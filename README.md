# ECU Startup Analyzer

[Watch the narrated QNX demo](https://youtu.be/cgk8NI6kM4A) · [Judging evidence by timestamp](docs/DEMO.md) · [Narration and English captions](docs/NARRATION.md)

Which service missed its startup deadline, and did it launch later or spend longer initializing? This host-side developer tool answers both questions from one QNX 8 `slog2info -f` export and an optional baseline. Each component verdict includes its start and ready line numbers. The profile defines the event meanings and deadlines.

To work through the measured case, start with the [QNX startup timing codelab](CODELAB.md). It includes a missed deadline, a missing readiness marker and a paired measurement on a QNX guest.

On a QNX 8.0.0 x86-64 VirtualBox guest, a diagnostic routing benchmark met the 250 ms readiness deadline in all 30 indexed trials. Scanning the same table missed it in all 30. Open the [QNX benchmark report](evidence/diagnostics-qnx/benchmark-report.html) to inspect each pair and the separate startup regression that motivated the experiment.

The slowest indexed trial reached readiness at **149 ms**, leaving **101 ms** before the deadline. The index used an additional 128 KiB during validation. [Project results and architecture](docs/RESULTS.md) · [Four-page visual brief (PDF)](docs/QNX-Startup-Brief.pdf) · [Replay the 120 archived captures](docs/RESULTS.md#verify-the-results).

## Reproduce the QNX VM result

Open [the measured startup report](evidence/qnx-vm/target-report.html) to inspect the timings and source line numbers. The same directory contains the original [baseline](evidence/qnx-vm/target-baseline.slog) and [regression](evidence/qnx-vm/target-regression.slog) exports from the QNX VM and the [machine-readable result](evidence/qnx-vm/target-report.json).

From the extracted project directory, run the following with Python 3.9 or newer. On Windows use `py -3` in place of `python3`.

```sh
python3 ecu_startup.py evidence/qnx-vm/target-regression.slog --profile examples/ecu-profile.json --baseline evidence/qnx-vm/target-baseline.slog --html replay.html --json replay.json
```

Expected result: baseline PASS, regression LATE, and Diagnostics ready at 411 ms against a 250 ms deadline. Exit code 1 identifies the missed deadline. Both replay reports are written.

The report estimates readiness if the engineer can restore one baseline interval while preserving the other candidate interval. In the recorded QNX run, restoring launch alone gives 397 ms. Restoring initialization alone gives 227 ms. Source lines are provided for both runs. These estimates guide a follow-up measurement.

## Measure faster Diagnostics startup

The original regression deliberately waits until 410 ms to emit the diagnostics-ready event. Its captured 411 ms result remains a test of detection. A separate pair of bench workloads tests a specific engineering change: replace repeated scans of diagnostic identifier-to-handler bindings with a direct index.

Both workloads use the same nominal 135 ms launch offset from the integration anchor and validate the same generated routing table. They check all 32,768 registered identifiers and one missing identifier against expected handlers. A failed binding check exits before the ready marker. Every ready marker carries the check count and a result digest that the Python runner verifies independently. The indexed workload allocates an additional 128 KiB for 65,536 16-bit handler entries and includes the cost of building and freeing the index in its measured interval. This is a stress workload with generated data. Its construction and validation are examples of work that a diagnostic service can perform at initialization.

| QNX 8.0.0 VM, 30 alternating pairs | Median ready | 95th percentile | Observed range | Ready by 250 ms |
|---|---:|---:|---:|---:|
| Linear scan | 341 ms | 405 ms | 297–451 ms | 0/30 |
| Direct index | 138 ms | 147 ms | 136–149 ms | 30/30 |

The difference between the two medians was 203 ms (59.5%). Median launch was 137 ms for both implementations. Median initialization fell from 194.5 ms to 1 ms. The slowest indexed trial was pair 22 at 149 ms, leaving 101 ms. All 60 rows carried digest `478b6fd1`. The VM runner uses fresh processes and reverses the order on alternate pairs. Timestamps have 1 ms resolution. [QNX measurements](evidence/diagnostics-qnx/measurements.csv) · [QNX summary and build identifiers](evidence/diagnostics-qnx/summary.json).

A separate Linux host replay gave median readiness of 330 ms for the scan and 136 ms for the index across ten pairs. Its raw logs are in [host benchmark evidence](evidence/diagnostics-host). The original 213 ms baseline and 411 ms regression on QNX use the scheduled demonstration workload.

### Can Diagnostics meet 124 ms?

In the 30 verified QNX pairs, the indexed version launched at a median of 137 ms and spent a median of 1 ms initializing. Even its earliest recorded launch was 135 ms. The benchmark currently inserts a 135 ms scheduled wait before starting that work. Its generated routes are local to the probe and are available at the integration marker.

The early-start variant removes the scheduled wait and runs exactly the same indexed validation from the same timing anchor. All 32,769 checks must complete before the ready marker. In a deployment, the inputs and actual dependencies must be available at that release point. This experiment measures from an in-process reference, after logging setup.

| QNX 8.0.0 VM · 124 ms deadline · 30 pairs | By deadline | Median ready | P95 ready | Slowest ready |
|---|---:|---:|---:|---:|
| Scheduled index | 0/30 | 139 ms | 144 ms | 145 ms |
| Early-start index | 30/30 | 1 ms | 2 ms | 2 ms |

Replaying all 60 target logs reproduced the timing and verdict in every CSV row. Both configurations validated the same 32,769 lookups and recorded digest `478b6fd1`. The difference in median readiness was 138 ms. The smallest observed early-start margin was 122 ms. Readiness is measured from the probe’s in-process anchor using log timestamps with 1 ms resolution.

The early-start variant also samples a monotonic clock from the probe reference through completion of validation, immediately before it emits ready. This interval had a median of 677 µs and a maximum of 2,074 µs. A logged readiness of 0 ms means both markers fell within one timestamp tick. [Original QNX logs](evidence/early-start-qnx) · [QNX measurements](evidence/early-start-qnx/measurements.csv) · [QNX summary and build identifiers](evidence/early-start-qnx/summary.json) · [Linux cross-check](evidence/early-start-host).

To test the new target on a QNX guest, open Command Prompt in this version of the project and run:

```bat
build-windows.cmd "%USERPROFILE%\qnx800"
py -3 compare_diagnostics.py --early-start --probe ecu-probe --qnx qnxuser@192.168.56.101 --pairs 30 --out qnx-results-124
```

Both variants use the 124 ms profile for this comparison. The resulting summary gives the candidate’s pass count and slowest ready time. The output directory must be new.

### Repeat the pair on your QNX VM

In Windows Command Prompt, open the extracted project folder. Build the updated executable and replace the example installation path and VM address below with yours. The second command copies the probe and scripts to a new guest directory, runs 30 pairs and verifies each returned log. Each command must succeed before proceeding. Run from an account with its own writable home directory.

```bat
build-windows.cmd "C:\path\to\your\qnx800"
py -3 compare_diagnostics.py --probe ecu-probe --qnx qnxuser@192.168.56.101 --pairs 30
```

The new timestamped `ecu-timing-...` directory on Windows contains all 60 logs, `measurements.csv`, and `summary.json`. Exit 0 means every indexed trial passed the deadline and functional checks. Exit 1 means at least one indexed trial missed 250 ms. Exit 2 signals a capture, validation or input problem.

The summary also records the guest system, release and machine reported by `uname`, plus SHA-256 hashes of the benchmark executable and deadline profile. Keep the same guest settings and other workloads throughout a comparison.

For a Linux host replay, compile both workloads in one binary at the same optimization level:

```sh
cc -std=c11 -O2 -Wall -Wextra qnx/ecu_probe.c qnx/diag_routes.c -o ecu-probe-replay
python3 compare_diagnostics.py --probe ./ecu-probe-replay --pairs 10
```

## Run the included demo

Use Python 3.9 or newer. The analyzer uses only the standard library. Extract the project, open a terminal in its directory and run this single command. On Windows, use `py -3` in place of `python3`.

```sh
python3 ecu_startup.py examples/regression.slog --profile examples/ecu-profile.json --baseline examples/baseline.slog --html report.html --json report.json
```

Open `report.html` in any modern browser. A prebuilt copy is included in `examples/ECU-startup-demo.html`. For a passing run, use `examples/baseline.slog` as the capture.

| Example component | Baseline ready | Candidate ready | Deadline | Result |
|---|---:|---:|---:|---|
| CAN manager | 110 ms | 110 ms | 150 ms | Pass |
| Diagnostics | 210 ms | 410 ms | 250 ms | Late by 160 ms |
| Instrument cluster | 360 ms | 360 ms | 500 ms | Pass |

In this synthetic example, diagnostics starts 15 ms later and its initialization takes 185 ms longer. Those add to the 200 ms shift in readiness. The 160 ms overrun is measured against the deadline. The fixtures and thresholds were created for this project.

## Use your own logs

1. On the QNX target, export a single instrumented startup with `slog2info -f > startup.slog` after the ready events have been logged. Transfer the text file to the host. Use five-column, single-line records with numeric seconds and milliseconds. Use the plain `-f` layout without extra severity, thread or color columns. On a busy target, a filtered export can help preserve a single run.
2. Copy the example profile. Set one identifiable timing anchor that occurs before the measured work. For each milestone, specify its buffer set name (without PID) and user-defined numeric code. Where software uses the same code for several messages, add `"message": "exact message text"` and, if helpful, `"buffer": "events"`. Set the start and ready event IDs and the ready deadline in milliseconds for each component.
3. Run the same command with the new paths. Omit `--baseline` for a single run. Use the same profile, clock configuration and equivalent anchor when comparing builds.

The origin is the selected anchor. To measure from power-on, establish a verified power-on reference in the capture. The demo starts its clock when the probe begins. A “ready” event should mark the point at which the component can deliver the service your budget describes. A process launch alone may precede that point.

The numeric timestamp in `slog2info -f` has millisecond resolution. QNX slogger2 normally uses the real-time clock, with a monotonic-clock option (`-m`) for configured lab images. Prefer a stable clock across startup captures. The analyzer detects backwards time among matched records. A forward wall-clock adjustment can resemble a delay. Missing records can reflect an incomplete capture or buffer rollover.

## Results and automation

| Exit | Meaning |
|---:|---|
| 0 | Every component has complete evidence and meets its ready deadline. |
| 1 | Evidence is complete and at least one component is late. The HTML and JSON reports are written when requested. |
| 2 | Evidence is incomplete, the input is invalid or an I/O error occurred. Missing component events appear in the report. Invalid captures produce a diagnostic on stderr. |

A deadline is inclusive. A missing or duplicate anchor, duplicate matched events, multiple matched PIDs in one buffer set, reversed milestones, or malformed input prevents a passing verdict. Distinct buffer sets can have different PIDs. Each file should represent one startup. A partial baseline leaves unavailable deltas blank. The exit status describes the candidate, with the baseline status displayed separately.

## Start on Windows

Use an x86-64 Windows 10 or 11 PC. You can open `examples/ECU-startup-demo.html` immediately. To regenerate the demo on Windows, run the command above with `py -3`.

1. Open [myQNX License Manager](https://www.qnx.com/account/dashboard/). Look for your personal QNX SDP 8.0 license. If it is already deployed to your account, continue. If it is accepted but unassigned, use the product's Users / Deploy action to assign yourself. If the product is absent, open [QNX Everywhere](https://www.qnx.com/getqnx) while signed in and follow the license steps.
2. Install [QNX Software Center for Windows Hosts](https://www.qnx.com/download/group.html?programid=29178). Sign in with that account. Create an installation of QNX Software Development Platform 8.0 (`com.qnx.qnx800`) and note its installation directory.
3. Open Command Prompt in the extracted project. Run the following command with the actual SDP folder. The script loads the QNX environment and cross-compiles the target executable `ecu-probe` in the project directory.

```bat
build-windows.cmd "C:\path\to\your\qnx800"
```

4. Set up the x86-64 target using the [QNX 8 VM guide](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/m/mkqnximage.html). On Windows, QNX documents VirtualBox and VMware. For VirtualBox, install it and configure the host-only network with DHCP per the guide. In Command Prompt, load your SDP environment and run the following commands **in a new empty folder reserved for this VM**. The directory contains the VM's generated files and saved configuration.

```bat
call "C:\path\to\your\qnx800\qnxsdp-env.bat"
mkqnximage --type=vbox --arch=x86_64
mkqnximage --run
mkqnximage --getip
```

5. Return to the extracted project directory in Windows Command Prompt. Use the address printed by `mkqnximage --getip` in place of `GUEST_IP` below. This sequence uses the SSH settings that succeeded on the tested Windows host. The capture commands redirect the guest's output into files on Windows. Run each command separately and check its result before proceeding.

```bat
set "QNX_GUEST=qnxuser@GUEST_IP"
set "QNX_SSH_OPTS=-o Ciphers=aes128-ctr -o MACs=hmac-sha2-256"
scp %QNX_SSH_OPTS% ecu-probe qnx/capture.sh %QNX_GUEST%:./
ssh %QNX_SSH_OPTS% %QNX_GUEST% "chmod +x ./ecu-probe && sh ./capture.sh ./ecu-probe baseline" > target-baseline.slog
ssh %QNX_SSH_OPTS% %QNX_GUEST% "sh ./capture.sh ./ecu-probe regression" > target-regression.slog
py -3 ecu_startup.py target-regression.slog --profile examples/ecu-profile.json --baseline target-baseline.slog --html target-report.html --json target-report.json
start "" "target-report.html"
```

The deliberately delayed diagnostics scenario normally returns exit code 1 and writes both reports. For separate on-target shell and file-transfer steps, see **Capture two QNX runs** below.

## Build on Ubuntu for a QNX 8 QEMU target

The package includes a C demo workload and a capture script for producing a target log. The workload schedules simulated service milestones and sends them through the QNX slog2 API. This verifies the capture path and allows timing to vary with target scheduling. Real ECU performance requires logs from the actual services.

1. Sign in to myQNX, activate the free personal non-commercial entitlement, and install QNX Software Center, SDP 8.0 and the Quick Start Target Image for QEMU. Boot the vendor image using the QNX setup guide.
2. In a host terminal configured for the SDP, build for the x86-64 QEMU target. The following is the Linux host example.

```sh
. ~/qnx800/qnxsdp-env.sh
qcc -Vgcc_ntox86_64 -std=c11 -O2 -D_QNX_SOURCE -Wall -Wextra -o ecu-probe qnx/ecu_probe.c qnx/diag_routes.c -lslog2
```

## Capture two QNX runs

1. Copy `ecu-probe` and `qnx/capture.sh` to a writable directory in your QNX guest using its configured file-transfer method. In that directory, run the following commands with slogger2 running and `awk` available. Each command exports the records for its own probe PID from the named buffer set. Check for successful exit before copying the files.

```sh
chmod +x ecu-probe
uname -a > target-version.txt
sh capture.sh ./ecu-probe baseline > target-baseline.slog
sh capture.sh ./ecu-probe regression > target-regression.slog
```

2. Copy the two logs back to the host, then run the analyzer. On Windows, use `py -3` in place of `python3`.

```sh
python3 ecu_startup.py target-regression.slog --profile examples/ecu-profile.json --baseline target-baseline.slog --html target-report.html --json target-report.json
```

On the target, `qnx/ecu_probe.c` registers the `ecu_startup` buffer set with `slog2_register()` and writes each event through `slog2c()`. On Linux the same C workload supports a timestamped simulation for local development.

```sh
cc -std=c11 -Wall -Wextra -O2 qnx/ecu_probe.c qnx/diag_routes.c -o ecu-probe-replay
./ecu-probe-replay regression > replay.slog
python3 ecu_startup.py replay.slog --profile examples/ecu-profile.json
python3 -m unittest discover -s tests -v
```

## Verification and competition fit

On 6 December 2026 the Windows host cross-compiled the probe with QNX SDP 8.0. The probe ran both simulated workloads on a QNX 8.0.0 x86-64 VirtualBox guest. The Windows analyzer read the exported logs, marked the baseline as PASS and located the injected diagnostics delay in the regression. The terminal output and rendered report supplied by the operator showed these results. All times are milliseconds from the probe's reference event.

| Component | Baseline ready | Regression ready | Deadline | Margin | Regression result |
|---|---:|---:|---:|---:|---|
| CAN manager | 111 | 111 | 150 | +39 | PASS |
| Diagnostics | 213 | 411 | 250 | −161 | LATE |
| Instrument cluster | 361 | 361 | 500 | +139 | PASS |

Diagnostics started at 136 ms and initialized for 275 ms. Compared with baseline, it started 14 ms later and initialized for 184 ms longer, accounting for the 198 ms change in readiness. Regression log lines 5 and 7 contain its start and ready events. Each original VM capture contains seven records from a simulated ECU workload executing on QNX. Replaying these captures on Linux reproduced the Windows verdicts and timing deltas for all three components. The separate logs under `examples/` are synthetic fixtures.

The host CLI and HTML report were also tested on Linux with Python 3.12. Automated tests cover the documented QNX record format, timing boundaries, baseline comparisons, event selection, incomplete captures, mixed PIDs, output protection and exit codes.

To measure analyzer throughput, run `python3 tools/benchmark_replay.py`. The benchmark inserts 100,000 generated background rows after the anchor in a temporary copy of the seven-record QNX capture. It checks every verdict, timing, estimate and adjusted evidence line against the originals. Parsing the candidate and comparing with a preloaded baseline took a median of 128 ms in seven warm-cache runs on the measured Linux host. The [raw timing samples and method](evidence/host-replay-benchmark.json) distinguish host analyzer time from target service readiness.

The intended hackathon category is **Developer Tooling & Host Tools**. The rules accept host-side software that analyzes QNX 8.0 projects. They also require a public open-source repository, instructions and a public YouTube demo. The project source includes an MIT license.

## References

- [Official QNX Global Hackathon rules](https://qnx.devpost.com/rules)
- [Personal QNX 8.0 access](https://qnx.com/products/everywhere/)
- [Quick Start Target Image for QEMU](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti_qemu/about.html)
- [QNX 8 slog2info output format](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/slog2info.html)
- [QNX 8 slogger2 clocks](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/slogger2.html)
- [QNX 8 slog2 buffer registration](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/slog2_register.html)
