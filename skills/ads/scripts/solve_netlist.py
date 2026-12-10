"""Solve a staged ADS netlist and export its newly created dataset."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def staged_path(run_dir, relative_name):
    relative = Path(relative_name)
    if (relative.is_absolute() or not relative.parts or ".." in relative.parts
            or relative.parts[0] == ".ads-run"):
        raise ValueError("expected a relative path inside the staged run directory")
    target = run_dir / relative
    resolved = target.resolve()
    if run_dir not in resolved.parents or run_dir / ".ads-run" in resolved.parents:
        raise ValueError("path escapes the staged inputs and outputs: {}".format(relative_name))
    if target.is_symlink():
        raise ValueError("expected a file path rather than a symbolic link: {}".format(relative_name))
    return resolved


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_status(evidence, report):
    temporary = evidence / "status.json.tmp"
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(evidence / "status.json")


def invoke(argv, directory, stdout_path, stderr_path, environment):
    with stdout_path.open("xb") as stdout, stderr_path.open("xb") as stderr:
        return subprocess.run(
            argv, cwd=str(directory), stdout=stdout, stderr=stderr, env=environment,
        ).returncode


def solve(install, run_dir, netlist_name, dataset_name):
    run_dir = run_dir.resolve(strict=True)
    netlist = staged_path(run_dir, netlist_name)
    dataset = staged_path(run_dir, dataset_name)
    if not netlist.is_file() or not netlist.stat().st_size:
        raise ValueError("expected a nonempty staged ADS netlist")
    if dataset.suffix.lower() != ".ds" or not dataset.parent.is_dir():
        raise ValueError("expected a .ds output path with an existing parent directory")
    if dataset.exists():
        raise ValueError("expected dataset already exists; use a new run directory")

    install = install.resolve(strict=True)
    environment = os.environ.copy()
    configured_install = environment.get("HPEESOF_DIR")
    if configured_install and Path(configured_install).resolve() != install:
        raise ValueError("HPEESOF_DIR differs from --install; load the selected ADS profile")
    environment["HPEESOF_DIR"] = str(install)
    solver = install / "bin" / "hpeesofsimScript"
    reader = install / "bin" / "dsdump"
    for executable in (solver, reader):
        if not executable.is_file() or not os.access(str(executable), os.X_OK):
            raise ValueError("ADS executable unavailable: {}".format(executable))

    evidence = run_dir / ".ads-run"
    evidence.mkdir(mode=0o700)
    input_digest = file_sha256(netlist)
    report = {
        "ads_install": str(install),
        "netlist": str(netlist.relative_to(run_dir)),
        "netlist_sha256": input_digest,
        "dataset": str(dataset.relative_to(run_dir)),
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "status": "running",
    }
    write_status(evidence, report)
    try:
        report["solver_exit"] = invoke(
            [str(solver), str(run_dir), report["netlist"]],
            run_dir, evidence / "solver.stdout", evidence / "solver.stderr", environment,
        )
        if report["solver_exit"] != 0:
            raise RuntimeError("ADS solver exited with {}".format(report["solver_exit"]))
        if dataset.is_symlink() or not dataset.is_file() or not dataset.stat().st_size:
            raise RuntimeError("solver did not create the expected nonempty dataset")
        if staged_path(run_dir, dataset_name) != dataset:
            raise RuntimeError("dataset path changed during the solve")
        if file_sha256(netlist) != input_digest:
            raise RuntimeError("staged netlist changed during the solve")

        dump = evidence / "dataset.txt"
        dataset_digest = file_sha256(dataset)
        report["dsdump_exit"] = invoke(
            [str(reader), str(dataset)], run_dir, dump, evidence / "dsdump.stderr", environment,
        )
        if report["dsdump_exit"] != 0 or not dump.stat().st_size:
            raise RuntimeError("dsdump did not produce a usable export")
        if file_sha256(dataset) != dataset_digest:
            raise RuntimeError("dataset changed during export")
        report["dataset_sha256"] = dataset_digest
        report["dataset_dump"] = str(dump.relative_to(run_dir))
        report["status"] = "exported"
    except (OSError, RuntimeError, ValueError) as error:
        report["status"] = "failed"
        report["error"] = str(error)
        raise
    except KeyboardInterrupt:
        report["status"] = "interrupted"
        raise
    finally:
        report["ended_utc"] = datetime.now(timezone.utc).isoformat()
        write_status(evidence, report)
    return evidence / "status.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    configured_install = os.environ.get("HPEESOF_DIR")
    parser.add_argument("--install", type=Path, required=not configured_install, default=configured_install)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--netlist", required=True, help="staged path relative to the run directory")
    parser.add_argument("--dataset", required=True, help="expected new .ds path relative to the run directory")
    args = parser.parse_args()
    try:
        print(solve(args.install, args.run_dir, args.netlist, args.dataset))
    except (OSError, RuntimeError, ValueError) as error:
        print("ADS solve: {}".format(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
