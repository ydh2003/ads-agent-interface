"""Command-line interface for the short-lived ADS Bridge Lite."""

from __future__ import print_function

import argparse
import getpass
import os
import sys
import time

try:
    import pwd
except ImportError:  # pragma: no cover - local Windows inspection only
    pwd = None

from .backends.gemx_ads2020 import SUPPORTED_LIBRARY_SHA256
from .job import execute_job
from .session import ProcfsAdsLocator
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


def _locator(args):
    return ProcfsAdsLocator(ads_user=args.ads_user, proc_root=args.proc_root)


def _print_identity(identity):
    print("ADS_INSTANCE_COUNT=1")
    for line in identity.summary_lines():
        print(line)
    print(
        "LIBGEMX_SUPPORTED={0}".format(
            "true"
            if identity.library_sha256 == SUPPORTED_LIBRARY_SHA256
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
    return 0


def command_run_job(args):
    locator = _locator(args)
    identity = locator.locate()
    if identity.library_sha256 != SUPPORTED_LIBRARY_SHA256:
        raise RuntimeError(
            "current ADS GEMX library hash is not qualified for v1 CLI"
        )
    _ensure_loader_environment(identity)

    runtime_dir = _runtime_dir(args)
    result_file = os.path.join(runtime_dir, "result.txt")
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
    )
    print("JOB_SHA256={0}".format(actual_sha256))
    print("TRANSPORT_COMMAND={0!r}".format(command))
    print("AEMX_SEND_RESULT={0}".format(transport.send_result))
    print("TERMINAL_TYPE={0}".format(transport.terminal_type))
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


def build_parser():
    parser = argparse.ArgumentParser(prog="ads-bridge-lite")
    parser.set_defaults(handler=None)
    parser.add_argument("--ads-user", default=_default_user())
    parser.add_argument("--proc-root", default="/proc")
    subparsers = parser.add_subparsers(dest="command")

    inspect_parser = subparsers.add_parser("inspect")
    inspect_parser.set_defaults(handler=command_inspect)

    run_parser = subparsers.add_parser("run-job")
    run_parser.add_argument("--runtime-dir")
    run_parser.add_argument("--job", required=True)
    run_parser.add_argument("--job-sha256", required=True)
    run_parser.add_argument("--nonce", required=True)
    run_parser.add_argument("--result-timeout", type=float, default=5.0)
    run_parser.add_argument("--expected-marker")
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
    raise SystemExit(code)
