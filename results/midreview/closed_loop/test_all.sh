#!/usr/bin/env bash
# 2-episode test of every method (videos in runs/test-<method>/videos/)
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for m in r1ask all ray r1block base; do
  "$HERE/run_method.sh" "$m" "$HERE/test_ids.txt" "test-$m" || echo "[test] $m failed rc $?"
done
echo "[test] all done $(date)"
