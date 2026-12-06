"""Offline HTML view of the same results used by the CI exit status."""
from html import escape


CSS = """
:root{color-scheme:light;--ink:#172b35;--muted:#49616b;--line:#cbd8d9;--pass:#086557;--late:#a03c24;--incomplete:#77550d}
*{box-sizing:border-box}body{margin:0;background:#f3f6f4;color:var(--ink);font:16px/1.45 system-ui,sans-serif}
main{max-width:1080px;margin:auto;padding:clamp(18px,5vw,64px) clamp(14px,4vw,44px)}h1{font-size:clamp(28px,5vw,50px);letter-spacing:-.05em;line-height:1.08;margin:.14em 0 .3em}
h2{font-size:22px;letter-spacing:-.03em;margin:0 0 12px}p{margin:6px 0;color:var(--muted);overflow-wrap:anywhere}.source{font-size:14px}
section{border:1px solid var(--line);border-radius:12px;background:white;padding:clamp(14px,3vw,28px);margin:18px 0}
.status{font-size:12px;font-weight:750;letter-spacing:.035em}.pass{color:var(--pass)}.late{color:var(--late)}.incomplete{color:var(--incomplete)}
.summary{border-left:5px solid var(--pass)}.summary.late{border-left-color:var(--late)}.summary.incomplete{border-left-color:var(--incomplete)}
.summary strong{font-size:21px}.chartrow{display:grid;grid-template-columns:minmax(112px,1fr) 3fr;align-items:center;gap:16px;margin:20px 0}
.chartrow b{font-size:14px}.lane{background:#edf2f0;position:relative;height:12px;border-radius:2px}.bar,.limit{display:block;position:absolute}
.bar{background:currentColor;height:100%;min-width:1px}.limit{height:22px;top:-5px;border-left:2px dashed #263b45}
.key{font-size:13px}.tablewrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{padding:10px 8px;border-bottom:1px solid var(--line);text-align:right;font-size:14px;white-space:nowrap}
th{font-size:12px;color:var(--muted)}td:first-child,th:first-child{text-align:left}footer{font-size:13px;color:var(--muted)}@media print{body{background:white}section{break-inside:avoid}}
"""


def ms(n):
    return "—" if n is None else str(n)


def delta(n):
    return "—" if n is None else f"{n:+d}"


def table(headers, rows):
    head = "".join(f"<th scope='col'>{escape(h)}</th>" for h in headers)
    body = []
    for row in rows:
        first, *cells = row
        body.append("<tr><th scope='row'>" + escape(str(first)) + "</th>" +
                    "".join(f"<td>{escape(str(cell))}</td>" for cell in cells) + "</tr>")
    return f"<div class='tablewrap'><table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"


def recovery_section(components):
    panels = []
    for row in components:
        if "recovery" not in row:
            continue
        estimate = row["recovery"]
        budget = estimate["initialization_budget_ms"]
        timing = (f"Starting at {row['start_ms']} ms leaves {budget} ms for initialization."
                  if budget >= 0 else f"Launch occurred {-budget} ms after the deadline.")
        cases = [
            ("Restore baseline launch only", estimate["ready_with_baseline_start_ms"]),
            ("Restore baseline initialization only", estimate["ready_with_baseline_init_ms"]),
        ]
        outcomes = table(["Change one interval", "Estimated ready (ms)", "Against deadline"], [
            (label, ready, f"{abs(ready - row['deadline_ms'])} ms " +
             ("over" if ready > row["deadline_ms"] else "within budget")) for label, ready in cases])
        panels.append(f"<h3>{escape(row['name'])} · {row['deadline_ms']} ms deadline</h3>"
                      f"<p>{timing} Observed initialization took {row['duration_ms']} ms.</p>{outcomes}"
                      f"<p class='key'>Start / ready evidence in candidate lines {row['start_line']} / {row['ready_line']}"
                      f" and baseline lines {estimate['baseline_start_line']} / {estimate['baseline_ready_line']}.</p>")
    if not panels:
        return ""
    return ("<section><h2>What would recover the deadline?</h2>"
            "<p>Each estimate uses one measured baseline interval and keeps the other interval at its "
            "candidate value. Shared resource or scheduling changes could affect both intervals.</p>"
            + "".join(panels) + "</section>")


