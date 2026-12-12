"""StreamVLN in Habitat (VLN-CE R2R) on one 16 GB GPU.

Runs StreamVLN's own evaluator (third_party/StreamVLN/streamvln/streamvln_eval.py) unedited and changes
two things from outside:

- How the model is loaded. StreamVLN loads everything in bf16: 8.03 B parameters, 16.1 GB of weights,
  more than the workstation's RTX 4080 SUPER has. --quant 8bit (default) makes the language model's
  linear layers int8 (bitsandbytes LLM.int8, ~11-12 GB in use); the SigLIP vision tower, the projector,
  the embeddings and lm_head stay bf16. 4bit (NF4) is for smaller GPUs, bf16 for 24 GB cards.
- No torchrun needed: a one-process process group is set up here (the evaluator all-gathers results).

Data (gitignored, data/habitat, linked into the clone as third_party/StreamVLN/data):
  scene_datasets/mp3d/17DRP5sb8fy      Habitat's free MP3D example scene (no Matterport access needed)
  datasets/r2r/<split>/<split>.json.gz VLN-CE R2R v1 episodes. Splits filtered to that scene:
    val_seen_17DRP   6 episodes: seen building, instructions and paths the model wasn't trained on
    train_17DRP     75 episodes: in StreamVLN's training data, so a pipeline check, not a score
  With the full MP3D scenes in scene_datasets/mp3d, the standard splits (val_unseen, ...) work as is.

Sensors follow StreamVLN's config/vln_r2r.yaml: 640x480 RGB-D, 79 deg HFOV, 25 cm / 15 deg actions,
success within 3 m.

Usage (conda env streamvln; `make streamvln-habitat`):
  python eval/streamvln/habitat_eval.py --split val_seen_17DRP --save_video
Arguments not defined here go to StreamVLN's evaluator (--num_history, --num_frames, ...).

Output: data/results/streamvln/<split>/<checkpoint>-<quant>/result.json, one line per episode
(success, spl, os, ne, steps) and the averages last; videos (camera + top-down map) in vis_0/ with
--save_video. Episodes already in result.json are skipped, so a run resumes: --fresh starts over.
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
STREAMVLN = Path(os.environ.get("STREAMVLN_DIR", REPO / "third_party" / "StreamVLN")).resolve()
DEFAULT_CKPT = STREAMVLN / "checkpoints" / "StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world"
# kept in bf16 when quantizing (substring match on module names)
KEEP_BF16 = ["vision_tower", "mm_projector", "vision_resampler", "lm_head"]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def quantization_config(quant: str):
    import torch
    from transformers import BitsAndBytesConfig

    if quant == "8bit":
        return BitsAndBytesConfig(load_in_8bit=True, llm_int8_skip_modules=KEEP_BF16)
    return BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                              bnb_4bit_compute_dtype=torch.bfloat16, llm_int8_skip_modules=KEEP_BF16)


def patch_loading(ev, quant: str, attn: str):
    """Load StreamVLNForCausalLM quantized and straight onto the GPU; the evaluator's model.to() is then
    a no-op (bitsandbytes models can't be moved)."""
    cls = ev.StreamVLNForCausalLM
    original = cls.from_pretrained

    def from_pretrained(path, *args, **kwargs):
        kwargs["attn_implementation"] = attn
        if quant != "bf16":
            kwargs.update(quantization_config=quantization_config(quant), low_cpu_mem_usage=True,
                          device_map={"": int(os.environ.get("LOCAL_RANK", 0))})
        model = original(path, *args, **kwargs)
        if quant != "bf16":
            model.to = lambda *a, **k: model
        print(f"[habitat_eval] StreamVLN loaded: {quant}, {attn}, "
              f"{model.get_memory_footprint() / 2**30:.1f} GiB of weights", flush=True)
        return model

    cls.from_pretrained = from_pretrained


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--quant", choices=["8bit", "4bit", "bf16"], default="8bit")
    p.add_argument("--model_path", default=str(DEFAULT_CKPT))
    p.add_argument("--split", default="val_seen_17DRP", help="episode split under data/habitat/datasets/r2r")
    p.add_argument("--habitat_config_path", default="config/vln_r2r.yaml", help="relative to the StreamVLN clone")
    p.add_argument("--output_path", default=None)
    p.add_argument("--attn", choices=["flash_attention_2", "sdpa"], default="flash_attention_2")
    p.add_argument("--fresh", action="store_true", help="delete earlier results for this split/checkpoint first")
    args, rest = p.parse_known_args()

    model_path = Path(args.model_path).resolve()
    if not (model_path / "config.json").exists():
        sys.exit(f"no checkpoint at {model_path}")
    output = Path(args.output_path or REPO / "data" / "results" / "streamvln" / args.split
                  / f"{model_path.name.replace('StreamVLN_Video_qwen_1_5_', '')}-{args.quant}").resolve()
    if args.fresh and output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True, exist_ok=True)

    # one-process "distributed" run: the evaluator calls dist.all_gather / barrier
    os.environ.setdefault("RANK", "0")
    os.environ.setdefault("WORLD_SIZE", "1")
    os.environ.setdefault("LOCAL_RANK", "0")
    os.environ.setdefault("MASTER_ADDR", "127.0.0.1")
    os.environ.setdefault("MASTER_PORT", str(free_port()))
    os.environ.setdefault("MAGNUM_LOG", "quiet")
    os.environ.setdefault("HABITAT_SIM_LOG", "quiet")

    # StreamVLN resolves config/ and data/ against the repo root, and imports model/, utils/ and
    # habitat_extensions/ from streamvln/
    os.chdir(STREAMVLN)
    sys.path.insert(0, str(STREAMVLN / "streamvln"))
    import streamvln_eval as ev

    patch_loading(ev, args.quant, args.attn)
    sys.argv = [ev.__file__, "--model_path", str(model_path), "--eval_split", args.split,
                "--habitat_config_path", args.habitat_config_path, "--output_path", str(output), *rest]
    print(f"[habitat_eval] {args.split} -> {output}", flush=True)
    ev.eval()


if __name__ == "__main__":
    main()
