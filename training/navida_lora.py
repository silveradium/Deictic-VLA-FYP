"""LoRA fine-tuning of NaVIDA-3B (Qwen2.5-VL) on NaVILA run 2's exact records, with NaVILA's recipe.

Same as navila_lora.py where it can be: LoRA r16 / alpha 32 / dropout 0.05 on every linear layer of the
language model (vision tower and merger frozen), base in 4-bit nf4 with fp16 compute (Turing: no bf16,
no FlashAttention), lr 1e-4, cosine, warmup 3%, no weight decay, 16 samples per step, one epoch.

The prompt is NaVIDA's own (src/eval/eval.py, act()): system "You are a helpful assistant.", up to 8
history frames picked by uniform_sample_with_ends, then the current frame, images at 308x252. DP QA
records get NaVILA's QA prompt with the same images. Only the answer tokens are trained on.

  torchrun --nproc_per_node 2 training/navida_lora.py --out ~/deictic/runs/navida-s1r1-dpqa-lora
  python training/navida_lora.py --out /tmp/x --max-steps 5           # smoke
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mix_common as mc  # noqa: E402

SYSTEM = "You are a helpful assistant."
NAV_HEAD = "Imagine you are a robot programmed for navigation tasks. You have been given a video of historical observations"
NAV_TAIL = ("'. Analyze this series of images to decide your next move, "
            "which could involve turning left or right by a specific degree or moving forward a certain distance.")
SIZE = (308, 252)
LLM_LINEAR = r".*model\.layers\.\d+\.(self_attn\.(q_proj|k_proj|v_proj|o_proj)|mlp\.(gate_proj|up_proj|down_proj))"


def load_image(f):
    from PIL import Image
    im = f if isinstance(f, Image.Image) else Image.open(f)
    return im.convert("RGB").resize(SIZE)


def user_content(kind: str, text: str, frames: list) -> list[dict]:
    """NaVIDA's user turn. frames: paths or PIL images, the last is the current observation."""
    current = frames[-1]
    history = mc.uniform_sample_with_ends(frames[:-1], 8) or [current]
    imgs = lambda fs: [{"type": "image", "image": load_image(f)} for f in fs]  # noqa: E731
    if kind == mc.NAV:
        return ([{"type": "text", "text": NAV_HEAD}] + imgs(history)
                + [{"type": "text", "text": "and an image of the current observation"}] + imgs([current])
                + [{"type": "text", "text": f". Your assigned task is: '{text}{NAV_TAIL}"}])
    head, rest = mc.QA_PROMPT.split("{history}")
    mid, tail = rest.split("{current}")
    return ([{"type": "text", "text": head}] + imgs(history) + [{"type": "text", "text": mid}] + imgs([current])
            + [{"type": "text", "text": tail.format(question=text.strip())}])


def messages(kind: str, text: str, frames: list, answer: str | None = None) -> list[dict]:
    m = [{"role": "system", "content": [{"type": "text", "text": SYSTEM}]},
         {"role": "user", "content": user_content(kind, text, frames)}]
    if answer is not None:
        m.append({"role": "assistant", "content": [{"type": "text", "text": answer}]})
    return m


def target(r: dict) -> str:
    return mc.to_navida(r["answer"]) if r["kind"] == mc.NAV else r["answer"]


class Data(torch.utils.data.Dataset):
    def __init__(self, records, processor):
        self.records, self.processor = records, processor

    def __len__(self):
        return len(self.records)

    def __getitem__(self, i):
        r = self.records[i]
        full = messages(r["kind"], r["text"], r["frames"], target(r))
        images = [c["image"] for m in full for c in m["content"] if c["type"] == "image"]
        text = self.processor.apply_chat_template(full, tokenize=False, add_generation_prompt=False)
        prompt = self.processor.apply_chat_template(full[:-1], tokenize=False, add_generation_prompt=True)
        enc = self.processor(text=[text], images=images, return_tensors="pt")
        n_prompt = self.processor(text=[prompt], images=images, return_tensors="pt")["input_ids"].shape[1]
        labels = enc["input_ids"].clone()
        labels[:, :n_prompt] = -100
        return {"input_ids": enc["input_ids"][0], "attention_mask": enc["attention_mask"][0], "labels": labels[0],
                "pixel_values": enc["pixel_values"], "image_grid_thw": enc["image_grid_thw"]}


