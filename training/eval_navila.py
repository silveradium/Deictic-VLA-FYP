"""Base NaVILA against our LoRA adapter on the pointing episodes (docs/finetune_plan.md, step 5).

Same inputs, same prompt, greedy decoding. One model is in memory at a time (an 8B in fp16 fills most
of a 24 GB card): the base model answers every record of its variants, is dropped, then the adapter
run is loaded and answers its own. Every answer is written to predictions_<variant>.json as it is
produced, and scoring only reads those files, so a re-score is free and an interrupted run continues
where it stopped (--force to answer again).

  python training/eval_navila.py --adapter ~/deictic/runs/deictic-s1r1-lora
  python training/eval_navila.py --adapter ... --variants base,adapter --limit 5   # a quick look

--deictic-set reads another set of deictic/'s layout instead (the injection study's deictic_<method>/,
docs/injection_study.md): its eval.json, frames/ and export_report.json.

Variants pair a model with a dataset and a treatment of the pointing frames:

  base, adapter                  deictic/eval.json, the frames as recorded
  base-ablate, adapter-ablate    the same, with each episode's pointing frames taken out: what the
                                 answers lose when the gesture is gone
  base-rxr, adapter-rxr          rxr_eval.json, whole RxR trajectories the base model was trained on:
                                 what fine-tuning forgot

The prompt and the frame sampling come from NaVILA itself (quick_infer.predict, vlnce_frame_sampling),
which is what llava/data/dataset.py's LazyVLNCEDataset builds during training, so the model sees at
evaluation exactly what it saw while training. Answers are read with the same parser the robot uses
(navila_go2.common.mid_level.parse_navila_output).
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from navila_lora import patch_4bit_loading, use_sdpa_if_needed  # noqa: E402

LEFT, RIGHT, STRAIGHT, STOP = "left", "right", "straight", "stop"
DIRECTION = {"turn_left": LEFT, "turn_right": RIGHT, "forward": STRAIGHT, "stop": STOP}

# variant -> (model, dataset, pointing frames removed)
VARIANTS = {
    "base": ("base", "deictic", False),
    "adapter": ("adapter", "deictic", False),
    "base-ablate": ("base", "deictic", True),
    "adapter-ablate": ("adapter", "deictic", True),
    "base-rxr": ("base", "rxr", False),
    "adapter-rxr": ("adapter", "rxr", False),
}
DEFAULT_VARIANTS = "base,adapter,adapter-ablate,base-rxr,adapter-rxr"


# --- the model ---------------------------------------------------------------------------------------

def load(model_dir: Path, adapter: Path | None, precision: str):
    """Base model, or base + adapter merged. Returns what NaVILA's builder returns, plus a fingerprint.

    The builder takes the LoRA path only when the folder name contains 'lora' (checked by the caller),
    loads the base, applies non_lora_trainables and merges the adapter. That path is unexercised
    upstream, hence the fingerprint: the weight it reports must differ between base and adapter, or
    the adapter did not reach the model."""
    from llava.mm_utils import get_model_name_from_path
    from llava.model.builder import load_pretrained_model
    from transformers import BitsAndBytesConfig

    kwargs = {}
    if precision == "4bit":
        patch_4bit_loading()
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True, bnb_4bit_quant_type="nf4",
        )
    # fp16 is the default of the builder; an 8B fits a 24 GB card, so no offloading cap here
    # (quick_infer.load_model caps at 11 GiB, which is for the workstation's 16 GB card).

    path = str(adapter or model_dir)
    name = get_model_name_from_path(path)
    base = str(model_dir) if adapter else None
    tokenizer, model, image_processor, _ = load_pretrained_model(path, name, model_base=base, **kwargs)
    model.eval()
    return tokenizer, model, image_processor, fingerprint(model)


def fingerprint(model) -> float:
    """Norms of a few q_proj weights, to tell a merged adapter from the base model.

    A LoRA delta is small and close to orthogonal to the weight it is added to, so a single layer's
    norm moves only in the fifth decimal: several layers together make the difference legible. It
    says the weights changed, not by how much, and the answers themselves are the real evidence."""
    try:
        layers = model.llm.model.layers
    except AttributeError:  # a different module layout: say so rather than lose the run
        print("[eval] could not read llm.model.layers for the fingerprint")
        return float("nan")
    picked = [0, len(layers) // 2, len(layers) - 1]
    return float(sum(layers[i].self_attn.q_proj.weight.float().norm() for i in picked))


# --- the records -------------------------------------------------------------------------------------

def episode_of(video_id: str) -> str:
    return video_id.rsplit("-", 1)[0]


def load_records(mix: Path, dataset: str, limit: int | None, deictic_set: str = "deictic") -> tuple[list[dict], Path]:
    if dataset == "rxr":
        records, folder = json.loads((mix / "rxr_eval.json").read_text()), mix / "rxr"
    else:
        records, folder = json.loads((mix / deictic_set / "eval.json").read_text()), mix / deictic_set / "frames"
    if limit:
        # whole episodes, so first decisions and their follow-ups stay together
        keep, episodes = [], []
        for r in records:
            e = episode_of(r["video_id"])
            if e not in episodes:
                if len(episodes) == limit:
                    break
                episodes.append(e)
            keep.append(r)
        records = keep
    return records, folder


def pointing_frames(mix: Path, deictic_set: str = "deictic") -> dict[str, int]:
    """How many frames at the front of each episode's history show the pointing (make export wrote it)."""
    report = json.loads((mix / deictic_set / "export_report.json").read_text())
    return {e["uid"]: e["pointing frames"] for e in report["per episode"]}


