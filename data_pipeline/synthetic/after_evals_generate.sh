#!/usr/bin/env bash
# Generate a planned synthetic set (default SYN-v2; OUT=.../SYN-v3 CONV=.../SYN-v3 for another) once the GPU is
# free, then convert it for StreamVLN.
#
#   setsid nohup data_pipeline/synthetic/after_evals_generate.sh > data/synthetic/SYN-v2.queue.log 2>&1 &
#
# 1. waits until the GPU has been free for FREE_MIN (10) minutes in a row: no evaluation queue, no training /
#    evaluation / closed-loop process, and no other program on the GPU (nvidia-smi compute apps)
# 2. generates the planned data/synthetic/SYN-v2 (plan it first: generate.py plan --set v2), 2 workers,
#    resumable; pause any time with  make synth-pause SYNTH_OUT=data/synthetic/SYN-v2
# 3. converts it: data/streamvln/SYN-v2/{train,test}/{multistep,multistep_named} + heldout_pairs/ambiguity_pairs
# Progress lines go to data/streamvln/OVERNIGHT_STATUS.md. Don't edit while it runs.
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO"
OUT="${OUT:-$REPO/data/synthetic/SYN-v2}"
CONV="${CONV:-$REPO/data/streamvln/SYN-v2}"
SYNTH_PY="${SYNTH_PY:-$HOME/miniconda3/envs/env_isaaclab/bin/python}"
STATUS="$REPO/data/streamvln/OVERNIGHT_STATUS.md"
TAG="$(basename "$OUT")"
note() { echo "- $(date '+%a %H:%M') [$TAG] $*" | tee -a "$STATUS"; }
gpu_busy() {   # our queues, or any other program on the GPU (other projects' training / data collection)
  pgrep -f "bash [^ ]*overnight(_closed_loop)?[.]sh" > /dev/null ||
    pgrep -f '^[^ ]*python[0-9.]* [^ ]*(train_lora|eval_openloop|policy_server|closed_loop|run_batch)[.]py' > /dev/null ||
    [[ -n "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2> /dev/null)" ]]
}
FREE_MIN="${FREE_MIN:-10}"                # the GPU must stay free this long (multi-chunk jobs pause between chunks)

[[ -f "$OUT/plan/order.txt" ]] || { note "no plan in $OUT: run generate.py plan first"; exit 1; }
note "queue started (pid $$); waiting until the GPU has been free for $FREE_MIN min"
free=0
while (( free < FREE_MIN )); do
  if gpu_busy; then free=0; else free=$((free + 1)); fi
  sleep 60
done

note "generation started: $(grep -c . "$OUT/manifest.jsonl") episodes planned, 2 workers. Pause: make synth-pause SYNTH_OUT=$OUT"
t0=$SECONDS
INHIBIT=(systemd-inhibit --what=sleep:idle --why="synthetic data generation ($TAG)")
"${INHIBIT[@]}" true 2> /dev/null || INHIBIT=()   # polkit can refuse it (then rely on the desktop's no-suspend setting)
"${INHIBIT[@]}" "$SYNTH_PY" "$REPO/data_pipeline/synthetic/generate.py" run --out "$OUT" --workers 2 >> "$OUT/run.log" 2>&1
[[ -f "$OUT/summary.json" ]] || { note "generation did not run, see $OUT/run.log"; exit 1; }
done_n=$(python3 -c "import json,sys; print(json.load(open('$OUT/summary.json'))['done'])" 2> /dev/null || echo "?")
if [[ -f "$OUT/PAUSE" ]]; then
  note "generation paused after $(( (SECONDS - t0) / 60 )) min, $done_n episodes done. Resume: make synth-run SYNTH_OUT=$OUT"
  exit 0
fi
note "generation finished in $(( (SECONDS - t0) / 60 )) min: $done_n episodes ($OUT/README.md)"

"$SYNTH_PY" "$REPO/data_pipeline/synthetic/to_streamvln.py" "$OUT" "$CONV" --workers 8 >> "$OUT/convert.log" 2>&1 \
  && note "converted -> $CONV (see its README.md / stats.json)" \
  || note "conversion FAILED, see $OUT/convert.log"
