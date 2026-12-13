# ECU Startup Analyzer | Final narration

[Watch the narrated demo](https://youtu.be/cgk8NI6kM4A) · [English captions](demo.en.srt) · [Project on Devpost](https://devpost.com/software/ecu-startup-analyzer)

Chapter boundaries and spoken text are taken from the 2 min 53 s master.

## 0:00.00 — Welcome

Welcome to the QNX Global Hackathon. I’m Vishwanath Hiremath, and this is ECU Startup Analyzer.

## 0:08.92 — The startup deadline

A vehicle controller can finish booting while diagnostics are still late. Which service missed its deadline, and where did the delay begin?

## 0:18.64 — Live QNX x64 console

Here’s the live target: QNX 8 on x86-64. I’ll run the baseline probe. Watch these two markers. Event one hundred is integration start. Event one twenty-one means diagnostics are ready. Now I’m running the regression on the same virtual machine. Both runs reach the ready marker and return to the shell. The timestamps tell us how long diagnostics took.

## 0:50.12 — Live timing results

The deadline is two hundred fifty milliseconds. The baseline passed at two hundred thirteen. The regression took four hundred eleven. That puts diagnostics one hundred sixty-one milliseconds late.

## 1:01.56 — Tracing an earlier capture

Now let’s investigate an earlier pair of captures. In this report, diagnostics went from two hundred eleven to four hundred twelve milliseconds. Of that slowdown, seventeen milliseconds came from a later launch. Another hundred eighty-four came from initialization. That tells the engineer where to look first.

## 1:21.20 — Routing benchmarks

Could a code change recover that time? In a separate QNX benchmark, we replaced repeated table scans with an index. Median readiness fell from three hundred forty-one to one hundred thirty-eight milliseconds. All thirty indexed runs met the deadline. Next, we tested a tighter deadline. The route data was already available, so we removed the scheduled wait. All thirty runs met the one hundred twenty-four millisecond target. Here, timing starts at the probe marker.

## 1:48.68 — Native QNX logging and codelab

Here’s where the measurement comes from. The native probe registers a QNX slog2 buffer. When diagnostics are ready, it writes event one twenty-one. That connects the report to a timestamp on the target. You can reproduce this check in the codelab. Remove the ready marker from a copy of the log and rerun the analyzer. It reports incomplete and returns exit code two. The build pipeline can flag the missing evidence.

## 2:13.76 — Correctness and judging evidence

Can a fast run still give the wrong answer? During our AI-assisted review, we changed an output digest in a copy. Timing passed, but the paired check caught the error. We also verified one hundred twenty archived captures and reran all twenty-five repository tests. The live probe demonstrates technical implementation. The report shows the design: an engineer can trace a delay to its source. The thirty-run benchmark shows potential impact. And the AI-assisted experiment demonstrates why we check correctness alongside speed.

## 2:44.04 — Closing

ECU Startup Analyzer helps automotive teams find a late service, trace the delay, and verify the fix. I’m Vishwanath Hiremath. Thank you for watching.
