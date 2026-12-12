#!/usr/bin/env bash
# StreamVLN + Habitat 0.2.4 conda env for eval/streamvln (`make streamvln-setup`).
#
# What it sets up (each step is skipped when already done):
#   third_party/StreamVLN   upstream clone, pinned (not a fork: nothing in it is edited)
#   conda env streamvln     Python 3.9, habitat-sim 0.2.4 (headless), habitat-lab/baselines 0.2.4,
#                           torch 2.1.2 cu121, StreamVLN's requirements, flash-attn 2.5.8
#   checkpoint              StreamVLN real-world checkpoint (~16 GB) in third_party/StreamVLN/checkpoints
#   data/habitat            free MP3D example scene + VLN-CE R2R v1 episodes, *_17DRP splits
#
# Differences from StreamVLN's README install, all found the hard way:
#   - pip is installed into the env first: the conda-forge python has none, and the system pip
#     would silently install into ~/.local instead (PYTHONNOUSERSITE=1 guards against that too)
#   - left out of requirements.txt: training-only packages (torch-scatter, deepspeed, wandb),
#     av (builds against the system FFmpeg and fails; only training video decoding uses it, and
#     llava imports it optionally) and wavedrom (setup.py breaks with the latest setuptools_scm)
#   - protobuf 3.20.3, not 6.x: habitat-baselines' TensorBoard protos fail to load with 6.x
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
STREAMVLN="${STREAMVLN_DIR:-$REPO/third_party/StreamVLN}"
STREAMVLN_COMMIT=e48f6ff
ENV_NAME="${STREAMVLN_ENV:-streamvln}"
CKPT_REPO=mengwei0427/StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world
DATA="$REPO/data/habitat"
export PYTHONNOUSERSITE=1

# --- code ---------------------------------------------------------------------
if [ ! -d "$STREAMVLN/.git" ]; then
    git clone https://github.com/InternRobotics/StreamVLN.git "$STREAMVLN"
    git -C "$STREAMVLN" checkout -q "$STREAMVLN_COMMIT"
fi
grep -qx 'checkpoints/' "$STREAMVLN/.git/info/exclude" || printf 'checkpoints/\ndata\nresults/\n' >> "$STREAMVLN/.git/info/exclude"
ln -sfn "$DATA" "$STREAMVLN/data"

# --- conda env ----------------------------------------------------------------
CONDA_BASE="$(conda info --base)"
# shellcheck disable=SC1091
source "$CONDA_BASE/etc/profile.d/conda.sh"
if ! conda env list | grep -q "^$ENV_NAME "; then
    conda create -y -n "$ENV_NAME" python=3.9 habitat-sim=0.2.4 withbullet headless pip \
        -c conda-forge -c aihabitat
fi
PY="$CONDA_BASE/envs/$ENV_NAME/bin/python"
[ -x "$CONDA_BASE/envs/$ENV_NAME/bin/pip" ] || conda install -y -n "$ENV_NAME" pip -c conda-forge

if ! "$PY" -c "import habitat, flash_attn, transformers" 2>/dev/null; then
    REQS="$(mktemp)"
    grep -vE '^(torch-scatter|nvidia-|deepspeed|wandb|sentry-sdk|torch==|torchvision==|triton==|av==|wavedrom==)' \
        "$STREAMVLN/requirements.txt" > "$REQS"
    "$PY" -m pip install torch==2.1.2 torchvision==0.16.2
    "$PY" -m pip install \
        "git+https://github.com/facebookresearch/habitat-lab.git@v0.2.4#subdirectory=habitat-lab" \
        "git+https://github.com/facebookresearch/habitat-lab.git@v0.2.4#subdirectory=habitat-baselines"
    "$PY" -m pip install -r "$REQS" torch==2.1.2 torchvision==0.16.2
    "$PY" -m pip install protobuf==3.20.3 \
        https://github.com/Dao-AILab/flash-attention/releases/download/v2.5.8/flash_attn-2.5.8+cu122torch2.1cxx11abiFALSE-cp39-cp39-linux_x86_64.whl
    rm -f "$REQS"
fi

# --- checkpoint ---------------------------------------------------------------
CKPT="$STREAMVLN/checkpoints/${CKPT_REPO#*/}"
if [ ! -f "$CKPT/model-00004-of-00004.safetensors" ]; then
    "$PY" -c "from huggingface_hub import snapshot_download as d; d('$CKPT_REPO', local_dir='$CKPT')"
fi

# --- Habitat data -------------------------------------------------------------
mkdir -p "$DATA/scene_datasets/mp3d" "$DATA/datasets/r2r"
if [ ! -f "$DATA/scene_datasets/mp3d/17DRP5sb8fy/17DRP5sb8fy.glb" ]; then
    tmp="$(mktemp -d)"
    curl -sSfL -o "$tmp/mp3d_example.zip" http://dl.fbaipublicfiles.com/habitat/mp3d_example.zip
    unzip -q "$tmp/mp3d_example.zip" -d "$tmp"
    mv "$tmp/17DRP5sb8fy" "$DATA/scene_datasets/mp3d/"
    rm -rf "$tmp"
fi
if [ ! -f "$DATA/datasets/r2r/val_seen/val_seen.json.gz" ]; then
    tmp="$(mktemp -d)"
    curl -sSfL -o "$tmp/r2r.zip" https://dl.fbaipublicfiles.com/habitat/data/datasets/vln/mp3d/r2r/v1/vln_r2r_mp3d_v1.zip
    unzip -q "$tmp/r2r.zip" -d "$DATA/datasets/r2r"
    rm -rf "$tmp"
fi
# splits with only the episodes in the free scene
"$PY" - "$DATA/datasets/r2r" <<'EOF'
import gzip, json, os, sys
root = sys.argv[1]
for split, new in [("val_seen", "val_seen_17DRP"), ("train", "train_17DRP")]:
    out = f"{root}/{new}/{new}.json.gz"
    if os.path.exists(out):
        continue
    d = json.load(gzip.open(f"{root}/{split}/{split}.json.gz"))
    d["episodes"] = [e for e in d["episodes"] if "17DRP5sb8fy" in e["scene_id"]]
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with gzip.open(out, "wt") as f:
        json.dump(d, f)
    print(f"{new}: {len(d['episodes'])} episodes")
EOF

echo "StreamVLN env '$ENV_NAME' ready. Try: make streamvln-habitat"
