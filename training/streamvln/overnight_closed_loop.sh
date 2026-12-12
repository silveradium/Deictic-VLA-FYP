#!/usr/bin/env bash
# Closed-loop queue, after overnight.sh has trained run 2 and evaluated it open-loop.
#
#   setsid nohup training/streamvln/overnight_closed_loop.sh > data/streamvln/closed_loop.log 2>&1 &
#
# 1. waits for overnight.sh's "eval run2-final" line, then pauses overnight.sh (its remaining open-loop
#    learning-curve evaluations need the GPU and matter less than this)
# 2. closed-loop smoke test: scripted actions, 3 episodes. Stops here if that produces nothing.
# 3. closed loop on the same 60 pointing episodes (6 people x 10, unseen house): run 2, base, scripted actions
#    (the ceiling), run 1. Each takes ~40-60 min.
# 4. comparison -> data/streamvln/closed_loop/comparison.md, then overnight.sh resumes (it skips finished work)
#
# Progress goes to data/streamvln/OVERNIGHT_STATUS.md like overnight.sh's. Restartable: finished episodes are
# skipped. Don't edit while it runs.
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO"
STATUS="$REPO/data/streamvln/OVERNIGHT_STATUS.md"
CL="$REPO/data/streamvln/closed_loop"
mkdir -p "$CL"
note() { echo "- $(date '+%a %H:%M') [closed loop] $*" | tee -a "$STATUS"; }
results() { local f="$CL/$1/results.jsonl"; if [[ -f "$f" ]]; then grep -c . "$f" || true; else echo 0; fi; }
closed_loop() {   # closed_loop NAME [VAR=VALUE ...]
  local name="$1"; shift
  local t0=$SECONDS
  note "$name: started"
  env NAME="$name" "$@" "$REPO/training/streamvln/closed_loop.sh" >> "$CL/$name.log" 2>&1
  note "$name: $(results "$name") episodes in $(( (SECONDS - t0) / 60 )) min -> data/streamvln/closed_loop/$name/summary.md"
}

note "queue started (pid $$); waiting for run 2's open-loop evaluation"
until grep -qE "eval run2-final: (done|FAILED|no adapter)" "$STATUS" 2> /dev/null; do sleep 60; done
pkill -f "bash [^ ]*overnight[.]sh" && note "paused overnight.sh (its learning curves resume at the end)"
sleep 5
pkill -f "^[^ ]*python[0-9.]* [^ ]*eval_openloop[.]py" && sleep 10
while pgrep -f '^[^ ]*python[0-9.]* [^ ]*(train_lora|eval_openloop)[.]py' > /dev/null; do sleep 30; done

SMOKE_CHUNK="$REPO/data/synthetic/SYN-v1-specs/plan/test-mp3d@0-c25aaa7e-00.jsonl"
closed_loop replay-smoke REPLAY=1 LIMIT=3 CHUNKS="$SMOKE_CHUNK"
if [[ "$(results replay-smoke)" -eq 0 ]]; then
  note "smoke test produced no episodes: stopping. See data/streamvln/closed_loop/replay-smoke.log and replay-smoke/isaac.log"
  exit 1
fi

closed_loop run2 ADAPTER="$REPO/data/streamvln/runs/run2-syn-v1" LIMIT=10
closed_loop base LIMIT=10
closed_loop replay REPLAY=1 LIMIT=10
closed_loop run1 ADAPTER="$REPO/data/streamvln/runs/run1-syn-v1" VISION=siglip LIMIT=10
dirs=()
for n in replay base run1 run2; do [[ "$(results $n)" -gt 0 ]] && dirs+=("$CL/$n"); done
if [[ ${#dirs[@]} -gt 0 ]]; then
  python3 "$REPO/training/streamvln/closed_loop_summary.py" "${dirs[@]}" > "$CL/comparison.md" \
    && note "comparison -> data/streamvln/closed_loop/comparison.md"
fi

note "resuming overnight.sh (open-loop learning curves)"
setsid nohup "$REPO/training/streamvln/overnight.sh" >> "$REPO/data/streamvln/overnight.log" 2>&1 < /dev/null &
note "done"
