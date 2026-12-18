#!/usr/bin/env bash
# Stop all streams at 10:20 (each finishes its current episode), so scoring, failure videos and summary.md are
# ready by 11:00.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sleep $(( $(date -d 'today 10:20' +%s) - $(date +%s) ))
touch "$HERE/runs/.stop"; echo "[$(date)] deadline: runs/.stop written"
