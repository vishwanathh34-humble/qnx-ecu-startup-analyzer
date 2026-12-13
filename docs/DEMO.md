# ECU Startup Analyzer | Judge’s evidence guide

[Watch the final narrated demo](https://youtu.be/cgk8NI6kM4A) · [Read the narration](NARRATION.md) · [Download English captions](demo.en.srt) · [Open the Devpost project](https://devpost.com/software/ecu-startup-analyzer)

[Download the six-slide judging deck](QNX-Judging-Evidence.pptx) · [Read the four-page engineering brief](QNX-Startup-Brief.pdf)

## Where to look in the film

| Judging criterion | Watch | What the viewer can verify |
|---|---|---|
| Technological Implementation | [0:19](https://youtu.be/cgk8NI6kM4A?t=19) and [1:49](https://youtu.be/cgk8NI6kM4A?t=109) | The x86-64 QNX guest runs the C probe. Event 100 starts the measurement and event 121 marks Diagnostics ready. The native probe registers a slog2 buffer. |
| Design | [1:02](https://youtu.be/cgk8NI6kM4A?t=62) and [2:02](https://youtu.be/cgk8NI6kM4A?t=122) | The report separates launch delay from initialization. Removing a required ready marker from a copy produces an incomplete verdict and exit code 2. |
| Potential Impact | [1:21](https://youtu.be/cgk8NI6kM4A?t=81) | The indexed implementation moves the benchmark from 0/30 to 30/30 within the 250 ms budget. Both variants check the same generated route data. |
| Innovation & AI Creativity | [2:14](https://youtu.be/cgk8NI6kM4A?t=134) | A deliberate digest change in a copied capture leaves timing within budget, but the paired verifier rejects the changed result. The AI-assisted review is reproducible. |

## Which numbers belong together?

| Source | Comparison | Interpretation |
|---|---|---|
| Direct console in this video, 0:19–1:02 | 213 → 411 ms, budget 250 ms | Baseline is 37 ms inside budget. Regression is 161 ms late and 198 ms slower. |
| Earlier browser report in this video, 1:02–1:21 | 211 → 412 ms | The 201 ms increase comprises 17 ms later launch and 184 ms longer initialization. |
| [Archived reference pair](../evidence/qnx-vm/) | 213 → 411 ms | For this capture, launch increased by 14 ms and initialization by 184 ms. The end-to-end values happen to match the filmed pair. |
| [Routing benchmark](../evidence/diagnostics-qnx/measurements.csv) | 30 alternating pairs, median 341 → 138 ms | All 30 indexed trials meet 250 ms. The slowest is 149 ms. Both variants validate 32,769 lookups. |
| [Early-start benchmark](../evidence/early-start-qnx/) | Separate 30 pairs, 124 ms target | Early start meets the target in 30/30 trials. Median is 1 ms and maximum is 2 ms from the application marker with generated inputs already available. |

Measurements describe a workload on a QNX 8.0.0 x86-64 VirtualBox guest. Physical ECU power-on timing and engineering time saved would require separate measurements.

## Reproduce it

Follow the [codelab](../CODELAB.md) to replay the reference pair and remove a required marker from a working copy. From the repository root, run `python3 tools/verify_captures.py .` to check all 120 archived benchmark captures and `python3 -m unittest discover -s tests` to run the 25 tests. Read the [engineering report](RESULTS.md) and [AI-assisted correctness experiment](../evidence/review/AI-REVIEW.md) for the inputs and decision criteria.
