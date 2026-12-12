"""eval_navila.py's evaluation for NaVIDA and StreamVLN: same records, variants, ablations and scoring.

Everything but the model comes from eval_navila.py: load_records, frames_for (last-frame, noperson,
blind), score, score_dpqa, markdown. Each model's answer is turned into NaVILA's answer text first
(mix_common.navida_to_navila / streamvln_to_navila; DP QA answers are kept as they are), so the three
models are scored by one scorer. Greedy decoding, fp16, the adapter applied with peft (not merged).

  python training/eval_vla.py --family navida --adapter ~/deictic/runs/navida-s1r1-dpqa-lora
  python training/eval_vla.py --family streamvln --adapter ~/deictic/runs/streamvln-s1r1-dpqa-lora
"""

from __future__ import annotations

import argparse
import gc
import json
import sys
from pathlib import Path

import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval_navila as en  # noqa: E402
import mix_common as mc  # noqa: E402

DEFAULT_VARIANTS = ("base,adapter,adapter-ablate,base-noperson,adapter-noperson,adapter-blind,"
                    "base-dpqa,adapter-dpqa,base-rxr,adapter-rxr")
TITLE = {"navida": "NaVIDA-3B", "streamvln": "StreamVLN-7B"}


# --- the two models ----------------------------------------------------------------------------------

