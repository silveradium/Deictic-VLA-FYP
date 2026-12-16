#!/usr/bin/env bash
# Injection study with StreamVLN on SYN-v1 + S1-R1 (docs/injection_study.md), on aberdeen, inside tmux.
# Every step skips what is done and training resumes from its last checkpoint, so run the same command again
# after an interruption.
#
#   training/jobs/injection_streamvln.sh smoke    5 steps of `raw`, then a 2-episode evaluation
#   training/jobs/injection_streamvln.sh train    every method -> $ROOT/runs/$PREFIX-<method>-s<seed>-lora
#   training/jobs/injection_streamvln.sh eval     base and adapters, on their own input and gesture removed
#   training/jobs/injection_streamvln.sh report   $ROOT/runs/$PREFIX-report/report.md
#
# Before: python -s -m data_pipeline.injection.streamvln_sets (env deictic_export), then
#         python training/streamvln/mask_study.py (env navila-train)
#
# Environment: METHODS, SEEDS (0), PREFIX (sinj), GPU (one card by its nvidia-smi index; required for smoke,
# train and eval), REAL_REPEAT (5: S1-R1's 190 episodes x 5 are ~16% of the mix), LORA_R (64),
# MEM_GB (cap on this process's GPU memory, to stay out of other people's way on a shared card; 0 = none).
# ROUND=2: every synthetic set and S1-R1 + S2-R2 + S3-R2 (streamvln_sets --round 2), PREFIX sinj2, REAL_REPEAT 2
# (604 real train episodes x 2 are ~14% of the mix).
set -euo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
ROOT=${ROOT:-$(dirname "$REPO")}
METHODS=${METHODS:-raw text_oracle give_ray eye_tip_2d highlight text_est}
SEEDS=${SEEDS:-0}
STEP=${1:-}
SYN=train/core,train/long_horizon,train/no_pointing,train/ambiguity
TESTS=test/core,test/long_horizon,test/no_pointing,test/ambiguity,test/ambiguity_pairs,test/S1-R1
if [ "${ROUND:-1}" = 2 ]; then
    INJ=${INJ:-$REPO/data/streamvln/inj2} PREFIX=${PREFIX:-sinj2} REAL_REPEAT=${REAL_REPEAT:-2} REAL_SETS="S1-R1 S2-R2 S3-R2"
    TITLE="SYN-v1/v2/v3 + S1-R1, S2-R2, S3-R2"
    SYN+=,train/multistep_v2,train/multistep_named_v2,train/core_v3,train/recovery_v3
    TESTS+=,test/S2-R2,test/S3-R2,test/multistep_v2,test/multistep_named_v2,test/recovery_v3
fi
INJ=${INJ:-$REPO/data/streamvln/inj}
PREFIX=${PREFIX:-sinj}
REAL_REPEAT=${REAL_REPEAT:-5}
REAL_SETS=${REAL_SETS:-S1-R1}
TITLE=${TITLE:-SYN-v1 + S1-R1}
export STREAMVLN_DIR=${STREAMVLN_DIR:-$ROOT/StreamVLN}
# StreamVLN's trainer picks the tokenizer by "qwen" in the model path: our copy under its original name
qwen=$ROOT/models/StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world
[ -e "$qwen" ] || ln -s StreamVLN-7B-realworld "$qwen"
export MODEL=${MODEL:-$qwen}
export SIGLIP_DIR=${SIGLIP_DIR:-$ROOT/models/siglip-so400m-patch14-384}
export PY=${PY:-$ROOT/miniforge3/envs/streamvln-train/bin/python}
export HF_HUB_OFFLINE=1 PYTHONNOUSERSITE=1 CUDA_DEVICE_ORDER=PCI_BUS_ID MEM_GB=${MEM_GB:-0}

need_gpu() {
    [ -n "${GPU:-}" ] || { echo "set GPU=<nvidia-smi index>"; nvidia-smi --query-gpu=index,memory.free,utilization.gpu --format=csv; exit 1; }
    export CUDA_VISIBLE_DEVICES=$GPU
}
folders() {  # the same mix for every method
    local f=$SYN i r
    for ((i = 0; i < REAL_REPEAT; i++)); do for r in $REAL_SETS; do f+=,train/$r; done; done
    echo "$f"
}
finished() { [ -f "$1/adapter_config.json" ] && [ -f "$1/non_lora_trainables.bin" ]; }
train_one() {  # method seed out
    SEED=$2 DATA=$INJ/$1 FOLDERS=$(folders) OUT=$3 TRAINER=train_study.py GPUS=1 ACCUM=${ACCUM:-8} PRECISION=fp16 ATTN=sdpa \
        LORA_R=${LORA_R:-64} SAVE_LIMIT=${SAVE_LIMIT:-2} bash "$REPO/training/streamvln/run_lora.sh"
}
evaluate() {  # name set [args]
    local name=$1 set=$2; shift 2
    if [ -f "$ROOT/runs/$PREFIX-eval/$name/summary.json" ]; then echo "[injection] $name: evaluated already"; return; fi
    "$PY" "$REPO/training/streamvln/eval_study.py" --name "$name" --model "$MODEL" --data "$INJ/$set" --subsets "$TESTS" \
        --out "$ROOT/runs/$PREFIX-eval" --precision fp16 --attn sdpa "$@"
}

case "$STEP" in
smoke)
    need_gpu
    out=$ROOT/runs/$PREFIX-smoke-lora
    MAX_STEPS=5 SAVE_STEPS=5 RETRIES=0 train_one raw 0 "$out"
    PREFIX=$PREFIX-smoke; rm -rf "$ROOT/runs/$PREFIX-eval/smoke"
    evaluate smoke raw --adapter "$out" --limit 2 ;;
train)
    need_gpu
    for s in $SEEDS; do for m in $METHODS; do
        out=$ROOT/runs/$PREFIX-$m-s$s-lora
        if finished "$out"; then echo "[injection] $m seed $s: trained already"; continue; fi
        echo "[injection] $m seed $s -> $out"
        train_one "$m" "$s" "$out"
    done; done ;;
eval)
    need_gpu
    [ -f "$INJ/nogesture/mask_report.json" ] || { echo "run training/streamvln/mask_study.py first"; exit 1; }
    evaluate base-nogesture nogesture
    for m in $METHODS; do
        evaluate "base-$m" "$m"
        for s in $SEEDS; do
            out=$ROOT/runs/$PREFIX-$m-s$s-lora
            finished "$out" || { echo "[injection] $m seed $s: not trained, skipped"; continue; }
            evaluate "$m-s$s" "$m" --adapter "$out"
            evaluate "$m-s$s-nogesture" nogesture --adapter "$out"
        done
    done ;;
report)
    "$PY" "$REPO/training/streamvln/report_study.py" --eval "$ROOT/runs/$PREFIX-eval" --out "$ROOT/runs/$PREFIX-report" \
        --methods "$METHODS" --title "$TITLE" ;;
*)
    sed -n '2,20p' "$0"; exit 1 ;;
esac
