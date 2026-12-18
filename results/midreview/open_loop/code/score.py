"""Score the mid-review open-loop runs (runs/*/samples.jsonl) -> tables, results.csv. CPU only, rerun any time.

First turn (Step 2/3), per episode, teacher-forced: walk the recorded actions from step 0; stop at the model's first
disagreement.
  recorded opening turn  all L/R steps before the first forward/stop, net, x 15 deg (+ left, - right)
  exact       agrees through the whole opening turn, then does not turn (forward or stop) where the recording goes on
  too_small   goes forward / stops before the opening turn is finished: error = the rest of the turn (exact value)
  too_big     still turning where the recording goes forward: error >= 15 deg ("at least": no frames beyond)
  wrong_way   the very first step turns the opposite way (counted apart, no error value)
  turned_back a later step of the opening turn reverses: error >= rest of the turn + 15 (lower bound)
  asked       r1 says "?" before the opening turn is done (counted apart)
  within 15   exact, or an exact error <= 15. "At least" cases are NOT counted as within (they may or may not be);
              their number is reported next to it
Rule D: its full turn is its bearing rounded to 15 deg steps (|b| < 7.5 -> 0, forward); no person -> no answer.
"""

from __future__ import annotations

import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
RUNS = HERE / "runs"
DATA = Path("/home/agra/deictic/Diectic-VLA-FYP/data/streamvln")
STUDY = Path("/home/agra/deictic/runs/streamvln-all-eval")
STOP, FWD, LEFT, RIGHT, ASK = 0, 1, 2, 3, 4
SYM = "S↑←→?"

RAW = ["inj/raw/test/S1-R1", "S2S3-R2/test", "SYN-v1/test/core", "SYN-v1/test/long_horizon", "SYN-v1/test/no_pointing"]
AMB = "inj/raw/test/ambiguity"
NAV2 = ["SYN-v2/test/multistep", "SYN-v2/test/multistep_named", "SYN-v3/test/recovery"]
MASK = {"inj2/nogesture/test/S1-R1": "inj/raw/test/S1-R1", "inj2/nogesture/test/S2-R2": "S2S3-R2/test",
        "inj2/nogesture/test/S3-R2": "S2S3-R2/test", "inj2/nogesture/test/core": "SYN-v1/test/core",
        "inj2/nogesture/test/long_horizon": "SYN-v1/test/long_horizon", "inj2/nogesture/test/ambiguity": AMB}
NO_NAME = re.compile(r"^(go|come)( to)? (there|here)\b", re.I)


# ---------------------------------------------------------------- episodes
def real_info(eid: str, instruction: str):
    """(category, in_view) of a real episode from the session logs (episode number -> protocol slot)."""
    s, n = eid.split("_ep_")[0], int(eid.split("_ep_")[1])
    if s in ("S1-R1", "S2-R2") or (s == "S3-R2" and n <= 70):
        iv = n <= 5 if n <= 10 else (n - 11) % 20 < 10
        return "core", iv
    if 71 <= n <= 106:                       # S3 two identical chairs (71-88) / yellow bins (89-106), go
        return "ambiguity", (71 <= n <= 76) or (89 <= n <= 94)
    if 107 <= n <= 124:
        return "multistep", None
    return "basic", None                     # 125-130, no person


def load_episodes() -> dict:
    eps = {}
    for sub in RAW + [AMB] + NAV2:
        for e in json.loads((DATA / sub / "annotations.json").read_text()):
            m = e.get("meta") or {}
            eid, ins = m["episode_id"], e["instructions"][0]
            real = sub in ("inj/raw/test/S1-R1", "S2S3-R2/test")
            if real:
                cat, iv = real_info(eid, ins)
                dom = "real"
            else:
                cat = sub.split("/")[-1]
                iv = m.get("in_view")
                dom = "syn1" if sub.startswith(("SYN-v1", "inj/raw/test/ambig")) else "syn2" if "SYN-v2" in sub else "syn3"
            named = not NO_NAME.match(ins.strip())
            pointing = cat in ("core", "long_horizon", "ambiguity", "multistep")
            eps[(sub, eid)] = dict(subset=sub, episode_id=eid, domain=dom, category=cat, in_view=iv, named=named,
                                   pointing=pointing, instruction=ins, actions=list(e["actions"][1:]),
                                   no_stop=bool(e.get("no_stop")))
    return eps


