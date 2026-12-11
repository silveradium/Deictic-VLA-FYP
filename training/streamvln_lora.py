"""LoRA fine-tuning of StreamVLN-7B (LLaVA-Video, Qwen2) on NaVILA run 2's exact records, NaVILA's recipe.

Recipe as navila_lora.py: LoRA r16 / alpha 32 / dropout 0.05 on every linear layer of the language
model (SigLIP and the projector frozen), base in 4-bit nf4 with fp16 compute (Turing: no bf16, no
FlashAttention, so sdpa), lr 1e-4, cosine, warmup 3%, no weight decay, 16 samples per step, one epoch.

One record = one StreamVLN turn, built the way its own VLNActionDataset builds one (and tokenized by
its preprocess_qwen, which also masks everything but the answer):
  human: "You are an autonomous navigation assistant. Your task is to <instruction> Devise an action
          sequence ... or STOP. These are your historical observations: <memory>. you can see <image>."
  gpt:   "→→→"   (← → = 15 deg, ↑ = 25 cm; our answers are whole multiples of those)
The frames before the current one become the memory, resampled to exactly num_history (8) frames as
StreamVLN's encoder expects, with a non-zero time id so the model takes them as memory; the current
frame is the image. With no earlier frames there is no memory sentence and a single image. DP QA
records get NaVILA's QA prompt with <memory> and <image> in the same places.

  CUDA_VISIBLE_DEVICES=1 python training/streamvln_lora.py --out ~/deictic/runs/streamvln-s1r1-dpqa-lora
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from pathlib import Path

import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix_common as mc  # noqa: E402

NAV_PROMPT = ("You are an autonomous navigation assistant. Your task is to <instruction>. Devise an action sequence "
              "to follow the instruction using the four actions: TURN LEFT (←) or TURN RIGHT (→) by 15 degrees, "
              "MOVE FORWARD (↑) by 25 centimeters, or STOP.")
NUM_HISTORY = 8
LLM_LINEAR = r".*model\.layers\.\d+\.(self_attn\.(q_proj|k_proj|v_proj|o_proj)|mlp\.(gate_proj|up_proj|down_proj))"


def setup_paths(streamvln: Path):
    for p in (streamvln, streamvln / "streamvln"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))


def human_text(kind: str, text: str, has_memory: bool) -> str:
    if kind == mc.NAV:
        s = NAV_PROMPT.replace("<instruction>.", text)  # as VLNActionDataset: the period goes with it
        if has_memory:
            s += " These are your historical observations: <memory>."
        return s + " you can see <image>."
    return mc.QA_PROMPT.format(history="<memory>" if has_memory else "(none)", current="<image>",
                               question=text.strip())


def target(r: dict) -> str:
    return mc.to_streamvln(r["answer"]) if r["kind"] == mc.NAV else r["answer"]


def images_and_time(frames: list, processor) -> tuple[torch.Tensor, torch.Tensor, bool]:
    """[V,3,384,384] images (memory first, current last), time ids, whether there is memory."""
    from PIL import Image

    def load(f):
        im = f if isinstance(f, Image.Image) else Image.open(f)
        return processor.preprocess(images=im.convert("RGB"), return_tensors="pt")["pixel_values"][0]

    history = mc.resample_exact(frames[:-1], NUM_HISTORY)
    imgs = [load(f) for f in history + frames[-1:]]
    has_memory = bool(history)
    time_ids = torch.tensor([NUM_HISTORY if has_memory else 0])  # non-zero start: the first 8 are memory
    return torch.stack(imgs), time_ids, has_memory


def encode(tokenizer, kind, text, has_memory, answer: str | None):
    """input_ids, labels via StreamVLN's preprocess_qwen. answer None: the prompt, ending in 'assistant\\n'."""
    from dataset.vln_action_dataset import preprocess_qwen
    src = [{"from": "human", "value": human_text(kind, text, has_memory)}, {"from": "gpt", "value": answer or ""}]
    d = preprocess_qwen([copy.deepcopy(src)], tokenizer, has_image=True)
    ids, labels = d["input_ids"][0], d["labels"][0]
    if answer is None:  # drop the empty answer's <|im_end|>\n
        ids, labels = ids[:-2], labels[:-2]
    return ids, labels


class Data(torch.utils.data.Dataset):
    def __init__(self, records, tokenizer, processor):
        self.records, self.tokenizer, self.processor = records, tokenizer, processor

    def __len__(self):
        return len(self.records)

    def __getitem__(self, i):
        r = self.records[i]
        images, time_ids, has_memory = images_and_time(r["frames"], self.processor)
        ids, labels = encode(self.tokenizer, r["kind"], r["text"], has_memory, target(r))
        return ids, labels, images, time_ids


def collate(batch, pad_id):
    from torch.nn.utils.rnn import pad_sequence
    ids, labels, images, time_ids = zip(*batch)
    assert len(batch) == 1 or len({im.shape[0] for im in images}) == 1, "batch size 1, or equal view counts"
    ids = pad_sequence(ids, batch_first=True, padding_value=pad_id)
    return {"input_ids": ids, "labels": pad_sequence(labels, batch_first=True, padding_value=-100),
            "attention_mask": ids.ne(pad_id), "images": torch.stack(images), "time_ids": list(time_ids),
            "task_type": [0] * len(batch)}


