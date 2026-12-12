#!/usr/bin/env bash
# One-time setup on aberdeen (ENTC) for StreamVLN LoRA training. No root, conda or Docker there, so
# everything goes in user space (same approach as the NaVILA setup on data/deictic-finetune):
#
#   $ROOT/miniforge3/                     conda (reused if the NaVILA setup already installed it)
#   env streamvln-train                   Python 3.9, torch 2.1.2 (CUDA 12.1), StreamVLN's requirements at the
#                                         workstation's versions. No Habitat, no flash-attn: training needs
#                                         neither, and aberdeen's Turing GPUs can't run FlashAttention 2.
#   $REPO/third_party/StreamVLN           upstream clone at e48f6ff (never edited: our patches live in
#                                         training/streamvln/train_lora.py)
#     checkpoints/StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world    ~15 GB, Hugging Face
#   Hugging Face cache                    google/siglip-so400m-patch14-384 (vision tower), ~3.5 GB
#   $REPO/data/streamvln/SYN-v1           our converted data, from one of:
#                                           DRIVE_URL=<Google Drive share link of SYN-v1-streamvln.tar>
#                                           DATA_TAR=<path of the tar copied here>
#
#   ROOT=$HOME DRIVE_URL='https://drive.google.com/file/d/.../view?usp=sharing' training/streamvln/aberdeen_setup.sh
#
# If the StreamVLN real-world checkpoint is already on aberdeen, add EXISTING_CKPT=<its folder> to link it
# instead of downloading 15 GB.
#
# Safe to re-run: finished steps are skipped, an interrupted download resumes. ~35 GB, 20-40 min. Then:
#   SMOKE=1 training/streamvln/aberdeen_lora.sh      20 steps on both 24 GB GPUs (~5 min)
#   training/streamvln/aberdeen_lora.sh              the full run
set -euo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
ROOT=${ROOT:-$(dirname "$REPO")}
ENV_NAME=${ENV_NAME:-streamvln-train}
STREAMVLN=${STREAMVLN_DIR:-$REPO/third_party/StreamVLN}
STREAMVLN_COMMIT=e48f6ff
CKPT_REPO=mengwei0427/StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world
VISION=google/siglip-so400m-patch14-384
DATA_DIR=$REPO/data/streamvln
export PYTHONNOUSERSITE=1

step() { printf '\n=== %s\n' "$*"; }

step "1/7 conda (Miniforge) in $ROOT/miniforge3"
if [ ! -x "$ROOT/miniforge3/bin/conda" ]; then
    installer=$ROOT/Miniforge3-Linux-x86_64.sh
    curl -fL -o "$installer" https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh
    bash "$installer" -b -p "$ROOT/miniforge3"
fi
# shellcheck disable=SC1091
source "$ROOT/miniforge3/etc/profile.d/conda.sh"

step "2/7 env $ENV_NAME: Python 3.9 + CUDA 12.1 runtime (bitsandbytes looks for libcudart in the env)"
conda env list | awk '{print $1}' | grep -qx "$ENV_NAME" || conda create -y -n "$ENV_NAME" python=3.9 pip
conda activate "$ENV_NAME"
[ -e "$CONDA_PREFIX/lib/libcudart.so" ] || conda install -y -c nvidia/label/cuda-12.1.1 cuda-toolkit
PY=$CONDA_PREFIX/bin/python

step "3/7 StreamVLN code ($STREAMVLN_COMMIT)"
if [ ! -d "$STREAMVLN/.git" ]; then
    git clone https://github.com/InternRobotics/StreamVLN.git "$STREAMVLN"
fi
git -C "$STREAMVLN" checkout -q "$STREAMVLN_COMMIT"
grep -qx 'checkpoints/' "$STREAMVLN/.git/info/exclude" 2>/dev/null || printf 'checkpoints/\ndata\n' >> "$STREAMVLN/.git/info/exclude"