# ---------------------------------------------------------------- model outputs
def load_samples(name: str, remap: dict | None = None) -> dict:
    """(subset, episode_id) -> (gt actions, argmax predictions, probabilities), windows joined in order."""
    f = RUNS / name / "samples.jsonl"
    if not f.exists():
        return {}
    by = defaultdict(list)
    for line in f.read_text().splitlines():
        r = json.loads(line)
        sub = (remap or {}).get(r["subset"], r["subset"])
        by[(sub, r["episode_id"])].append(r)
    out = {}
    for k, ws in by.items():
        ws.sort(key=lambda w: w["win"])
        steps = [s for w in ws for s in w["steps"]]
        assert steps == list(range(len(steps))), (name, k, steps[:10])
        gt = [a for w in ws for a in w["gt"]]
        p = [q for w in ws for q in w["p"]]
        out[k] = (gt, [max(range(len(q)), key=q.__getitem__) for q in p], p)
    return out


def study_full(name: str) -> dict:
    """The 16 Dec study's full-route predictions (A = streamvln-all, C = base), same format."""
    out = {}
    for line in (STUDY / name / "per_episode.jsonl").read_text().splitlines():
        r = json.loads(line)
        m = {"S": STOP, "↑": FWD, "←": LEFT, "→": RIGHT}
        out[(r["subset"], r["episode_id"])] = ([m[c] for c in r["gt"]], [m[c] for c in r["pred"]], None)
    return out


# ---------------------------------------------------------------- first turn
def net(acts) -> int:
    return sum(15 if a == LEFT else -15 if a == RIGHT else 0 for a in acts)


def opening(acts) -> int:
    n = 0
    while n < len(acts) and acts[n] in (LEFT, RIGHT):
        n += 1
    return n


def first_turn(gt, pred) -> dict:
    n = opening(gt)
    true = net(gt[:n])
    r = dict(gt_first=SYM[gt[0]], pred_first=SYM[pred[0]], first_ok=gt[0] == pred[0], gt_turn=true)
    for k in range(len(gt) + 1):
        if k == len(gt) or k >= len(pred):          # recording ends inside the turn: agreed with all of it
            return {**r, "outcome": "exact", "error": 0, "lower_bound": False, "pred_turn": true}
        g, p = gt[k], pred[k]
        if k < n and p == g:
            continue
        if p == ASK:
            return {**r, "outcome": "asked", "error": None, "lower_bound": False, "pred_turn": None}
        done = net(gt[:k])
        if k < n:
            if p in (FWD, STOP):
                # the recording sometimes overshoots and corrects (e.g. ← ← → ←): judge by the heading reached
                err = abs(true - done)
                kind = "exact" if err == 0 else "too_big" if abs(done) > abs(true) and done * true > 0 else "too_small"
                return {**r, "outcome": kind, "error": err, "lower_bound": False, "pred_turn": done}
            if k == 0:
                return {**r, "outcome": "wrong_way", "error": None, "lower_bound": False, "pred_turn": None}
            return {**r, "outcome": "turned_back", "error": abs(true - done) + 15, "lower_bound": True, "pred_turn": None}
        # k == n: the recording stops turning here
        if p in (FWD, STOP):
            return {**r, "outcome": "exact", "error": 0, "lower_bound": False, "pred_turn": true}
        return {**r, "outcome": "too_big", "error": 15, "lower_bound": True,
                "pred_turn": None}