class NaVIDA:
    def __init__(self, model_path, adapter, device):
        import navida_lora as nl
        from transformers import AutoProcessor
        self.nl = nl
        self.processor = AutoProcessor.from_pretrained(model_path, use_fast=False)
        self.model = nl.load_model(model_path, bits=16, device_map={"": device})
        if adapter:
            from peft import PeftModel
            self.model = PeftModel.from_pretrained(self.model, str(adapter))
        self.model.eval()

    def answer(self, kind, text, frames) -> str:
        msgs = self.nl.messages(kind, text, frames)
        images = [c["image"] for m in msgs for c in m["content"] if c["type"] == "image"]
        prompt = self.processor.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        enc = self.processor(text=[prompt], images=images, return_tensors="pt").to(self.model.device)
        with torch.inference_mode():
            out = self.model.generate(**enc, do_sample=False, max_new_tokens=48)
        return self.processor.batch_decode(out[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)[0].strip()

    @staticmethod
    def to_navila(text):
        return mc.navida_to_navila(text)


class StreamVLN:
    def __init__(self, model_path, adapter, device, siglip, streamvln_dir, bits=16):
        import streamvln_lora as sl
        sl.setup_paths(streamvln_dir)
        self.sl = sl
        self.model, self.tokenizer, self.processor = sl.load_model(model_path, siglip, bits=bits, device=device)
        if adapter:
            from peft import PeftModel
            self.model = PeftModel.from_pretrained(self.model, str(adapter))
        self.model.eval()
        self.device = device

    def answer(self, kind, text, frames) -> str:
        images, time_ids, has_memory = self.sl.images_and_time(list(frames), self.processor)
        ids, _ = self.sl.encode(self.tokenizer, kind, text, has_memory, None)
        base = self.model.get_base_model() if hasattr(self.model, "get_base_model") else self.model
        base.reset(1)
        with torch.inference_mode():
            out = base.generate(inputs=ids.unsqueeze(0).to(self.device),
                                images=images.unsqueeze(0).to(self.device, torch.float16),
                                time_ids=[time_ids], task_ids=[0], env_id=0, do_sample=False, num_beams=1,
                                max_new_tokens=48, use_cache=True, return_dict_in_generate=True)
        seq = out.sequences[0]
        if seq.shape[0] > ids.shape[0] and torch.equal(seq[: ids.shape[0]].cpu(), ids):
            seq = seq[ids.shape[0]:]  # generate returned prompt + answer
        return self.tokenizer.decode(seq, skip_special_tokens=True).strip()

    @staticmethod
    def to_navila(text):
        return mc.streamvln_to_navila(text)


# --- answering ---------------------------------------------------------------------------------------

def answer_all(m, records, folder, points, treatment, dataset) -> list[dict]:
    out = []
    for i, r in enumerate(records, 1):
        frames = en.frames_for(r, folder, points.get(en.episode_of(r["video_id"]), 0), treatment)
        if dataset == "rxr":  # long trajectories: what NaVILA saw, 7 history frames + current
            frames = mc.uniform_sample_with_ends(frames[:-1], 7) + frames[-1:]
        kind = mc.QA if dataset == "dpqa" else mc.NAV
        raw = m.answer(kind, r["q"], frames)
        p = {"video_id": r["video_id"], "gold": r["a"], "raw": raw, "frames": len(frames),
             "pred": raw if kind == mc.QA else m.to_navila(raw)}
        if kind == mc.QA:
            p.update({"qa_type": r["qa_type"], "yaw_deg": r.get("yaw_deg")})
        out.append(p)
        if i % 25 == 0 or i == len(records):
            print(f"    {i}/{len(records)}  e.g. {raw!r}", flush=True)
    return out


def main():
    repo = HERE.parent
    root = repo.parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--family", choices=("navida", "streamvln"), required=True)
    ap.add_argument("--model", help="default: models/NaVIDA-3B or models/StreamVLN-7B-realworld")
    ap.add_argument("--adapter", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--mix", type=Path, default=repo / "data" / "navila_mix")
    ap.add_argument("--navila", type=Path, default=root / "NaVILA", help="for NaVILA's answer parser")
    ap.add_argument("--siglip", default=str(root / "models" / "siglip-so400m-patch14-384"))
    ap.add_argument("--streamvln", type=Path, default=root / "StreamVLN")
    ap.add_argument("--variants", default=DEFAULT_VARIANTS)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--rxr-records", type=int, default=300)
    ap.add_argument("--dpqa-records", type=int, default=0)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    model_path = args.model or str(root / "models" / ("NaVIDA-3B" if args.family == "navida" else "StreamVLN-7B-realworld"))
    variants = [v.strip() for v in args.variants.split(",") if v.strip()]
    unknown = [v for v in variants if v not in en.VARIANTS]
    if unknown:
        sys.exit(f"unknown variant(s): {unknown}")
    out_dir = args.out or ((args.adapter or Path(model_path)) / "eval")
    out_dir.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(args.navila))
    from navila_go2.common.mid_level import parse_navila_output

    points, episodes = en.pointing_frames(args.mix), en.episode_fields(args.mix)
    predictions = {}
    for which in ("base", "adapter"):
        mine = [v for v in variants if en.VARIANTS[v][0] == which]
        todo = [v for v in mine if args.force or not (out_dir / f"predictions_{v}.json").exists()]
        for v in mine:
            if v not in todo:
                predictions[v] = json.loads((out_dir / f"predictions_{v}.json").read_text())["predictions"]
        if not todo:
            continue
        adapter = args.adapter if which == "adapter" else None
        print(f"[eval_vla] loading {args.family} {which}", flush=True)
        m = (NaVIDA(model_path, adapter, 0) if args.family == "navida"
             else StreamVLN(model_path, adapter, 0, args.siglip, args.streamvln))
        for v in todo:
            _, dataset, treatment = en.VARIANTS[v]
            records, folder = en.load_records(args.mix, dataset, args.limit)
            if dataset == "rxr":
                records = records[: args.rxr_records]
            if dataset == "dpqa" and args.dpqa_records:
                records = records[: args.dpqa_records]
            print(f"[eval_vla] {v}: {len(records)} records", flush=True)
            preds = answer_all(m, records, folder, points if dataset == "deictic" else {}, treatment, dataset)
            (out_dir / f"predictions_{v}.json").write_text(json.dumps(
                {"variant": v, "family": args.family, "model": which, "dataset": dataset, "treatment": treatment,
                 "predictions": preds}, indent=1, ensure_ascii=False))
            predictions[v] = preds
        del m
        gc.collect()
        torch.cuda.empty_cache()

    report = {
        "adapter": str(args.adapter) if args.adapter else None, "family": args.family, "base model": model_path,
        "precision": "fp16", "attention": "sdpa", "variants": variants, "fingerprints": {},
        "scores": {v: en.score_dpqa(predictions[v]) if en.VARIANTS[v][1] == "dpqa" else
                   en.score(predictions[v], parse_navila_output, None if en.VARIANTS[v][1] == "rxr" else episodes)
                   for v in variants},
        "changed answers": {
            f"base -> {b}": en.changed_answers(predictions["base" if b == "adapter" else "base-rxr"], predictions[b])
            for b in ("adapter", "adapter-rxr")
            if b in predictions and ("base" if b == "adapter" else "base-rxr") in predictions},
    }
    (out_dir / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    text = en.markdown(report).replace("# NaVILA on the pointing episodes", f"# {TITLE[args.family]} on the pointing episodes")
    (out_dir / "report.md").write_text(text)
    print(text)
    print(f"[eval_vla] {out_dir}/report.md")


if __name__ == "__main__":
    main()
