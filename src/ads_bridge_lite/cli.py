"""Command-line interface for the short-lived ADS Bridge Lite."""

from __future__ import print_function

import argparse
import getpass
import json
import math
import os
import sys
import time

try:
    import pwd
except ImportError:  # pragma: no cover - local Windows inspection only
    pwd = None

from . import __version__, updates
from .backends.atspi import AtspiUnavailable, prepare_atspi_trigger
from .backends.gemx_ads2020 import Ads2020GemxTransport, SUPPORTED_LIBRARY_SHA256
from .backends.relay import ResidentRelayTransport, inspect_relay
from .job import execute_job
from .relay_install import check_x11_runtime, provision_relay, wait_for_relay
from .session import ProcfsAdsLocator, read_process_environment
from .simulation import (
    DEFAULT_DSDUMP,
    ProcfsSimulatorLocator,
    SimulatorIdentity,
    baseline_keys,
    dump_dataset,
    parse_identity_token,
    wait_for_simulation,
    wait_for_simulator_exit,
)


LOADER_READY_ENV = "ADS_BRIDGE_LITE_LOADER_READY"


def _default_user():
    if pwd is None:
        return getpass.getuser()
    return pwd.getpwuid(os.getuid()).pw_name


def _runtime_dir(args):
    if args.runtime_dir:
        return os.path.realpath(args.runtime_dir)
    if pwd is None:
        raise RuntimeError("--runtime-dir is required outside Linux")
    return os.path.join(pwd.getpwnam(args.ads_user).pw_dir, "ads-bridge-lite-runtime")


