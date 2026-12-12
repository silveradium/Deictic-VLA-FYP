#!/usr/bin/env bash
# Overnight queue on the workstation (4080 SUPER): evaluate run 1, train run 2, evaluate run 2.
#
#   setsid nohup training/streamvln/overnight.sh > data/streamvln/overnight.log 2>&1 &
#
#   progress:  cat data/streamvln/OVERNIGHT_STATUS.md     (one line per step)
#   live log:  tail -f data/streamvln/overnight.log
#   stop:      touch data/streamvln/OVERNIGHT_STOP        (stops before the next step; the current one finishes)
#   kill now:  pkill -f "overnight[.]sh"; pkill -f "train_lora[.]py"; pkill -f "eval_openloop[.]py"
#
# Restartable: an evaluation whose summary.json exists is skipped, and so is run 2 once its final adapter is
# saved (an interrupted run 2 resumes from its last checkpoint). Don't edit this file while it runs (bash
# reads it as it goes); copy it instead.
#
# Why run 2: run1-syn-v1 was trained with the plain hub SigLIP vision tower instead of StreamVLN's fine-tuned
# one (see vision_tower.py). Run 2 is the same recipe with StreamVLN's tower. Run 1 is evaluated with the
# tower it was trained with (--vision siglip); the base model both ways, so run 1's gain over its own
# starting point and run 2's gain over the true base are both visible.
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO"
PY="${PY:-$HOME/miniconda3/envs/streamvln/bin/python}"
RUNS="$REPO/data/streamvln/runs"
EVAL="$REPO/data/streamvln/eval"
RUN1="$RUNS/run1-syn-v1"
RUN2="$RUNS/run2-syn-v1"
STATUS="$REPO/data/streamvln/OVERNIGHT_STATUS.md"
STOP="$REPO/data/streamvln/OVERNIGHT_STOP"
export PYTHONNOUSERSITE=1 TOKENIZERS_PARALLELISM=false
mkdir -p "$EVAL"

note() { echo "- $(date '+%a %H:%M') $*" | tee -a "$STATUS"; }
check_stop() { if [[ -f "$STOP" ]]; then note "stopped: $STOP exists (delete it and rerun to continue)"; exit 0; fi; }
wait_for_training() {   # anchored on the python binary: shells whose text mentions the script don't count
  while pgrep -f '^[^ ]*python[0-9.]* [^ ]*train_lora[.]py' > /dev/null; do sleep 60; done
}
final_adapter() {   # the final save if it exists, else the newest checkpoint, else empty
  local run="$1"
  if [[ -f "$run/adapter_config.json" ]]; then echo "$run"; return; fi
  ls -d "$run"/checkpoint-* 2> /dev/null | sort -t- -k2 -n | tail -1
}
evaluate() {        # evaluate NAME VISION [ADAPTER]
  local name="$1" vision="$2" adapter="${3:-}"
  check_stop
  if [[ -f "$EVAL/$name/summary.json" ]]; then note "eval $name: already done, skipped"; return; fi
  if [[ -n "$adapter" && ! -f "$adapter/adapter_config.json" ]]; then note "eval $name: no adapter at $adapter, skipped"; return; fi
  mkdir -p "$EVAL/$name"
  local t0=$SECONDS args=(--name "$name" --vision "$vision")
  [[ -n "$adapter" ]] && args+=(--adapter "$adapter")
  note "eval $name (vision $vision${adapter:+, adapter ${adapter#$REPO/}}): started"
  "$PY" "$REPO/training/streamvln/eval_openloop.py" "${args[@]}" > "$EVAL/$name/eval.log" 2>&1
  local rc=$?
  if [[ $rc -eq 0 ]]; then
    note "eval $name: done in $(( (SECONDS - t0) / 60 )) min -> data/streamvln/eval/$name/summary.md"
  else
    note "eval $name: FAILED (exit $rc) after $(( (SECONDS - t0) / 60 )) min, see data/streamvln/eval/$name/eval.log"
  fi
}
compare() {         # compare OUTFILE COLS RUN...
  local out="$1" cols="$2"; shift 2
  local dirs=()
  for r in "$@"; do [[ -f "$EVAL/$r/summary.json" ]] && dirs+=("$EVAL/$r"); done
  if [[ ${#dirs[@]} -lt 2 ]]; then note "compare $(basename "$out"): fewer than 2 finished evals, skipped"; return; fi
  "$PY" "$REPO/training/streamvln/eval_openloop.py" --compare "${dirs[@]}" --cols "$cols" > "$out" 2>> "$EVAL/compare.err" \
    && note "compare -> ${out#$REPO/}" || note "compare $(basename "$out"): FAILED, see data/streamvln/eval/compare.err"
}

echo "# Overnight queue ($(date '+%Y-%m-%d'))" >> "$STATUS"
echo "" >> "$STATUS"
note "queue started (pid $$); waiting for run 1 to finish"
wait_for_training
A1="$(final_adapter "$RUN1")"
note "run 1 finished; evaluating adapter ${A1#$REPO/}"

# 1. Run 1 against the base model (the headline numbers for tonight).
evaluate run1-final siglip "$A1"
evaluate base checkpoint
evaluate base-siglip siglip
compare "$EVAL/run1_vs_base.md" first_action_acc,first_wrong_way,action_acc,stop_recall base base-siglip run1-final

# 2. Run 2: same recipe, StreamVLN's own vision tower.
check_stop
if [[ -f "$RUN2/adapter_config.json" ]]; then
  note "run 2: already trained, skipped"
else
  note "run 2: training started (about 2 h 15 min) -> data/streamvln/runs/run2-syn-v1/train.log"
  t0=$SECONDS
  STREAMVLN_VISION=checkpoint PRECISION=bf16 ATTN=flash_attention_2 OUT="$RUN2" \
    "$REPO/training/streamvln/run_lora.sh" > "$RUNS/run2-syn-v1.launch.log" 2>&1
  rc=$?
  [[ $rc -eq 0 ]] && note "run 2: done in $(( (SECONDS - t0) / 60 )) min" \
                  || note "run 2: FAILED (exit $rc), see data/streamvln/runs/run2-syn-v1/train.log"
fi

# 3. Run 2 evaluation, then the learning curves (intermediate checkpoints) of both runs.
later_evals() {
  evaluate run2-final checkpoint "$(final_adapter "$RUN2")"
  compare "$EVAL/headline.md" first_action_acc,first_wrong_way,action_acc,stop_recall base base-siglip run1-final run2-final
  for step in 600 400 200; do
    evaluate "run2-ckpt$step" checkpoint "$RUN2/checkpoint-$step"
  done
  for step in 600 400 200; do
    evaluate "run1-ckpt$step" siglip "$RUN1/checkpoint-$step"
  done
  compare "$EVAL/curve_run2.md" first_action_acc,action_acc base run2-ckpt200 run2-ckpt400 run2-ckpt600 run2-final
  compare "$EVAL/curve_run1.md" first_action_acc,action_acc base-siglip run1-ckpt200 run1-ckpt400 run1-ckpt600 run1-final
}
later_evals

# 4. Second pass: anything that failed above runs again (finished ones are skipped). If eval_openloop.py had a
#    bug and was fixed while run 2 trained, this picks the fix up.
note "second pass over all evaluations (finished ones are skipped)"
evaluate run1-final siglip "$A1"
evaluate base checkpoint
evaluate base-siglip siglip
compare "$EVAL/run1_vs_base.md" first_action_acc,first_wrong_way,action_acc,stop_recall base base-siglip run1-final
later_evals
note "queue finished. Start with data/streamvln/eval/headline.md"
