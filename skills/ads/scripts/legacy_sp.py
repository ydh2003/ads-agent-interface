"""Check two specific single-leaf ADS 2017 SP fixtures from pinned dsdump text."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re


def check_dump(text, fixture, resistance):
    if fixture not in ("series", "workspace") or resistance not in (50, 75):
        raise ValueError("unsupported fixture")
    workspace = fixture == "workspace"
    blocks = re.split(r"^\* Vectorset name: ", text, flags=re.M)
    blocks = [s for s in blocks if s.startswith('"SP1.SP"\n')]
    if len(blocks) != 1 or blocks[0].count("* Leaf node name:") != 1:
        raise ValueError("expected exactly one SP1.SP leaf")
    meta, section = blocks[0].split("* Number of points: ")
    head, data = section.split("\n", 1)
    records = re.findall(r'^\s*(\d+): "([^"\n]+)" 0 (\w)\s*$', meta, re.M)
    if not records or records[0] != ("0", "freq", "r"):
        raise ValueError("missing real frequency axis")
    names = [name for _, name, _ in records[1:]]
    n = 4 if workspace else 2
    count = 36 if workspace else 6
    points = 24 if workspace else 3
    if (
        len(set(names)) != count
        or len(names) != count
        or int(head) != points
        or records[1:] != [(str(k), name, "c") for k, name in enumerate(names)]
    ):
        raise ValueError("unexpected dependent layout")
    lines = [line.strip() for line in data.splitlines() if line.strip() and not line.startswith("#")]
    if len(lines) != points * (count + 1):
        raise ValueError("truncated or extra SP rows")
    worst = -1
    trace = []
    for k in range(points):
        row = lines[k * (count + 1) : (k + 1) * (count + 1)]
        index, freq = row[0].split(":")
        f = float(freq)
        expected = min(10e9, 1e9 + k * (4e8 if workspace else 5e8))
        if int(index) != k or f != expected:
            raise ValueError("wrong SP frequency or index")
        values = {}
        for name, line in zip(names, row[1:]):
            if not (line.startswith("(") and line.endswith(")")):
                raise ValueError("expected complex pair")
            a, b = map(float, line[1:-1].split(","))
            if not (math.isfinite(a) and math.isfinite(b)):
                raise ValueError("nonfinite vector")
            values[name] = complex(a, b)
        z = [50.0] * n
        if workspace:
            z[0] = resistance
        if any(values["PortZ[{}]".format(i + 1)] != zi for i, zi in enumerate(z)):
            raise ValueError("wrong reference impedance")
        matrix = [[0.0] * n for _ in range(n)]
        for i in range(0, n, 2):
            r = (5 if i == 0 else 5 * 5e9 / f) if workspace else resistance
            a, b = z[i : i + 2]
            den = a + b + r
            matrix[i][i] = (b + r - a) / den
            matrix[i + 1][i + 1] = (a + r - b) / den
            matrix[i][i + 1] = matrix[i + 1][i] = 2 * math.sqrt(a * b) / den
        for i in range(n):
            for j in range(n):
                name = "S[{},{}]".format(i + 1, j + 1)
                err = abs(values[name] - matrix[i][j])
                if err > worst:
                    worst, location = err, [f, name]
        s21 = values["S[2,1]"]
        trace.append([f, s21.real, s21.imag])
    if worst > 1e-7:
        raise ValueError("SP fixture mismatch: {} at {}".format(worst, location))
    return dict(
        fixture=fixture,
        ohm=resistance,
        complex_values=n * n * points,
        max_abs=worst,
        worst=location,
        s21=trace,
    )


def verify(run, fixture, ohm):
    folder = run / ".ads-run"
    s = json.loads((folder / "status.json").read_text(encoding="utf-8"))
    raw = (folder / "dataset.txt").read_bytes()
    if (
        s["status"] != "exported"
        or s["solver_exit"] != 0
        or s["dsdump_exit"] != 0
        or s["actual_datasets"] != [s["dataset"]]
        or not s["run_id"]
        or hashlib.sha256(raw).hexdigest() != s["dataset_dump_sha256"]
    ):
        raise ValueError("unbound or failed SP dump")
    report = check_dump(raw.decode("utf-8").replace("\r\n", "\n"), fixture, ohm)
    report.update(run_id=s["run_id"], dataset_sha256=s["dataset_sha256"])
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture", choices=["series", "workspace"])
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    args = p.parse_args()
    runs = [verify(folder, args.fixture, r) for folder, r in [(args.before, 50), (args.after, 75)]]
    if any(runs[0][key] == runs[1][key] for key in ("run_id", "dataset_sha256")):
        raise ValueError("the two runs must be independent")
    print(json.dumps(runs, allow_nan=False))
