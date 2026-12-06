#!/bin/sh
# On a QNX target, run the workload and dump only this process's records.
set -eu
if [ "$#" != 2 ]; then
    echo 'Usage: sh capture.sh /path/to/ecu-probe baseline|regression|diag-scan|diag-index|diag-early-index > run.slog' >&2
    exit 2
fi
probe=$1
mode=$2
case "$mode" in
    baseline|regression) expected=7 ;;
    diag-scan|diag-index|diag-early-index) expected=3 ;;
    *) echo 'Unknown scenario' >&2; exit 2 ;;
esac
command -v slog2info >/dev/null
# Capture output from slog2info before filtering, so its error status is retained.
"$probe" "$mode" >&2 &
pid=$!
wait "$pid"
dump=$(slog2info -f -b ecu_startup) || exit 1
printf '%s\n' "$dump" | awk -v set="ecu_startup.$pid" -v expected="$expected" '
    $2 == set { print; count++ }
    END { if (count != expected) { exit 1 } }
' || { echo 'Unexpected milestone count for the probe PID; discard this capture.' >&2; exit 1; }