def episode_fields(mix: Path, deictic_set: str = "deictic") -> dict[str, dict]:
    report = json.loads((mix / deictic_set / "export_report.json").read_text())
    return {e["uid"]: e for e in report["per episode"]}


def frames_for(record: dict, folder: Path, n_point: int, ablate: bool) -> list[str]:
    """The record's frames as paths. With ablate, the pointing frames at the front are dropped.

    Dropping rather than replacing them with the frame at go: the frame at go can still show the arm,
    so a replacement would not remove the gesture (docs/finetune_plan.md, open questions). Fewer than
    8 frames is what vlnce_frame_sampling already pads at the front for short histories."""
    frames = [str(folder / f) for f in record["frames"]]
    if ablate and n_point:
        frames = frames[n_point:] or frames[-1:]
    return frames


# --- answering ---------------------------------------------------------------------------------------

def answer_all(quick_infer, model_parts, records, folder, points, ablate, num_frames) -> list[dict]:
    from llava.mm_utils import vlnce_frame_sampling

    tokenizer, model, image_processor = model_parts
    out = []
    for i, r in enumerate(records, 1):
        paths = frames_for(r, folder, points.get(episode_of(r["video_id"]), 0), ablate)
        images = vlnce_frame_sampling(list(paths), num_frames)
        instruction = quick_infer.normalize_instruction(r["q"])
        text = quick_infer.predict(model, tokenizer, image_processor, images, instruction)
        out.append({"video_id": r["video_id"], "gold": r["a"], "pred": text, "frames": len(paths)})
        if i % 10 == 0 or i == len(records):
            print(f"    {i}/{len(records)}", flush=True)
    return out


# --- scoring -----------------------------------------------------------------------------------------

def act(parse, text: str) -> tuple[str, float]:
    a = parse(text)
    return a.kind, a.value


def signed_deg(kind: str, value: float) -> float | None:
    """Turns as one number: left positive, right negative. None when the action is not a turn."""
    if kind == "turn_left":
        return value
    if kind == "turn_right":
        return -value
    return None


