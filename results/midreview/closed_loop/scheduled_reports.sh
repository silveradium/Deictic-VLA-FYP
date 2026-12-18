#!/usr/bin/env bash
# 08:00 and 09:00 progress reports to aberdeen (score + report + copy), as the user asked.
cd "$(dirname "$0")"
for at in 08:00 09:00; do
  w=$(( $(date -d "today $at" +%s) - $(date +%s) )); (( w > 0 )) && sleep $w
  echo "$(date) scheduled report $at" >> deliver.log
  ./deliver.sh --report
done
