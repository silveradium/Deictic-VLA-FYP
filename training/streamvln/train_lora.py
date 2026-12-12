"""LoRA fine-tuning of StreamVLN on our trajectories, without editing the StreamVLN clone.

Runs streamvln/streamvln_train.py:train() (all its arguments pass straight through) after six patches
that make 4-bit LoRA fit a 16 GB card, run on Turing GPUs (aberdeen: no bf16, no FlashAttention 2) and
keep the model StreamVLN actually trained:

  1. BitsAndBytesConfig keeps vision_tower / mm_projector / vision_resampler / lm_head out of 4-bit
     (as eval/streamvln/habitat_eval.py does; the trainer's own config quantizes everything).
  2. The model loads in the run's 16-bit dtype. The trainer passes torch_dtype=None for fp16 runs, which
     loads the unquantized embedding + lm_head (152k vocab) in fp32: +2.2 GB. It also passes
     low_cpu_mem_usage=False next to the 4-bit device_map, which transformers refuses.
  3. peft's prepare_model_for_kbit_training (0.5.0) upcasts every non-4-bit weight to fp32 (+3-4 GB:
     embedding, lm_head, vision tower). Replaced by: freeze, gradient checkpointing, input grads. The
     trainer itself still moves norms to fp32 afterwards.
  4. maybe_zero_3 (used by the final LoRA save) imports deepspeed unconditionally: replaced, so training
     needs no DeepSpeed for single-node LoRA.
  5. The loss runs lm_head on the labelled (action) tokens only instead of the whole sequence (see below).
  6. The vision tower is StreamVLN's fine-tuned one, not the plain hub SigLIP that a LoRA run otherwise
     loads (see vision_tower.py; features differ a lot: cosine ~0.5 on our frames). STREAMVLN_VISION=siglip
     turns this off, which reproduces run1-syn-v1 (trained before this fix).

Normally started by training/streamvln/run_lora.sh, which sets the arguments.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.stdout.reconfigure(line_buffering=True)   # loss lines reach train.log (through tee) as they happen
STREAMVLN = Path(os.environ.get("STREAMVLN_DIR", Path(__file__).resolve().parents[2] / "third_party" / "StreamVLN"))
os.chdir(STREAMVLN)                      # the trainer and the checkpoint paths are relative to the clone
sys.path[:0] = [str(STREAMVLN), str(STREAMVLN / "streamvln"), str(Path(__file__).resolve().parent)]

import torch          # noqa: E402
import transformers   # noqa: E402

KEEP_16BIT = ["vision_tower", "mm_projector", "vision_resampler", "lm_head"]


def _arg(name: str) -> str | None:
    for i, a in enumerate(sys.argv):
        if a == name and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return None


def _dtype_from_argv() -> torch.dtype:
    argv = " ".join(sys.argv)
    return torch.float16 if "--fp16 True" in argv else torch.bfloat16


def patch() -> None:
    dtype = _dtype_from_argv()

    # torch 2.1's flash SDPA backward needs sm80+ for Qwen2's head dim; Turing uses the mem-efficient kernel
    if torch.cuda.is_available() and torch.cuda.get_device_capability()[0] < 8:
        torch.backends.cuda.enable_flash_sdp(False)

    _BnB = transformers.BitsAndBytesConfig

    class BnBKeep16(_BnB):
        def __init__(self, *a, **kw):
            kw.setdefault("llm_int8_skip_modules", KEEP_16BIT)
            super().__init__(*a, **kw)

    transformers.BitsAndBytesConfig = BnBKeep16

    import peft

    def lean_prepare(model, use_gradient_checkpointing=True, **_):
        for p in model.parameters():
            p.requires_grad = False
        if use_gradient_checkpointing:
            model.gradient_checkpointing_enable()
            if hasattr(model, "enable_input_require_grads"):
                model.enable_input_require_grads()
        return model

    peft.prepare_model_for_kbit_training = lean_prepare

    from streamvln.model.stream_video_vln import StreamVLNForCausalLM
    orig = StreamVLNForCausalLM.from_pretrained.__func__

    def from_pretrained(cls, *a, **kw):
        if kw.get("torch_dtype") is None:
            kw["torch_dtype"] = dtype
        if "device_map" in kw:               # 4/8-bit: the trainer also passes low_cpu_mem_usage=False, which
            kw["low_cpu_mem_usage"] = True   # transformers rejects with a device_map (its 4-bit path never ran)
        if "quantization_config" in kw:      # ... and load_in_4bit/8bit next to quantization_config: refused too
            kw.pop("load_in_4bit", None)
            kw.pop("load_in_8bit", None)
        return orig(cls, *a, **kw)

    StreamVLNForCausalLM.from_pretrained = classmethod(from_pretrained)

    # 5. Loss on the labelled tokens only. Qwen2ForCausalLM.forward (transformers 4.45) runs lm_head over every
    #    position and upcasts to fp32 before the loss: a 3,000-token sample (16 frames) makes ~5 GB of logits
    #    for the ~60 action tokens that are actually trained, and ran a 16 GB card out of memory. Same loss
    #    (mean cross-entropy over labels != -100), logits returned only for those positions.
    from transformers.models.qwen2 import modeling_qwen2
    from transformers.modeling_outputs import CausalLMOutputWithPast
    qwen_forward = modeling_qwen2.Qwen2ForCausalLM.forward

    def forward(self, input_ids=None, attention_mask=None, position_ids=None, past_key_values=None,
                inputs_embeds=None, labels=None, use_cache=None, output_attentions=None,
                output_hidden_states=None, return_dict=None, cache_position=None, num_logits_to_keep=0, **kw):
        if labels is None or not self.training:
            return qwen_forward(self, input_ids=input_ids, attention_mask=attention_mask, position_ids=position_ids,
                                past_key_values=past_key_values, inputs_embeds=inputs_embeds, labels=labels,
                                use_cache=use_cache, output_attentions=output_attentions,
                                output_hidden_states=output_hidden_states, return_dict=return_dict,
                                cache_position=cache_position, num_logits_to_keep=num_logits_to_keep, **kw)
        out = self.model(input_ids=input_ids, attention_mask=attention_mask, position_ids=position_ids,
                         past_key_values=past_key_values, inputs_embeds=inputs_embeds, use_cache=use_cache,
                         output_attentions=output_attentions, output_hidden_states=output_hidden_states,
                         return_dict=True, cache_position=cache_position)
        shift_labels = labels[:, 1:].to(out[0].device)
        keep = shift_labels != -100
        logits = self.lm_head(out[0][:, :-1][keep]).float()
        loss = torch.nn.functional.cross_entropy(logits, shift_labels[keep])
        return CausalLMOutputWithPast(loss=loss, logits=logits, past_key_values=out.past_key_values,
                                      hidden_states=out.hidden_states, attentions=out.attentions)

    modeling_qwen2.Qwen2ForCausalLM.forward = forward

    # 6. StreamVLN's own vision tower.
    import vision_tower
    if vision_tower.mode() == "checkpoint":
        vision_tower.patch_load_model(_arg("--model_name_or_path"))   # relative paths: cwd is the clone
    else:
        print("[vision_tower] STREAMVLN_VISION=siglip: using the plain hub SigLIP (as run1-syn-v1)", flush=True)


def _maybe_zero_3(param, ignore_status=False, name=None):
    """streamvln_train.maybe_zero_3 without DeepSpeed (it imports deepspeed even when ZeRO-3 is off, which
    crashes the final LoRA save if deepspeed isn't installed). Only ZeRO-3 params carry ds_id."""
    if hasattr(param, "ds_id"):
        from deepspeed import zero
        with zero.GatheredParameters([param]):
            return param.data.detach().cpu().clone()
    return param.detach().cpu().clone()


if __name__ == "__main__":
    patch()
    from streamvln import streamvln_train
    streamvln_train.maybe_zero_3 = _maybe_zero_3
    streamvln_train.train()