def score(preds: list[dict], parse, episodes: dict[str, dict] | None) -> dict:
    rows = []
    for p in preds:
        gk, gv = act(parse, p["gold"])
        pk, pv = act(parse, p["pred"])
        rows.append({
            "video_id": p["video_id"], "episode": episode_of(p["video_id"]),
            "step": int(p["video_id"].rsplit("-", 1)[1]),
            "gold_kind": gk, "pred_kind": pk, "gold_value": gv, "pred_value": pv,
            "kind_ok": gk == pk, "exact": p["pred"].strip() == p["gold"].strip(),
            "dir_ok": DIRECTION[gk] == DIRECTION[pk],
            "gold_deg": signed_deg(gk, gv), "pred_deg": signed_deg(pk, pv),
        })

    def summarise(sel: list[dict]) -> dict:
        if not sel:
            return {"n": 0}
        turns = [r for r in sel if r["gold_deg"] is not None]
        both_turn = [r for r in turns if r["pred_deg"] is not None]
        fwd = [r for r in sel if r["gold_kind"] == "forward" and r["pred_kind"] == "forward"]
        stops = [r for r in sel if r["gold_kind"] == "stop"]
        said_stop = [r for r in sel if r["pred_kind"] == "stop"]
        s = {
            "n": len(sel),
            "direction accuracy": mean(r["dir_ok"] for r in sel),
            "action type accuracy": mean(r["kind_ok"] for r in sel),
            "exact answer": mean(r["exact"] for r in sel),
            "turns": len(turns),
            "turn direction accuracy": mean(r["dir_ok"] for r in turns) if turns else None,
            "angle error deg (both turns)": mean(abs(r["gold_deg"] - r["pred_deg"]) for r in both_turn) if both_turn else None,
            "turns answered as a turn": mean(r["pred_deg"] is not None for r in turns) if turns else None,
            "forward distance error cm": mean(abs(r["gold_value"] - r["pred_value"]) * 100 for r in fwd) if fwd else None,
            "stop recall": mean(r["pred_kind"] == "stop" for r in stops) if stops else None,
            "stop precision": mean(r["gold_kind"] == "stop" for r in said_stop) if said_stop else None,
            "stops in the gold": len(stops),
        }
        return s

    first = [r for r in rows if r["step"] == 0]
    out = {"all records": summarise(rows), "first decision": summarise(first), "episodes": len(
        {r["episode"] for r in rows})}

    if episodes:  # break the headline down by what the data itself shows
        for field in ("turn group", "named", "verb"):
            groups = defaultdict(list)
            for r in first:
                meta = episodes.get(r["episode"])
                if meta is not None:
                    groups[str(meta[field])].append(r)
            out[f"first decision by {field}"] = {k: summarise(v) for k, v in sorted(groups.items())}
    out["rows"] = rows
    return out


def changed_answers(a: list[dict], b: list[dict]) -> dict:
    """How many records the two variants answered differently, over the records they share."""
    by_id = {p["video_id"]: p["pred"].strip() for p in b}
    shared = [p for p in a if p["video_id"] in by_id]
    if not shared:
        return {"n": 0}
    differ = sum(1 for p in shared if p["pred"].strip() != by_id[p["video_id"]])
    return {"n": len(shared), "changed": differ, "fraction": round(differ / len(shared), 4)}


def mean(values) -> float:
    values = list(values)
    return round(statistics.mean(values), 4) if values else None


# --- the report --------------------------------------------------------------------------------------

def pct(x) -> str:
    return "-" if x is None else f"{100 * x:.1f}%"


def num(x, suffix: str = "") -> str:
    return "-" if x is None else f"{x:.1f}{suffix}"


