#!/usr/bin/env bash
# Mid-review open-loop queue on GPU 1 only. Every stage resumes from its saved windows.
#   code/run.sh start step0     A and C, first windows (Step 0 check + Step 2)
#   code/run.sh start rest      B all windows (Steps 1-2, 4), A/C ambiguity, A/B person hidden (Step 3)
#   code/run.sh pause           stop cleanly (progress is saved after every window), GPU memory freed
#   code/run.sh resume          continue the last stage started
# Log: logs/run.log. Results: runs/<name>/samples.jsonl
set -uo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$HERE"
mkdir -p logs runs
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 PYTHONNOUSERSITE=1 \
       STREAMVLN_DIR=/home/agra/deictic/StreamVLN SIGLIP_DIR=/home/agra/deictic/models/siglip-so400m-patch14-384
PY=/home/agra/deictic/miniforge3/envs/streamvln-train/bin/python
A=/home/agra/deictic/runs/streamvln-all-lora
B=/home/agra/deictic/runs/bidvln-r1-lora
RAW=inj/raw/test/S1-R1,S2S3-R2/test,SYN-v1/test/core,SYN-v1/test/long_horizon,SYN-v1/test/no_pointing
AMB=inj/raw/test/ambiguity
NAV2=SYN-v2/test/multistep,SYN-v2/test/multistep_named,SYN-v3/test/recovery
MASK=inj2/nogesture/test/S1-R1,inj2/nogesture/test/S2-R2,inj2/nogesture/test/S3-R2,inj2/nogesture/test/core,inj2/nogesture/test/long_horizon,inj2/nogesture/test/ambiguity

ev() { echo "=== $(date '+%H:%M:%S') $*"; "$PY" -u code/ol_eval.py --out runs "$@" || { echo "FAILED: $*"; exit 1; }; }

stage_step0() {
  ev --backend study --name A_raw --adapter "$A" --subsets "$RAW" --windows first
  ev --backend study --name C_raw --adapter none --subsets "$RAW" --windows first
}
stage_rest() {
  ev --backend bidvln --name B_raw --adapter "$B" --subsets "$RAW,$AMB,$NAV2" --windows all
  ev --backend study --name A_amb --adapter "$A" --subsets "$AMB,SYN-v2/test/multistep" --windows first
  ev --backend study --name C_amb --adapter none --subsets "$AMB,SYN-v2/test/multistep" --windows first
  ev --backend study --name A_mask --adapter "$A" --subsets "$MASK" --windows first
  ev --backend bidvln --name B_mask --adapter "$B" --subsets "$MASK" --windows first
}

case "${1:-}" in
start)
  [ -f logs/run.pid ] && kill -0 "$(cat logs/run.pid)" 2>/dev/null && { echo "already running (pid $(cat logs/run.pid))"; exit 1; }
  echo "$2" > logs/stage
  setsid nohup bash code/run.sh _stage "$2" >> logs/run.log 2>&1 < /dev/null &
  echo $! > logs/run.pid; echo "started stage $2, pid $!, log logs/run.log" ;;
_stage)
  echo "### $(date) stage $2 (pid $$)"; "stage_$2" && echo "### $(date) stage $2 FINISHED" ;;
pause)
  pid=$(cat logs/run.pid 2>/dev/null) || { echo "nothing started"; exit 0; }
  kill -TERM -- -"$pid" 2>/dev/null && echo "$(date '+%H:%M:%S') paused stage $(cat logs/stage)" | tee -a logs/run.log
  sleep 5; nvidia-smi --query-compute-apps=pid,used_memory --format=csv ;;
resume)
  exec "$0" start "$(cat logs/stage)" ;;
*) sed -n '2,7p' "$0" ;;
esac
