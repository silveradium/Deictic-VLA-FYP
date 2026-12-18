#!/usr/bin/env bash
# Copy the report bundle to aberdeen (no per-episode videos: aberdeen's disk is 99% full).
# Usage: deliver.sh [--score]   (--score re-runs score.py --videos first)
cd "$(dirname "$0")"
[[ "$1" == --score ]] && { /home/rysera/miniconda3/envs/env_isaaclab/bin/python score.py --videos > deliver_score.log 2>&1; python3 make_report.py ${2:-} >> deliver_score.log 2>&1; }
[[ "$1" == --report ]] && { python3 score.py > deliver_score.log 2>&1; python3 make_report.py >> deliver_score.log 2>&1; }
AB=agra@192.248.10.120
DEST=deictic/Diectic-VLA-FYP/results/midreview/closed_loop/
for k in 1 2 3 4 5 6; do
  timeout 1800 rsync -a --partial -e "ssh -o BatchMode=yes -o ConnectTimeout=20" \
    --exclude 'videos/' --exclude 'chunks/' --exclude 'isaac.log' --exclude 'frames/' \
    ./ "$AB:$DEST" && { echo "$(date) delivered to aberdeen:~/$DEST" | tee -a deliver.log; touch .delivered; exit 0; }
  echo "$(date) rsync failed (try $k), retry in 60 s" >> deliver.log; sleep 60
done
exit 1
