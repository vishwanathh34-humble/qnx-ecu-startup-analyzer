# QNX 8.0 ECU Startup Analyzer — AI technical review

[See the controlled digest experiment at 2:14 in the narrated demo](https://youtu.be/cgk8NI6kM4A?t=134). The evidence below documents the archived-data review.

**Verdict.** The first three codelab exercises reproduced on Linux. The kit verifier agreed with the published results for all 120 archived QNX captures. For the 250 ms deadline, the indexed implementation passed all 30 trials. Its slowest observed result was 149 ms, leaving 101 ms of headroom.

**Method.** A Codex review session ran the kit verifier in a fresh Python 3.12.16 virtual environment on Linux x86-64. A second Codex reviewer started with fresh context, its own checkout and no expected results supplied in its task. It followed the published tutorial, checked raw timestamps against the measured results and tested one altered copy. The tutorial itself includes worked answers. Both reviews used repository revision `ba3ff36cd0286a138198c9c8a8cd3464ec2557d3`. [Source revision](https://github.com/vishwanathh34-humble/qnx-ecu-startup-analyzer/tree/ba3ff36cd0286a138198c9c8a8cd3464ec2557d3)

## Reproduced results

| Check | Observed result |
|---|---|
| Exercise 1 · Identify the delay | Diagnostics became ready at 411 ms against 250 ms. The baseline was 213 ms. Launch accounted for 14 ms of the 198 ms regression and initialization accounted for 184 ms. The candidate exited with code 1 and produced its reports. |
| Exercise 2 · Evaluate a possible fix | Restoring baseline launch alone gives an estimated 397 ms. Restoring baseline initialization alone gives an estimated 227 ms, with 23 ms to spare. These are estimates from the captured intervals. |
| Exercise 3 · Remove a ready marker | With the Diagnostics ready marker removed from a copy, the analyzer returned INCOMPLETE and exit code 2. CAN and the instrument cluster still passed. |
| Pair 17 · Apply the method to two archived logs | Scan started at 136 ms and took 203 ms to initialize, reaching 339 ms. Index started at 138 ms and took 1 ms, reaching 139 ms. The index launched 2 ms later but saved 202 ms during initialization. Lines 1, 2 and 3 in each log give the anchor, start and ready events. |
| 250 ms experiment · 60 captures | Scan passed 0/30, with a median of 341 ms. Index passed 30/30, with a median of 138 ms and a maximum of 149 ms. The reviewer checked the 60 log records against the CSV. |
| Separate 124 ms experiment · 60 captures | Scheduled index passed 0/30. Early-start index passed 30/30, with a 1 ms median and 2 ms maximum measured from the probe marker. These values describe the probe workload on the recorded VM. |
| Automated checks | All 25 repository unit tests passed. The kit verifier's output matched the reference JSON. |

## What the reviewer found

**A passing time and correct diagnostic output need separate checks.** In a temporary copy of the pair 17 indexed log, the reviewer changed one digit of the output digest while preserving the timestamp and check count. The timing analyzer still correctly reported 139 ms. In paired-runner tests using synthetic playback of the archived records, the intact control passed and the altered copy failed with exit code 2 and `startup validation proof differs`. This illustrates which check an engineer should use when accepting an optimization.

Suggested sentence for exercise 4: “Use the timing report to check when Diagnostics became ready. Use the paired runner to verify that the scan and index completed the same checks and produced the expected digest.”

**Use the profile that matches the capture.** The reviewer ran pair 17 with the three-component profile from exercise 1. Diagnostics passed at 139 ms, but the overall verdict was INCOMPLETE because these captures contain only Diagnostics. The worksheet’s `examples/diagnostics-profile.json` gives the intended single-service verdict.

**Two small tutorial edits would make replay easier.** Give Linux and macOS readers `echo $?` directly after the analyzer command and tell them to open the generated HTML in a browser. For the optional kit verifier, distinguish the kit folder containing `verify_captures.py` from the pinned project folder containing `evidence/early-start-qnx/summary.json`. An older project copy was the cause of the earlier missing-file error on Windows.

## What this review establishes

This is automated technical evidence for replaying the tutorial and interpreting its logs. Docker was unavailable in the review workspace. The review used a clean Linux host environment and archived QNX captures. Fresh guest measurements, physical ECU boot times, and usability or completion time for an outside engineer were outside the review. The project author's earlier Windows walkthrough is a separate result.

**Suggested submission wording.** “An AI-assisted Linux replay reproduced the first three codelab exercises and verified 120 archived QNX captures at the published revision. In the 250 ms comparison, indexed Diagnostics passed 30/30 trials, with a worst observed readiness of 149 ms.”