def markdown(report: dict) -> str:
    lines = ["# NaVILA on the pointing episodes: base vs the LoRA adapter", ""]
    lines += [f"Run `{report['adapter']}` on `{report.get('deictic set', 'deictic')}`, {report['precision']}, "
              f"greedy decoding, attention `{report['attention']}`.", ""]

    deictic = [v for v in report["variants"] if not v.endswith("-rxr")]
    if deictic:
        lines += ["## First decision of each episode", "",
                  "The one that matters: where the robot turns when it has only seen the pointing.", "",
                  "| | " + " | ".join(deictic) + " |", "|---|" + "---|" * len(deictic)]
        for label, key, fmt in (
            ("episodes", "n", str),
            ("direction correct (left/right/straight)", "direction accuracy", pct),
            ("action type correct", "action type accuracy", pct),
            ("exact answer", "exact answer", pct),
            ("turn direction correct", "turn direction accuracy", pct),
            ("angle error (both turns)", "angle error deg (both turns)", lambda x: num(x, " deg")),
        ):
            cells = [fmt(report["scores"][v]["first decision"].get(key)) for v in deictic]
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
        lines.append("")

        lines += ["## Every record", "", "| | " + " | ".join(deictic) + " |",
                  "|---|" + "---|" * len(deictic)]
        for label, key, fmt in (
            ("records", "n", str),
            ("action type accuracy", "action type accuracy", pct),
            ("exact answer", "exact answer", pct),
            ("direction correct", "direction accuracy", pct),
            ("angle error (both turns)", "angle error deg (both turns)", lambda x: num(x, " deg")),
            ("forward distance error", "forward distance error cm", lambda x: num(x, " cm")),
            ("stop recall", "stop recall", pct),
            ("stop precision", "stop precision", pct),
        ):
            cells = [fmt(report["scores"][v]["all records"].get(key)) for v in deictic]
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
        n_stop = report["scores"][deictic[0]]["all records"].get("stops in the gold")
        lines += ["", f"Only {n_stop} of the eval records are a stop: read those two rows lightly.", ""]

        for field in ("turn group", "named", "verb"):
            key = f"first decision by {field}"
            groups = sorted({g for v in deictic for g in report["scores"][v].get(key, {})})
            if not groups:
                continue
            lines += [f"## First decision by {field}", "",
                      "| " + field + " | n | " + " | ".join(deictic) + " |",
                      "|---|---|" + "---|" * len(deictic)]
            for g in groups:
                n = next((report["scores"][v][key][g]["n"] for v in deictic if g in report["scores"][v][key]), 0)
                cells = [pct(report["scores"][v].get(key, {}).get(g, {}).get("direction accuracy")) for v in deictic]
                lines.append(f"| {g} | {n} | " + " | ".join(cells) + " |")
            lines += ["", "Direction of the first decision.", ""]

    rxr = [v for v in report["variants"] if v.endswith("-rxr")]
    if rxr:
        lines += ["## RxR: what fine-tuning forgot", "",
                  "Trajectories the base model was trained on, which ours never touched.", "",
                  "| | " + " | ".join(rxr) + " |", "|---|" + "---|" * len(rxr)]
        for label, key, fmt in (
            ("records", "n", str),
            ("action type accuracy", "action type accuracy", pct),
            ("exact answer", "exact answer", pct),
            ("angle error (both turns)", "angle error deg (both turns)", lambda x: num(x, " deg")),
        ):
            cells = [fmt(report["scores"][v]["all records"].get(key)) for v in rxr]
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
        lines.append("")

    fp, ch = report["fingerprints"], report.get("changed answers") or {}
    if ("base" in fp and "adapter" in fp) or ch:
        lines += ["## The adapter really loaded", ""]
        if "base" in fp and "adapter" in fp:
            same = abs(fp["base"] - fp["adapter"]) < 1e-9
            lines.append(
                f"- Weights: q_proj norms sum to {fp['base']:.5f} on the base and {fp['adapter']:.5f} "
                f"with the adapter"
                + (" — **identical, so the adapter never reached the model**." if same
                   else ". A merged LoRA delta is small and nearly orthogonal to the weight it is added"
                        " to, so a change this size is what it should be."))
        for pair, c in ch.items():
            if c.get("n"):
                lines.append(f"- Answers on `{pair}`: {c['changed']} of {c['n']} records changed "
                             f"({pct(c['fraction'])})"
                             + (" — **none, so nothing the adapter did reached the output**." if not c["changed"] else "."))
        lines.append("")
    return "\n".join(lines)


# --- main --------------------------------------------------------------------------------------------

