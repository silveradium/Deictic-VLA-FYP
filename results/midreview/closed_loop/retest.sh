#!/usr/bin/env bash
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for m in r1ask all; do "$HERE/run_method.sh" "$m" "$HERE/test_ids.txt" "test-$m" || echo "[test] $m failed rc $?"; done
echo "[test] retest done $(date)"