def html_report(run):
    rows = run["components"]
    late = [r for r in rows if r["status"] == "LATE"]
    incomplete = [r for r in rows if r["missing"]]
    summary = f"{len(late)} of {len(rows)} components missed a deadline"
    if not late and not incomplete:
        summary = f"All {len(rows)} components met their deadlines"
    if incomplete:
        summary = f"{len(incomplete)} incomplete · {len(late)} confirmed late"
    worst = min(late, key=lambda r: r["margin_ms"]) if late else None
    note = ""
    if worst:
        note = f"{worst['name']} became ready at {worst['ready_ms']} ms, {abs(worst['margin_ms'])} ms over budget."
    state = run["status"].lower()
    scale = max(1, *(max(r["deadline_ms"], r["ready_ms"] or 0, r["start_ms"] or 0) for r in rows))
    lanes = []
    details = []
    for r in rows:
        name = escape(r["name"])
        bar = ""
        if r["duration_ms"] is not None:
            bar = (f"<span class='bar {r['status'].lower()}' style='left:{100*r['start_ms']/scale:.4f}%;"
                   f"width:{100*r['duration_ms']/scale:.4f}%'></span>")
        lanes.append(f"<div class='chartrow'><b>{name}</b><div class='lane'>{bar}"
                     f"<span class='limit' style='left:{100*r['deadline_ms']/scale:.4f}%'></span></div></div>")
        details.append([r["name"], r["status"], ms(r["start_ms"]), ms(r["duration_ms"]),
                        ms(r["ready_ms"]), r["deadline_ms"], delta(r["margin_ms"]),
                        f"{ms(r['start_line'])} / {ms(r['ready_line'])}"])
    timings = table(["Component", "Result", "Start", "Init", "Ready", "Budget", "Margin", "Log lines¹"], details)
    missing = "".join(f"<p>{escape(r['name'])} · Missing {escape(', '.join(r['missing']))}</p>" for r in incomplete)
    baseline_view = ""
    if "baseline" in run:
        old = run["baseline"]
        changes = table(["Component", "Δ start", "Δ init", "Δ ready"], [
            [r["name"], delta(r["delta_start_ms"]), delta(r["delta_duration_ms"]),
             delta(r["delta_ready_ms"])] for r in rows])
        baseline_type = " · synthetic fixture" if old["synthetic"] else ""
        baseline_view = (f"<section><h2>Change from baseline</h2><p>{escape(old['file'])} · {old['status']}{baseline_type}. "
                         f"Positive values mean later or longer, in ms.</p>{changes}</section>")
    provenance = "Synthetic fixture" if run["synthetic"] else "Supplied log export"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ECU startup report · {escape(run['file'])}</title><style>{CSS}</style></head><body><main>
<header><p class="source">{escape(run['profile'])} · {provenance}</p><h1>ECU startup report</h1>
<p>{escape(run['file'])} · {run['records']} log records · timing origin: {escape(run['anchor'])} (line {run['anchor_line']})</p></header>
<section class="summary {state}"><div class="status">{run['status']}</div><strong>{summary}</strong><p>{escape(note)}</p>{missing}</section>
<section><h2>Startup timeline</h2><p class="key">Each bar runs from start to ready. The dashed mark is the component deadline. Shared scale: 0–{scale} ms.</p>
{''.join(lanes)}</section>{recovery_section(rows)}<section><h2>Milestone evidence</h2>{timings}
<p class="key">Times in ms relative to the anchor. Margin = budget minus ready. ¹ Start / ready source line numbers.</p></section>
{baseline_view}<footer>Deadlines come from the selected profile. Missing evidence is shown as —.</footer></main></body></html>"""