def rule_turn(rec, gt) -> dict:
    n = opening(gt)
    true = net(gt[:n])
    b = (rec or {}).get("bearing", {}).get("eye_fingertip")
    r = dict(gt_first=SYM[gt[0]], gt_turn=true)
    if b is None:
        return {**r, "pred_first": "none", "first_ok": False, "outcome": "no_answer", "error": None,
                "lower_bound": False, "pred_turn": None}
    steps = 0 if abs(b) < 7.5 else int(math.copysign(math.floor(abs(b) / 15 + 0.5), b))
    pf = FWD if steps == 0 else LEFT if steps > 0 else RIGHT
    pred_turn = 15 * steps
    out = {**r, "pred_first": SYM[pf], "first_ok": pf == gt[0], "pred_turn": pred_turn, "lower_bound": False}
    if true and pred_turn and (true > 0) != (pred_turn > 0):
        return {**out, "outcome": "wrong_way", "error": None}
    err = abs(true - pred_turn)
    return {**out, "outcome": "exact" if err == 0 else "too_small" if abs(pred_turn) < abs(true) else "too_big",
            "error": err}


def always_right(gt) -> dict:
    n = opening(gt)
    true = net(gt[:n])
    err = abs(true - (-15))
    return dict(gt_first=SYM[gt[0]], pred_first="→", first_ok=gt[0] == RIGHT, gt_turn=true, pred_turn=-15,
                outcome="wrong_way" if true > 0 else ("exact" if err == 0 else "off"),
                error=None if true > 0 else err, lower_bound=False)


# ---------------------------------------------------------------- tables
def pc(a, b) -> str:
    if not b:
        return "–"
    s = f"{a}/{b} ({100 * a / b:.0f}%)"
    return s + " ⚠" if b < 10 else s


def turn_row(rs: list) -> dict:
    n = len(rs)
    within = sum(1 for r in rs if r["error"] is not None and not r["lower_bound"] and r["error"] <= 15)
    maybe = sum(1 for r in rs if r["lower_bound"] and r["error"] is not None and r["error"] <= 15)
    errs = [r["error"] for r in rs if r["error"] is not None and not r["lower_bound"]]
    lb = [r["error"] for r in rs if r["error"] is not None]
    return {"n": n, "first_move": pc(sum(r["first_ok"] for r in rs), n),
            "within_15": pc(within, n) + (f" (+{maybe} at least 15)" if maybe else ""),
            "mean_error_deg": f"{sum(errs) / len(errs):.1f} (n={len(errs)})" if errs else "–",
            "mean_error_incl_at_least": (f"≥{sum(lb) / len(lb):.1f} (n={len(lb)})" if lb else "–"),
            "wrong_way": pc(sum(r["outcome"] == "wrong_way" for r in rs), n),
            "too_small": sum(r["outcome"] == "too_small" for r in rs),
            "too_big": sum(r["outcome"] in ("too_big", "turned_back") for r in rs),
            "asked": sum(r["outcome"] == "asked" for r in rs),
            "no_answer": sum(r["outcome"] == "no_answer" for r in rs),
            "_k": (sum(r["first_ok"] for r in rs), within, n)}


def md_table(rows: list[dict], cols: list[str]) -> str:
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |")
    return "\n".join(out)


# ---------------------------------------------------------------- steps
def step0(eps) -> dict:
    out = {}
    targets = {"A_raw": {"real": (69, 74), "syn1": (213, 260)}, "C_raw": {"real": (20, 74), "syn1": (158, 260)}}
    for name, tg in targets.items():
        s = load_samples(name)
        got = {}
        for dom in ("real", "syn1"):
            ks = [k for k in s if eps[k]["domain"] == dom and k[0] in RAW]
            got[dom] = (sum(s[k][0][0] == s[k][1][0] for k in ks), len(ks))
        out[name] = {"got": got, "target": tg, "match": got == tg}
    return out