def load_model(model_path: str, siglip: str, bits: int, device):
    """StreamVLNForCausalLM in fp16 (or 4-bit nf4 language model), tokenizer and the SigLIP processor."""
    import transformers

    # torch 2.1's flash SDPA backward needs sm80+ for head dim 128 (Qwen2); Turing gets mem-efficient/math
    if torch.cuda.get_device_capability(device)[0] < 8:
        torch.backends.cuda.enable_flash_sdp(False)
    from model.stream_video_vln import StreamVLNForCausalLM

    tokenizer = transformers.AutoTokenizer.from_pretrained(model_path, model_max_length=4096, padding_side="right")
    config = transformers.AutoConfig.from_pretrained(model_path)
    config.mm_vision_tower = config.vision_tower = siglip  # the local copy, not the hub
    kw = {"torch_dtype": torch.float16, "attn_implementation": "sdpa", "config": config, "low_cpu_mem_usage": True}
    if bits == 4:
        kw["quantization_config"] = transformers.BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_compute_dtype=torch.float16, bnb_4bit_use_double_quant=True,
            bnb_4bit_quant_type="nf4", llm_int8_skip_modules=["vision_tower", "mm_projector", "lm_head"])
        kw["device_map"] = {"": device}
    model = StreamVLNForCausalLM.from_pretrained(model_path, **kw)
    if bits != 4:
        model.to(device)
    model.model.num_history = NUM_HISTORY
    vt = model.get_vision_tower()
    if not vt.is_loaded:
        vt.load_model(device_map={"": device})
    vt.to(device=device, dtype=torch.float16)
    model.get_model().mm_projector.to(device=device, dtype=torch.float16)
    model.reset(1)
    return model, tokenizer, vt.image_processor


def main():
    repo = HERE.parent
    root = repo.parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=str(root / "models" / "StreamVLN-7B-realworld"))
    ap.add_argument("--siglip", default=str(root / "models" / "siglip-so400m-patch14-384"))
    ap.add_argument("--streamvln", type=Path, default=root / "StreamVLN")
    ap.add_argument("--mix", type=Path, default=repo / "data" / "navila_mix")
    ap.add_argument("--navila-run", type=Path, default=root / "runs" / "deictic-s1r1-dpqa-lora")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--bits", type=int, choices=(4, 16), default=4)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--lora-r", type=int, default=16)
    ap.add_argument("--lora-alpha", type=int, default=32)
    ap.add_argument("--samples-per-step", type=int, default=16)
    ap.add_argument("--max-steps", type=int, default=-1)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    setup_paths(args.streamvln)

    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import Trainer, TrainingArguments

    world = int(os.environ.get("WORLD_SIZE", 1))
    local = int(os.environ.get("LOCAL_RANK", 0))
    torch.cuda.set_device(local)
    args.out.mkdir(parents=True, exist_ok=True)

    records = mc.training_records(args.mix, args.navila_run, seed=args.seed)
    model, tokenizer, processor = load_model(args.model, args.siglip, args.bits, local)
    model.config.use_cache = False
    for p in model.parameters():
        p.requires_grad_(False)
    if args.bits == 4:
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    else:
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=args.lora_r, lora_alpha=args.lora_alpha, lora_dropout=0.05,
                                             target_modules=LLM_LINEAR, bias="none", task_type="CAUSAL_LM"))
    # prepare_model_for_kbit_training casts non-quantized weights to fp32: put the frozen vision side back
    model.get_model().get_vision_tower().to(torch.float16)
    model.get_model().mm_projector.to(torch.float16)
    if local == 0:
        model.print_trainable_parameters()
        counts = {}
        for r in records:
            counts[r["source"]] = counts.get(r["source"], 0) + 1
        info = {"records": len(records), "by source": counts, "args": {k: str(v) for k, v in vars(args).items()},
                "world": world, "example target": target(records[0])}
        (args.out / "run_info.json").write_text(json.dumps(info, indent=1, ensure_ascii=False))
        print("[streamvln_lora]", json.dumps(info, ensure_ascii=False), flush=True)

    targs = TrainingArguments(
        output_dir=str(args.out), num_train_epochs=1, max_steps=args.max_steps,
        per_device_train_batch_size=1, gradient_accumulation_steps=max(1, args.samples_per_step // world),
        learning_rate=args.lr, weight_decay=0.0, warmup_ratio=0.03, lr_scheduler_type="cosine",
        fp16=True, logging_steps=1, save_strategy="steps", save_steps=50, save_total_limit=2,
        ddp_find_unused_parameters=False, dataloader_num_workers=4, remove_unused_columns=False,
        report_to=[], seed=args.seed, data_seed=args.seed)
    trainer = Trainer(model=model, args=targs, train_dataset=Data(records, tokenizer, processor),
                      data_collator=lambda b: collate(b, tokenizer.pad_token_id))
    trainer.train()
    if local == 0:
        model.save_pretrained(str(args.out))
        tokenizer.save_pretrained(str(args.out))
        (args.out / "log_history.json").write_text(json.dumps(trainer.state.log_history, indent=1))
        print(f"[streamvln_lora] saved {args.out}", flush=True)


if __name__ == "__main__":
    main()
