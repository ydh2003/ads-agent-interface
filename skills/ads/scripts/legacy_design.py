"""Read or edit an ADS schematic through an installed Linux AEL Relay."""

import argparse
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

from solve_netlist import file_sha256, solve, staged_path


TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "legacy-design.ael.in"


def ael_string(value):
    value = str(value)
    if any(ord(character) < 32 or ord(character) > 126 for character in value):
        raise ValueError("legacy ADS inputs must be printable ASCII")
    return '"{}"'.format(value.replace("\\", "\\\\").replace('"', '\\"'))


def render_job(nonce, result, workspace, cellview, action, netlist=None, instance="", parameter="",
               expect="", value=""):
    fields = {
        "NONCE": nonce,
        "RESULT": result,
        "WORKSPACE": workspace,
        "CELLVIEW": cellview,
        "ACTION": action,
        "INSTANCE": instance,
        "PARAMETER": parameter,
        "EXPECT": expect,
        "VALUE": value,
        "NETLIST": netlist or "",
    }
    replacements = {name: ael_string(text) for name, text in fields.items()}
    replacements["PREFIX"] = "ads_workflow_" + nonce
    return re.sub(
        r"__([A-Z]+)__", lambda match: replacements[match.group(1)],
        TEMPLATE.read_text(encoding="ascii"),
    )


def execute(args):
    if not math.isfinite(args.result_timeout) or args.result_timeout <= 0:
        raise ValueError("expected a positive finite result timeout")
    workspace = args.workspace.resolve(strict=True)
    if not (workspace / "lib.defs").is_file():
        raise ValueError("expected an existing ADS workspace with lib.defs")
    if not re.fullmatch(r"[^:\s]+:[^:\s]+:schematic", args.cellview):
        raise ValueError("expected library:cell:schematic")
    runtime = args.runtime_dir.resolve(strict=True)
    if not runtime.is_dir() or runtime.stat().st_uid != os.getuid() or runtime.stat().st_mode & 0o077:
        raise ValueError("use the private runtime directory created by install-relay")
    install = args.install.resolve(strict=True)

    run_dir = args.run_dir.resolve()
    run_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    evidence = run_dir / ".ads-design"
    if args.action == "read" and args.dataset:
        raise ValueError("a solve requires netlist or set")
    netlist = None
    if args.action != "read":
        netlist = staged_path(run_dir, args.netlist)
        if evidence in netlist.parents or netlist.exists() or not netlist.parent.is_dir():
            raise ValueError("netlist output must be a new file outside the evidence directory")
    if args.dataset:
        dataset = staged_path(run_dir, args.dataset)
        if (dataset == netlist or evidence in dataset.parents or dataset.exists()
                or dataset.suffix.lower() != ".ds" or not dataset.parent.is_dir()
                or (run_dir / ".ads-run").exists()):
            raise ValueError("expected a fresh batch run and an unused .ds output path")
        configured = os.environ.get("HPEESOF_DIR")
        if configured and Path(configured).resolve() != install:
            raise ValueError("load the selected ADS installation's profile before solving")
        for name in ("hpeesofsimScript", "dsdump"):
            executable = install / "bin" / name
            if not executable.is_file() or not os.access(str(executable), os.X_OK):
                raise ValueError("ADS executable unavailable: {}".format(executable))

    nonce = uuid.uuid4().hex
    job = runtime / ("schematic-" + nonce + ".ael")
    source = render_job(nonce, runtime / "result.txt", workspace, args.cellview, args.action, netlist,
                        args.instance, args.parameter, args.expect, args.value)
    evidence.mkdir(mode=0o700)
    with job.open("x", encoding="ascii", newline="\n") as stream:
        stream.write(source)
    command = [
        sys.executable, "-m", "ads_bridge_lite", "--ads-pid", str(args.ads_pid),
        "run-job", "--transport", "relay", "--runtime-dir", str(runtime),
        "--relay-trigger", args.relay_trigger,
        "--workspace", str(workspace), "--require-install", str(install),
        "--job", str(job), "--job-sha256", file_sha256(job), "--nonce", nonce,
        "--result-timeout", str(args.result_timeout),
    ]
    error_log = evidence / "bridge.stderr"
    with (evidence / "bridge.stdout").open("xb") as output, error_log.open("xb") as errors:
        completed = subprocess.run(command, stdout=output, stderr=errors)
    try:
        with error_log.open(encoding="utf-8", errors="replace") as errors:
            for line in errors:
                if line.startswith("ADS_BRIDGE_UPDATE_AVAILABLE="):
                    sys.stderr.write(line)
    except OSError:
        pass
    if completed.returncode:
        raise RuntimeError("ADS job exited with {}; inspect {} before retrying".format(
            completed.returncode, evidence,
        ))
    if netlist and (netlist.is_symlink() or not netlist.is_file() or not netlist.stat().st_size):
        raise RuntimeError("ADS did not produce a new nonempty netlist")
    print(evidence / "bridge.stdout", flush=True)
    if args.dataset:
        print(solve(install, run_dir, args.netlist, args.dataset))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ads-pid", type=int, required=True)
    parser.add_argument("--runtime-dir", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--cellview", required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    install = os.environ.get("HPEESOF_DIR")
    parser.add_argument("--install", type=Path, required=not install, default=install)
    parser.add_argument("--result-timeout", type=float, default=60)
    parser.add_argument("--relay-trigger", choices=("auto", "atspi", "x11"), default="auto")
    parser.add_argument("--netlist", default="circuit.net")
    parser.add_argument("--dataset", help="also solve and export this expected new .ds file")
    actions = parser.add_subparsers(dest="action")
    read = actions.add_parser("read")
    edit = actions.add_parser("set")
    actions.add_parser("netlist")
    for action in (read, edit):
        action.add_argument("--instance", required=True)
        action.add_argument("--parameter", required=True)
    edit.add_argument("--expect", required=True)
    edit.add_argument("--value", required=True)
    parser.set_defaults(instance="", parameter="", expect="", value="")
    args = parser.parse_args()
    if not args.action:
        parser.error("choose read, set or netlist")
    if os.name != "posix" or not os.path.isdir("/proc"):
        parser.error("run this helper on the Linux ADS host")
    if os.environ.get("ADS_BRIDGE_LITE_ENABLE") != "1":
        parser.error("set ADS_BRIDGE_LITE_ENABLE=1 to send the ADS job")
    try:
        execute(args)
    except (OSError, RuntimeError, ValueError) as error:
        print("ADS design: {}".format(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
