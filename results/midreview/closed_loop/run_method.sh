#!/usr/bin/env bash
# Mid-review closed loop: one method over the fixed eval set, in Isaac Sim on this workstation.
#
#   results/midreview/closed_loop/run_method.sh <method> [ids] [name]
#     method  all | r1ask | ray | r1block | base | everything-yolo-ask (SESSION=0|1: two simulators, one server)
#     ids     comma list or file of episode ids (default: the whole set)
#     name    output folder under runs/ (default: method)
#   SET=eval_v4.json ...   another fixed set
#
# StreamVLN models run on aberdeen (policy_server_midreview.py, tmux session mr-policy-$PORT, GPU $GPU, port $PORT),
# reached through an SSH tunnel; all at 4-bit weights, fp16, sdpa (as the old 45/60 run). ray needs no server.
# Resumable: finished episodes are skipped. A Kit freeze (isaac.log unchanged STALL_S) kills that Isaac run and
# retries the chunk (an episode that froze twice is skipped and listed in frozen.txt). Never stops a job it did not
# start: on aberdeen it only replaces its own tmux session mr-policy.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
M="${1:?method}"; SEL="${2:-}"; NAME="${3:-$M}"
SET="${SET:-$HERE/eval_set.json}"; [[ "$SET" = /* ]] || SET="$HERE/$SET"
OUT="$HERE/runs/$NAME"
PORT="${PORT:-5811}"; GPU="${GPU:-2}"; AB="${AB:-agra@192.248.10.120}"
ISAACLAB="${ISAACLAB_DIR:-$HOME/IsaacLab}"; SYNTH_ENV="${SYNTH_ENV:-env_isaaclab}"
STALL_S="${STALL_S:-300}"; TRIES="${TRIES:-3}"
mkdir -p "$OUT"
log() { echo "[$(date '+%a %d %b %H:%M:%S')] $NAME: $*" | tee -a "$OUT/run.log"; }

case "$M" in
  all)     LABEL="StreamVLN everything adapter (streamvln-all-lora)"; X="" ;;
  r1ask)   LABEL="BiD-VLN r1 with asking (bidvln-r1-lora)"; X="--ask" ;;
  r1block) LABEL="BiD-VLN r1 with ? blocked (bidvln-r1-lora)"; X="" ;;
  base)    LABEL="original StreamVLN, not fine-tuned"; X="" ;;
  r1ask-low) LABEL="BiD-VLN r1, ask threshold 0.15 (bidvln-r1-lora)"; X="--ask" ;;
  everything-yolo-ask) LABEL="Everything adapter + YOLO-World ask rule"; X="--yolo_ask --session ${SESSION:-0}" ;;
  ray)     LABEL="eye-to-fingertip ray + A* planner (no model)"; X="--mode ray" ;;
  *) echo "unknown method $M"; exit 2 ;;
esac

tunnel() {
  ss -ltn | grep -q "127.0.0.1:$PORT " && return 0
  setsid nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=4 \
    -L "$PORT:127.0.0.1:$PORT" "$AB" > /dev/null 2>&1 < /dev/null &
  sleep 3
}

server_matches() {   # the running server is this method's
  curl -sf "http://127.0.0.1:$PORT/health" | python3 -c "
import json,sys
h=json.load(sys.stdin); m='$M'
ad=(h.get('adapter') or '').rstrip('/').split('/')[-1]
want={'all':('streamvln-all-lora',False,False),'r1ask':('bidvln-r1-lora',True,False),
      'r1block':('bidvln-r1-lora',True,True),'base':('',False,False),
      'r1ask-low':('bidvln-r1-lora',True,False),'everything-yolo-ask':('streamvln-all-lora',False,False)}[m]
sys.exit(0 if h.get('ask_threshold')==(0.15 if m=='r1ask-low' else None) and bool(h.get('yolo_ask'))==(m=='everything-yolo-ask') and (ad,bool(h.get('bidvln')),bool(h.get('block_ask')))==want and h.get('precision')=='fp16' and h.get('bits')==4 else 1)"
}

if [[ "$M" != ray ]]; then
  tunnel
  if ! server_matches 2> /dev/null; then
    log "starting the policy server on aberdeen GPU $GPU"
    for k in 1 2 3 4 5; do   # aberdeen sometimes refuses or hangs new ssh connections: time out and retry
      timeout 90 ssh -o BatchMode=yes -o ConnectTimeout=20 "$AB" "~/deictic/runs/mr_server.sh $M $GPU $PORT" | tee -a "$OUT/run.log"
      [[ ${PIPESTATUS[0]} == 0 ]] && break; log "server start over ssh failed (try $k), retrying in 30 s"; sleep 30; done
    for i in $(seq 1 90); do sleep 10; tunnel; server_matches 2> /dev/null && break; done
    server_matches 2> /dev/null || { log "policy server not up after 15 min: see aberdeen ~/deictic/runs/midreview_cl/$M-$PORT.server.log"; exit 1; }
  fi
  curl -sf "http://127.0.0.1:$PORT/health" > "$OUT/server.json"
  timeout 90 ssh -o BatchMode=yes -o ConnectTimeout=20 "$AB" "grep -m16 -E '^\[start\]|^\[hash\]|^\[vision_tower\]|^\[server\] BiD-VLN|^\[server\] YOLO|^\[yolo\]|^\[server\] ready' ~/deictic/runs/midreview_cl/$M-$PORT.server.log" \
    > "$OUT/server_check.txt"
  log "server: $(cat "$OUT/server.json")"
  log "checks: $(tr '\n' ' ' < "$OUT/server_check.txt")"
  # GPU memory on aberdeen while this method runs (peak check)
  ( while true; do ssh -o BatchMode=yes "$AB" "nvidia-smi -i $GPU --query-gpu=memory.used --format=csv,noheader,nounits" \
      | sed "s/^/$(date +%H:%M:%S) /" >> "$OUT/gpu_mem.log" 2> /dev/null; sleep 300; done ) &
  MEMPID=$!
  trap 'kill $MEMPID 2> /dev/null' EXIT
fi

run_chunk() {   # chunk ids -> 0 done, 1 stalled (killed)
  setsid bash -lc "source \$(conda info --base)/etc/profile.d/conda.sh && conda activate $SYNTH_ENV && \
    $ISAACLAB/isaaclab.sh -p $REPO/data_pipeline/synthetic/closed_loop.py --chunk $1 --out $OUT \
      --url http://127.0.0.1:$PORT --categories all --episodes $2 --max_s 90 --max_calls 60 --frames 0 ${VIDEO_FLAG---video} \
      --stop_file $STOPS --label $(printf %q "$LABEL") $X --headless --device cpu" \
    >> "$OUT/isaac.log" 2>&1 < /dev/null &
  local pid=$!
  while kill -0 "$pid" 2> /dev/null; do
    sleep "${POLL:-30}"
    if (( $(date +%s) - $(stat -c %Y "$OUT/isaac.log") > STALL_S )); then
      local ep; ep="$(cat "$OUT/current.txt" 2> /dev/null)"
      log "isaac.log unchanged for ${STALL_S} s: killing this Isaac run (in ${ep:-?})"
      if [[ -n "$ep" ]] && grep -qx "$ep" "$OUT/stalled.txt" 2> /dev/null; then
        echo "$ep" >> "$OUT/frozen.txt"; log "$ep froze twice: skipped (frozen.txt), not scored"
      fi
      [[ -n "$ep" ]] && echo "$ep" >> "$OUT/stalled.txt"
      kill -TERM -- "-$pid" 2> /dev/null; sleep 20; kill -KILL -- "-$pid" 2> /dev/null
      wait "$pid" 2> /dev/null
      return 1
    fi
    [[ "$M" != ray ]] && tunnel
  done
  wait "$pid" 2> /dev/null
  return 0
}

STOPS="$HERE/runs/.stop,$HERE/runs/.pause-$PORT"     # deadline / "pause GPU 1": finish the episode, then stop
stopped() { [[ -e "$HERE/runs/.stop" || -e "$HERE/runs/.pause-$PORT" ]]; }
run_set() {   # ids ("" = all) -> runs every unfinished episode, one Isaac run per (house, person)
  python3 "$HERE/chunks.py" "$SET" "$1" "$OUT/chunks" | while read -r chunk ids; do
    stopped && { log "stop file found: stopping"; break; }
    for try in $(seq 1 "$TRIES"); do
      log "$(basename "$chunk") ($(awk -F, '{print NF}' <<< "$ids") episodes, try $try)"
      run_chunk "$chunk" "$ids" && break
      stopped && break
    done
    log "done so far: $(grep -c . "$OUT/results.jsonl" 2> /dev/null || echo 0) / $N"
  done
}
N=$(python3 "$HERE/chunks.py" "$SET" "$SEL" "$OUT/chunks" | awk '{n += split($2, a, ",")} END {print n}')
log "start: $N episodes, $(python3 "$HERE/chunks.py" "$SET" "$SEL" "$OUT/chunks" | wc -l) Isaac runs ($LABEL)"
if [[ "$M" == r1block && -z "$SEL" ]]; then   # copy what r1 asking already did where it never asked (checked first)
  SRC="$HERE/runs/${NAME/r1block/r1ask}"
  SRC_GPU=$(grep -o "policy server on aberdeen GPU [0-9]" "$SRC/run.log" 2> /dev/null | tail -1 | grep -o "[0-9]$")
  if [[ -n "$SRC_GPU" && "$SRC_GPU" != "$GPU" ]]; then
    log "r1 asking ran on GPU $SRC_GPU, this is GPU $GPU: no copying across GPUs, running every episode"
  elif [[ -s "$SRC/results.jsonl" ]]; then
    if [[ ! -f "$OUT/copy_check.json" ]]; then
      ids=$(python3 "$HERE/copy_r1block.py" pick "$SRC" "$OUT" "$SET")
      log "copy check: running 5 episodes r1 asking never asked in: $ids"
      run_set "$ids"
      stopped || python3 "$HERE/copy_r1block.py" compare "$SRC" "$OUT" >> "$OUT/run.log"
    fi
    if [[ -f "$OUT/copy_check.json" ]] && python3 -c "import json,sys; sys.exit(0 if json.load(open('$OUT/copy_check.json'))['all_match'] else 1)"; then
      log "copy check passed (5/5 identical): $(python3 "$HERE/copy_r1block.py" copy "$SRC" "$OUT" "$SET")"
    else
      log "copy check did not pass (or not run): running every episode"
    fi
  fi
fi
stopped || run_set "$SEL"
[[ "$M" != ray ]] && curl -sf "http://127.0.0.1:$PORT/health" > "$OUT/server_end.json"
log "finished: $(grep -c . "$OUT/results.jsonl" 2> /dev/null || echo 0) / $N episodes scored"