def first_turn_results(eps, model_samples: dict, rule: dict, masked: dict) -> list[dict]:
    """One row per (model, input, episode) for every pointing episode."""
    rows = []
    for model, s in model_samples.items():
        for k, (gt, pred, _) in s.items():
            e = eps[k]
            if not e["pointing"]:
                continue
            rows.append({"model": model, "input": "normal", **meta(e), **first_turn(gt, pred)})
    for k, e in eps.items():
        if e["pointing"] and k in rule:
            rows.append({"model": "D", "input": "normal", **meta(e), **rule_turn(rule[k], e["actions"])})
    for model, s in masked.items():
        for k, (gt, pred, _) in s.items():
            e = eps[k]
            if e["pointing"]:
                rows.append({"model": model, "input": "person_hidden", **meta(e), **first_turn(gt, pred)})
    for k, e in eps.items():
        if e["pointing"] and any(k in s for s in masked.values()):
            rows.append({"model": "always right", "input": "person_hidden", **meta(e), **always_right(e["actions"])})
    return rows


def meta(e) -> dict:
    return {k: e[k] for k in ("domain", "subset", "episode_id", "category", "in_view", "named", "instruction")}


def route(gt, pred) -> dict:
    """Step 4: every action, teacher-forced."""
    per = {t: [0, 0] for t in (FWD, LEFT, RIGHT, STOP)}
    for g, p in zip(gt, pred):
        per[g][0] += g == p
        per[g][1] += 1
    stop = (pred[-1] == STOP) if gt and gt[-1] == STOP else None
    early = sum(1 for g, p in zip(gt, pred) if g != STOP and p == STOP)
    return {"all_actions_ok": sum(g == p for g, p in zip(gt, pred)), "n_actions": len(gt),
            **{f"{n}_ok": per[t][0] for t, n in ((FWD, "fwd"), (LEFT, "left"), (RIGHT, "right"), (STOP, "stop"))},
            **{f"{n}_n": per[t][1] for t, n in ((FWD, "fwd"), (LEFT, "left"), (RIGHT, "right"), (STOP, "stop"))},
            "stop_on_time": stop, "early_stops": early, "asks": sum(p == ASK for p in pred)}


def rows_where(rows, **kw):
    return [r for r in rows if all((r[k] == v) if not callable(v) else v(r[k]) for k, v in kw.items())]


SPLITS = [("all", {}), ("in view", {"in_view": True}), ("out of view", {"in_view": False}),
          ("in view unknown", {"in_view": lambda v: v is None}), ("named", {"named": True}),
          ("not named", {"named": False})]
CATS = ["core", "long_horizon", "ambiguity", "multistep"]


def step2_tables(rows) -> tuple[list, list]:
    t, short = [], []
    for dom in ("real", "syn"):
        d = [r for r in rows if r["input"] == "normal" and (r["domain"] == "real") == (dom == "real")]
        for model in ("A", "B", "C", "D"):
            for split, kw in SPLITS + [(f"cat: {c}", {"category": c}) for c in CATS]:
                rs = rows_where(d, model=model, **kw)
                if not rs:
                    continue
                t.append({"domain": dom, "model": model, "split": split, **turn_row(rs)})
                if split == "all":
                    short.append(t[-1])
    return t, short


def step3_table(rows) -> list:
    t = []
    for dom in ("real", "syn"):
        hidden_eps = {(r["subset"], r["episode_id"]) for r in rows
                      if r["input"] == "person_hidden" and (r["domain"] == "real") == (dom == "real")}
        for model, inp in (("A", "normal"), ("A", "person_hidden"), ("B", "normal"), ("B", "person_hidden"),
                           ("always right", "person_hidden")):
            rs = [r for r in rows if r["model"] == model and r["input"] == inp
                  and (r["subset"], r["episode_id"]) in hidden_eps]
            if rs:
                t.append({"domain": dom, "model": model, "input": inp, **turn_row(rs)})
    return t


