#!/usr/bin/env bash
# Overnight queue for the three-model comparison (2026-12-01), second version: StreamVLN's eval is split
# over both GPUs so neither sits idle.
#   LANE=0 (GPU 0)  after the running NaVIDA eval (pid in runs/navida_eval.pid) and StreamVLN training:
#                   StreamVLN adapter-dpqa, adapter-rxr (the long ones)
#   LANE=1 (GPU 1)  after StreamVLN training: StreamVLN base variants, then the short adapter variants
# Each eval writes predictions_<variant>.json into the same eval folder; a last pass with every
# variant (all cached, no model load) writes the report.
set -uo pipefail
ROOT=/home/agra/deictic
REPO=$ROOT/Diectic-VLA-FYP
RUNS=$ROOT/runs
ADAPTER=$RUNS/streamvln-s1r1-dpqa-lora
EVAL=$ADAPTER/eval
ALL="base,adapter,adapter-ablate,base-noperson,adapter-noperson,adapter-blind,base-dpqa,adapter-dpqa,base-rxr,adapter-rxr"
source "$ROOT/miniforge3/etc/profile.d/conda.sh"
conda activate streamvln
export CUDA_DEVICE_ORDER=PCI_BUS_ID TOKENIZERS_PARALLELISM=false PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True

until grep -q "^EXIT=" $ADAPTER/train.log 2>/dev/null; do sleep 60; done
echo "[lane$LANE] StreamVLN training: $(grep '^EXIT=' $ADAPTER/train.log) $(date)"
mkdir -p $EVAL

ev() {  # variants, console log
    python $REPO/training/eval_vla.py --family streamvln --adapter $ADAPTER --out $EVAL --variants "$1" >> "$2" 2>&1
    echo "[lane$LANE] $1 exit $? $(date)"
}

if [ "$LANE" = 0 ]; then
    export CUDA_VISIBLE_DEVICES=0
    while kill -0 "$(cat $RUNS/navida_eval.pid)" 2>/dev/null; do sleep 60; done
    echo "[lane0] NaVIDA eval finished $(date)"
    ev adapter-dpqa,adapter-rxr $RUNS/streamvln-lane0.eval.console.log
    touch $EVAL/LANE0_DONE
else
    export CUDA_VISIBLE_DEVICES=1
    ev base,base-noperson,base-dpqa,base-rxr $RUNS/streamvln-lane1.eval.console.log
    ev adapter,adapter-ablate,adapter-noperson,adapter-blind $RUNS/streamvln-lane1.eval.console.log
    until [ -f $EVAL/LANE0_DONE ]; do sleep 60; done
    ev $ALL $RUNS/streamvln-final.eval.console.log   # all cached: scoring and the report only
    echo "[lane1] ALL DONE $(date)"
fi
