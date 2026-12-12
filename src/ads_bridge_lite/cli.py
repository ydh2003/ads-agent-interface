"""Short-lived bridge CLI. Native solving and SDK editing live in skills/ads."""
import argparse
import getpass
import json
import math
import os
import sys
import time
try:
    import pwd
except ImportError:
    pwd = None

from . import __version__, updates
from .backends.atspi import AtspiUnavailable, prepare_atspi_trigger
from .backends.gemx_ads2020 import Ads2020GemxTransport, SUPPORTED_LIBRARY_SHA256
from .backends.relay import ResidentRelayTransport, inspect_relay
from .job import execute_job
from .relay_install import check_x11_runtime, provision_relay, wait_for_relay
from .session import ProcfsAdsLocator, read_process_environment
from .simulation import (DEFAULT_DSDUMP, ProcfsSimulatorLocator, SimulatorIdentity, baseline_keys,
                         dump_dataset, log_cursor, parse_identity_token, wait_for_simulation, wait_for_simulator_exit)


def _seconds(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds < 0:
        raise argparse.ArgumentTypeError('expected a finite nonnegative duration')
    return seconds


def _runtime_dir(args):
    if args.runtime_dir:
        return os.path.realpath(args.runtime_dir)
    return os.path.join(pwd.getpwnam(args.ads_user).pw_dir,'ads-bridge-lite-runtime')


def _locator(args):
    return ProcfsAdsLocator(ads_user=args.ads_user,proc_root=args.proc_root,target_pid=args.ads_pid,
                            require_portmapper=args.transport=='direct')


def _print_identity(identity):
    print('ADS_INSTANCE_COUNT=1')
    for line in identity.summary_lines():
        print(line)
    print('LIBGEMX_SUPPORTED='+str(identity.library_sha256==SUPPORTED_LIBRARY_SHA256).lower())


def _print_relay(info):
    print('RELAY_READY='+str(info.ready).lower())
    print('RELAY_REASON='+info.reason)


def command_inspect(args):
    identity=_locator(args).locate()
    _print_identity(identity)
    if args.transport=='relay':
        _print_relay(inspect_relay(os.path.join(_runtime_dir(args),'relay.json'),identity))
    return 0


def command_install_relay(args):
    locator=_locator(args)
    identity=locator.locate()
    root=_runtime_dir(args)
    files=provision_relay(identity,args.proc_root,root,os.path.join(root,'relay.json'),
                          display=args.display,xauthority=args.xauthority,menu_x=args.menu_x,menu_y=args.menu_y)
    _print_identity(identity)
    print('RELAY_BOOTSTRAP='+files['bootstrap_path'])
    print('RELAY_ADS_ACTION_1=load({}, "CmdOp");'.format(json.dumps(files['bootstrap_path'],ensure_ascii=False)))
    print('RELAY_ADS_ACTION_2=adsbr_relay_install_menu();',flush=True)
    if args.wait_seconds:
        _print_relay(wait_for_relay(locator,identity,files['manifest_path'],args.wait_seconds))
    return 0


def _relay_transport(endpoint,args):
    if args.relay_trigger!='x11':
        try:
            trigger=prepare_atspi_trigger(endpoint.ads_pid,read_process_environment(args.proc_root,endpoint.ads_pid),args.relay_timeout)
        except AtspiUnavailable:
            if args.relay_trigger=='atspi':
                raise
        else:
            return ResidentRelayTransport(endpoint,args.relay_timeout,trigger,trigger_name='atspi')
    check_x11_runtime()
    return ResidentRelayTransport(endpoint,args.relay_timeout)


def _ensure_loader_environment(identity):
    path=os.pathsep.join(identity.loader_components)
    key='ADS_BRIDGE_LITE_LOADER_READY'
    if os.environ.get(key)==identity.loader_sha256 and os.environ.get('LD_LIBRARY_PATH')==path:
        return
    env=dict(os.environ,LD_LIBRARY_PATH=path)
    env[key]=identity.loader_sha256
    os.execvpe(sys.executable,[sys.executable,'-m','ads_bridge_lite']+sys.argv[1:],env)


def command_run_job(args):
    locator=_locator(args)
    identity=locator.locate()
    if args.workspace and identity.cwd!=os.path.realpath(args.workspace):
        raise RuntimeError('unexpected workspace')
    if args.require_install:
        install=os.path.realpath(args.require_install)
        if not identity.executable or os.path.commonpath((install,identity.executable))!=install:
            raise RuntimeError('selected ADS process is outside the requested installation')
    root=_runtime_dir(args)
    if args.transport=='relay':
        def factory(current):
            info=inspect_relay(os.path.join(root,'relay.json'),current)
            if not info.ready:
                raise RuntimeError('relay not ready: '+info.reason)
            return _relay_transport(info.endpoint,args)
    else:
        if identity.library_sha256!=SUPPORTED_LIBRARY_SHA256:
            raise RuntimeError('GEMX library hash is not qualified')
        _ensure_loader_environment(identity)
        factory=Ads2020GemxTransport
    _print_identity(identity)
    digest,command,transport,result=execute_job(identity,locator,args.job,args.job_sha256,root,
        os.path.join(root,'result.txt'),args.nonce,args.result_timeout,args.expected_marker,factory)
    print('JOB_SHA256='+digest)
    print('TRANSPORT_COMMAND='+repr(command))
    if args.transport=='direct':
        print('AEMX_SEND_RESULT={}'.format(transport.send_result))
        print('TERMINAL_TYPE={}'.format(transport.terminal_type))
    else:
        print('RELAY_WAIT_MODE='+transport.wait_mode)
    print('TERMINAL_PAYLOAD='+repr(transport.terminal_payload))
    print('ADS_PID_UNCHANGED=true\nRESULT_FILE_CURRENT=true\nRESULT_NONCE_MATCH=true')
    print('RAW_RESULT_BEGIN')
    sys.stdout.write(result.raw)
    if not result.raw.endswith('\n'):
        print()
    print('RAW_RESULT_END')
    print('JOB_STATUS='+result.status)
    return 0 if result.ok else 10


def simulation_command(args):
    if args.command=='dump-dataset':
        result=dump_dataset(args.dataset,args.dsdump,args.timeout)
        print('DSDUMP_COMMAND='+repr(result.command))
        print('DSDUMP_EXIT=0\nDSDUMP_STDOUT_BEGIN')
        print(result.stdout.rstrip('\n'))
        print('DSDUMP_STDOUT_END')
        if result.stderr:
            print('DSDUMP_STDERR_BEGIN\n'+result.stderr.rstrip('\n')+'\nDSDUMP_STDERR_END')
        return 0
    loc=ProcfsSimulatorLocator(ads_user=args.ads_user,proc_root=args.proc_root)
    if args.command=='sim-snapshot':
        started=time.time()
        snapshot=loc.snapshot()
        print('SIM_SNAPSHOT_EPOCH={:.6f}'.format(started))
        print('SIM_BASELINE_COUNT={}'.format(len(snapshot)))
        if args.log:
            print('SIM_LOG_CURSOR='+log_cursor(args.log))
        for item in sorted(snapshot.values(),key=lambda i:i.pid):
            print('SIM_BASELINE='+item.token)
            print('SIM_{}_CWD={}'.format(item.pid,item.cwd))
            print('SIM_{}_CMDLINE={}'.format(item.pid,' '.join(item.cmdline)))
        return 0
    if args.command=='wait-simulator-exit':
        pid,ticks=parse_identity_token(args.simulator)
        wait_for_simulator_exit(loc,SimulatorIdentity(pid,ticks,'',()),args.timeout,args.poll_interval)
        print('EXACT_SIMULATOR_EXITED=true')
    else:
        evidence=wait_for_simulation(loc,baseline_keys(args.baseline),args.dataset,args.started_after,args.timeout,
            args.log,args.require_log_marker,args.poll_interval,args.settle_seconds,args.sim_cwd,args.log_cursor)
        pid,ticks=evidence.simulator.key()
        print('SIMULATION_COMPLETION_EVIDENCE=OBSERVED')
        print('SIM_CWD='+evidence.simulator.cwd)
        print('DATASET='+evidence.dataset)
        print('DATASET_SIZE={}'.format(evidence.dataset_size))
        print('DATASET_SHA256='+evidence.dataset_sha256)
        print('SIM_LOG='+evidence.log_path)
        for marker in evidence.required_log_markers:
            print('SIM_LOG_MARKER_FOUND='+marker)
    print('SIM_PID={}'.format(pid))
    print('SIM_START_TICKS={}'.format(ticks))
    return 0


def command_check_update(args):
    report=updates.check_update(refresh=True)
    print(json.dumps(report,sort_keys=True) if args.json else '{}: {}'.format(report['status'],report.get('version_url') or report.get('releases_url')))
    return 2 if report['status']=='unavailable' else 0


def build_parser():
    p=argparse.ArgumentParser(prog='ads-bridge-lite')
    p.add_argument('--version',action='version',version='%(prog)s '+__version__)
    p.add_argument('--ads-user',default=pwd.getpwuid(os.getuid()).pw_name if pwd else getpass.getuser())
    p.add_argument('--proc-root',default='/proc')
    p.add_argument('--ads-pid',type=int)
    sub=p.add_subparsers(dest='command')
    update=sub.add_parser('check-update')
    update.add_argument('--json',action='store_true')
    update.set_defaults(handler=command_check_update)
    inspect=sub.add_parser('inspect')
    inspect.set_defaults(handler=command_inspect)
    install=sub.add_parser('install-relay')
    install.add_argument('--runtime-dir',required=True)
    install.add_argument('--display')
    install.add_argument('--xauthority')
    install.add_argument('--menu-x',type=int,default=375)
    install.add_argument('--menu-y',type=int,default=10)
    install.add_argument('--wait-seconds',type=_seconds,default=0)
    install.set_defaults(handler=command_install_relay,transport='relay')
    run=sub.add_parser('run-job')
    for cmd in (inspect,run):
        cmd.add_argument('--runtime-dir')
        cmd.add_argument('--transport',choices=['direct','relay'],default='direct')
    for name in ('job','job-sha256','nonce'):
        run.add_argument('--'+name,required=True)
    run.add_argument('--result-timeout',type=_seconds,default=5)
    run.add_argument('--expected-marker')
    run.add_argument('--workspace')
    run.add_argument('--require-install')
    run.add_argument('--relay-trigger',choices=['auto','atspi','x11'],default='auto')
    run.add_argument('--relay-timeout',type=_seconds,default=10)
    run.set_defaults(handler=command_run_job)
    snapshot=sub.add_parser('sim-snapshot')
    snapshot.add_argument('--log')
    wait=sub.add_parser('wait-simulation')
    wait.add_argument('--baseline',action='append',default=[])
    wait.add_argument('--started-after',type=float,required=True)
    for name in ('log','log-cursor','sim-cwd'):
        wait.add_argument('--'+name,required=True)
    wait.add_argument('--require-log-marker',action='append',required=True)
    wait.add_argument('--settle-seconds',type=_seconds,default=0.5)
    dump=sub.add_parser('dump-dataset')
    dump.add_argument('--dsdump',default=DEFAULT_DSDUMP)
    release=sub.add_parser('wait-simulator-exit')
    release.add_argument('--simulator',required=True)
    for cmd in (snapshot,wait,dump,release):
        cmd.set_defaults(handler=simulation_command)
    for cmd in (wait,dump):
        cmd.add_argument('--dataset',required=True)
    for cmd,default in ((wait,60),(dump,30),(release,10)):
        cmd.add_argument('--timeout',type=_seconds,default=default)
    for cmd in (wait,release):
        cmd.add_argument('--poll-interval',type=_seconds,default=0.1)
    return p


def main(argv=None):
    parser=build_parser()
    args=parser.parse_args(argv)
    if not args.command:
        parser.error('choose a command')
    try:
        code=args.handler(args)
    except Exception as exc:
        print('BRIDGE_ERROR={}'.format(exc),file=sys.stderr)
        code=2
    if args.command in ('inspect','run-job') and os.environ.get(updates.UPDATE_CHECK_ENV)=='1':
        updates.notify_on_use()
    raise SystemExit(code)
