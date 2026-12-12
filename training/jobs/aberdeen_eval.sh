#!/usr/bin/env bash
# Base NaVILA against a LoRA adapter on the pointing episodes, on aberdeen (ENTC): step 5 of
# docs/finetune_plan.md. One model at a time in fp16 on a single 24 GB card. Run inside tmux, the
# five default variants take about an hour:
#
#   training/jobs/aberdeen_eval.sh                       the run of RUN (default deictic-s1r1)
#   ARGS="--limit 2" training/jobs/aberdeen_eval.sh      the first two episodes, to see it work
#   ARGS="--variants base,adapter" training/jobs/...     fewer variants
#
# Answers already in the run's eval/ are reused; ARGS="--force" answers again.
set -euo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
ROOT=${ROOT:-$(dirname "$REPO")}
NAVILA_DIR=${NAVILA_DIR:-$ROOT/NaVILA}
MODEL_DIR=${MODEL_DIR:-$ROOT/models/navila-llama3-8b-8f}
MIX=${MIX:-$REPO/data/navila_mix}
RUN=${RUN:-deictic-s1r1}
GPU=${GPU:-0}  # one card is enough; the training job's GPUS= takes a list, this takes one
EVAL_EXTRA=${EVAL_EXTRA:-}  # appended to every call, e.g. "--precision 4bit" when no card has ~20 GB free
                            # (injection.sh sets ARGS itself; this reaches every one of its evaluations)

# shellcheck disable=SC1091
source "$ROOT/miniforge3/etc/profile.d/conda.sh"
conda activate "${ENV_NAME:-navila-train}"
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=$GPU
export TOKENIZERS_PARALLELISM=false

# shellcheck disable=SC2086
exec python "$REPO/training/eval_navila.py" \
    --mix "$MIX" --model "$MODEL_DIR" --navila "$NAVILA_DIR" \
    --adapter "$ROOT/runs/$RUN-lora" ${ARGS:-} $EVAL_EXTRA
