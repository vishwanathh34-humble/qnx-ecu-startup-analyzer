#!/usr/bin/env python3
"""Review a single QNX 8 slog2info -f capture against a milestone profile."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile


# Fields are derived from the five-column slog2info -f format in the QNX 8 reference.
ROW = re.compile(
    r"(?P<sec>[0-9]+)\.(?P<ms>[0-9]{3})\s+(?P<set>\S+)\.(?P<pid>[0-9]+)"
    r"\s+(?P<buffer>\S+)\s+(?P<code>0[xX][0-9a-fA-F]+|[0-9]+)(?:\s+(?P<message>.*))?"
)
FIXTURE_HEADER = "# Synthetic ECU startup fixture"


class InputError(ValueError):
    pass


def unique_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise InputError(f"Duplicate profile key: {key}")
        result[key] = value
    return result


def fields(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys() <= set(required) | set(optional):
        raise InputError(f"Expected fields {', '.join(required)}; optional: {', '.join(optional) or 'none'}")


def positive_text(value):
    return isinstance(value, str) and bool(value.strip())


def load_profile(path):
    profile = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    fields(profile, ("name", "anchor", "events", "components"))
    events = profile["events"]
    if not positive_text(profile["name"]) or not isinstance(events, dict) or not events:
        raise InputError("A profile needs a name and an events object")
    if not positive_text(profile["anchor"]) or profile["anchor"] not in events:
        raise InputError("The anchor must name a configured event")
    for name, rule in events.items():
        fields(rule, ("set", "code"), ("buffer", "message"))
        if not positive_text(name) or not positive_text(rule["set"]):
            raise InputError("An event and its buffer set need names")
        if type(rule["code"]) is not int or not 0 <= rule["code"] <= 65535:
            raise InputError(f"{name}: code must be a 16-bit unsigned integer")
        if any(not positive_text(rule[key]) for key in ("buffer", "message") if key in rule):
            raise InputError(f"{name}: buffer and message selectors must be nonempty strings")
    components = profile["components"]
    if not isinstance(components, list) or not components:
        raise InputError("The profile needs at least one component")
    names = set()
    for c in components:
        fields(c, ("name", "start", "ready", "deadline_ms"))
        if not positive_text(c["name"]) or c["name"] in names:
            raise InputError("Each component needs a unique name")
        names.add(c["name"])
        if any(not positive_text(c[k]) or c[k] not in events for k in ("start", "ready")):
            raise InputError(f"{c['name']}: start and ready must reference configured events")
        if c["start"] == c["ready"]:
            raise InputError(f"{c['name']}: start and ready must be distinct")
        if type(c["deadline_ms"]) is not int or c["deadline_ms"] < 0:
            raise InputError(f"{c['name']}: deadline_ms must be a nonnegative integer")
    return profile


@dataclass(frozen=True)
class Hit:
    time_ms: int
    line: int


def read_capture(path, profile):
    by_key = {}
    for name, rule in profile["events"].items():
        by_key.setdefault((rule["set"], rule["code"]), []).append((name, rule))
    hits = {}
    owners = {}
    previous = None
    records = 0
    synthetic = False
    with path.open(encoding="utf-8-sig") as stream:
        for line_number, raw in enumerate(stream, 1):
            line = raw.strip()
            if not line:
                continue
            if line == FIXTURE_HEADER:
                synthetic = True
                continue
            m = ROW.fullmatch(line)
            if m is None:
                raise InputError(f"{path.name}:{line_number}: expected a single-line record from slog2info -f")
            records += 1
            token = m["code"]
            code = int(token, 16 if token.lower().startswith("0x") else 10)
            stamp = int(m["sec"]) * 1000 + int(m["ms"])
            matching = []
            for name, rule in by_key.get((m["set"], code), ()):
                if "buffer" in rule and rule["buffer"] != m["buffer"].removesuffix("*"):
                    continue
                if "message" in rule and rule["message"] != (m["message"] or ""):
                    continue
                matching.append(name)
            if not matching:
                continue
            if len(matching) > 1:
                raise InputError(f"{path.name}:{line_number}: overlapping event selectors: {', '.join(matching)}")
            name = matching[0]
            if name in hits:
                raise InputError(f"{path.name}:{line_number}: repeated {name} (first at line {hits[name].line}); export one run")
            if previous is not None and stamp < previous:
                raise InputError(f"{path.name}:{line_number}: matched timestamps moved backwards; check capture order or clock")
            pid = int(m["pid"])
            if owners.setdefault(m["set"], pid) != pid:
                raise InputError(f"{path.name}:{line_number}: different PIDs for matched events in buffer set {m['set']}")
            hits[name] = Hit(stamp, line_number)
            previous = stamp
    anchor = profile["anchor"]
    if anchor not in hits:
        raise InputError(f"{path.name}: missing anchor {anchor}; verify the profile and capture one complete run")
    return hits, records, synthetic


def analyze(path, profile):
    hits, records, synthetic = read_capture(path, profile)
    origin = hits[profile["anchor"]].time_ms
    rows = []
    for c in profile["components"]:
        start = hits.get(c["start"])
        ready = hits.get(c["ready"])
        start_ms = start.time_ms - origin if start else None
        ready_ms = ready.time_ms - origin if ready else None
        duration = ready.time_ms - start.time_ms if ready and start else None
        before_anchor = any(h.line < hits[profile["anchor"]].line for h in (start, ready) if h)
        reversed_pair = start and ready and ready.line < start.line
        if before_anchor or reversed_pair or any(x is not None and x < 0 for x in (start_ms, ready_ms, duration)):
            raise InputError(f"{path.name}: invalid anchor/start/ready order for {c['name']}")
        missing = [c[k] for k in ("start", "ready") if c[k] not in hits]
        margin = c["deadline_ms"] - ready_ms if ready_ms is not None else None
        status = "INCOMPLETE" if missing else ("LATE" if margin < 0 else "PASS")
        rows.append(dict(name=c["name"], deadline_ms=c["deadline_ms"], start_ms=start_ms,
                         ready_ms=ready_ms, duration_ms=duration, margin_ms=margin, status=status,
                         missing=missing, start_line=start.line if start else None,
                         ready_line=ready.line if ready else None))
    status = "INCOMPLETE" if any(r["missing"] for r in rows) else (
        "LATE" if any(r["status"] == "LATE" for r in rows) else "PASS")
    return dict(file=path.name, synthetic=synthetic, profile=profile["name"], anchor=profile["anchor"],
                anchor_line=hits[profile["anchor"]].line, records=records, status=status, components=rows)


def compare(run, baseline):
    run["baseline"] = {k: baseline[k] for k in ("file", "status", "synthetic")}
    for row, old in zip(run["components"], baseline["components"]):
        for key in ("start_ms", "duration_ms", "ready_ms"):
            row["delta_" + key] = (row[key] - old[key]
                                   if row[key] is not None and old[key] is not None else None)
        if row["status"] == "LATE" and old["status"] != "INCOMPLETE":
            row["recovery"] = dict(
                baseline_start_line=old["start_line"], baseline_ready_line=old["ready_line"],
                initialization_budget_ms=row["deadline_ms"] - row["start_ms"],
                ready_with_baseline_start_ms=old["start_ms"] + row["duration_ms"],
                ready_with_baseline_init_ms=row["start_ms"] + old["duration_ms"])


def number(value, signed=False):
    if value is None:
        return "—"
    return f"{value:+d}" if signed else str(value)


def text_report(run):
    source = " [synthetic fixture]" if run["synthetic"] else ""
    lines = [f"{run['status']}  {run['file']}{source}  |  anchor {run['anchor']} on line {run['anchor_line']}"]
    if "baseline" in run:
        lines.append(f"Compared with {run['baseline']['file']} ({run['baseline']['status']})")
    for r in run["components"]:
        line = (f"{r['status']:10} {r['name']}: ready {number(r['ready_ms'])} ms / "
                f"{r['deadline_ms']} ms budget; margin {number(r['margin_ms'], True)} ms")
        if r["missing"]:
            line += "; missing " + ", ".join(r["missing"])
        if "baseline" in run:
            line += (f"; delta ready {number(r['delta_ready_ms'], True)} ms"
                     f" (start {number(r['delta_start_ms'], True)}, init {number(r['delta_duration_ms'], True)})")
        lines.append(line)
        if "recovery" in r:
            recovery = r["recovery"]
            lines.append(f"           At this start, initialization budget {recovery['initialization_budget_ms']} ms. "
                         f"Estimated ready with baseline launch alone {recovery['ready_with_baseline_start_ms']} ms, "
                         f"with baseline initialization alone {recovery['ready_with_baseline_init_ms']} ms.")
    return "\n".join(lines)


def write_report(path, content):
    # Replace after a complete write so an interrupted report can't look successful.
    temp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(content)
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="single-run slog2info -f text export")
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, help="reference run using the same profile")
    parser.add_argument("--html", type=Path, help="write a standalone visual report")
    parser.add_argument("--json", type=Path, help="write a machine-readable report")
    args = parser.parse_args(argv)
    try:
        inputs = {p.resolve() for p in (args.capture, args.profile, args.baseline) if p}
        outputs = [p.resolve() for p in (args.html, args.json) if p]
        if len(outputs) != len(set(outputs)) or inputs.intersection(outputs):
            raise InputError("Each output must have its own path, separate from the inputs")
        profile = load_profile(args.profile)
        run = analyze(args.capture, profile)
        if args.baseline:
            compare(run, analyze(args.baseline, profile))
        if args.html:
            from ecu_report import html_report
            write_report(args.html, html_report(run))
        if args.json:
            write_report(args.json, json.dumps(run, indent=2, ensure_ascii=False) + "\n")
        print(text_report(run))
        return {"PASS": 0, "LATE": 1, "INCOMPLETE": 2}[run["status"]]
    except (ValueError, OSError) as exc:
        print(f"ecu-startup: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