def collate(batch, pad_id):
    from torch.nn.utils.rnn import pad_sequence
    return {
        "input_ids": pad_sequence([b["input_ids"] for b in batch], batch_first=True, padding_value=pad_id),
        "attention_mask": pad_sequence([b["attention_mask"] for b in batch], batch_first=True, padding_value=0),
        "labels": pad_sequence([b["labels"] for b in batch], batch_first=True, padding_value=-100),
        "pixel_values": torch.cat([b["pixel_values"] for b in batch]),
        "image_grid_thw": torch.cat([b["image_grid_thw"] for b in batch]),
    }


def load_model(path: str, bits: int, device_map=None):
    from transformers import BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration
    kw = {"torch_dtype": torch.float16, "attn_implementation": "sdpa"}
    if bits == 4:
        kw["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_compute_dtype=torch.float16, bnb_4bit_use_double_quant=True,
            bnb_4bit_quant_type="nf4", llm_int8_skip_modules=["visual", "lm_head"])
    if device_map is not None:
        kw["device_map"] = device_map
    return Qwen2_5_VLForConditionalGeneration.from_pretrained(path, **kw)


def main():
    repo = Path(__file__).resolve().parents[1]
    root = repo.parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=str(root / "models" / "NaVIDA-3B"))
    ap.add_argument("--mix", type=Path, default=repo / "data" / "navila_mix")
    ap.add_argument("--navila-run", type=Path, default=root / "runs" / "deictic-s1r1-dpqa-lora",
                    help="the NaVILA run whose rxr_replay_subset.json / dp_qa_subset.json are reused")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--bits", type=int, choices=(4, 16), default=4)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--lora-r", type=int, default=16)
    ap.add_argument("--lora-alpha", type=int, default=32)
    ap.add_argument("--samples-per-step", type=int, default=16)
    ap.add_argument("--max-steps", type=int, default=-1)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import AutoProcessor, Trainer, TrainingArguments

    world = int(os.environ.get("WORLD_SIZE", 1))
    local = int(os.environ.get("LOCAL_RANK", 0))
    torch.cuda.set_device(local)
    args.out.mkdir(parents=True, exist_ok=True)

    records = mc.training_records(args.mix, args.navila_run, seed=args.seed)
    processor = AutoProcessor.from_pretrained(args.model, use_fast=False)
    model = load_model(args.model, args.bits, device_map={"": local})
    model.config.use_cache = False
    if args.bits == 4:
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True,
                                                gradient_checkpointing_kwargs={"use_reentrant": False})
    else:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=args.lora_r, lora_alpha=args.lora_alpha, lora_dropout=0.05,
                                             target_modules=LLM_LINEAR, bias="none", task_type="CAUSAL_LM"))
    if local == 0:
        model.print_trainable_parameters()
        counts = {}
        for r in records:
            counts[r["source"]] = counts.get(r["source"], 0) + 1
        info = {"records": len(records), "by source": counts, "args": {k: str(v) for k, v in vars(args).items()},
                "world": world, "example target": target(records[0])}
        (args.out / "run_info.json").write_text(json.dumps(info, indent=1))
        print("[navida_lora]", json.dumps(info), flush=True)

    targs = TrainingArguments(
        output_dir=str(args.out), num_train_epochs=1, max_steps=args.max_steps,
        per_device_train_batch_size=1, gradient_accumulation_steps=max(1, args.samples_per_step // world),
        learning_rate=args.lr, weight_decay=0.0, warmup_ratio=0.03, lr_scheduler_type="cosine",
        fp16=True, logging_steps=1, save_strategy="steps", save_steps=50, save_total_limit=2,
        gradient_checkpointing=False,  # already on, through prepare_model_for_kbit_training
        ddp_find_unused_parameters=False, dataloader_num_workers=4, remove_unused_columns=False,
        report_to=[], seed=args.seed, data_seed=args.seed)
    trainer = Trainer(model=model, args=targs, train_dataset=Data(records, processor),
                      data_collator=lambda b: collate(b, processor.tokenizer.pad_token_id))
    trainer.train()
    if local == 0:
        model.save_pretrained(str(args.out))
        processor.save_pretrained(str(args.out))
        (args.out / "log_history.json").write_text(json.dumps(trainer.state.log_history, indent=1))
        print(f"[navida_lora] saved {args.out}", flush=True)


if __name__ == "__main__":
    main()
