"""Build one self-contained full report: reports/report_<HHMM>.md (or ..._final.md).

  python3 score.py && python3 make_report.py [--final]

Everything needed to understand the evaluation is in the one file: what was tested and why, the simulator and
robot loop, each method (with its training data), the eval set (category breakdown, start distances, every
episode), the metric rules, the plain-English findings (notes.md, written by hand), all result tables
(tables.md from score.py), extra breakdowns, every failure with its reason, every "?" event, falls, skipped
episodes, the run timeline and the known caveats. Paste it into an assistant and ask anything.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import statistics as st
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
RUNS = HERE / "runs"
sys.path.insert(0, str(HERE))
import score as S  # noqa: E402

RUN_OF = {"1.": "all", "2.": "r1ask", "3.": "ray", "5.": "r1block", "4.": "base",
          "6.": "everything-yolo-ask"}
SHORT = {"all": "Everything", "r1ask": "r1 ask", "ray": "Ray", "r1block": "r1 block", "base": "Original",
         "everything-yolo-ask": "YOLO ask"}
JOBS = [("all", "1. Everything adapter", 180), ("r1ask", "2. BiD-VLN r1, asking", 180),
        ("ray", "3. Ray + planner", 180), ("r1block", "5. BiD-VLN r1, ? blocked", 180),
        ("base", "4. Original StreamVLN", 180), ("v4-r1ask", "SYN-v4 test: r1 asking", 40),
        ("v4-r1block", "SYN-v4 test: r1 ? blocked", 40),
        ("everything-yolo-ask", "6. Everything + YOLO-World ask rule", 180),
        ("v4-everything-yolo-ask", "SYN-v4 test: Everything + YOLO ask", 40)]
GROUP_TEXT = {
    "core": "Core pointing: one person points at one target (+ clutter). Unseen house. 15 per block A/B/C/D.",
    "long_horizon": "Long horizon: far targets (scripted paths 4.5-14 m), often out of view / around corners. Unseen house.",
    "multistep": "Multistep: first leg pointed ('that/those/there'), then 1-2 named legs ('then turn right and go to "
                 "the black dustbin'). Unseen house.",
    "no_pointing": "No pointing: the person is there but does not point; the instruction names a unique object. "
                   "Unseen house.",
    "pair_clear": "Two objects, clear: the twin of an unclear scene (same house, start pose, person and target) "
                  "with the look-alike placed well away from the pointing line (> 25 deg), so the pointing is "
                  "clear. Held-out episodes in the TRAINING houses (HM3D).",
    "pair_unclear": "Two objects, unclear: target + 1 look-alike, both close to the pointing line (second-best "
                    "angle < 10 deg) and the instruction does not single one out (gesture only, or a name both "
                    "share, e.g. two vases). The right behaviour is to ask; a model that cannot ask must guess. "
                    "Success needs the robot to end at the intended target, not the look-alike. TRAINING houses.",
    "v4_clear": "SYN-v4 confirm pairs, clear member (unseen house).",
    "v4_unclear": "SYN-v4 confirm pairs, unclear member (unseen house): the robot should ask 'this one?' and get a yes.",
}


def count(p):
    return sum(1 for l in p.read_text().splitlines() if l.strip()) if p.exists() else 0


def status(job):
    if job.endswith("everything-yolo-ask"):
        n, f = count(RUNS / job / "results.jsonl"), count(RUNS / job / "frozen.txt")
        return "finished" if n + f >= (40 if job.startswith("v4-") else 180) else "partial (afternoon of 18 Dec)"
    c = RUNS / f".claim-{job}"
    if (c / "done").exists() or (job == "ray" and count(RUNS / "ray" / "results.jsonl") >= 180):
        return "finished"
    pid = (c / "pid").read_text().strip() if (c / "pid").exists() else ""
    if pid and os.path.exists(f"/proc/{pid}"):
        return "running (" + ((c / "by").read_text().strip() if (c / "by").exists() else "") + ")"
    return "not started" if not (RUNS / job).exists() else "paused / waiting for a free GPU"


def yes(v):
    return str(v) == "True"


def pct(k, n):
    return f"{k}/{n} ({100 * k / n:.0f}%)" if n else "-"


def med(xs):
    xs = [x for x in xs if x is not None]
    return f"{st.median(xs):.2f}" if xs else "-"


def start_dist(e, spec, eps_by_pair):
    sx, sy = spec["robot"]["start_xy"]
    t = spec["goal"]["face_point"] if e["group"] == "multistep" else spec["target"]["point"]
    spot = spec["goal"]["xy"]
    if e["group"] in ("pair_unclear",):
        twin = eps_by_pair.get(e.get("pair_id"))
        spot = twin or spot
    return min(math.hypot(sx - t[0], sy - t[1]), math.hypot(sx - spot[0], sy - spot[1]))


def path_len(wps):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(wps, wps[1:]))


def outcome(r):
    if r is None or r.get("status") != "scored":
        return "-"
    d = float(r["final_dist_m"])
    if yes(r["success_1m"]):
        return f"OK {d:.1f}"
    k = S.fail_kind({**r, "status": "scored", "success_1m": False, "fell": yes(r["fell"]),
                     "stopped": yes(r["stopped"]), "wrong_object": yes(r["wrong_object"]),
                     "reached_no_stop": yes(r["reached_no_stop"])})
    code = {"fell / crashed": "FELL", "stopped at the wrong object": "WRONG", "stopped short / off target": "SHORT",
            "passed the target, stopped too far": "PASSED", "never stopped": "NOSTOP",
            "ray method could not start": "NORAY"}[k]
    return code if code in ("FELL", "NORAY") else f"{code} {d:.1f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--tag", default="", help="file name suffix, e.g. method6 -> report_HHMM_method6.md")
    a = ap.parse_args()
    out = HERE / "reports" / (f"report_{time.strftime('%H%M')}_final.md" if a.final
                              else f"report_{time.strftime('%H%M')}{'_' + a.tag if a.tag else ''}.md")
    out.parent.mkdir(exist_ok=True)
    ev = json.loads((HERE / "eval_set.json").read_text())
    ev4 = json.loads((HERE / "eval_v4.json").read_text())
    eps, eps4 = ev["episodes"], ev4["episodes"]
    specs = S.load_specs(eps + eps4)
    twin_spot = {}
    for e in eps:
        if e["group"] == "pair_clear":
            twin_spot[e["pair_id"]] = specs[e["episode_id"]]["goal"]["xy"]
    rows = list(csv.DictReader(open(HERE / "episodes.csv")))
    R = defaultdict(dict)       # (set, run) -> episode_id -> row
    for r in rows:
        run = RUN_OF[r["method"][:2]]
        R[(r["set"], run)][r["episode_id"]] = r
    runs_main = [m for m, _ in S.METHODS if ("main", m) in R]
    md = []
    W = md.append

    # ------------------------------------------------------------------ header
    W(f"# Mid-review closed-loop evaluation: {'FINAL REPORT' if a.final else 'progress report'} "
      f"({time.strftime('%a %d %b %Y, %H:%M')})")
    W("")
    W("Project: deictic (pointing) navigation for a Unitree Go2 robot dog. A person points and says e.g. \"Go to "
      "that chair and stop\"; the robot must walk to the object the person means and stop there. This report is "
      "the closed-loop test in simulation for the mid-review (Fri 18 Dec, 4 pm). It is self-contained: every "
      "number, definition and caveat needed to interpret the results is in this file.")
    W("")
    W("Contents: 1 status · 2 findings in plain English · 3 what was tested · 4 simulator and robot loop · "
      "5 methods · 6 eval set · 7 metric rules · 8 result tables · 9 extra breakdowns · 10 asking events · "
      "11 falls · 12 failures, every one · 13 skipped episodes · 14 every episode, every method · "
      "15 run timeline · 16 caveats · 17 files")
    W("")

    # ------------------------------------------------------------------ 1 status
    W("## 1. Run status")
    W("")
    W("| job | episodes scored | froze twice (skipped) | status |")
    W("|---|---|---|---|")
    for job, label, n in JOBS:
        W(f"| {label} | {count(RUNS / job / 'results.jsonl')}/{n} | {count(RUNS / job / 'frozen.txt')} | {status(job)} |")
    W("")
    W("Methods that are not finished are also compared on only the episodes every method finished (section 8).")
    W("")

    # ------------------------------------------------------------------ 2 notes
    W("## 2. Findings in plain English")
    W("")
    notes = HERE / "notes.md"
    W(re.sub(r"^## .*\n", "", notes.read_text().strip()) if notes.exists() else "(not written yet)")
    W("")

    m6 = HERE / "method6.md"
    if m6.exists():
        W("## 2a. Method 6 (Everything + YOLO-World ask rule), added on the afternoon of 18 Dec")
        W("")
        W("Section 2 was written before method 6 existed and covers methods 1-5 only.")
        W("")
        W(re.sub(r"^# .*\n", "", m6.read_text().strip()).replace("\n## ", "\n### "))
        W("")
    summ = HERE / "summary.md"
    if a.final and summ.exists():
        W("## 2b. summary.md (the short result, as delivered)")
        W("")
        W(re.sub(r"^# .*\n", "", summ.read_text().strip()).replace("\n## ", "\n### "))
        W("")

    # ------------------------------------------------------------------ 3 what
    W("## 3. What was tested and why")
    W("")
    W("- Question: in closed loop (the model drives the robot and sees the result of its own moves), how well do "
      "our fine-tuned models follow pointing instructions, compared with the original StreamVLN and with a "
      "simple geometric baseline (eye-to-fingertip ray + path planner)? Does the BiD-VLN model's ability to ask "
      "(\"?\") help when the pointing is unclear?")
    W("- Rules set for this test: closed loop in Isaac Sim; no training and no new data; same episodes and the same "
      "start poses for every method; fixed eval set (seed 18), never changed after the first run; groups in the "
      "training houses and in the unseen house are reported separately and never averaged; if a number is "
      "missing it is reported as missing, never guessed.")
    W("")

    # ------------------------------------------------------------------ 4 sim
    W("## 4. Simulator and robot loop")
    W("")
    W("- **Simulator:** NVIDIA Isaac Sim / Isaac Lab, Unitree Go2 with Isaac Lab's learned walking policy "
      "(flat-terrain velocity policy), on the workstation (RTX 4080 SUPER 16 GB). Houses are scanned HM3D / "
      "Matterport3D meshes; props (target, look-alikes, clutter) are added as objects; the person is an animated "
      "digital human who points, speaks and lowers the arm, with an invisible capsule collider (radius 0.22 m).")
    W("- **Camera:** the robot's head camera, 15 Hz, the newest frame is sent to the model at each decision.")
    W("- **Model loop** (as StreamVLN's own real-robot client): (1) send the newest frame (+ instruction) to the "
      "policy server and get up to 4 actions; (2) add them to a goal pose: forward = +25 cm, left / right = "
      "+/-15 deg, STOP = 0; the goal moves from the previous goal; (3) a PD controller (10 Hz, the real client's "
      "gains; speed caps 0.6 m/s and 1.0 rad/s) walks there until within 10 cm / 0.1 rad, then back to (1). A "
      "goal not reached in 8 s is given up and the model is asked again.")
    W("- **Episode ends** at STOP, a fall / body contact, 90 s after the start signal, or 60 model calls.")
    W("- **Fall / body hit:** Isaac Lab's termination rule: more than 1 N of contact force on the robot's body "
      "(base), i.e. the body touched something (a wall, furniture, a prop, the person) or the robot fell. Leg "
      "contacts do not count. Every such episode is a failure.")
    W("- **No obstacle-avoidance layer** for the model methods: the model's own actions are executed. A small "
      "'gait supervisor' only gives a short push when the walking policy freezes in place for 0.8 s.")
    W("- **Policy server** on the aberdeen GPU server, reached through an SSH tunnel; the simulator waits for the "
      "model at every step (no real-time pressure on the model). All StreamVLN models: 4-bit weights, fp16 "
      "compute, sdpa attention, greedy decoding (do_sample=False, num_beams=1), StreamVLN's own fine-tuned "
      "SigLIP vision tower reloaded after the LoRA set-up (checked in every server log). Same precision as the "
      "earlier 45/60 run.")
    W("- **Instruction text** ends with a period, as in training (the earlier 45/60 run sent it without one).")
    W("")

    # ------------------------------------------------------------------ 5 methods
    W("## 5. Methods")
    W("")
    W("| # | method | what it is | trained on |")
    W("|---|---|---|---|")
    W("| 1 | Everything adapter (`streamvln-all-lora`) | StreamVLN-7B + LoRA (r=64), 4 actions per call | "
      "SYN-v1 train (core, long horizon, no pointing, ambiguity), SYN-v2 train (multistep, multistep named), "
      "SYN-v3 train (core, recovery), the real robot sessions S1-R1 + S2/S3-R2 repeated 5x, plus 2,000 RxR "
      "and 1,000 DeePoint-QA replay records. 15,624 samples, 1 epoch = 1,953 steps (10 h 14 min). |")
    W("| 2 | BiD-VLN r1, asking (`bidvln-r1-lora`) | starts from the Everything adapter; adds a fifth answer "
      "\"?\" (ask). In this test: if the model's most likely next token is \"?\", the robot stops, the simulated "
      "person answers, and the model continues. At most one question per episode | the same navigation data "
      "(half of the synthetic replay), the real sessions x3, and SYN-v4 confirm / mixed / colour-named pairs x3 "
      "(ask-then-walk episodes; every training answer is a \"yes\"; there are NO \"no\" answers in training). "
      "11,105 samples, 1 epoch = 1,388 steps. |")
    W("| 2b | r1 asking + scripted recovery | same runs as 2, but an episode rescued by the scripted turn after a "
      "\"no\" counts as the success it ended in. The main r1 result is 2 (model only), because r1 never saw a "
      "\"no\" in training | - |")
    W("| 3 | Ray + planner (no model) | geometric baseline: a ray from the person's eye through the index "
      "fingertip to the floor; A* path on the house map (props and person blocked) to the free spot nearest the "
      "ray's floor hit; walk there and stop. Uses privileged simulator information (exact eye / fingertip "
      "positions, the map). Cannot handle 'no pointing' instructions or the named legs of multistep | none |")
    W("| 4 | Original StreamVLN | the public StreamVLN-7B real-world checkpoint, no training on our data | - |")
    W("| 5 | BiD-VLN r1, \"?\" blocked | the r1 model with the \"?\" token forbidden during decoding, so it must "
      "always act | as 2 |")
    W("| 6 | Everything + YOLO-World ask rule (`everything-yolo-ask`) | method 1's model and server settings. Just before "
      "the first forward step the robot stands still, takes 3 pictures, and the real robot's own rule (`ask.py`, "
      "YOLO-World yolov8x-worldv2, majority of 3) decides whether to ask; then method 2's simulated person and "
      "confirmation line. At most one question per episode | as 1; it never saw the confirmation line |")
    W("| 6b | method 6 + scripted recovery | as 2b | - |")
    W("")
    W("**The simulated person** (methods 2 / 2b only): when r1 asks, it looks at which object the robot is "
      "facing (smallest angle between the robot's heading and the object). It answers \"yes\" if that is the "
      "intended target, otherwise \"no\". It is ALWAYS correct; a real person would sometimes be wrong or unclear. "
      "On yes: the line \"The person says: \"Yes, that one\". The person confirmed the object you were facing.\" "
      "(the training wording) is added and the model continues. On no: a scripted turn to the remaining candidate "
      "closest to the pointing direction (it may be the wrong one), plus the same confirmation line; the episode "
      "is marked 'corrected after a no'.")
    W("")
    W("Shortcut NOT used: the plan was to copy r1-asking results into r1-blocked for episodes where r1 never asked "
      "(both should act the same until the first \"?\"). A check showed the simulator is not exactly repeatable "
      "(about 0.3 deg heading difference at the first call between runs; 1 of 3 test episodes gave identical "
      "actions), so every r1-blocked episode was run for real. No result is copied.")
    W("")

    # ------------------------------------------------------------------ 6 eval set
    W("## 6. The eval set")
    W("")
    W(f"Fixed set of {len(eps)} episodes (`eval_set.json`, seed {ev['meta']['seed']}) + a separate SYN-v4 set of "
      f"{len(eps4)} episodes (`eval_v4.json`). Built by `build_eval_set.py`: from each pool, a seeded shuffle, "
      "then a greedy pick that always takes the episode whose target class and person are least used so far. "
      f"Pool sizes: {json.dumps(ev['meta']['pools'])}. None of these episodes was used in training.")
    W("")
    W("**Houses.** 'Unseen house' = Matterport3D `17DRP5sb8fy`, never used in training (the only Matterport house "
      "we have). 'Training house' = the 3 HM3D houses used for training data (00337-CFVBbU9Rsyb, "
      "00770-NBg5UqG3di3, 00861-GLAQ4DNUx5U); the pair episodes there are held out, but the rooms were seen.")
    W("")
    W("**Taxonomy** (from the real data collection): condition T0 floor spot (\"Go there\") | T1 dustbin | T2 chair | "
      "T3 shoes | T4 standing fan | T5 broom (with brooms of other colours as distractors) | T6 door | TX other "
      "object (basket, bucket, stool, plant, box, sign, vase). Block A = target in view, gesture only; B = in view, "
      "gesture + name; C = out of view, gesture only; D = out of view, gesture + name ('in view' = target inside "
      "the camera image at the start pose). near = target within about 1 m of the person (\"Come ...\"), far = "
      "more than 2 m (\"Go ...\").")
    W("")
    by_group = defaultdict(list)
    for e in eps + eps4:
        by_group[e["group"]].append(e)
    W("Start distance = from the robot's start to the target (min of the object's centre and the scripted stop "
      "spot). Scripted path = the expert route's length; for unclear scenes it is 0 because the scripted "
      "episode stops at the start to ask (their clear twin's stop spot is used for scoring).")
    W("")
    W("| group | n | house | env(s) | people | start distance to target, m (median / min / max) | scripted path, m (median) |")
    W("|---|---|---|---|---|---|---|")
    for g in ["core", "long_horizon", "multistep", "no_pointing", "pair_clear", "pair_unclear", "v4_clear", "v4_unclear"]:
        es = by_group.get(g, [])
        if not es:
            continue
        sd = [start_dist(e, specs[e["episode_id"]], twin_spot) for e in es]
        pl = [path_len(specs[e["episode_id"]]["goal"]["waypoints"]) for e in es]
        envs = Counter(e["env"] for e in es)
        W(f"| {g} | {len(es)} | {es[0]['house']} | {', '.join(f'{k} ({v})' for k, v in envs.items())} | "
          f"{len({e['person'] for e in es})} | {st.median(sd):.1f} / {min(sd):.1f} / {max(sd):.1f} | {st.median(pl):.1f} |")
    W("")
    for g in ["core", "long_horizon", "multistep", "no_pointing", "pair_clear", "pair_unclear", "v4_clear", "v4_unclear"]:
        es = by_group.get(g, [])
        if not es:
            continue
        W(f"**{g}** ({len(es)}): {GROUP_TEXT[g]}")
        W("")
        W(f"- target class: {dict(sorted(Counter(e['target_class'] for e in es).items()))}")
        W(f"- condition: {dict(sorted(Counter(e['condition'] for e in es).items()))}; block: "
          f"{dict(sorted(Counter(e['block'] for e in es).items()))}; in view {sum(bool(e['in_view']) for e in es)}, "
          f"named {sum(bool(e['named']) for e in es)}, near {sum(bool(e['near']) for e in es)}")
        if g == "multistep":
            legs = Counter(len(specs[e["episode_id"]]["goal"].get("legs") or []) or
                           (e["instruction"].count(", then") + 1) for e in es)
            W(f"- legs per instruction: {dict(sorted(legs.items()))}")
        ex = list(dict.fromkeys(e["instruction"] for e in es))[:4]
        W(f"- example instructions: " + "; ".join(f"\"{x}\"" for x in ex))
        if g in ("pair_unclear", "v4_unclear"):
            W(f"- look-alike candidates per scene: {dict(Counter(len(e.get('candidates') or []) for e in es))} "
              "(every scene: the target + 1 look-alike)")
        W("")

    # ------------------------------------------------------------------ 7 rules
    W("## 7. Metric rules (exactly as scored by score.py)")
    W("")
    W("```")
    W(S.__doc__.split("Rules", 1)[1].strip() if "Rules" in S.__doc__ else S.__doc__)
    W("```")
    W("")
    W("Why the 1 m rule uses min(centre, spot): the scripted (expert) route stops about 1 m in front of the object "
      "(core median 0.97 m from the centre; 24/60 core routes end more than 1 m from the centre), so a pure "
      "'1 m from the centre' rule would fail the expert itself; a pure 'spot' rule would fail a robot that reaches "
      "the object from the other side. A 3 m radius (usual in VLN benchmarks with ~10 m routes) is NOT used: our "
      "episodes start a median 2-5 m from the target (core out of view: 26/30 start within 3 m), so 3 m would count "
      "standing still as success.")
    W("")

    # ------------------------------------------------------------------ 8 tables
    W("## 8. Result tables (score.py)")
    W("")
    W(re.sub(r"^# .*\n", "", (HERE / "tables.md").read_text().strip()))
    W("")

    # ------------------------------------------------------------------ 9 breakdowns
    W("## 9. Extra breakdowns (success within 1 m, main set; model-only for r1 asking)")
    W("")

    def sx(r):
        return yes(r.get("success_model_only_1m") if r["method"][:2] in ("2.", "6.") else r["success_1m"])

    def brk(title, groups, keyf, order=None):
        W(f"### {title}")
        W("")
        W("| " + " | ".join(["value"] + [SHORT[m] for m in runs_main]) + " |")
        W("|" + "---|" * (len(runs_main) + 1))
        vals = set()
        for m in runs_main:
            for r in R[("main", m)].values():
                if r["group"] in groups and r["status"] == "scored":
                    vals.add(keyf(r))
        for v in (order or sorted(vals, key=str)):
            if v not in vals:
                continue
            cells = []
            for m in runs_main:
                rs = [r for r in R[("main", m)].values() if r["group"] in groups and r["status"] == "scored"
                      and keyf(r) == v]
                cells.append(pct(sum(sx(r) for r in rs), len(rs)))
            W(f"| {v} | " + " | ".join(cells) + " |")
        W("")

    brk("Core, by block (A in view gesture only, B in view + name, C out of view gesture only, D out of view + name)",
        ("core",), lambda r: r["block"], ["A", "B", "C", "D"])
    brk("Core + long horizon, by target class", ("core", "long_horizon"), lambda r: r["target_class"])
    brk("Core, near vs far", ("core",), lambda r: "near" if yes(r["near"]) else "far")
    sd_of = {e["episode_id"]: start_dist(e, specs[e["episode_id"]], twin_spot) for e in eps}
    bins = lambda d: "< 2 m" if d < 2 else "2-4 m" if d < 4 else "4-6 m" if d < 6 else ">= 6 m"
    brk("Unseen-house pointing groups (core, long horizon, multistep), by start distance to the target",
        ("core", "long_horizon", "multistep"), lambda r: bins(sd_of[r["episode_id"]]), ["< 2 m", "2-4 m", "4-6 m", ">= 6 m"])
    brk("Two-object pairs, by training house", ("pair_clear", "pair_unclear"), lambda r: r["episode_id"].split("-")[3]
        if False else next(e["env"] for e in eps if e["episode_id"] == r["episode_id"]))
    W("### Why episodes failed, by group (counts of failed episodes)")
    W("")
    W("| method | group | failed | " + " | ".join(S.KINDS) + " |")
    W("|" + "---|" * (len(S.KINDS) + 3))
    for m in runs_main:
        for g in ["core", "long_horizon", "multistep", "no_pointing", "pair_clear", "pair_unclear"]:
            rs = [r for r in R[("main", m)].values() if r["group"] == g and r["status"] == "scored"]
            if not rs:
                continue
            ks = [None if yes(r["success_1m"]) else outcome(r).split()[0] for r in rs]
            names = {"FELL": S.KINDS[0], "WRONG": S.KINDS[1], "SHORT": S.KINDS[2], "PASSED": S.KINDS[3],
                     "NOSTOP": S.KINDS[4], "NORAY": S.KINDS[5]}
            kk = [names.get(k) for k in ks if k]
            W(f"| {SHORT[m]} | {g} | {len(kk)}/{len(rs)} | " + " | ".join(str(kk.count(k)) for k in S.KINDS) + " |")
    W("")
    W("### Median final distance (m) of FAILED episodes that stopped (not fell), by group")
    W("")
    W("| method | " + " | ".join(["core", "long_horizon", "multistep", "no_pointing", "pair_clear", "pair_unclear"]) + " |")
    W("|---|---|---|---|---|---|---|")
    for m in runs_main:
        cells = []
        for g in ["core", "long_horizon", "multistep", "no_pointing", "pair_clear", "pair_unclear"]:
            ds = [float(r["final_dist_m"]) for r in R[("main", m)].values() if r["group"] == g and r["status"] == "scored"
                  and not yes(r["success_1m"]) and not yes(r["fell"]) and yes(r["stopped"])]
            cells.append(f"{med(ds)} (n={len(ds)})")
        W(f"| {SHORT[m]} | " + " | ".join(cells) + " |")
    W("")

    # ------------------------------------------------------------------ 10 asks
    W("## 10. Every \"?\" (ask) event")
    W("")
    W("| method | set | episode | group | p(?) at the ask, or the YOLO rule's reason (pictures) | robot faced | answer | "
      "after a no, turned to | result | final dist m |")
    W("|---|---|---|---|---|---|---|---|---|---|")
    n_ask = 0
    for setname, asker in (("main", "r1ask"), ("v4", "r1ask"), ("main", "everything-yolo-ask"), ("v4", "everything-yolo-ask")):
        run = ("v4-" if setname == "v4" else "") + asker
        for eid, r in sorted(R[(setname, asker)].items()):
            if not yes(r.get("asked")):
                continue
            det = json.loads((RUNS / run / "episodes" / f"{eid}.json").read_text())
            ask = (det.get("asks") or [{}])[0]
            pa = (f"{ask.get('rule')} ({ask.get('votes')}/3)" if asker != "r1ask" else
                  f"{max([d.get('p_ask') or 0 for d in det.get('decisions', [])] or [0]):.2f}")
            n_ask += 1
            W(f"| {SHORT[asker]} | {setname} | {eid} | {r['group']} | {pa} | {ask.get('faced')} | {ask.get('answer')} | "
              f"{ask.get('turned_to') or '-'} | {'success' if yes(r['success_1m']) else 'fail: ' + (r['why_failed'] or '')} | "
              f"{float(r['final_dist_m']):.2f} |")
    if not n_ask:
        W("| (none yet) | | | | | | | | | |")
    W("")
    W("p(?) = the model's probability of \"?\" at the first action token of the call where it asked. r1 asks only "
      "when \"?\" is its single most likely token (greedy), not with the open-loop threshold 0.477. For "
      "reference, open-loop on the same model: \"?\" was the most likely token in 36/150 SYN-v2 held-out "
      "ambiguous pairs and 24/40 SYN-v4 test ambiguous pairs.")
    W("")

    # ------------------------------------------------------------------ 11 falls
    W("## 11. Falls / body hits")
    W("")
    W("| method | unseen house | training house |")
    W("|---|---|---|")
    for m in runs_main:
        rs = [r for r in R[("main", m)].values() if r["status"] == "scored"]
        f = lambda h: pct(sum(yes(r["fell"]) for r in rs if r["house"] == h), sum(r["house"] == h for r in rs))
        W(f"| {SHORT[m]} | {f('unseen house')} | {f('training house')} |")
    W("")
    pts = []
    for m in runs_main:
        if m == "ray":
            continue
        for eid, r in R[("main", m)].items():
            if r["status"] != "scored" or not yes(r["fell"]) or "mp3d" not in eid:
                continue
            tr = json.loads((RUNS / m / "episodes" / f"{eid}.json").read_text())["trajectory"]
            j = next((p for p, q in zip(tr, tr[1:]) if math.hypot(q[1] - p[1], q[2] - p[2]) / max(q[0] - p[0], 1e-3) > 1.5), None)
            if j:
                pts.append((j[1], j[2]))
    if pts:
        g = S.geom("mp3d-17DRP5sb8fy@0")
        cl = Counter((round(x), round(y)) for x, y in pts)
        W(f"Where model falls start in the unseen house (first moment the robot moves faster than 1.5 m/s, i.e. is "
          f"thrown; {len(pts)} falls with such a moment; rounded to 1 m):")
        W("")
        W("| x, y (m) | falls | house objects within 1.2 m |")
        W("|---|---|---|")
        for (x, y), n in cl.most_common(6):
            objs = sorted({(o.get("category") or "?").split("#")[0] for o in g.objects.values()
                           if (o.get("center") or o.get("centroid")) and
                           math.hypot((o.get("center") or o.get("centroid"))[0] - x,
                                      (o.get("center") or o.get("centroid"))[1] - y) < 1.2} - {"remove", "unknown"})
            W(f"| {x}, {y} | {n} | {', '.join(objs[:8]) or '-'} |")
        W("")
        W("Reading: the falls are not tip-overs in open space; the robot walks into the house's own furniture "
          "(not our props) and the physics throws it. The ray method plans around these on the map; the models "
          "have no avoidance layer.")
        W("")

    # ------------------------------------------------------------------ 12 failures
    W("## 12. Every failure, with its reason (success within 1 m)")
    W("")
    for m in runs_main:
        fs = [r for r in R[("main", m)].values() if r["status"] == "scored" and not yes(r["success_1m"])]
        W(f"### {dict(S.METHODS)[m]}: {len(fs)} failures")
        W("")
        W("| episode | group | instruction | reason |")
        W("|---|---|---|---|")
        for r in sorted(fs, key=lambda r: (r["group"], r["episode_id"])):
            W(f"| {r['episode_id']} | {r['group']} | {r['instruction']} | {r['why_failed']} |")
        W("")
    for m in ("r1ask", "r1block", "everything-yolo-ask"):
        fs = [r for r in R[("v4", m)].values() if r["status"] == "scored" and not yes(r["success_1m"])]
        if R[("v4", m)]:
            W(f"### SYN-v4, {SHORT[m]}: {len(fs)} failures")
            W("")
            W("| episode | group | instruction | reason |")
            W("|---|---|---|---|")
            for r in sorted(fs, key=lambda r: (r["group"], r["episode_id"])):
                W(f"| {r['episode_id']} | {r['group']} | {r['instruction']} | {r['why_failed']} |")
            W("")

    # ------------------------------------------------------------------ 13 skipped
    W("## 13. Skipped / not run episodes")
    W("")
    W("Isaac Sim (Kit) sometimes freezes mid-episode (the policy server answers, the simulator stops). A watchdog "
      "kills a frozen run and retries; an episode that freezes twice is skipped (frozen.txt) and not scored. "
      "A chunk (one house + one person) gets 3 tries; if 3 different episodes freeze in the same chunk, its "
      "remaining episodes are left unrun and re-run at the end if time allows.")
    W("")
    W("| job | froze twice (skipped) | not run yet |")
    W("|---|---|---|")
    for job, label, n in JOBS:
        if not (RUNS / job).exists():
            continue
        es = eps4 if job.startswith("v4-") else eps
        done = set()
        if (RUNS / job / "results.jsonl").exists():
            done = {json.loads(l)["episode_id"] for l in (RUNS / job / "results.jsonl").read_text().splitlines() if l.strip()}
        fr = [l.split()[0] for l in (RUNS / job / "frozen.txt").read_text().splitlines() if l.strip()] \
            if (RUNS / job / "frozen.txt").exists() else []
        left = [e["episode_id"] for e in es if e["episode_id"] not in done and e["episode_id"] not in fr]
        W(f"| {label} | {', '.join(fr) or '-'} | {len(left)}{' (' + ', '.join(left) + ')' if 0 < len(left) <= 6 else ''} |")
    W("")

    # ------------------------------------------------------------------ 14 matrix
    W("## 14. Every episode, every method")
    W("")
    W("Codes: OK d = success, final distance d m; FELL = fell / body hit; WRONG d = stopped at a wrong object; "
      "SHORT d = stopped short or off target; PASSED d = came within 1 m earlier but stopped too far; NOSTOP d = "
      "never stopped (time / call limit); NORAY = ray method could not start; - = not run (yet), skipped, or "
      "frozen. 'start' = start distance to the target (m). r1 ask column: '?' marks an episode where it asked.")
    W("")
    W("| episode | group | house | cond/block | start | instruction | " + " | ".join(SHORT[m] for m in runs_main) + " |")
    W("|" + "---|" * (6 + len(runs_main)))
    for e in eps:
        eid = e["episode_id"]
        cells = []
        for m in runs_main:
            r = R[("main", m)].get(eid)
            c = outcome(r)
            if m in S.ASKERS and r is not None and yes(r.get("asked")):
                c += f" ?{r.get('ask_answer')}"
            cells.append(c)
        W(f"| {eid} | {e['group']} | {'unseen' if e['house'] == 'unseen house' else 'training'} | "
          f"{e['condition']}/{e['block']}{'/near' if e['near'] else ''} | {sd_of[eid]:.1f} | {e['instruction']} | "
          + " | ".join(cells) + " |")
    W("")
    if R[("v4", "r1ask")] or R[("v4", "r1block")]:
        W("SYN-v4 set:")
        W("")
        W("| episode | group | instruction | r1 ask | r1 block | YOLO ask |")
        W("|---|---|---|---|---|---|")
        for e in eps4:
            eid = e["episode_id"]
            ra = R[("v4", "r1ask")].get(eid)
            ca = outcome(ra) + (f" ?{ra.get('ask_answer')}" if ra is not None and yes(ra.get("asked")) else "")
            ry = R[("v4", "everything-yolo-ask")].get(eid)
            cy = outcome(ry) + (f" ?{ry.get('ask_answer')}" if ry is not None and yes(ry.get("asked")) else "")
            W(f"| {eid} | {e['group']} | {e['instruction']} | {ca} | {outcome(R[('v4', 'r1block')].get(eid))} | {cy} |")
        W("")

    # ------------------------------------------------------------------ 15 timeline
    W("## 15. Run timeline (from the queue logs)")
    W("")
    W("```")
    for f in ("queue-ray.log", "queue-5811.log", "queue-5812.log"):
        p = HERE / f
        if p.exists():
            for l in p.read_text().splitlines():
                if re.search(r"queue \S+: (start|rc|done)|stream .* (stops|done)|stopped our policy server", l):
                    W(f"{f.split('.')[0]}: {l}")
    W("```")
    W("")
    W("Hardware: Isaac Sim on the workstation (RTX 4080 SUPER 16 GB; two simulator processes at once, 11.8 GB). "
      "Policy servers on aberdeen: stream A = GPU 2 (RTX 5000 16 GB; peak 11.5 GB on the longest episode), "
      "stream B = GPU 1 (Quadro RTX 6000 24 GB) once it was free. Checkpoint and code hashes were checked "
      "identical on both GPUs. A 3-episode cross-GPU check gave identical actions in 1 of 3 episodes (the "
      "differences come from the simulator not being exactly repeatable), so each method is kept on one GPU:")
    W("")
    W("| job | GPU |")
    W("|---|---|")
    for j, gg in [("1. Everything", "GPU 2"), ("2. r1 asking (main set)", "GPU 1"), ("3. Ray", "no GPU model"),
                  ("5. r1 ? blocked", "GPU 2"), ("4. Original StreamVLN", "GPU 1 (see below)"),
                  ("SYN-v4 r1 asking / r1 blocked", "GPU 2"),
                  ("6. Everything + YOLO ask (both sets; YOLO-World on the same GPU)", "GPU 2")]:
        W(f"| {j} | {gg} |")
    W("")
    W("The original StreamVLN's first 32 episodes (+1 frozen) ran on GPU 2 (03:04-03:55) before it was paused for "
      "priority; it resumed on GPU 1 at 06:00. That broke the one-GPU rule, so those episodes are moved to "
      "runs/base-gpu2-first/ (kept, not scored) and re-run on GPU 1 after the rest (fill_gaps.sh). Until that "
      "re-run is done, the Original column has fewer episodes. Note: the same r1 adapter served 'asking' on GPU 1 "
      "and '? blocked' on GPU 2, so r1 asking vs r1 blocked differences include any GPU difference as well as "
      "simulator noise.")
    fl = HERE / "fill_gaps.log"
    if fl.exists():
        W("")
        W("```")
        W(fl.read_text().strip())
        W("```")
    W("")

    # ------------------------------------------------------------------ 16 caveats
    W("## 16. Caveats and deviations from the plan")
    W("")
    for c in [
        "The simulated person always answers correctly (section 5). Real answers would be noisier.",
        "r1 asks only when \"?\" is its single most likely token (greedy); the open-loop threshold 0.477 was not used "
        "in closed loop.",
        "r1 never saw a \"no\" in training; the scripted turn after a \"no\" is not the model's behaviour, so the main "
        "r1 row counts those episodes as failures (model only).",
        "Success rule changed during the test design (before the full run): min(distance to the object's centre, "
        "distance to the scripted stop spot) <= 1 m; see section 7 for why.",
        "Instruction now ends with \".\" as in training; the earlier 45/60 run had no period.",
        "The earlier 45/60 (75%) closed-loop result used a different, skewed set (one house, first 60 episodes "
        "in ID order) and a different model; it is NOT mixed into these tables.",
        "The simulator is not exactly repeatable: re-running an episode can give a slightly different path. "
        "Differences of a few episodes between two methods are within this noise.",
        "Kit freezes: frozen-twice episodes are skipped and listed (section 13).",
        "Two-object pair scenes are in the training houses (held-out episodes, seen rooms); everything else is in "
        "the one unseen house. Results for the two are never averaged. With one unseen house, results may not "
        "generalise to other houses.",
        "No obstacle avoidance for the models; the ray baseline uses the simulator's exact map, eye and fingertip "
        "positions (privileged information a real robot would not have).",
        "The 'near hit' collision measure is an estimate from the saved 10 Hz path, not a contact sensor.",
        "The original StreamVLN was split across two GPUs by mistake (section 15); its GPU-2 episodes are re-run on GPU 1.",
        "The file GPU1_FREE (the agreed signal that GPU 1 was free) was not found on aberdeen; stream B was started "
        "on the user's word plus nvidia-smi showing GPU 1 empty.",
        "Method 6 ran in the afternoon as two simulators on one copy of the model (separate memories; a test with "
        "recorded frames gave identical actions alone and interleaved). Its Isaac runs mix groups differently.",
        "Aberdeen refused new SSH connections twice during the night; one server start hung and was restarted by "
        "hand (no episode affected).",
    ]:
        W(f"- {c}")
    W("")

    # ------------------------------------------------------------------ 17 files
    W("## 17. Files (results/midreview/closed_loop/)")
    W("")
    for f, d in [("reports/", "these reports, one per time"),
                 ("episodes.csv", "one row per episode per method, every metric (incl. 1.5 m / 3 m, closest distances "
                                  "to wall / prop / person, first-turn errors, ask fields)"),
                 ("tables.md", "the result tables (section 8)"), ("notes.md", "the plain-English findings (section 2)"),
                 ("eval_set.json, eval_v4.json", "the fixed eval sets"),
                 ("runs/<method>/results.jsonl", "raw per-episode results from the simulator"),
                 ("runs/<method>/episodes/<id>.json", "trajectory (10 Hz), every model call (pose, actions, text, "
                                                      "p(?)), ask events, ray details"),
                 ("runs/<method>/run.log, server_check.txt, frozen.txt", "run log, server checks (hashes, precision, "
                                                                         "vision tower), skipped episodes"),
                 ("runs/<method>/failures.mp4", "(final report) every failure with a title card giving the reason"),
                 ("runs/<method>/videos/", "every episode's video: on the workstation only (5 GB; aberdeen's disk is full)"),
                 ("build_eval_set.py, score.py, make_report.py, run_method.sh, queue.sh, mr_server.sh", "the code"),
                 ("../../../data_pipeline/synthetic/closed_loop.py", "the simulator client (robot loop, ray method, "
                                                                     "simulated person)"),
                 ("../../../training/streamvln/policy_server.py", "the policy server (BiD-VLN mode)"),
                 ("../../../training/streamvln/policy_server_yoloask.py, yolo_ask_robot_code/", "method 6's server, and "
                  "the robot's ask rule files it imports (branch feat/ask-which-one)"),
                 ("backup-before-method6/", "tables, csv, reports and code as they were before method 6")]:
        W(f"- `{f}`: {d}")
    W("")
    out.write_text("\n".join(md) + "\n")
    print(out, f"{out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
