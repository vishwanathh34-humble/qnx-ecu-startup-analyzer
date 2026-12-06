import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from ecu_startup import InputError, analyze, compare, load_profile
from ecu_report import html_report

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
PROFILE = EXAMPLES / "ecu-profile.json"


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.profile = load_profile(PROFILE)
        self.base_lines = (EXAMPLES / "baseline.slog").read_text().splitlines()

    def with_lines(self, lines):
        path = self.folder / "capture.slog"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return analyze(path, self.profile)

    def cli(self, capture, *args):
        return subprocess.run([sys.executable, str(ROOT / "ecu_startup.py"), str(capture),
                               "--profile", str(PROFILE), *args], capture_output=True, text=True)

    def test_healthy_at_second_boundary(self):
        run = self.with_lines(self.base_lines)
        self.assertEqual((run["status"], run["components"][0]["ready_ms"], run["records"]), ("PASS", 110, 8))

    def test_regression_and_evidence(self):
        run = analyze(EXAMPLES / "regression.slog", self.profile)
        compare(run, self.with_lines(self.base_lines))
        diag = run["components"][1]
        self.assertEqual((diag["delta_ready_ms"], diag["delta_start_ms"], diag["delta_duration_ms"]), (200, 15, 185))
        self.assertEqual((diag["margin_ms"], diag["ready_line"], diag["status"]), (-160, 9, "LATE"))

    def test_vm_recovery_estimates_are_traceable(self):
        logs = ROOT / "evidence" / "qnx-vm"
        candidate = analyze(logs / "target-regression.slog", self.profile)
        compare(candidate, analyze(logs / "target-baseline.slog", self.profile))
        self.assertEqual(candidate["components"][1]["recovery"], dict(
            baseline_start_line=5, baseline_ready_line=6, initialization_budget_ms=114,
            ready_with_baseline_start_ms=397, ready_with_baseline_init_ms=227))
        self.assertNotIn("recovery", candidate["components"][0])
        self.assertIn("23 ms within budget", html_report(candidate))

    def test_incomplete_baseline_suppresses_estimate(self):
        base = self.with_lines([s for s in self.base_lines if " 120 " not in s])
        candidate = analyze(EXAMPLES / "regression.slog", self.profile)
        compare(candidate, base)
        self.assertNotIn("recovery", candidate["components"][1])
        self.assertNotIn("What would recover", html_report(candidate))

    def test_threshold_equality_passes(self):
        self.profile["components"][1]["deadline_ms"] = 210
        self.assertEqual(self.with_lines(self.base_lines)["components"][1]["status"], "PASS")

    def test_missing_event_yields_incomplete(self):
        run = self.with_lines([s for s in self.base_lines if " 121 " not in s])
        self.assertEqual(run["status"], "INCOMPLETE")
        self.assertIsNone(run["components"][1]["ready_ms"])
        self.assertEqual(run["components"][1]["missing"], ["diag_ready"])

    def test_mixed_boot_rejected(self):
        with self.assertRaisesRegex(InputError, "repeated boot_reference"):
            self.with_lines(self.base_lines + self.base_lines)

    def test_missing_anchor_rejected(self):
        with self.assertRaisesRegex(InputError, "missing anchor"):
            self.with_lines(self.base_lines[2:])

    def test_backwards_clock_rejected(self):
        self.base_lines[-1] = self.base_lines[-1].replace("3600.260", "3599.001")
        with self.assertRaisesRegex(InputError, "moved backwards"):
            self.with_lines(self.base_lines)

    def test_tied_time_reversed_events_rejected(self):
        self.base_lines[2], self.base_lines[5] = self.base_lines[5], self.base_lines[2]
        lines = [s if s.startswith("#") else "4.000 " + s.split(" ", 1)[1] for s in self.base_lines]
        with self.assertRaisesRegex(InputError, "invalid anchor/start/ready"):
            self.with_lines(lines)

    def test_wrong_pid_rejected(self):
        self.base_lines[-1] = self.base_lines[-1].replace("4104", "99")
        with self.assertRaisesRegex(InputError, "different PIDs"):
            self.with_lines(self.base_lines)

    def test_multiple_buffers_and_exact_payload(self):
        self.profile["events"]["diag_ready"]["message"] = "diagnostics ready"
        lines = self.base_lines[:7] + [self.base_lines[7].replace("ready", "starting"),
                                       self.base_lines[7].replace("milestones", "other")] + self.base_lines[7:]
        self.assertEqual(self.with_lines(lines)["status"], "PASS")

    def test_documented_five_column_record(self):
        # Format example from the QNX SDP 8.0 slog2info reference, with the documented PID and timestamp.
        self.profile["events"]["boot_reference"] = dict(set="server_monitor", buffer="events", code=0)
        self.profile["components"] = [dict(name="demo", start="boot_reference", ready="can_ready", deadline_ms=1)]
        run = self.with_lines(["4511797920.029   server_monitor.4104   events*       0   200 pulses in private pulse pool",
                               "4511797920.030   ecu_startup.4104 milestones 111 ready"])
        self.assertEqual(run["components"][0]["duration_ms"], 1)

    def test_partial_baseline_cannot_create_delta(self):
        base = self.with_lines(self.base_lines[:-1])
        run = analyze(EXAMPLES / "regression.slog", self.profile)
        compare(run, base)
        self.assertIsNone(run["components"][-1]["delta_ready_ms"])

    def test_bad_input_and_wrong_timestamp_format(self):
        for line in ("corrupt", "Dec 21 21:12:00.029 server_monitor.4104 events 0 example"):
            with self.subTest(line=line), self.assertRaisesRegex(InputError, "slog2info -f"):
                self.with_lines([line])

    def test_profile_typos(self):
        path = self.folder / "profile.json"
        path.write_text(PROFILE.read_text().replace('"deadline_ms": 150', '"deadine_ms": 150'))
        with self.assertRaisesRegex(InputError, "Expected fields"):
            load_profile(path)

    def test_cli_and_reports(self):
        sample = EXAMPLES / "regression.slog"
        html = self.folder / "out.html"
        js = self.folder / "out.json"
        result = self.cli(sample, "--baseline", str(EXAMPLES / "baseline.slog"), "--html", str(html), "--json", str(js))
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("160 ms over budget", html.read_text())
        self.assertEqual(json.loads(js.read_text())["status"], "LATE")
        self.assertEqual(self.cli(EXAMPLES / "baseline.slog").returncode, 0)
        bad = self.folder / "bad.slog"
        bad.write_text("incomplete")
        self.assertEqual(self.cli(bad).returncode, 2)

    def test_output_collision_preserves_capture(self):
        file = self.folder / "base.slog"
        data = (EXAMPLES / "baseline.slog").read_bytes()
        file.write_bytes(data)
        self.assertEqual(self.cli(file, "--json", str(file)).returncode, 2)
        self.assertEqual(file.read_bytes(), data)

    def test_report_escapes_external_names(self):
        run = self.with_lines(self.base_lines)
        run["components"][0]["name"] = "<x>"
        self.assertNotIn("<x>", html_report(run))
        self.assertIn("&lt;x&gt;", html_report(run))
