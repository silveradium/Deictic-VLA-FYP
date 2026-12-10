#!/usr/bin/env bash
# StreamVLN LoRA on aberdeen: training/streamvln/run_lora.sh with aberdeen's settings.
#
#   SMOKE=1 training/streamvln/aberdeen_lora.sh     20 steps, to check the setup (~5 min)
#   training/streamvln/aberdeen_lora.sh             full run (1 epoch over SYN-v1/train)
#   nohup training/streamvln/aberdeen_lora.sh > lora.out 2>&1 &     ... and log out safely
#
# - Uses every GPU with >= 22 GB (the two Quadro RTX 6000; the 16 GB RTX 5000 is left out) unless
#   CUDA_VISIBLE_DEVICES is already set.
# - Turing: fp16 + PyTorch attention (no bf16, no FlashAttention 2).
# - ACCUM=4 on 2 GPUs keeps the effective batch at 8, as on the workstation.
# Any run_lora.sh variable can be overridden (DATA, FOLDERS, OUT, EPOCHS, LR, ...).
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ROOT=${ROOT:-$(dirname "$REPO")}

if [ -z "${CUDA_VISIBLE_DEVICES:-}" ]; then
    CUDA_VISIBLE_DEVICES=$(nvidia-smi --query-gpu=index,memory.total --format=csv,noheader,nounits \
        | awk -F', ' '$2 >= 22000 {print $1}' | paste -sd, -)
    export CUDA_VISIBLE_DEVICES
fi
n_gpus=$(awk -F, '{print NF}' <<< "$CUDA_VISIBLE_DEVICES")
echo "GPUs: $CUDA_VISIBLE_DEVICES ($n_gpus)"

export PY=${PY:-$ROOT/miniforge3/envs/streamvln-train/bin/python}
export GPUS=${GPUS:-$n_gpus}
export PRECISION=${PRECISION:-fp16} ATTN=${ATTN:-sdpa}
export ACCUM=${ACCUM:-$(( 8 / GPUS > 0 ? 8 / GPUS : 1 ))}
if [ -n "${SMOKE:-}" ]; then
    export MAX_STEPS=${MAX_STEPS:-20} SAVE_STEPS=${SAVE_STEPS:-20} OUT=${OUT:-$REPO/data/streamvln/runs/aberdeen-smoke}
fi
exec "$REPO/training/streamvln/run_lora.sh"