def main():
    repo = Path(__file__).resolve().parents[1]
    root = Path(os.environ.get("ROOT", repo.parent))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mix", type=Path, default=repo / "data" / "navila_mix", help="navila_mix folder")
    ap.add_argument("--model", type=Path, default=root / "models" / "navila-llama3-8b-8f", help="base model")
    ap.add_argument("--navila", type=Path, default=Path(os.environ.get("NAVILA_DIR", root / "NaVILA")))
    ap.add_argument("--adapter", type=Path, help="a run folder, e.g. runs/deictic-s1r1-lora")
    ap.add_argument("--out", type=Path, help="default: <adapter>/eval")
    ap.add_argument("--variants", default=DEFAULT_VARIANTS, help=f"of {', '.join(VARIANTS)}")
    ap.add_argument("--precision", choices=("fp16", "4bit"), default="fp16")
    ap.add_argument("--attention", choices=("auto", "flash", "sdpa"), default="auto")
    ap.add_argument("--limit", type=int, help="first N episodes only (a quick look)")
    ap.add_argument("--rxr-records", type=int, default=300, help="records of rxr_eval.json to use")
    ap.add_argument("--deictic-set", default="deictic", help="folder in --mix to evaluate on (e.g. deictic_give_ray)")
    ap.add_argument("--force", action="store_true", help="answer again even where predictions exist")
    args = ap.parse_args()

    variants = [v.strip() for v in args.variants.split(",") if v.strip()]
    unknown = [v for v in variants if v not in VARIANTS]
    if unknown:
        sys.exit(f"unknown variant(s): {', '.join(unknown)}; pick from {', '.join(VARIANTS)}")
    if any(VARIANTS[v][0] == "adapter" for v in variants):
        if not args.adapter:
            sys.exit("--adapter is needed for the adapter variants")
        if "lora" not in args.adapter.name.lower():
            sys.exit(f"--adapter {args.adapter}: NaVILA loads an adapter only from a path containing 'lora'")

    out_dir = args.out or ((args.adapter or args.model.parent) / "eval")
    out_dir.mkdir(parents=True, exist_ok=True)

    sys.path.insert(0, str(args.navila))
    sys.path.insert(0, str(args.navila / "scripts" / "inference"))
    import quick_infer
    from navila_go2.common.mid_level import parse_navila_output

    attention = use_sdpa_if_needed(args.attention)
    num_frames = json.loads((args.model / "config.json").read_text()).get("num_video_frames", 8)
    points = pointing_frames(args.mix, args.deictic_set)
    episodes = episode_fields(args.mix, args.deictic_set)
    print(f"[eval] {len(variants)} variant(s) -> {out_dir}; attention {attention}, {args.precision}, "
          f"{num_frames} frames", flush=True)

    fingerprints, predictions = {}, {}
    for which in ("base", "adapter"):  # one model in memory at a time
        mine = [v for v in variants if VARIANTS[v][0] == which]
        todo = [v for v in mine if args.force or not (out_dir / f"predictions_{v}.json").exists()]
        for v in mine:
            if v not in todo:
                cached = json.loads((out_dir / f"predictions_{v}.json").read_text())
                predictions[v] = cached["predictions"]
                if cached.get("fingerprint") is not None:  # the model is not loaded on a cached run
                    fingerprints.setdefault(which, cached["fingerprint"])
                print(f"[eval] {v}: {len(predictions[v])} answers already on disk", flush=True)
        if not todo:
            continue
        print(f"[eval] loading the {which} model", flush=True)
        tokenizer, model, image_processor, fp = load(
            args.model, args.adapter if which == "adapter" else None, args.precision)
        fingerprints[which] = fp
        print(f"[eval] {which} fingerprint {fp:.4f}", flush=True)
        for v in todo:
            _, dataset, ablate = VARIANTS[v]
            records, folder = load_records(args.mix, dataset, args.limit, args.deictic_set)
            if dataset == "rxr":
                records = records[: args.rxr_records]
            print(f"[eval] {v}: {len(records)} records", flush=True)
            preds = answer_all(quick_infer, (tokenizer, model, image_processor), records, folder,
                               points if dataset == "deictic" else {}, ablate, num_frames)
            (out_dir / f"predictions_{v}.json").write_text(json.dumps(
                {"variant": v, "model": which, "dataset": dataset, "deictic set": args.deictic_set,
                 "ablate pointing frames": ablate,
                 "fingerprint": fp, "predictions": preds}, indent=1))
            predictions[v] = preds
        del model, tokenizer, image_processor  # the next model needs the card
        gc.collect()
        torch.cuda.empty_cache()

    report = {
        "adapter": str(args.adapter) if args.adapter else None,
        "base model": str(args.model), "deictic set": args.deictic_set,
        "precision": args.precision, "attention": attention,
        "variants": variants, "fingerprints": fingerprints,
        "scores": {v: score(predictions[v], parse_navila_output,
                            None if VARIANTS[v][1] == "rxr" else episodes) for v in variants},
        "changed answers": {
            f"base -> {b}": changed_answers(predictions["base" if b == "adapter" else "base-rxr"], predictions[b])
            for b in ("adapter", "adapter-rxr")
            if b in predictions and ("base" if b == "adapter" else "base-rxr") in predictions
        },
    }
    (out_dir / "report.json").write_text(json.dumps(report, indent=1))
    text = markdown(report)
    (out_dir / "report.md").write_text(text)
    print()
    print(text)
    print(f"[eval] {out_dir}/report.md")


if __name__ == "__main__":
    main()
