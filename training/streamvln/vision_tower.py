"""Put StreamVLN's own vision-tower weights back when only LoRA is trained.

StreamVLN fine-tuned its SigLIP encoder (mm_tunable_parts includes mm_vision_tower, lr 5e-6): its checkpoint's
tower differs from google/siglip-so400m-patch14-384 by 2.6% (relative L2 over the whole tower, up to 11% in
single layers). But a LoRA run sets mm_tunable_parts=mm_lora_layer, which makes LLaVA build the tower
config-only, drop the checkpoint's 421 tower weights ("Some weights of the model checkpoint ... were not
used") and later load the plain hub SigLIP in SigLipVisionTower.load_model. So the LLM and projector would
see features from a different encoder than the one they were trained with.

patch_load_model(ckpt) wraps load_model so that, right after the hub SigLIP is loaded, the checkpoint's
tower weights are copied in (all 421 must match, or it raises). Used by train_lora.py and eval_openloop.py.

STREAMVLN_VISION=siglip turns it off (that reproduces run1-syn-v1, which was trained before this fix).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

PREFIX = "model.vision_tower.vision_tower."


def mode() -> str:
    m = os.environ.get("STREAMVLN_VISION", "checkpoint")
    if m not in ("checkpoint", "siglip"):
        raise ValueError(f"STREAMVLN_VISION must be checkpoint or siglip, not {m!r}")
    return m


def checkpoint_state(ckpt_dir: str | Path) -> dict:
    """The tower's weights from a (sharded or single-file) safetensors checkpoint, keys as in SigLipVisionModel."""
    from safetensors import safe_open
    ckpt_dir = Path(ckpt_dir)
    index = ckpt_dir / "model.safetensors.index.json"
    if index.exists():
        shards = sorted({v for k, v in json.loads(index.read_text())["weight_map"].items() if k.startswith(PREFIX)})
    else:
        shards = ["model.safetensors"]
    state = {}
    for shard in shards:
        with safe_open(str(ckpt_dir / shard), "pt") as f:
            for k in f.keys():
                if k.startswith(PREFIX):
                    state[k[len(PREFIX):]] = f.get_tensor(k)
    if not state:
        raise RuntimeError(f"no {PREFIX}* weights in {ckpt_dir}")
    return state


def patch_load_model(ckpt_dir: str | Path) -> None:
    from llava.model.multimodal_encoder.siglip_encoder import SigLipVisionTower
    if getattr(SigLipVisionTower.load_model, "_streamvln_ckpt", None):
        return
    orig = SigLipVisionTower.load_model
    ckpt_dir = Path(ckpt_dir).resolve()

    def load_model(self, device_map=None):
        if self.is_loaded:
            return orig(self, device_map=device_map)
        if os.environ.get("SIGLIP_DIR"):  # a local copy instead of the hub (its weights are replaced below)
            self.vision_tower_name = os.environ["SIGLIP_DIR"]
        orig(self, device_map=device_map)
        state = checkpoint_state(ckpt_dir)
        missing, unexpected = self.vision_tower.load_state_dict(state, strict=False)
        if missing or unexpected:
            raise RuntimeError(f"vision tower mismatch: missing {missing[:5]} unexpected {unexpected[:5]}")
        print(f"[vision_tower] loaded StreamVLN's fine-tuned tower ({len(state)} tensors) from {ckpt_dir}", flush=True)

    load_model._streamvln_ckpt = str(ckpt_dir)
    SigLipVisionTower.load_model = load_model
