#!/bin/sh
# Stream one marked capture per process, reversing trial order in alternate pairs.
set -eu
system=$(uname -s)
release=$(uname -r)
machine=$(uname -m)
printf 'TARGET %s %s %s\n' "$system" "$release" "$machine"
chmod +x ./ecu-probe
reference=${2:-diag-scan}
candidate=${3:-diag-index}
i=1
while [ "$i" -le "$1" ]; do
    if [ $((i % 2)) -eq 1 ]; then
        first=$reference
        second=$candidate
    else
        first=$candidate
        second=$reference
    fi
    for mode in "$first" "$second"; do
        echo "CAPTURE $i $mode"
        sh ./capture.sh ./ecu-probe "$mode"
    done
    i=$((i + 1))
done
