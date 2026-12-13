# Diagnose a missed startup deadline on QNX 8.0

[Watch the QNX codelab demonstration at 2:02](https://youtu.be/cgk8NI6kM4A?t=122) · [Identify the capture used in each scene](docs/DEMO.md)

You are reviewing a build in which Diagnostics must be ready within 250 ms of an integration event. By the end of this lab you can identify the missed milestone, test two explanations using the original timestamps and run a paired experiment on a QNX guest.

**What you need.** For the first three exercises, use Python 3.9 or later and the extracted project. For the last exercise, use a running x86-64 QNX 8.0 guest reachable by SSH, Windows with QNX SDP 8.0 and the Windows OpenSSH client. The [setup guide](README.md#start-on-windows) covers the VM. Run Windows commands in Command Prompt from the folder containing `ecu_startup.py`. On Linux or macOS, substitute `python3` for `py -3` in the replay commands. After the analyzer, run `echo $?` to see its exit code. Open `lab-report.html` in your browser. The `echo %ERRORLEVEL%` and `start` lines below are for Windows Command Prompt.

## 1. Locate the missed milestone

Run the analyzer on two saved QNX 8.0.0 VirtualBox captures. The probe emits service milestones on the target into a named slog2 buffer. Its first marker is the time origin for this exercise.

```bat
py -3 ecu_startup.py evidence/qnx-vm/target-regression.slog --baseline evidence/qnx-vm/target-baseline.slog --profile examples/ecu-profile.json --html lab-report.html --json lab-report.json
echo %ERRORLEVEL%
start "" lab-report.html
```

Expect exit code 1 and a complete report. The baseline passed. In the candidate, CAN and the instrument cluster passed, while Diagnostics exceeded its deadline by 161 ms. Open the two `.slog` files in a text editor. Find event code 100 on line 1 of each, code 120 at Diagnostics start and code 121 at Diagnostics ready. Subtract timestamps within each run before comparing the two runs.

| Measured interval | Baseline | Candidate | Evidence lines, baseline / candidate |
|---|---:|---:|---|
| Anchor to Diagnostics start | 122 ms | 136 ms | 1→5 / 1→5 |
| Diagnostics start to ready | 91 ms | 275 ms | 5→6 / 5→7 |
| Anchor to Diagnostics ready | 213 ms | 411 ms | 1→6 / 1→7 |

## 2. Choose what to investigate

Suppose you can recover only one interval. Which change is sufficient? Work it out from the table, then open **What would recover the deadline?** in the report.

* Restore the baseline launch. The estimate is 122 + 275 = 397 ms, still 147 ms over.
* Restore baseline initialization. The estimate is 136 + 91 = 227 ms, leaving 23 ms of headroom.
* At the observed 136 ms launch, initialization can take at most 114 ms. An engineer should instrument the operations between the start and ready markers. The two markers identify an interval. Identifying an expensive operation inside it takes another measurement.

Each scenario holds one interval fixed. Scheduling dependencies could affect both when you actually change the implementation.

## 3. Check that missing evidence cannot pass a build

Create a scratch copy with the Diagnostics ready event omitted. Preserve the original evidence. The following command creates a new file and stops if that filename already exists.

```bat
py -3 -c "from pathlib import Path; p=Path('evidence/qnx-vm/target-regression.slog'); f=open('lab-missing.slog','x',encoding='utf-8'); f.writelines(s for s in p.read_text().splitlines(True) if 'diagnostics ready' not in s); f.close()"
py -3 ecu_startup.py lab-missing.slog --profile examples/ecu-profile.json
echo %ERRORLEVEL%
```

Expect INCOMPLETE, a missing `diag_ready` marker and exit code 2. A pipeline can distinguish a timing failure from missing evidence and retain the original log for either outcome.

## 4. Measure a candidate improvement on your QNX guest

The original demo injects a scheduled delay. This independent workload instead computes and checks a generated diagnostic routing table. Compare a scan for each identifier against a direct index, including the cost of building that index. Both use the same executable, inputs, validation and nominal launch time. A successful ready event carries a digest for all 32,769 checks.

Start your QNX guest. Substitute the path to your SDP and the address of your guest.

```bat
build-windows.cmd "C:\path\to\qnx800"
py -3 compare_diagnostics.py --probe ecu-probe --qnx qnxuser@192.168.56.101 --pairs 30
```

The runner creates a new results folder, copies the probe to the target, and alternates which variant runs first. Authentication prompts go to your terminal. Each capture is filtered by its probe process ID. Open `summary.json` and confirm the QNX identity, number of pairs and result digest. Open `measurements.csv` to inspect an individual trial, then open its matching `.slog` file. An indexed pass requires valid output and readiness at or before 250 ms. The indexed table uses an extra 128 KiB during validation.

The timing analyzer checks readiness against the deadline. The paired runner also validates the number of completed route checks and the expected digest. A time alone cannot establish that routing produced the correct output.

**Record the result:** Write down the number of indexed passes, the median, the slowest readiness and the smallest observed margin. State the guest version and target. If any trial missed, keep its log and report the miss count. This measures application startup on a VM from an explicit probe marker. A physical ECU power-on measurement needs a verified power-on reference and milestones from the real services.

Compare your result with the [reference QNX run](evidence/diagnostics-qnx/benchmark-report.html). The indexed version passed 30/30. Its median was 138 ms and its slowest trial was 149 ms. Your guest scheduling and host load can differ.

**Apply it to another service.** Copy the [milestone profile](examples/ecu-profile.json). Set the buffer set, codes, and deadline for a service you control. Place its ready marker immediately after its first required operation succeeds, then capture a known-good and a candidate run under comparable conditions. Use the line references to audit the resulting verdict.

## Try a 124 ms budget

Open [the measured QNX comparison](evidence/diagnostics-qnx/measurements.csv). Find the earliest start for the indexed variant. It launched at or after 135 ms in every trial. Its generated route data is already available at the timing anchor. Use the [early-start experiment](README.md#can-diagnostics-meet-124-ms) to test whether releasing that same work immediately meets 124 ms. Check the digest, slowest readiness and actual launch time in the resulting QNX captures.

Check your interpretation against the [124 ms QNX run](evidence/early-start-qnx). The scheduled index passed 0 of 30 trials and the early-start index passed all 30. The early median was 1 ms and the slowest was 2 ms. Open the log for a trial that reports 0 ms and compare the timestamps with its microsecond completion field.


## Replay pair 17 with the Diagnostics profile

From the project folder, run the two commands separately. On Windows, use `py -3` in place of `python3`.

```sh
python3 ecu_startup.py evidence/diagnostics-qnx/017-diag-scan.slog --profile examples/diagnostics-profile.json
python3 ecu_startup.py evidence/diagnostics-qnx/017-diag-index.slog --profile examples/diagnostics-profile.json
```

Open each named file. Line 1 is the integration marker, line 2 is Diagnostics start and line 3 is Diagnostics ready. Subtract the first timestamp from the second to get launch time, then the second from the third to get initialization time. Which interval changed enough to explain the result? Compare your calculation with the [worked pair and raw evidence](docs/RESULTS.md#check-one-pair-by-hand). These captures contain only Diagnostics. The three-service profile used in exercise 1 also expects CAN and instrument cluster markers.

For a complete replay, run `python3 tools/verify_captures.py .` in the project folder containing `ecu_startup.py` and both benchmark evidence directories. [Verification instructions and expected output](docs/RESULTS.md#verify-the-results).
