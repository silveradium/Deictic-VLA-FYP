#!/usr/bin/env bash
# Insurance: if the report was not delivered by 10:50, score and copy whatever exists.
cd "$(dirname "$0")"
sleep $(( $(date -d 'today 10:50' +%s) - $(date +%s) ))
[[ -f .delivered ]] && exit 0
echo "$(date) fallback delivery: report not delivered yet, copying what exists" >> deliver.log
./deliver.sh --score
