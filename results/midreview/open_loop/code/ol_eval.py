"""Mid-review open-loop runner: the last study's evaluation, resumable, one saved line per model call window.

Backends
  study   models A (streamvln-all) and C (base): training/streamvln/eval_openloop.py's load() and the study's dataset
          (study_dataset.StudyDataset), same order, same seed per subset, same prompt draws as the 16 Dec study
  bidvln  model B (BiD-VLN r1): training/bidvln/evaluate.py's load and dataset (5 actions, "?" = ask)

Teacher-forced: recorded frames and the true earlier actions go in; we keep, at every action, the probabilities.
Nothing is decided here: score.py reads samples.jsonl.

Resumable: every finished window is appended to <out>/<name>/samples.jsonl and flushed; a rerun skips windows
already there. Prompt filler phrases (study backend) are drawn for skipped windows too, so the random sequence is the
one of an uninterrupted full run.

  python ol_eval.py --backend study --name A --adapter /home/agra/deictic/runs/streamvln-all-lora \
      --subsets inj/raw/test/S1-R1,S2S3-R2/test --windows first --out ../runs
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import random
import sys
import time
from pathlib import Path
from types import SimpleNamespace

STUDY = Path("/home/agra/deictic/wt-streamvln-train/training/streamvln")
BIDVLN = Path("/home/agra/deictic/wt-bidvln/training/bidvln")
DATA = Path("/home/agra/deictic/Diectic-VLA-FYP/data/streamvln")
MODEL = Path("/home/agra/deictic/models/StreamVLN_Video_qwen_1_5_r2r_rxr_envdrop_scalevln_real_world")


def check_gpu():
    import torch
    assert os.environ.get("CUDA_DEVICE_ORDER") == "PCI_BUS_ID", "set CUDA_DEVICE_ORDER=PCI_BUS_ID"
    assert os.environ.get("CUDA_VISIBLE_DEVICES") == "1", "set CUDA_VISIBLE_DEVICES=1"
    p = torch.cuda.get_device_properties(0)
    gb = p.total_memory / 2**30
    print(f"[gpu] visible device 0 = {p.name}, {gb:.1f} GB total, {torch.cuda.mem_get_info(0)[0] / 2**30:.1f} GB free",
          flush=True)
    assert "RTX 6000" in p.name and gb > 23, "not the 24 GB card: refusing to load"


def check_tower(model, model_path):
    """The vision tower in memory must equal the StreamVLN checkpoint's (not plain SigLIP)."""
    import torch
    sys.path.insert(0, str(STUDY))
    import vision_tower
    state = vision_tower.checkpoint_state(model_path)
    base = model.get_base_model() if hasattr(model, "get_base_model") else model
    live = base.get_model().get_vision_tower().vision_tower.state_dict()
    worst = 0.0
    for k in list(state)[:: max(len(state) // 12, 1)]:       # 12+ tensors spread over the tower
        a, b = live[k].float().cpu(), state[k].float()
        worst = max(worst, (a - b).abs().max().item())
    ok = worst < 1e-2
    print(f"[tower check] {len(state)} checkpoint tensors; sampled max |live - checkpoint| = {worst:.2e} -> "
          f"{'StreamVLN tower in place' if ok else 'MISMATCH'}", flush=True)
    assert ok, "vision tower is not StreamVLN's"
    return worst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["study", "bidvln"], required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--adapter", default="none")
    ap.add_argument("--subsets", required=True)
    ap.add_argument("--windows", choices=["first", "all"], default="all")
    ap.add_argument("--limit", type=int, default=0, help="episodes per subset (tests)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    out = Path(args.out).resolve() / args.name
    out.mkdir(parents=True, exist_ok=True)
    done_file = out / "samples.jsonl"
    done = set()
    if done_file.exists():
        for line in done_file.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                done.add((r["subset"], r["ep"], r["ins"], r["win"]))
    print(f"[resume] {len(done)} windows already saved in {done_file}", flush=True)

    import torch
    check_gpu()
    sys.path[:0] = [str(STUDY)]
    import eval_openloop as eo
    sys.path[:0] = [str(eo.STREAMVLN), str(eo.STREAMVLN / "streamvln")]
    os.chdir(eo.STREAMVLN)
    adapter = None if args.adapter == "none" else args.adapter
    model, tok, action_tok = eo.load(str(MODEL), adapter, 4, "fp16", "sdpa", "checkpoint")
    worst = check_tower(model, MODEL)
    (out / "run_info.json").write_text(json.dumps({
        "backend": args.backend, "adapter": adapter, "model": str(MODEL), "bits": 4, "precision": "fp16",
        "attn": "sdpa", "vision": "checkpoint", "tower_check_max_abs_diff": worst,
        "gpu": torch.cuda.get_device_properties(0).name, "date": time.strftime("%Y-%m-%d %H:%M")}, indent=1))
    from llava import conversation as conversation_lib
    conversation_lib.default_conversation = conversation_lib.conv_templates["qwen_1_5"]
    from streamvln.dataset.vln_action_dataset import collate_fn

    if args.backend == "study":
        sys.path.insert(0, str(STUDY))
        import study_dataset
        study_dataset.use()
        from streamvln.dataset.vln_action_dataset import VLNActionDataset as DS
    else:
        sys.path.insert(0, str(BIDVLN))
        import dataset as bd
        import protocol as P
        bd.BiDDataset.training = False
        bd.BiDDataset.split = "all"
        DS = bd.BiDDataset

    f = done_file.open("a")
    t0, n_run = time.time(), 0
    for subset in args.subsets.split(","):
        random.seed(0)                                   # as eval_openloop.evaluate, per subset
        da = SimpleNamespace(image_size=384, transform_train=None, num_frames=32, num_history=8, num_future_steps=4,
                             remove_init_turns=False, video_folder=str(DATA / subset))
        ds = DS(tok, da, task_id=0)
        if args.backend == "study":
            order = sorted(range(len(ds.data_list)), key=lambda i: ds.data_list[i][:3])
            act_ids = action_tok
        else:
            order = list(range(len(ds.data_list)))
            act_ids = ds.action_ids
        if args.limit:
            keep = sorted({ds.data_list[i][0] for i in order})[:args.limit]
            order = [i for i in order if ds.data_list[i][0] in keep]
        tok2act = {t: a for a, t in enumerate(act_ids)}
        for i in order:
            ep, ins, win, _ = ds.data_list[i]
            key = (subset, ep, ins, win)
            first = win == 0
            if key in done or (args.windows == "first" and not first):
                if args.backend == "study":              # draw this window's prompt phrases anyway
                    e = ds.nav_data[ep]
                    acts = ds.actions_of(e)
                    tids = list(range(win, min(win + ds.num_frames, len(acts))))
                    ds.prepare_conversation(copy.deepcopy(ds.conversations), [acts[t] for t in tids])
                continue
            batch = collate_fn([ds[i]], tok)
            batch = {k: (v.to(0) if torch.is_tensor(v) else v) for k, v in batch.items()}
            if batch["images"].dtype != torch.long:
                batch["images"] = batch["images"].to(torch.float16)
            with torch.inference_mode():
                model(**batch)
            gt_tok, logits = eo.CAPTURE["gt"].tolist(), eo.CAPTURE["logits"]
            pos = [j for j, t in enumerate(gt_tok) if t in tok2act]
            probs = torch.softmax(logits[pos][:, act_ids], dim=-1).cpu().tolist()
            full = logits[pos].argmax(-1).tolist()
            if args.backend == "study":
                steps = list(range(win, win + len(pos)))
            else:
                _, _, actions, window = ds.window(i)
                steps = list(range(window[0][0], window[-1][1]))
                assert len(steps) == len(pos), (subset, ep, len(steps), len(pos))
            e = ds.nav_data[ep]
            m = e.get("meta") or {}
            rec = {"subset": subset, "ep": ep, "ins": ins, "win": win, "episode_id": m.get("episode_id", e["video"]),
                   "instruction": e["instructions"][ins], "steps": steps,
                   "gt": [tok2act[gt_tok[j]] for j in pos], "p": [[round(x, 5) for x in q] for q in probs],
                   "full_is_action": [t in tok2act for t in full]}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            n_run += 1
            if n_run % 10 == 0:
                print(f"  {args.name} {subset}: {n_run} windows run this session, {time.time() - t0:.0f} s", flush=True)
        print(f"[subset done] {args.name} {subset} ({time.time() - t0:.0f} s)", flush=True)
    f.close()
    print(f"[done] {args.name}: {n_run} windows run this session in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
