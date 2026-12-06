import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from compare_diagnostics import EARLY_MODES, expected_digest, parse_target_capture, report_trials, trial_order

ROOT = Path(__file__).resolve().parents[1]


class DiagnosticWorkloadTests(unittest.TestCase):
    def test_trial_order_pairs_both_variants(self):
        self.assertEqual(list(trial_order(2)), [(1, "diag-scan"), (1, "diag-index"),
                                                (2, "diag-index"), (2, "diag-scan")])

    def test_checked_routing_table(self):
        self.assertEqual(expected_digest(), "478b6fd1")

    def test_early_target_capture_order(self):
        output = b"TARGET QNX 8.0.0 x86pc\n"
        for pair, mode in trial_order(2, EARLY_MODES):
            output += f"CAPTURE {pair} {mode}\ntest row\n".encode()
        runs, _ = parse_target_capture(output, 2, EARLY_MODES)
        self.assertEqual(list(runs), [(1, "diag-index"), (1, "diag-early-index"),
                                      (2, "diag-early-index"), (2, "diag-index")])
        with self.assertRaises(ValueError):
            parse_target_capture(output, 2)

    def test_124ms_gate_is_inclusive_and_scores_candidate(self):
        with TemporaryDirectory() as t:
            rows = [dict(mode=EARLY_MODES[0], ready_ms=137, work_complete_us=None),
                    dict(mode=EARLY_MODES[1], ready_ms=124, work_complete_us=123990)]
            for ready, expected in [(124, 0), (125, 1)]:
                rows[1]["ready_ms"] = ready
                self.assertEqual(report_trials(Path(t), rows, "test", 1, expected_digest(), {}, EARLY_MODES, 124),
                                 expected)

    def test_target_identification_and_complete_pairs(self):
        output = b"TARGET QNX 8.0.0 x86pc\nCAPTURE 1 diag-scan\nfirst\nCAPTURE 1 diag-index\nsecond\n"
        runs, target = parse_target_capture(output, 1)
        self.assertEqual(target, dict(system="QNX", release="8.0.0", machine="x86pc"))
        self.assertEqual(runs[1, "diag-index"], b"second\n")
        for invalid in (output.replace(b"QNX", b"Linux"), output.replace(b"CAPTURE 1 diag-index\n", b"")):
            with self.assertRaises(ValueError):
                parse_target_capture(invalid, 1)

    @unittest.skipUnless(shutil.which("cc") and sys.platform.startswith("linux"), "requires Linux C compiler")
    def test_probe_and_collector_agree(self):
        with TemporaryDirectory() as t:
            probe = Path(t) / "probe"
            out = Path(t) / "results"
            subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                            str(ROOT / "qnx/ecu_probe.c"), str(ROOT / "qnx/diag_routes.c"),
                            "-o", str(probe)], check=True)
            p = subprocess.run([sys.executable, str(ROOT / "compare_diagnostics.py"),
                                "--probe", str(probe), "--pairs", "2", "--out", str(out)],
                               capture_output=True, text=True)
            # Host load can miss a timing budget; integrity and completeness are mandatory.
            self.assertIn(p.returncode, (0, 1), p.stderr)
            stats = json.loads((out / "summary.json").read_text())
            with (out / "measurements.csv").open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 4)
            self.assertEqual({r["digest"] for r in rows}, {"478b6fd1"})
            for row in rows:
                self.assertEqual(int(row["margin_ms"]), 250 - int(row["ready_ms"]))
                self.assertEqual(int(row["init_ms"]), int(row["ready_ms"]) - int(row["start_ms"]))
                self.assertTrue((out / row["log"]).is_file())
            self.assertEqual(stats["pairs"], 2)
            self.assertEqual(stats["execution"], "Linux/Unix host replay")
            early_out = Path(t) / "early"
            early = subprocess.run([sys.executable, str(ROOT / "compare_diagnostics.py"), "--early-start",
                                    "--probe", str(probe), "--pairs", "2", "--out", str(early_out)],
                                   capture_output=True, text=True)
            self.assertIn(early.returncode, (0, 1), early.stderr)
            early_stats = json.loads((early_out / "summary.json").read_text())
            self.assertEqual(early_stats["deadline_ms"], 124)
            self.assertEqual(set(early_stats["modes"]), set(EARLY_MODES))
            self.assertGreaterEqual(early_stats["modes"]["diag-early-index"]["max_work_complete_us"], 0)
            with (early_out / "measurements.csv").open() as stream:
                for r in csv.DictReader(stream):
                    self.assertEqual(124 - int(r["ready_ms"]), int(r["margin_ms"]))
                    self.assertIn("checks=32769 digest=478b6fd1", (early_out / r["log"]).read_text())