step "4/7 packages: torch 2.1.2 + StreamVLN's requirements (same exclusions as the workstation's eval/streamvln/setup_env.sh)"
if ! "$PY" -c "import torch, transformers, peft, bitsandbytes, gdown" 2>/dev/null; then
    REQS=$(mktemp)
    # training-only extras we don't use (deepspeed: ZeRO off, wandb: report_to none), video decoding we don't
    # use (av), packages that fail to build (wavedrom, torch-scatter), torch and its CUDA wheels (installed here)
    grep -vE '^(torch-scatter|nvidia-|deepspeed|wandb|sentry-sdk|torch==|torchvision==|triton==|av==|wavedrom==)' \
        "$STREAMVLN/requirements.txt" > "$REQS"
    "$PY" -m pip install torch==2.1.2 torchvision==0.16.2 --index-url https://download.pytorch.org/whl/cu121
    "$PY" -m pip install -r "$REQS" torch==2.1.2 torchvision==0.16.2 protobuf==3.20.3 gdown \
        --extra-index-url https://download.pytorch.org/whl/cu121
    rm -f "$REQS"
fi

step "5/7 models: $CKPT_REPO (~15 GB) and $VISION"
CKPT=$STREAMVLN/checkpoints/${CKPT_REPO#*/}
if [ -n "${EXISTING_CKPT:-}" ] && [ ! -e "$CKPT" ]; then    # a copy already on the machine: link it, no download
    [ -f "$EXISTING_CKPT/model-00004-of-00004.safetensors" ] || { echo "no model-00004-of-00004.safetensors in $EXISTING_CKPT" >&2; exit 1; }
    mkdir -p "$(dirname "$CKPT")"
    ln -s "$(realpath "$EXISTING_CKPT")" "$CKPT"
    echo "linked $EXISTING_CKPT"
fi
if [ ! -f "$CKPT/model-00004-of-00004.safetensors" ]; then
    "$PY" -c "import sys; from huggingface_hub import snapshot_download as d; d(sys.argv[1], local_dir=sys.argv[2])" \
        "$CKPT_REPO" "$CKPT"
fi
"$PY" -c "import sys; from huggingface_hub import snapshot_download as d; d(sys.argv[1])" "$VISION" >/dev/null

step "6/7 data -> $DATA_DIR/SYN-v1"
if [ -f "$DATA_DIR/SYN-v1/train/core/annotations.json" ]; then
    echo "already there"
else
    mkdir -p "$DATA_DIR"
    if [ -z "${DATA_TAR:-}" ] && [ -n "${DRIVE_URL:-}" ]; then
        DATA_TAR=$ROOT/SYN-v1-streamvln.tar
        [ -f "$DATA_TAR" ] || "$PY" -m gdown --fuzzy "$DRIVE_URL" -O "$DATA_TAR"
    fi
    if [ -n "${DATA_TAR:-}" ]; then
        tar -xf "$DATA_TAR" -C "$DATA_DIR"
        echo "extracted $(find "$DATA_DIR/SYN-v1" -name '*.jpg' | wc -l) frames (expect 113842)"
    else
        echo "skipped: set DRIVE_URL=<share link> or DATA_TAR=<path> and re-run"
    fi
fi

step "7/7 GPUs, 4-bit and the StreamVLN trainer import"
"$PY" - "$STREAMVLN" <<'EOF'
import sys, torch
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/streamvln"]
import bitsandbytes.nn as bnb
print("torch", torch.__version__, "CUDA", torch.version.cuda, "| bitsandbytes 4-bit:", hasattr(bnb, "Linear4bit"))
for i in range(torch.cuda.device_count()):
    p = torch.cuda.get_device_properties(i)
    print(f"  GPU {i}: {p.name}, {p.total_memory / 2**30:.0f} GB, compute capability {p.major}.{p.minor}")
x = torch.randn(64, 64, device="cuda", dtype=torch.float16)
print("fp16 matmul on GPU:", tuple((x @ x).shape))
from streamvln import streamvln_train  # noqa: F401  (fails here if a package is missing)
print("StreamVLN trainer imports fine")
EOF

echo
echo "Setup done. Next:"
echo "  SMOKE=1 training/streamvln/aberdeen_lora.sh     20 steps on the two 24 GB GPUs (~5 min)"
echo "  training/streamvln/aberdeen_lora.sh             full run (1 epoch)"
