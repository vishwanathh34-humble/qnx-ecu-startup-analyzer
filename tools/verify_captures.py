"""Check the published ECU Startup Analyzer reference evidence using Python 3.9+."""
import argparse
import csv
from decimal import Decimal
import hashlib
import json
from math import ceil
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

REFERENCE = "ba3ff36cd0286a138198c9c8a8cd3464ec2557d3"

def check(condition, message):
    if not condition:
        raise ValueError(message)

def document(path):
    return json.loads(path.read_text(encoding="utf-8"))

def run_cli(repo, root, label, source, expected_exit, baseline=None):
    report = root / (label + ".json")
    html = root / (label + ".html")
    cmd = [sys.executable, str(repo / "ecu_startup.py"), str(source),
           "--profile", str(repo / "examples/ecu-profile.json"),
           "--json", str(report), "--html", str(html)]
    if baseline:
        cmd.extend(["--baseline", str(baseline)])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    check(proc.returncode == expected_exit and report.exists() and html.exists(),
          f"{label}: expected exit {expected_exit} and both reports; got {proc.returncode} {proc.stderr}")
    return document(report)

def check_tutorial(repo):
    evidence = repo / "evidence/qnx-vm"
    base = evidence / "target-baseline.slog"
    late = evidence / "target-regression.slog"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        passing = run_cli(repo, root, "baseline", base, 0)
        check(passing["status"] == "PASS", "Baseline did not pass")
        regression = run_cli(repo, root, "regression", late, 1, base)
        check(regression == document(evidence / "target-report.json"), "Regression report differs from published JSON")
        partial = root / "lab-missing.slog"
        partial.write_bytes(b"".join(line for line in late.read_bytes().splitlines(True)
                                    if b"diagnostics ready" not in line))
        missing = run_cli(repo, root, "missing", partial, 2)
        diag = next(row for row in missing["components"] if row["name"] == "Diagnostics")
        check(missing["status"] == "INCOMPLETE" and "diag_ready" in diag["missing"],
              "Removing the ready marker did not mark Diagnostics incomplete")
    return {"baseline_exit": 0, "late_exit": 1, "missing_exit": 2, "matched_published_regression_json": True}

def check_series(repo, directory, modes, budget, profile_file):
    folder = repo / "evidence" / directory
    summary = document(folder / "summary.json")
    check(summary["pairs"] == 30 and summary["deadline_ms"] == budget, f"{directory}: wrong reference setup")
    check(summary["checks_per_trial"] == 32769 and summary["digest"] == "478b6fd1", f"{directory}: unexpected proof")
    profile = repo / "examples" / profile_file
    check(document(profile)["components"][0]["deadline_ms"] == budget, f"{profile.name}: wrong deadline")
    # Compare profile content across native LF and Windows CRLF checkouts.
    lf = profile.read_bytes().replace(b"\r\n", b"\n")
    profile_hashes = [hashlib.sha256(p).hexdigest() for p in (lf, lf.replace(b"\n", b"\r\n"))]
    check(summary["provenance"]["profile_sha256"] in profile_hashes, f"{directory}: profile hash differs")
    with (folder / "measurements.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    ordered = [(pair, mode) for pair in range(1, 31) for mode in (modes if pair % 2 else modes[::-1])]
    check([(int(r["pair"]), r["mode"]) for r in rows] == ordered, f"{directory}: incomplete or out-of-order pairs")
    check({r["log"] for r in rows} == {p.name for p in folder.glob("*.slog")}, f"{directory}: log inventory differs")
    times = {mode: [] for mode in modes}
    micros = []
    for row in rows:
        label = f"{int(row['pair']):03d}-{row['mode']}.slog"
        check(row["log"] == label, f"{directory}/{label}: filename mismatch")
        lines = [s.split(None, 4) for s in (folder / label).read_text(encoding="ascii").splitlines()]
        check(len(lines) == 3 and all(len(line) == 5 for line in lines), f"{label}: expected three records")
        check([s[3] for s in lines] == ["100","120","121"] and len({s[1] for s in lines}) == 1
              and all(re.fullmatch(r"ecu_startup\.\d+", s[1]) and s[2].rstrip("*") == "milestones" for s in lines),
              f"{label}: wrong milestone sequence or producer")
        check(lines[0][4] == "integration start" and lines[1][4] == "diagnostics start", f"{label}: wrong markers")
        proof = re.fullmatch(r"diagnostics ready checks=32769 digest=478b6fd1(?: work_complete_us=(\d+))?", lines[2][4])
        check(proof is not None and row["digest"] == "478b6fd1", f"{label}: result proof differs")
        check(bool(proof[1]) == (row["mode"] == "diag-early-index")
              and row.get("work_complete_us", "") == (proof[1] or ""), f"{label}: fine timing differs")
        if proof[1]:
            micros.append(int(proof[1]))
        origin, started, done = [Decimal(line[0]) * 1000 for line in lines]
        check(origin <= started <= done, f"{label}: time order invalid")
        ready = done - origin
        observed = [started - origin, done - started, ready, budget - ready]
        expected = [int(row[key]) for key in ("start_ms", "init_ms", "ready_ms", "margin_ms")]
        check(observed == expected and row["verdict"] == ("PASS" if ready <= budget else "LATE"),
              f"{label}: timing or verdict differs")
        times[row["mode"]].append(int(ready))
    computed = {}
    for mode, values in times.items():
        values.sort()
        stats = dict(min_ms=values[0], median_ms=median(values), p95_ms=values[ceil(0.95*len(values))-1],
                     max_ms=values[-1], within_budget=sum(v <= budget for v in values))
        if mode == "diag-early-index":
            stats.update(median_work_complete_us=median(micros), max_work_complete_us=max(micros))
        computed[mode] = stats
    check(computed == summary["modes"], f"{directory}: published summary differs from raw logs")
    return {"captures_checked": len(rows), "budget_ms": budget, "modes": computed}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path, help="Path to extracted project or checkout")
    args = parser.parse_args()
    repo = args.repo.resolve()
    result = {
        "reference_revision": REFERENCE,
        "method": "Host replay of published QNX captures. No live guest, ECU or human participant.",
        "tutorial": check_tutorial(repo),
        "routing": check_series(repo,"diagnostics-qnx",("diag-scan","diag-index"),250,"diagnostics-profile.json"),
        "early_start": check_series(repo,"early-start-qnx",("diag-index","diag-early-index"),124,"diagnostics-124-profile.json"),
    }
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError, StopIteration) as exc:
        sys.exit(f"Evidence check failed: {exc}")
