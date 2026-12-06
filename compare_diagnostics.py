#!/usr/bin/env python3
"""Run paired diagnostic readiness trials on the host or an authenticated QNX VM."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import re
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from ecu_startup import analyze, load_profile

ROOT = Path(__file__).resolve().parent
MODES = ("diag-scan", "diag-index")
EARLY_MODES = ("diag-index", "diag-early-index")
SSH_OPTIONS = ["-o", "Ciphers=aes128-ctr", "-o", "MACs=hmac-sha2-256"]


def trial_order(count, modes=MODES):
    for pair in range(1, count + 1):
        for mode in (modes if pair % 2 else modes[::-1]):
            yield pair, mode


def expected_digest():
    result = 2166136261
    for ordinal in range(32768, -1, -1):
        identifier = (ordinal * 40503 + 17) & 65535
        handler = 0 if ordinal == 32768 else 1 + ordinal % 251
        for word in (identifier, handler):
            result = ((result ^ word) * 16777619) & 0xffffffff
    return f"{result:08x}"


def capture_qnx(guest, probe, count, tag, modes):
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9.-]*", guest):
        raise ValueError("Use user@hostname or user@IPv4-address for --qnx")
    with TemporaryDirectory() as temp:
        folder = Path(temp) / tag
        folder.mkdir()
        shutil.copyfile(probe, folder / "ecu-probe")
        for filename in ("capture.sh", "run-pairs.sh"):
            # Windows Git checkouts may use CRLF; the QNX shell expects LF.
            data = (ROOT / "qnx" / filename).read_bytes().replace(b"\r\n", b"\n")
            (folder / filename).write_bytes(data)
        subprocess.run(["scp", *SSH_OPTIONS, "-r", tag, f"{guest}:./"], cwd=temp, check=True)
    remote = f"cd {tag} && sh ./run-pairs.sh {count} {modes[0]} {modes[1]}"
    proc = subprocess.run(["ssh", *SSH_OPTIONS, guest, remote], stdout=subprocess.PIPE, check=True)
    return parse_target_capture(proc.stdout, count, modes)


def parse_target_capture(raw, count, modes=MODES):
    lines = raw.splitlines(keepends=True)
    header = lines[0].split() if lines else []
    if len(header) != 4 or header[:2] != [b"TARGET", b"QNX"]:
        raise ValueError("Missing QNX system identification in the target response")
    system, release, machine = (field.decode("ascii") for field in header[1:])
    captures = {}
    active = None
    for line in lines[1:]:
        label = re.fullmatch(rb"CAPTURE ([0-9]+) (diag-scan|diag-index|diag-early-index)\s*", line)
        if label:
            active = (int(label[1]), label[2].decode("ascii"))
            if active in captures:
                raise ValueError("Duplicate QNX trial")
            captures[active] = bytearray()
        elif active is not None:
            captures[active].extend(line)
        elif line.strip():
            raise ValueError("Unexpected output before first QNX trial")
    if list(captures) != list(trial_order(count, modes)):
        raise ValueError("Incomplete or out-of-order QNX trial set")
    return captures, dict(system=system, release=release, machine=machine)


def report_trials(folder, rows, execution, count, digest, provenance, modes, deadline):
    with (folder / "measurements.csv").open("w", newline="", encoding="utf-8") as out:
        table = csv.DictWriter(out, list(rows[0]))
        table.writeheader()
        table.writerows(rows)
    summary = {"execution": execution, "pairs": count, "deadline_ms": deadline,
               "checks_per_trial": 32769, "digest": digest, "provenance": provenance, "modes": {}}
    for mode in modes:
        ordered = sorted(r["ready_ms"] for r in rows if r["mode"] == mode)
        stats = dict(min_ms=ordered[0], median_ms=median(ordered),
                     p95_ms=ordered[math.ceil(0.95 * count) - 1], max_ms=ordered[-1],
                     within_budget=sum(x <= deadline for x in ordered))
        if mode == "diag-early-index":
            micros = [r["work_complete_us"] for r in rows if r["mode"] == mode]
            stats["median_work_complete_us"] = median(micros)
            stats["max_work_complete_us"] = max(micros)
        summary["modes"][mode] = stats
        print(f"{mode}: median {stats['median_ms']:g} ms, max {stats['max_ms']} ms; "
              f"{stats['within_budget']}/{count} ready by {deadline} ms")
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0 if summary["modes"][modes[1]]["within_budget"] == count else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--probe", type=Path, required=True, help="compiled host or QNX executable")
    ap.add_argument("--qnx", help="target login, e.g. qnxuser@192.168.56.101; omit for host replay")
    ap.add_argument("--pairs", type=int, default=10)
    ap.add_argument("--early-start", action="store_true",
                    help="compare scheduled and immediate indexed initialization against 124 ms")
    ap.add_argument("--out", type=Path, help="new output directory (a fresh one is generated by default)")
    opts = ap.parse_args()
    if not 1 <= opts.pairs <= 100:
        ap.error("--pairs must be between 1 and 100")
    probe = opts.probe.resolve(strict=True)
    tag = "ecu-timing-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:8]
    folder = opts.out or Path(tag)
    folder.mkdir(parents=True, exist_ok=False)
    print(f"Results directory: {folder.resolve()}", flush=True)
    modes = EARLY_MODES if opts.early_start else MODES
    if opts.qnx:
        capture, system_info = capture_qnx(opts.qnx, probe, opts.pairs, tag, modes)
    else:
        capture = None
        system_info = dict(system=platform.system(), release=platform.release(), machine=platform.machine())
    filename = "diagnostics-124-profile.json" if opts.early_start else "diagnostics-profile.json"
    profile_path = ROOT / "examples" / filename
    profile = load_profile(profile_path)
    deadline = profile["components"][0]["deadline_ms"]
    provenance = dict(system_info, probe_sha256=hashlib.sha256(probe.read_bytes()).hexdigest(),
                      profile_sha256=hashlib.sha256(profile_path.read_bytes()).hexdigest())
    digest = expected_digest()
    rows = []
    for pair, mode in trial_order(opts.pairs, modes):
        if capture is None:
            data = subprocess.run([str(probe), mode], stdout=subprocess.PIPE, check=True).stdout
        else:
            data = bytes(capture[pair, mode])
        path = folder / f"{pair:03d}-{mode}.slog"
        path.write_bytes(data)
        run = analyze(path, profile)
        row = run["components"][0]
        if (run["records"] != 3 or run["synthetic"] != (capture is None)
                or row["missing"] or row["ready_line"] is None):
            raise ValueError(f"{path.name}: expected three complete {('host' if capture is None else 'QNX')} records")
        ready_line = data.splitlines()[row["ready_line"] - 1].split(None, 4)[-1].decode("ascii").rstrip()
        proof, has_clock, clock = ready_line.partition(" work_complete_us=")
        expect_clock = mode == "diag-early-index"
        if (proof != f"diagnostics ready checks=32769 digest={digest}" or bool(has_clock) != expect_clock
                or (expect_clock and not re.fullmatch(r"[0-9]+", clock))):
            raise ValueError(f"{path.name}: startup validation proof differs")
        rows.append(dict(pair=pair, mode=mode, start_ms=row["start_ms"], init_ms=row["duration_ms"],
                         ready_ms=row["ready_ms"], margin_ms=row["margin_ms"], verdict=row["status"],
                         digest=digest, log=path.name))
        if opts.early_start:
            rows[-1]["work_complete_us"] = int(clock) if expect_clock else None
    return report_trials(folder, rows, "QNX target" if opts.qnx else "Linux/Unix host replay",
                         opts.pairs, digest, provenance, modes, deadline)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f"compare_diagnostics: {exc}", file=sys.stderr)
        sys.exit(2)