def step4_table(eps, full: dict) -> tuple[list, list]:
    t, rows = [], []
    groups = {"real": lambda e: e["domain"] == "real", "syn1": lambda e: e["domain"] == "syn1" and e["subset"] != AMB,
              "syn2": lambda e: e["domain"] == "syn2", "syn3": lambda e: e["domain"] == "syn3"}
    for model, s in full.items():
        for k, (gt, pred, _) in s.items():
            if k in eps:
                rows.append({"model": model, **meta(eps[k]), **route(gt, pred)})
    for g, f in groups.items():
        for model in full:
            rs = [r for r in rows if r["model"] == model and f(eps[(r["subset"], r["episode_id"])])]
            if not rs:
                continue
            sm = lambda c: sum(r[c] for r in rs)  # noqa: E731
            st = [r["stop_on_time"] for r in rs if r["stop_on_time"] is not None]
            t.append({"group": g, "model": model, "episodes": len(rs),
                      "all actions": pc(sm("all_actions_ok"), sm("n_actions")),
                      "forward": pc(sm("fwd_ok"), sm("fwd_n")), "left": pc(sm("left_ok"), sm("left_n")),
                      "right": pc(sm("right_ok"), sm("right_n")), "stop": pc(sm("stop_ok"), sm("stop_n")),
                      "stops on time": pc(sum(st), len(st)),
                      "episodes with a wrong early stop": pc(sum(r["early_stops"] > 0 for r in rs), len(rs)),
                      "wrong asks (any step)": pc(sum(r["asks"] > 0 for r in rs), len(rs)) if model == "B" else "–"})
    return t, rows


def main():
    eps = load_episodes()
    s0 = step0(eps)
    (HERE / "step0.json").write_text(json.dumps(s0, indent=1))
    print("STEP 0", json.dumps(s0))
    A = {**load_samples("A_raw"), **load_samples("A_amb")}
    C = {**load_samples("C_raw"), **load_samples("C_amb")}
    B = load_samples("B_raw")
    rule = {(r["subset"], r["episode_id"]): r for f in ("/home/agra/deictic/review/data/pointing_baselines.json",
            str(RUNS / "D_rule_extra.json")) if Path(f).exists() for r in json.loads(Path(f).read_text())}
    masked = {"A": load_samples("A_mask", MASK), "B": load_samples("B_mask", MASK)}
    rows = first_turn_results(eps, {"A": A, "B": B, "C": C}, rule, masked)
    t2, short = step2_tables(rows)
    t3 = step3_table(rows)
    full = {"A": study_full("streamvln-all"), "B": B, "C": study_full("base")}
    t4, r4 = step4_table(eps, full)
    out = {"step2": t2, "step3": t3, "step4": t4}
    (HERE / "tables.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    cols2 = ["domain", "model", "split", "n", "first_move", "within_15", "mean_error_deg", "mean_error_incl_at_least", "wrong_way", "too_small",
             "too_big", "asked", "no_answer"]
    md = ["# Open-loop tables (generated by code/score.py)", "", "⚠ = under 10 episodes, too small to trust", "",
          "## Step 2: first turn, pointing episodes", "", md_table(t2, cols2), "",
          "## Step 3: person hidden under a grey box (first move from frame 0)", "",
          md_table(t3, ["domain", "model", "input", "n", "first_move", "within_15", "mean_error_deg", "wrong_way"]),
          "", "## Step 4: the rest of the route (teacher-forced)", "", md_table(t4, list(t4[0]) if t4 else [])]
    (HERE / "tables.md").write_text("\n".join(md))
    # results.csv: one row per model x input x episode
    by = defaultdict(dict)
    for r in rows:
        by[(r["model"], r["input"], r["subset"], r["episode_id"])].update(r)
    for r in r4:
        by[(r["model"], "normal", r["subset"], r["episode_id"])].update(r)
    cols = ["model", "input", "domain", "subset", "episode_id", "category", "in_view", "named", "instruction",
            "gt_first", "pred_first", "first_ok", "gt_turn", "pred_turn", "outcome", "error", "lower_bound",
            "all_actions_ok", "n_actions", "fwd_ok", "fwd_n", "left_ok", "left_n", "right_ok", "right_n", "stop_ok",
            "stop_n", "stop_on_time", "early_stops", "asks"]
    with (HERE / "results.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        for k in sorted(by, key=lambda k: (str(k[0]), k[1], k[2], k[3])):
            w.writerow(by[k])
    print(f"tables.md, tables.json, results.csv ({len(by)} rows) written")


if __name__ == "__main__":
    main()
