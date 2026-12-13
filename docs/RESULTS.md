# ECU Startup Analyzer on QNX 8.0

[Watch the final QNX demo](https://youtu.be/cgk8NI6kM4A) · [Match the console, browser report and archived runs to the film](DEMO.md)

The direct-console demonstration shows Diagnostics ready at 213 ms and 411 ms. The report shown at 1:02 uses an earlier pair at 211 ms and 412 ms. The archived pair below has its own launch and initialization breakdown.
## What changed for an integration engineer

A missed startup deadline leaves two different engineering choices: release the service earlier, or shorten the work it does before becoming usable. ECU Startup Analyzer separates these intervals and gives the engineer the original start and ready log lines to inspect. A profile defines each service’s markers and deadline. [Tutorial](../CODELAB.md) · [Presentation (PDF)](QNX-Startup-Brief.pdf)

## Architecture and timing origin

| Stage | What happens | Implementation |
|---|---|---|
| Capture on QNX 8.0.0 x86-64 | The probe registers a named slog2 buffer and records integration, start and ready events. The capture script exports the buffer using slog2info and selects records for the emitting process. | [C probe](../qnx/ecu_probe.c) · [capture script](../qnx/capture.sh) |
| Analyze on the host | The Python CLI applies the service profile to timestamps, compares with a baseline and reports source line numbers. Exit codes are 0 for PASS, 1 for LATE and 2 for incomplete evidence or an analysis error. | [CLI](../ecu_startup.py) · [example profile](../examples/ecu-profile.json) · [report generator](../ecu_report.py) |
| Verify a change | A paired runner alternates the order of the two variants. The readiness marker carries the route-check count and digest. The runner validates both before accepting the capture. | [routing workload](../qnx/diag_routes.c) · [paired runner](../compare_diagnostics.py) |

The integration marker defines time zero for each capture. These are application measurements on a QNX VirtualBox guest. Measuring vehicle power-on to service readiness requires a physical power-on reference and markers from the actual services.

## Three engineering questions

| Question | Evidence | Decision |
|---|---|---|
| Where did the archived reference regression occur? | Diagnostics moved from 213 to 411 ms against 250 ms. Start moved from 122 to 136 ms (+14). Initialization went from 91 to 275 ms (+184). CAN and cluster still passed. | Investigate between Diagnostics start and ready. Restoring baseline initialization alone would give an estimated 227 ms. Restoring launch alone would give 397 ms. Both estimates hold the other interval fixed. [Original captures and report](../evidence/qnx-vm/) |
| Can a routing workload meet 250 ms with the same functional checks? | In 30 alternating QNX pairs, scan passed 0/30 (median 341, maximum 451 ms) and direct index passed 30/30 (median 138, p95 147, maximum 149 ms). Each validates 32,769 lookups with the same digest. | For this generated workload, the index reduced median readiness by 203 ms. Even the slowest indexed trial had 101 ms to spare. The additional lookup table uses 128 KiB during validation. [Individual measurements](../evidence/diagnostics-qnx/measurements.csv) |
| Can indexed Diagnostics meet a tighter 124 ms target? | In a separate 30 pairs the scheduled index passed 0/30. Starting as soon as its generated inputs were available passed 30/30 (median 1, maximum 2 ms). | A scheduled 135 ms wait already exceeds the budget. Immediate release was valid for these locally available inputs. A different service must first establish when its dependencies become available. [Measurements and completion timestamps](../evidence/early-start-qnx/) |

The first experiment demonstrates an injected delay in the three-service demo. The two routing benchmarks use a different, generated workload. Each row compares like with like within its own experiment.

## Check one pair by hand

| Pair 17, relative to its integration marker | Start | Initialization | Ready | Margin against 250 ms |
|---|---:|---:|---:|---:|
| [Scan log](../evidence/diagnostics-qnx/017-diag-scan.slog) | 136 ms | 203 ms | 339 ms | −89 ms |
| [Indexed log](../evidence/diagnostics-qnx/017-diag-index.slog) | 138 ms | 1 ms | 139 ms | +111 ms |

The index started 2 ms later and spent 202 ms less initializing. The net improvement was 200 ms. In both files, lines 1, 2 and 3 show the anchor, start and ready timestamps. The ready lines record 32,769 checks and the same digest.

## Verify the results

Use Python 3.9 or later. Open a terminal in this repository’s root, where `ecu_startup.py`, `evidence/diagnostics-qnx/` and `evidence/early-start-qnx/` are present. Both sets of archived QNX records are included.

```sh
python3 tools/verify_captures.py .
```

On Windows use `py -3 tools\verify_captures.py .`. A successful replay exits 0, writes JSON to the terminal, verifies 60 archived QNX captures per benchmark series (120 captures in total), and reproduces the tutorial results. [Reference JSON](../evidence/review/verified-captures.json) · [Source revision for the captured evidence](https://github.com/vishwanathh34-humble/qnx-ecu-startup-analyzer/tree/ba3ff36cd0286a138198c9c8a8cd3464ec2557d3)

| Review | Result and scope |
|---|---|
| Author walkthrough on Windows | The project author reproduced pair 17 with Python 3.12.6 and used AI assistance to interpret the intervals. The author separately ran the full archive verifier against the pinned revision and reported a successful exit. |
| AI-assisted Linux review | The first three exercises reproduced on Linux with Python 3.12.16, all 25 repository tests passed and all 120 archived captures matched. In a controlled replay with a changed digest, the time still passed while the paired runner rejected the result. [Review](../evidence/review/AI-REVIEW.md) · [Test output](../evidence/review/QNX-Codelab-AI-Evidence.zip) |
| Transfer to another service | Select a meaningful ready event, set its budget and collect a baseline plus a candidate on the target. The codelab includes an offline practice worksheet and a live guest exercise. [Worksheet, verifier and Linux control runs](../evidence/review/QNX-Codelab-Review-Kit.zip) |

The measured benefit is earlier readiness for the benchmark workload. Time saved by an engineer using the tool has yet to be measured in a comparative human study.
