"""Measure host analysis time and confirm unchanged verdicts with unrelated log traffic."""
import json
from pathlib import Path
import platform
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ecu_startup import analyze, compare, load_profile


def main():
    profile = load_profile(ROOT / "examples/ecu-profile.json")
    logs = ROOT / "evidence/qnx-vm"
    baseline = analyze(logs / "target-baseline.slog", profile)
    original = analyze(logs / "target-regression.slog", profile)
    compare(original, baseline)
    lines = (logs / "target-regression.slog").read_text(encoding="utf-8").splitlines(True)
    timestamp = lines[0].split()[0]
    noise = f"{timestamp} other_service.234 status 9 generated background event\n"
    count = 100_000
    trials = 7
    with TemporaryDirectory() as temp:
        path = Path(temp) / "mixed.slog"
        with path.open("w", encoding="utf-8", newline="\n") as mixed:
            mixed.write(lines[0])
            for _ in range(count):
                mixed.write(noise)
            mixed.writelines(lines[1:])

        def run():
            candidate = analyze(path, profile)
            compare(candidate, baseline)
            return candidate

        def verify(candidate):
            if candidate["records"] != original["records"] + count or candidate["status"] != original["status"]:
                raise ValueError("Record count or verdict changed")
            # The inserted rows shift candidate evidence lines, while baseline references stay fixed.
            for observed, source in zip(candidate["components"], original["components"]):
                expected = dict(source, start_line=source["start_line"] + count,
                                ready_line=source["ready_line"] + count)
                if observed != expected:
                    raise ValueError(f"Changed result for {source['name']}")

        verify(run())
        times = []
        for _ in range(trials):
            start = perf_counter()
            result = run()
            times.append(round(1000 * (perf_counter() - start), 3))
            verify(result)
        # Memory tracking has overhead, so measure it in its own untimed run.
        tracemalloc.start()
        result = run()
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        verify(result)
        report = dict(system=platform.system(), machine=platform.machine(), python=platform.python_version(),
                      source="7 QNX capture records plus generated background at the anchor timestamp",
                      records=result["records"], input_bytes=path.stat().st_size,
                      timed_scope="parse candidate and compare with preloaded baseline, after one warm-up",
                      samples_ms=times, median_ms=median(times),
                      median_records_per_second=round(result["records"] * 1000 / median(times)),
                      peak_traced_python_bytes=peak, component_verdicts=[c["status"] for c in result["components"]])
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