def _nonnegative_seconds(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds < 0:
        raise argparse.ArgumentTypeError("expected a finite nonnegative duration")
    return seconds


def _locator(args):
    return ProcfsAdsLocator(
        ads_user=args.ads_user, proc_root=args.proc_root, target_pid=args.ads_pid,
        require_portmapper=args.transport == "direct",
    )


def _relay_manifest(args):
    return os.path.join(_runtime_dir(args), "relay.json")


def _print_relay(inspection):
    print("RELAY_READY={0}".format(str(inspection.ready).lower()))
    print("RELAY_REASON={0}".format(inspection.reason))


def _print_identity(identity):
    print("ADS_INSTANCE_COUNT=1")
    for line in identity.summary_lines():
        print(line)
    print(
        "LIBGEMX_SUPPORTED={0}".format(
            "true"
            if identity.portmapper is not None
            and identity.library_sha256 == SUPPORTED_LIBRARY_SHA256
            else "false"
        )
    )


def _ensure_loader_environment(identity):
    loader_path = os.pathsep.join(identity.loader_components)
    if (
        os.environ.get(LOADER_READY_ENV) == identity.loader_sha256
        and os.environ.get("LD_LIBRARY_PATH") == loader_path
    ):
        return
    environment = os.environ.copy()
    environment["LD_LIBRARY_PATH"] = loader_path
    environment[LOADER_READY_ENV] = identity.loader_sha256
    argv = [sys.executable, "-m", "ads_bridge_lite"] + sys.argv[1:]
    os.execvpe(sys.executable, argv, environment)


def command_inspect(args):
    identity = _locator(args).locate()
    _print_identity(identity)
    if args.transport == "relay":
        inspection = inspect_relay(_relay_manifest(args), identity)
        _print_relay(inspection)
    return 0


def command_install_relay(args):
    locator = _locator(args)
    identity = locator.locate()
    files = provision_relay(
        identity, args.proc_root, _runtime_dir(args), _relay_manifest(args),
        display=args.display, xauthority=args.xauthority,
        menu_x=args.menu_x, menu_y=args.menu_y,
    )
    _print_identity(identity)
    print("RELAY_BOOTSTRAP={0}".format(files["bootstrap_path"]))
    print('RELAY_ADS_ACTION_1=load("{0}", "CmdOp");'.format(
        files["bootstrap_path"].replace("\\", "\\\\").replace('"', '\\"')
    ))
    print("RELAY_ADS_ACTION_2=adsbr_relay_install_menu();")
    sys.stdout.flush()
    if args.wait_seconds:
        _print_relay(wait_for_relay(locator, identity, files["manifest_path"], args.wait_seconds))
    return 0


def _relay_transport(endpoint, args):
    if args.relay_trigger != "x11":
        try:
            trigger = prepare_atspi_trigger(
                endpoint.ads_pid, read_process_environment(args.proc_root, endpoint.ads_pid),
                args.relay_timeout,
            )
        except AtspiUnavailable:
            if args.relay_trigger == "atspi":
                raise
        else:
            return ResidentRelayTransport(endpoint, args.relay_timeout, trigger, trigger_name="atspi")
    check_x11_runtime()
    return ResidentRelayTransport(endpoint, args.relay_timeout)


def command_run_job(args):
    locator = _locator(args)
    identity = locator.locate()
    if args.workspace and identity.cwd != os.path.realpath(args.workspace):
        raise RuntimeError("selected ADS is not in the requested workspace")
    if args.require_install:
        executable = os.path.realpath(os.path.join(args.proc_root, str(identity.pid), "exe"))
        installation = os.path.realpath(args.require_install)
        if os.path.commonpath((installation, executable)) != installation:
            raise RuntimeError("selected ADS process is outside the requested installation")
    runtime_dir = _runtime_dir(args)
    result_file = os.path.join(runtime_dir, "result.txt")
    if args.transport == "relay":
        inspection = inspect_relay(_relay_manifest(args), identity)
        if not inspection.ready:
            raise RuntimeError("relay is not ready: {}".format(inspection.reason))

        def transport_factory(current):
            ready = inspect_relay(_relay_manifest(args), current)
            if not ready.ready:
                raise RuntimeError("relay is not ready: {}".format(ready.reason))
            return _relay_transport(ready.endpoint, args)
    else:
        if identity.library_sha256 != SUPPORTED_LIBRARY_SHA256:
            raise RuntimeError("current ADS GEMX library hash is not qualified for v1 CLI")
        _ensure_loader_environment(identity)
        transport_factory = Ads2020GemxTransport

    _print_identity(identity)
    actual_sha256, command, transport, result = execute_job(
        identity=identity,
        locator=locator,
        job_path=args.job,
        job_sha256=args.job_sha256,
        runtime_dir=runtime_dir,
        result_file=result_file,
        nonce=args.nonce,
        result_timeout=args.result_timeout,
        expected_marker=args.expected_marker,
        transport_factory=transport_factory,
    )
    print("JOB_SHA256={0}".format(actual_sha256))
    print("TRANSPORT_COMMAND={0!r}".format(command))
    if args.transport == "direct":
        print("AEMX_SEND_RESULT={0}".format(transport.send_result))
        print("TERMINAL_TYPE={0}".format(transport.terminal_type))
    else:
        print("RELAY_WAIT_MODE={0}".format(transport.wait_mode))
    print("TERMINAL_PAYLOAD={0!r}".format(transport.terminal_payload))
    print("ADS_PID_UNCHANGED=true")
    print("RESULT_FILE_CURRENT=true")
    print("RESULT_NONCE_MATCH=true")
    print("RAW_RESULT_BEGIN")
    sys.stdout.write(result.raw)
    if result.raw and not result.raw.endswith("\n"):
        sys.stdout.write("\n")
    print("RAW_RESULT_END")
    print("JOB_STATUS={0}".format(result.status))
    return 0 if result.ok else 10


def _simulator_locator(args):
    return ProcfsSimulatorLocator(
        ads_user=args.ads_user, proc_root=args.proc_root
    )


def command_sim_snapshot(args):
    captured_at = time.time()
    snapshot = _simulator_locator(args).snapshot()
    print("SIM_SNAPSHOT_EPOCH={0:.6f}".format(captured_at))
    print("SIM_BASELINE_COUNT={0}".format(len(snapshot)))
    for identity in sorted(snapshot.values(), key=lambda item: item.pid):
        print("SIM_BASELINE={0}".format(identity.token))
        print("SIM_{0}_CWD={1}".format(identity.pid, identity.cwd))
        print(
            "SIM_{0}_CMDLINE={1}".format(
                identity.pid, " ".join(identity.cmdline)
            )
        )
    return 0


def command_wait_simulation(args):
    evidence = wait_for_simulation(
        locator=_simulator_locator(args),
        baseline=baseline_keys(args.baseline),
        dataset=args.dataset,
        started_after=args.started_after,
        timeout_seconds=args.timeout,
        log_path=args.log,
        required_log_markers=args.require_log_marker,
        poll_interval=args.poll_interval,
        settle_seconds=args.settle_seconds,
    )
    print("SIMULATION_COMPLETION_EVIDENCE=PASS")
    print("SIM_PID={0}".format(evidence.simulator.pid))
    print("SIM_START_TICKS={0}".format(evidence.simulator.start_ticks))
    print("SIM_CWD={0}".format(evidence.simulator.cwd))
    print("DATASET={0}".format(evidence.dataset))
    print("DATASET_SIZE={0}".format(evidence.dataset_size))
    print("DATASET_SHA256={0}".format(evidence.dataset_sha256))
    if evidence.log_path:
        print("SIM_LOG={0}".format(evidence.log_path))
    for marker in evidence.required_log_markers:
        print("SIM_LOG_MARKER_FOUND={0}".format(marker))
    return 0


def command_dump_dataset(args):
    result = dump_dataset(
        dataset=args.dataset,
        executable=args.dsdump,
        timeout_seconds=args.timeout,
    )
    print("DSDUMP_COMMAND={0!r}".format(result.command))
    print("DSDUMP_EXIT={0}".format(result.returncode))
    print("DSDUMP_STDOUT_BEGIN")
    sys.stdout.write(result.stdout)
    if result.stdout and not result.stdout.endswith("\n"):
        sys.stdout.write("\n")
    print("DSDUMP_STDOUT_END")
    if result.stderr:
        print("DSDUMP_STDERR_BEGIN")
        sys.stdout.write(result.stderr)
        if not result.stderr.endswith("\n"):
            sys.stdout.write("\n")
        print("DSDUMP_STDERR_END")
    return 0


def command_wait_simulator_exit(args):
    pid, start_ticks = parse_identity_token(args.simulator)
    identity = SimulatorIdentity(pid, start_ticks, "", ())
    wait_for_simulator_exit(
        _simulator_locator(args),
        identity,
        timeout_seconds=args.timeout,
        poll_interval=args.poll_interval,
    )
    print("EXACT_SIMULATOR_EXITED=true")
    print("SIM_PID={0}".format(pid))
    print("SIM_START_TICKS={0}".format(start_ticks))
    return 0


def command_check_update(args):
    report = updates.check_update(refresh=True)
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        messages = {
            "update-available": "Installed {current_version}. New version {latest_tag} at {version_url}",
            "up-to-date": "Installed {current_version}. Latest published tag is {latest_tag}.",
            "no-version-tags": "Installed {current_version}. No version tags have been published.",
            "unavailable": "Installed {current_version}. Could not check GitHub for version tags.",
        }
        print(messages[report["status"]].format(**report))
    return 2 if report["status"] == "unavailable" else 0


def build_parser():
    parser = argparse.ArgumentParser(prog="ads-bridge-lite")
    parser.set_defaults(handler=None)
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    parser.add_argument("--ads-user", default=_default_user())
    parser.add_argument("--proc-root", default="/proc")
    parser.add_argument("--ads-pid", type=int)
    subparsers = parser.add_subparsers(dest="command")

    update_parser = subparsers.add_parser("check-update", help="check published version tags")
    update_parser.add_argument("--json", action="store_true", help="emit one JSON report")
    update_parser.set_defaults(handler=command_check_update)

    inspect_parser = subparsers.add_parser("inspect")
    inspect_parser.add_argument("--transport", choices=("direct", "relay"), default="direct")
    inspect_parser.add_argument("--runtime-dir")
    inspect_parser.set_defaults(handler=command_inspect)

    install_parser = subparsers.add_parser("install-relay")
    install_parser.add_argument("--runtime-dir", required=True)
    install_parser.add_argument("--display")
    install_parser.add_argument("--xauthority")
    install_parser.add_argument("--menu-x", type=int, default=375)
    install_parser.add_argument("--menu-y", type=int, default=10)
    install_parser.add_argument("--wait-seconds", type=_nonnegative_seconds, default=0)
    install_parser.set_defaults(handler=command_install_relay, transport="relay")

    run_parser = subparsers.add_parser("run-job")
    run_parser.add_argument("--runtime-dir")
    run_parser.add_argument("--job", required=True)
    run_parser.add_argument("--job-sha256", required=True)
    run_parser.add_argument("--nonce", required=True)
    run_parser.add_argument("--result-timeout", type=float, default=5.0)
    run_parser.add_argument("--expected-marker")
    run_parser.add_argument("--workspace", help="require ADS's current workspace path")
    run_parser.add_argument("--require-install", help="require the ADS executable to belong to this installation")
    run_parser.add_argument("--transport", choices=("direct", "relay"), default="direct")
    run_parser.add_argument(
        "--relay-trigger", choices=("auto", "atspi", "x11"), default="auto",
        help="select the relay menu trigger (auto tries AT-SPI before X11)",
    )
    run_parser.add_argument("--relay-timeout", type=_nonnegative_seconds, default=10.0)
    run_parser.set_defaults(handler=command_run_job)

    snapshot_parser = subparsers.add_parser("sim-snapshot")
    snapshot_parser.set_defaults(handler=command_sim_snapshot)

    wait_parser = subparsers.add_parser("wait-simulation")
    wait_parser.add_argument("--baseline", action="append", default=[])
    wait_parser.add_argument("--dataset", required=True)
    wait_parser.add_argument("--started-after", type=float, required=True)
    wait_parser.add_argument("--log")
    wait_parser.add_argument(
        "--require-log-marker", action="append", default=[]
    )
    wait_parser.add_argument("--timeout", type=float, default=60.0)
    wait_parser.add_argument("--poll-interval", type=float, default=0.1)
    wait_parser.add_argument("--settle-seconds", type=float, default=0.5)
    wait_parser.set_defaults(handler=command_wait_simulation)

    dump_parser = subparsers.add_parser("dump-dataset")
    dump_parser.add_argument("--dataset", required=True)
    dump_parser.add_argument("--dsdump", default=DEFAULT_DSDUMP)
    dump_parser.add_argument("--timeout", type=float, default=30.0)
    dump_parser.set_defaults(handler=command_dump_dataset)

    exit_parser = subparsers.add_parser("wait-simulator-exit")
    exit_parser.add_argument("--simulator", required=True)
    exit_parser.add_argument("--timeout", type=float, default=10.0)
    exit_parser.add_argument("--poll-interval", type=float, default=0.1)
    exit_parser.set_defaults(handler=command_wait_simulator_exit)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.handler is None:
        parser.print_help()
        raise SystemExit(2)
    try:
        code = args.handler(args)
    except Exception as exc:
        sys.stderr.write("BRIDGE_ERROR={0}\n".format(exc))
        code = 2
    if args.command in ("inspect", "run-job"):
        updates.notify_on_use()
    raise SystemExit(code)
