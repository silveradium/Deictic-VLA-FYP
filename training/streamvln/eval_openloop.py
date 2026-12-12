"""Open-loop evaluation of StreamVLN (base or LoRA fine-tuned) on converted trajectories.

  python training/streamvln/eval_openloop.py --name base
  python training/streamvln/eval_openloop.py --name run1-ckpt600 --adapter data/streamvln/runs/run1-syn-v1/checkpoint-600
  python training/streamvln/eval_openloop.py --compare data/streamvln/eval/base data/streamvln/eval/run1-ckpt600

Teacher-forced: for every trajectory it runs the same forward pass as training (StreamVLN's own
VLNActionDataset builds the input, so prompt, frames and history are exactly what the model trains on) and
reads, at every action, the model's probabilities over the 4 actions (STOP, forward, left, right) given the
true frames and the true earlier actions. No simulator: the frames are the recorded ones, so this measures
decisions, not whether the robot would arrive (that needs closed-loop runs in Isaac).

Per episode (per_episode.jsonl):
  first        the very first action, decided from frame 0 alone: the person holding the point. THE pointing
               metric. gt / pred / probabilities / entropy (entropy is also the plain uncertainty score
               for the ask-trigger work).
  wrong_way    first action is a turn in the opposite direction to the true one
  chunk_first  accuracy on the first action of every model call (every 4 steps), where nothing of the
               current answer is given
  action_acc   accuracy on all actions (later actions in a call see the true earlier ones)
  stop_ok      STOP predicted where the true trajectory stops; premature_stops: STOP predicted elsewhere
summary.json / summary.md: the same, averaged per subset and per taxonomy label (condition, block, near/far,
response, horizon, pointing hand visible in frame 0), plus AUROC of first-action entropy for ask vs go.

Defaults: 4-bit, bf16, FlashAttention 2 (workstation). aberdeen: --precision fp16 --attn sdpa.
--vision checkpoint (default) uses StreamVLN's fine-tuned vision tower, as train_lora.py now does; --vision
siglip uses the plain hub SigLIP, which is what run1-syn-v1 was trained with (see vision_tower.py).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import time
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
STREAMVLN = Path(os.environ.get("STREAMVLN_DIR", REPO / "third_party" / "StreamVLN")).resolve()
DEFAULT_MODEL = STREAMVLN / "checkpoints" / "StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world"
DEFAULT_SUBSETS = "test/core,test/long_horizon,test/no_pointing,test/ambiguity,test/ambiguity_pairs"
SYMBOLS = ["STOP", "↑", "←", "→"]            # index = StreamVLN action id: 0 stop, 1 forward, 2 left, 3 right
KEEP_16BIT = ["vision_tower", "mm_projector", "vision_resampler", "lm_head"]
GROUP_KEYS = ["condition", "block", "near", "named", "in_view", "response", "horizon", "hand_visible"]
CAPTURE: dict = {}


def load(model_path: str, adapter: str | None, bits: int, precision: str, attn: str, vision: str,
         capture: bool = True):
    """Model + tokenizer + action token ids. capture=True patches the forward pass for teacher-forced scoring
    (logits of the labelled positions only); capture=False leaves it normal, for generation (policy_server.py)."""
    import torch
    import transformers
    from transformers import BitsAndBytesConfig
    from transformers.modeling_outputs import CausalLMOutputWithPast
    from transformers.models.qwen2 import modeling_qwen2

    def forward(self, input_ids=None, attention_mask=None, position_ids=None, past_key_values=None,
                inputs_embeds=None, labels=None, use_cache=None, output_attentions=None,
                output_hidden_states=None, return_dict=None, cache_position=None, num_logits_to_keep=0, **kw):
        """Logits only where the answer is (labels != -100), stashed with the true tokens. The labels here
        are the ones StreamVLN rebuilt after expanding the image tokens, so positions line up."""
        out = self.model(input_ids=input_ids, attention_mask=attention_mask, position_ids=position_ids,
                         inputs_embeds=inputs_embeds, use_cache=False, return_dict=True)
        shift = labels[:, 1:].to(out[0].device)
        keep = shift != -100
        CAPTURE["logits"] = self.lm_head(out[0][:, :-1][keep]).float()
        CAPTURE["gt"] = shift[keep]
        return CausalLMOutputWithPast(loss=None, logits=CAPTURE["logits"])

    if capture:
        modeling_qwen2.Qwen2ForCausalLM.forward = forward
    from streamvln.model.stream_video_vln import StreamVLNForCausalLM
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import vision_tower

    # Built the way streamvln_train.py builds it for a LoRA run (same config overrides), so a fine-tuned adapter
    # sees the model it was trained on: the vision tower starts config-only and is loaded after the adapter.
    cfg = transformers.AutoConfig.from_pretrained(model_path)
    for k, v in dict(use_pos_skipping=False, pos_skipping_range=4096, mm_spatial_pool_mode="bilinear",
                     num_future_steps=4, num_history=8, mm_tunable_parts="mm_lora_layer",
                     mm_newline_position="grid", mm_patch_merge_type="flat").items():
        setattr(cfg, k, v)
    dtype = torch.float16 if precision == "fp16" else torch.bfloat16
    kw = dict(config=cfg, attn_implementation=attn, torch_dtype=dtype, low_cpu_mem_usage=True, device_map={"": 0})
    if bits == 4:
        kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                       bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=dtype,
                                                       llm_int8_skip_modules=KEEP_16BIT)
    elif bits == 8:
        kw["quantization_config"] = BitsAndBytesConfig(load_in_8bit=True, llm_int8_skip_modules=KEEP_16BIT)
    model = StreamVLNForCausalLM.from_pretrained(model_path, **kw)
    base = model
    if adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, adapter)
        extra = Path(adapter) / "non_lora_trainables.bin"
        if extra.exists():
            state = torch.load(extra, map_location="cpu")
            if state:
                model.load_state_dict(state, strict=False)
    if vision == "checkpoint":
        vision_tower.patch_load_model(model_path)
    else:
        print("[vision_tower] plain hub SigLIP (as run1-syn-v1 was trained)", flush=True)
    tower = base.get_model().get_vision_tower()
    tower.load_model()
    tower.to(dtype=dtype, device=0)
    model.eval()
    model.requires_grad_(False)

    tok = transformers.AutoTokenizer.from_pretrained(model_path, model_max_length=32768, padding_side="right")
    if tok.unk_token is not None:                     # as streamvln_train.py does for qwen_1_5
        tok.pad_token = tok.unk_token
    ids = [tok(s).input_ids for s in SYMBOLS]
    assert all(len(i) == 1 for i in ids), f"action symbols are not single tokens: {ids}"
    return model, tok, [i[0] for i in ids]


def entropy(p) -> float:
    return -sum(x * math.log(x) for x in p if x > 0)


def auroc(pos: list, neg: list) -> float | None:
    """P(score of a random positive > score of a random negative), ties count half."""
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return round(wins / (len(pos) * len(neg)), 3)


def evaluate(args) -> None:
    import torch
    sys.path[:0] = [str(STREAMVLN), str(STREAMVLN / "streamvln")]
    data = Path(args.data).resolve()
    out = Path(args.out).resolve() / args.name
    out.mkdir(parents=True, exist_ok=True)
    os.chdir(STREAMVLN)

    model, tok, action_tok = load(args.model, args.adapter, args.bits, args.precision, args.attn, args.vision)
    from llava import conversation as conversation_lib
    conversation_lib.default_conversation = conversation_lib.conv_templates["qwen_1_5"]
    from streamvln.dataset.vln_action_dataset import VLNActionDataset, collate_fn
    tok2act = {t: a for a, t in enumerate(action_tok)}

    episodes = []
    t0 = time.time()
    for subset in args.subsets.split(","):
        random.seed(0)                                  # the prompt's filler phrases are random
        da = SimpleNamespace(image_size=384, transform_train=None, num_frames=32, num_history=8, num_future_steps=4,
                             remove_init_turns=False, video_folder=str(data / subset))
        ds = VLNActionDataset(tok, da, task_id=0)
        n_annot = len(ds.nav_data)
        order = sorted(range(len(ds.data_list)), key=lambda i: ds.data_list[i][:3])
        if args.limit:
            keep_eps = sorted({ds.data_list[i][0] for i in order})[:args.limit]
            order = [i for i in order if ds.data_list[i][0] in keep_eps]
        per_ep = defaultdict(list)                      # ep index -> [(global step, gt, pred, probs, full_is_action)]
        for k, i in enumerate(order):
            ep_idx, _, start, _ = ds.data_list[i]
            batch = collate_fn([ds[i]], tok)
            batch = {k2: (v.to(0) if torch.is_tensor(v) else v) for k2, v in batch.items()}
            if batch["images"].dtype != torch.long:
                batch["images"] = batch["images"].to(torch.float16 if args.precision == "fp16" else torch.bfloat16)
            with torch.inference_mode():
                model(**batch)
            gt_tok, logits = CAPTURE["gt"].tolist(), CAPTURE["logits"]
            pos = [j for j, t in enumerate(gt_tok) if t in tok2act]
            p4 = torch.softmax(logits[pos][:, action_tok], dim=-1).cpu().tolist()
            full = logits[pos].argmax(-1).tolist()
            for n, (j, p) in enumerate(zip(pos, p4)):
                per_ep[ep_idx].append((start + n, tok2act[gt_tok[j]], max(range(4), key=lambda a: p[a]), p,
                                       full[n] in tok2act))
            if (k + 1) % 25 == 0:
                print(f"  {subset}: {k + 1}/{len(order)} samples  {time.time() - t0:.0f} s", flush=True)

        for ep_idx, steps in per_ep.items():
            steps.sort(key=lambda s: s[0])
            item = ds.nav_data[ep_idx]
            m = item.get("meta", {})
            gt = [s[1] for s in steps]
            pr = [s[2] for s in steps]
            first = steps[0]
            stop_at = [s for s in steps if s[1] == 0]
            chunk_first = [s for s in steps if s[0] % 4 == 0]
            episodes.append({
                "episode_id": m.get("episode_id", item["video"]), "subset": subset,
                "instruction": item["instructions"][0],
                **{k: m.get(k) for k in ("condition", "target_class", "block", "near", "named", "in_view", "response",
                                         "horizon", "pair_id", "pair_member", "env")},
                "hand_visible": (m.get("frame0_visible") or {}).get("pointing_hand"),
                "n_actions": len(steps),
                "gt": "".join(SYMBOLS[a] if a else "S" for a in gt),
                "pred": "".join(SYMBOLS[a] if a else "S" for a in pr),
                "first": {"gt": SYMBOLS[first[1]], "pred": SYMBOLS[first[2]],
                          "p": dict(zip(SYMBOLS, (round(x, 4) for x in first[3]))),
                          "entropy": round(entropy(first[3]), 4), "correct": first[1] == first[2]},
                "wrong_way": {(2, 3), (3, 2)}.__contains__((first[1], first[2])),
                "chunk_first_acc": round(sum(s[1] == s[2] for s in chunk_first) / len(chunk_first), 4),
                "action_acc": round(sum(a == b for a, b in zip(gt, pr)) / len(gt), 4),
                "stop_ok": (stop_at[0][2] == 0) if stop_at else None,
                "premature_stops": sum(1 for s in steps if s[1] != 0 and s[2] == 0),
                "non_action_outputs": sum(1 for s in steps if not s[4]),
            })
        print(f"{subset}: {len(per_ep)}/{n_annot} trajectories evaluated "
              f"(StreamVLN skips trajectories under 4 steps)", flush=True)

    with (out / "per_episode.jsonl").open("w") as f:
        for e in episodes:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    summary = summarise(episodes)
    summary["run"] = {"name": args.name, "model": str(args.model), "adapter": args.adapter, "bits": args.bits,
                      "vision": args.vision, "precision": args.precision, "data": str(data), "subsets": args.subsets,
                      "minutes": round((time.time() - t0) / 60, 1), "date": time.strftime("%Y-%m-%d %H:%M")}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    (out / "summary.md").write_text(markdown({args.name: summary}))
    print(markdown({args.name: summary}))


def metrics(eps: list) -> dict:
    n = len(eps)
    stops = [e["stop_ok"] for e in eps if e["stop_ok"] is not None]
    steps = sum(e["n_actions"] for e in eps)
    return {
        "episodes": n,
        "first_action_acc": round(sum(e["first"]["correct"] for e in eps) / n, 3),
        "first_wrong_way": round(sum(e["wrong_way"] for e in eps) / n, 3),
        "chunk_first_acc": round(sum(e["chunk_first_acc"] for e in eps) / n, 3),
        "action_acc": round(sum(e["action_acc"] for e in eps) / n, 3),
        "stop_recall": round(sum(stops) / len(stops), 3) if stops else None,
        "premature_stop_rate": round(sum(e["premature_stops"] for e in eps) / max(steps, 1), 4),
        "first_entropy": round(sum(e["first"]["entropy"] for e in eps) / n, 3),
    }


def summarise(episodes: list) -> dict:
    s = {"overall": metrics(episodes), "by_subset": {}, "by": {}}
    for sub in sorted({e["subset"] for e in episodes}):
        es = [e for e in episodes if e["subset"] == sub]
        s["by_subset"][sub] = metrics(es)
        ask = [e["first"]["entropy"] for e in es if e["response"] == "ask"]
        go = [e["first"]["entropy"] for e in es if e["response"] == "go"]
        if ask and go:
            s["by_subset"][sub]["ask_vs_go_entropy_auroc"] = auroc(ask, go)
    pointing = [e for e in episodes if e["subset"] != "test/no_pointing" and not e["subset"].startswith("heldout")]
    for key in GROUP_KEYS:
        groups = defaultdict(list)
        for e in pointing:
            groups[str(e.get(key))].append(e)
        s["by"][key] = {g: metrics(es) for g, es in sorted(groups.items())}
    return s


ALL_COLS = ["first_action_acc", "first_wrong_way", "chunk_first_acc", "action_acc", "stop_recall", "first_entropy"]


def markdown(runs: dict, cols: list | None = None) -> str:
    """Runs side by side: one table per view, one column per run (per metric in cols)."""
    names = list(runs)
    cols = cols or ALL_COLS
    lines = [f"# Open-loop evaluation: {', '.join(names)}", ""]

    def table(title, rows):
        lines.extend([f"## {title}", "", "| | " + " | ".join(f"{n}: {c}" for c in cols for n in names) + " |",
                      "|---" * (1 + len(cols) * len(names)) + "|"])
        for label, getter in rows:
            vals = []
            for c in cols:
                for n in names:
                    d = getter(runs[n]) or {}
                    v = d.get(c)
                    vals.append("" if v is None else f"{v:.3f}" if isinstance(v, float) else str(v))
            ep = (getter(runs[names[0]]) or {}).get("episodes", "")
            lines.append(f"| {label} ({ep}) | " + " | ".join(vals) + " |")
        lines.append("")

    table("By subset", [("overall", lambda r: r["overall"])] +
          [(sub, lambda r, sub=sub: r["by_subset"].get(sub)) for sub in runs[names[0]]["by_subset"]])
    for key in GROUP_KEYS:
        table(f"Pointing episodes by {key}",
              [(g, lambda r, key=key, g=g: r["by"].get(key, {}).get(g)) for g in runs[names[0]]["by"].get(key, {})])
    aur = {n: {sub: v.get("ask_vs_go_entropy_auroc") for sub, v in runs[n]["by_subset"].items()
               if v.get("ask_vs_go_entropy_auroc") is not None} for n in names}
    if any(aur.values()):
        lines.append("## Ask vs go: AUROC of first-action entropy (0.5 = no signal)")
        lines.append("")
        for n in names:
            lines.append(f"- {n}: " + ", ".join(f"{k} {v}" for k, v in aur[n].items()))
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--name", help="results go to <out>/<name>/")
    ap.add_argument("--adapter", default=None, help="LoRA output dir or checkpoint-N dir (none = base model)")
    ap.add_argument("--model", default=str(DEFAULT_MODEL))
    ap.add_argument("--data", default=str(REPO / "data" / "streamvln" / "SYN-v1"))
    ap.add_argument("--subsets", default=DEFAULT_SUBSETS, help="comma-separated; add heldout_ask/ambiguity for ask work")
    ap.add_argument("--out", default=str(REPO / "data" / "streamvln" / "eval"))
    ap.add_argument("--bits", type=int, default=4, choices=[4, 8, 16])
    ap.add_argument("--precision", default="bf16", choices=["bf16", "fp16"])
    ap.add_argument("--attn", default="flash_attention_2", choices=["flash_attention_2", "sdpa"])
    ap.add_argument("--vision", default=os.environ.get("STREAMVLN_VISION", "checkpoint"), choices=["checkpoint", "siglip"],
                    help="vision tower: StreamVLN's fine-tuned one, or plain hub SigLIP (what run1-syn-v1 trained with)")
    ap.add_argument("--limit", type=int, default=0, help="episodes per subset, for quick tests")
    ap.add_argument("--compare", nargs="+", help="result dirs to put side by side (no model run)")
    ap.add_argument("--cols", default=",".join(ALL_COLS), help="--compare: metrics to show, comma-separated")
    args = ap.parse_args()
    if args.adapter:
        args.adapter = str(Path(args.adapter).resolve())
    if args.compare:
        runs = {Path(d).name: json.loads((Path(d) / "summary.json").read_text()) for d in args.compare}
        print(markdown(runs, args.cols.split(",")))
        return
    if not args.name:
        ap.error("--name is required")
    evaluate(args)


if __name__ == "__main__":
    main()
