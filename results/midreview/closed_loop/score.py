"""Score the mid-review closed-loop runs: episodes.csv, tables.md (+ failures.mp4 per method with --videos).

  python3 results/midreview/closed_loop/score.py [--videos]

Reads eval_set.json / eval_v4.json, the plan specs, and runs/<run>/results.jsonl + episodes/<id>.json.
Rules (distances on the floor, robot base position at the end of the episode):
  intended target   the object the person means: target.point; multistep: the last landmark (goal.face_point)
  target spot       where the scripted route stops in front of the intended target (spec goal.xy). The route
                    stops about 1 m from the object's centre (core median 0.97 m, 24/60 over 1 m), so the
                    centre alone would fail even the script. Unclear SYN-v2 scenes end where the script asks,
                    so they use their clear twin's spot (same start, same target)
  distance          min(distance to the object's centre, distance to the target spot): a robot is at the
                    target when it is close to the object or where the script stands, whichever side it came from
  success           the robot said STOP (or the ray method stopped), did not fall, and its distance is within
                    1 m (also 1.5 m). Unclear scenes: also nearer the intended target than its
                    look-alike, else it is "wrong object" and a fail, for every method
  reached_no_stop   came within 1 m of the target spot at some point, but did not succeed
  wrong_object      stopped, and the nearest object (target, look-alikes, other props) is not the intended one
                    and is within 1 m
  first_turn_err    heading when the robot has first moved 10 cm from its start vs the direction of the scripted
                    route's first straight piece (also vs the straight line to the target)
  multistep         pointing_part: came within 1 m of the first leg's stop spot (goal.first_leg.xy); whole: success
  BiD-VLN r1        asked (any "?"), answer yes / no; "model only" counts "corrected after a no" episodes as fails
  collisions        No method had an obstacle-avoidance layer (the ray method plans around props and the person on the
                    map; the models only have what they learned). Two measures, both from what was saved:
                    body_hit  the episode ended because the robot's body touched something (Isaac Lab's base-contact
                              rule, > 1 N on the body: a wall, prop or the person, or a fall). Logged as "fell".
                              Leg contacts do not end the episode
                    near_hit  a proxy from the 10 Hz path: the robot's centre came within 0.15 m of a wall (the Go2
                              is 0.31 m wide, so its side is touching; the scripted routes never come closer than
                              0.25 m), within 0.40 m of a prop that is not the target, or within 0.45 m of the person
                    collision_free_success = success within 1 m and neither of the two
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
RUNS = HERE / "runs"
METHODS = [("all", "1. Everything adapter (streamvln-all)"), ("r1ask", "2. BiD-VLN r1, asking"),
           ("ray", "3. Ray + planner (no model)"), ("r1block", "5. BiD-VLN r1, ? blocked"),
           ("base", "4. Original StreamVLN"), ("everything-yolo-ask", "6. Everything + YOLO-World ask rule")]
ASKERS = {"r1ask": ("2b", "2b. BiD-VLN r1, asking + scripted recovery"),      # headline = model only
          "everything-yolo-ask": ("6b", "6b. Everything + YOLO ask + scripted recovery")}
COLS = [("core in view (unseen house)", lambda e: e["group"] == "core" and e["in_view"]),
        ("core out of view (unseen house)", lambda e: e["group"] == "core" and not e["in_view"]),
        ("long horizon (unseen house)", lambda e: e["group"] == "long_horizon"),
        ("multistep (unseen house)", lambda e: e["group"] == "multistep"),
        ("no pointing (unseen house)", lambda e: e["group"] == "no_pointing"),
        ("two objects clear (training house)", lambda e: e["group"] == "pair_clear"),
        ("two objects unclear (training house)", lambda e: e["group"] == "pair_unclear")]
V4COLS = [("SYN-v4 clear (unseen house)", lambda e: e["group"] == "v4_clear"),
          ("SYN-v4 unclear (unseen house)", lambda e: e["group"] == "v4_unclear")]
UNCLEAR = ("pair_unclear", "v4_unclear")
WALL_M, PROP_M, PERSON_M = 0.15, 0.40, 0.45
_GEO = {}


def geom(env):
    if env not in _GEO:
        import sys
        sys.path.insert(0, str(REPO / "data_pipeline" / "synthetic"))
        from scene_geom import SceneGeom
        _GEO[env] = SceneGeom(env)
    return _GEO[env]


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def load_specs(eps):
    want, out = defaultdict(set), {}
    for e in eps:
        want[e["chunk"]].add(e["episode_id"])
    for chunk, ids in want.items():
        for line in (REPO / chunk).read_text().splitlines():
            if line.strip():
                s = json.loads(line)
                if s["episode_id"] in ids:
                    out[s["episode_id"]] = s
    return out


def score(e, spec, res, det, spot=None):
    """One episode of one method -> a dict of columns."""
    row = {k: e.get(k) for k in ("episode_id", "group", "house", "category", "condition", "target_class", "block",
                                  "in_view", "named", "near", "instruction")}
    if res is None or det is None:
        return {**row, "status": "not run"}
    traj = det["trajectory"]
    px, py = traj[-1][1], traj[-1][2]
    sx, sy, syaw = det["start"]
    multistep = e["group"] == "multistep"
    tgt = spec["goal"]["face_point"][:2] if multistep else spec["target"]["point"][:2]
    pointed = spec["target"]["point"][:2]
    spot = spot or spec["goal"]["xy"]
    d_center = math.hypot(px - tgt[0], py - tgt[1])
    d_spot = math.hypot(px - spot[0], py - spot[1])
    d = min(d_center, d_spot)
    stopped, fell = res["end_reason"] == "stop", res["fell"]
    objs = [("TARGET", tgt)]
    for c in (spec.get("ambiguity") or {}).get("candidates", []):
        objs.append((c["name"], c["point"][:2]))
    for p in spec["props"]:
        if p["role"] != "target" and not (multistep and math.hypot(p["xy"][0] - tgt[0], p["xy"][1] - tgt[1]) < 0.05):
            objs.append((p["name"], p["xy"]))
    if multistep:   # the pointed object is a prop with role target: keep it as a wrong object for the final stop
        objs.append(("pointed object", pointed))
    near = min(objs, key=lambda o: math.hypot(px - o[1][0], py - o[1][1]))
    d_near = math.hypot(px - near[1][0], py - near[1][1])
    wrong = stopped and near[0] != "TARGET" and d_near <= 1.0
    look = [c["point"][:2] for c in (spec.get("ambiguity") or {}).get("candidates", [])]
    nearer_lookalike = any(math.hypot(px - c[0], py - c[1]) < d_center for c in look)
    ok_obj = not (e["group"] in UNCLEAR and nearer_lookalike)
    succ = {r: stopped and not fell and d <= r and ok_obj for r in (1.0, 1.5, 3.0)}
    min_d = min(min(math.hypot(s[1] - spot[0], s[2] - spot[1]), math.hypot(s[1] - tgt[0], s[2] - tgt[1])) for s in traj)
    # first turn: heading once 10 cm from the start
    ft = next((s for s in traj if math.hypot(s[1] - sx, s[2] - sy) >= 0.10), None)
    wps = spec["goal"]["waypoints"]
    route = math.atan2(wps[1][1] - wps[0][1], wps[1][0] - wps[0][0]) if len(wps) > 1 else None
    line = math.atan2(pointed[1] - sy, pointed[0] - sx)
    asks = det.get("asks") or []
    out = {**row, "status": "scored", "end_reason": res["end_reason"], "stopped": stopped, "fell": fell,
           "final_dist_m": round(d, 3), "final_dist_center_m": round(d_center, 3), "final_dist_spot_m": round(d_spot, 3), "success_1m": succ[1.0], "success_1.5m": succ[1.5], "success_3m": succ[3.0],
           "reached_no_stop": min_d <= 1.0 and not succ[1.0], "wrong_object": wrong or (stopped and not ok_obj),
           "nearest_object": near[0], "min_dist_m": round(min_d, 3), "came_within_3m": min_d <= 3.0,
           "first_turn_err_route_deg": None if ft is None or route is None else round(math.degrees(abs(wrap(ft[3] - route))), 1),
           "first_turn_err_line_deg": None if ft is None else round(math.degrees(abs(wrap(ft[3] - line))), 1),
           "pointing_part_done": (min(math.hypot(s[1] - spec["goal"]["first_leg"]["xy"][0], s[2] - spec["goal"]["first_leg"]["xy"][1])
                                      for s in traj) <= 1.0) if multistep else None,
           "asked": bool(asks), "ask_answer": asks[0]["answer"] if asks else None,
           "corrected_after_no": bool(asks) and asks[0]["answer"] == "no",
           "ask_faced": asks[0]["faced"] if asks else None,
           "turned_to_target_after_no": asks[0].get("turned_to_target") if asks and asks[0]["answer"] == "no" else None,
           "ask_faced_off_deg": asks[0].get("faced_off_deg") if asks else None,
           **yolo_fields(det),
           "p_ask_first_call": (det["decisions"][0].get("p_ask") if det.get("decisions") else None),
           "ray_why": det.get("ray_why"), "ray_hit_to_target_m": (det.get("ray") or {}).get("hit_to_target_m"),
           "copied_from": res.get("copied_from"),
           "n_calls": res.get("n_calls"), "path_m": res.get("path_m"), "wall_s": res.get("wall_s")}
    g = geom(spec["env"])
    wall = min(g.clearance((s[1], s[2])) for s in traj)
    others = [p["xy"] for p in spec["props"] if p["role"] != "target"]
    prop = min([math.hypot(s[1] - q[0], s[2] - q[1]) for s in traj for q in others] or [math.inf])
    hx, hy = spec["human"]["xy"][:2]
    person = min(math.hypot(s[1] - hx, s[2] - hy) for s in traj)
    near_hit = wall < WALL_M or prop < PROP_M or person < PERSON_M
    out.update(min_wall_clear_m=round(wall, 3), min_other_prop_m=round(prop, 3) if prop < math.inf else None,
               min_person_m=round(person, 3), body_hit=bool(fell), near_hit=near_hit,
               near_hit_what=",".join(w for w, c in (("wall", wall < WALL_M), ("prop", prop < PROP_M),
                                                     ("person", person < PERSON_M)) if c) or None,
               any_hit=bool(fell) or near_hit)
    out["collision_free_success_1m"] = out["success_1m"] and not out["any_hit"]
    out["success_model_only_1m"] = out["success_1m"] and not out["corrected_after_no"]
    out["success_model_only_1.5m"] = out["success_1.5m"] and not out["corrected_after_no"]
    out["success_model_only_3m"] = out["success_3m"] and not out["corrected_after_no"]
    return out


def yolo_fields(det):
    """Method 6: the robot rule's check before the first forward step, and YOLO-World's log at every model call."""
    ds = det.get("decisions") or []
    if not any("yolo" in d for d in ds):
        return {}
    c = next((d["check"] for d in ds if "check" in d), None)
    ys = [d["yolo"] for d in ds if d.get("yolo")]
    a = (det.get("asks") or [None])[0]
    return {"yolo_target": ds[0].get("ask_target"), "yolo_checked": c is not None, "yolo_ask": bool(c and c["ask"]),
            "yolo_reason": c and c["reason"], "yolo_votes": c and c["votes"],
            "yolo_held_stop": a.get("held_stop") if a else None,
            "yolo_calls": len(ys), "yolo_calls_rule_true": sum(y["ask"] for y in ys),
            "yolo_latency_ms_median": sorted(y["latency_ms"] for y in ys)[len(ys) // 2] if ys else None,
            "yolo_check_latency_s": c and c["latency_s"]}


def reason(r):
    if r["status"] != "scored":
        return "not run"
    if r["fell"]:
        return "the robot fell"
    if r["end_reason"] == "no_ray_plan":
        return f"ray method could not start: {r['ray_why']}"
    if r["corrected_after_no"] and r["success_1m"]:
        return "asked about the wrong object; succeeded only after the scripted turn"
    if r["wrong_object"]:
        return f"stopped at the wrong object ({r['nearest_object']}), {r['final_dist_m']:.1f} m from the target"
    if not r["stopped"]:
        return (f"reached the target but did not stop ({r['end_reason']})" if r["reached_no_stop"] else
                f"never stopped ({r['end_reason']}), ended {r['final_dist_m']:.1f} m from the target")
    if r["reached_no_stop"]:
        return f"passed the target, stopped {r['final_dist_m']:.1f} m from the target"
    return f"stopped {r['final_dist_m']:.1f} m from the target (needs 1 m)"


def fail_kind(r):
    """One short category per failed episode (success within 1 m = no category)."""
    if r.get("status") != "scored" or r.get("success_1m"):
        return None
    if r["fell"]:
        return "fell / crashed"
    if r["end_reason"] == "no_ray_plan":
        return "ray method could not start"
    if r["wrong_object"]:
        return "stopped at the wrong object"
    if not r["stopped"]:
        return "never stopped"
    if r["reached_no_stop"]:
        return "passed the target, stopped too far"
    return "stopped short / off target"


KINDS = ["fell / crashed", "stopped at the wrong object", "stopped short / off target",
         "passed the target, stopped too far", "never stopped", "ray method could not start"]


def frac(rows, key):
    rs = [r for r in rows if r.get("status") == "scored"]
    k = sum(bool(r[key]) for r in rs)
    return f"{k}/{len(rs)} ({100 * k / len(rs):.0f}%)" if rs else "-"


def failures_video(method, rows, path):
    import cv2
    import imageio.v2 as imageio
    import numpy as np
    W, H = 1280, 600
    fails = [r for r in rows if r.get("status") == "scored" and not r["success_1m"]]
    if not fails:
        return 0
    def fit(img):
        h, w = img.shape[:2]
        s = min(W / w, H / h)
        img = cv2.resize(img, (int(w * s) // 2 * 2, int(h * s) // 2 * 2))
        out = np.zeros((H, W, 3), np.uint8)
        y, x = (H - img.shape[0]) // 2, (W - img.shape[1]) // 2
        out[y:y + img.shape[0], x:x + img.shape[1]] = img
        return out
    with imageio.get_writer(path, fps=15, codec="libx264", quality=7, macro_block_size=8) as w:
        for i, r in enumerate(fails):
            card = np.zeros((H, W, 3), np.uint8)
            lines = [f"{method}: failure {i + 1}/{len(fails)}", r["episode_id"], f"{r['group']} ({r['house']})",
                     f'"{r["instruction"]}"', "Why: " + reason(r)]
            for k, s in enumerate(lines):
                cv2.putText(card, s[:110], (30, 120 + 60 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.8 if k else 1.0,
                            (235, 235, 235) if k != 4 else (120, 160, 255), 2, cv2.LINE_AA)
            for _ in range(30):
                w.append_data(card)
            v = RUNS / r["_run"] / "videos" / f"{r['episode_id']}.mp4"
            if v.exists():
                for k, fr in enumerate(imageio.get_reader(v)):
                    if k % 2 == 0:                      # 2x speed
                        w.append_data(fit(fr))
    return len(fails)


def table(rows_by, methods, cols, key):
    head = "| method | " + " | ".join(c for c, _ in cols) + " |"
    out = [head, "|" + "---|" * (len(cols) + 1)]
    for m, label in methods:
        rows = rows_by.get(m)
        if rows is None:
            continue
        out.append(f"| {label} | " + " | ".join(frac([r for r in rows if f(r)], key) for _, f in cols) + " |")
    return "\n".join(out)


def ask_rates(by):
    """Who asked where: clear vs unclear scenes, and what the robot faced when it asked (both asking methods)."""
    md = ["", "## Ask rate and what the robot faced when it asked", "",
          "Faced the target = the answer was \"yes\" (the simulated person says yes exactly when the object nearest the "
          "robot's heading is the intended one).", "",
          "| method | set | asked in unclear scenes | asked in clear scenes | asked in all other groups | asks | faced the "
          "target at the ask | of those asks: success, model only | success incl. scripted recovery |",
          "|---|---|---|---|---|---|---|---|---|"]
    for m in ASKERS:
        for name, u, c in (("main", "pair_unclear", "pair_clear"), ("v4", "v4_unclear", "v4_clear")):
            rs = [r for r in by.get((name, m), []) if r.get("status") == "scored"]
            if not rs:
                continue
            a = [dict(r, _y=r["ask_answer"] == "yes") for r in rs if r["asked"]]
            g = lambda f: frac([r for r in rs if f(r["group"])], "asked")
            md.append(f"| {dict(METHODS)[m]} | {name} | {g(lambda x: x == u)} | {g(lambda x: x == c)} | "
                      f"{g(lambda x: x not in (u, c))} | {len(a)} | {frac(a, '_y')} | {frac(a, 'success_model_only_1m')} | "
                      f"{frac(a, 'success_1m')} |")
    return md


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", action="store_true", help="also write runs/<method>/failures.mp4")
    ap.add_argument("--prefix", default="", help="run folder prefix, e.g. test-")
    a = ap.parse_args()
    sets = [("main", json.loads((HERE / "eval_set.json").read_text())["episodes"], ""),
            ("v4", json.loads((HERE / "eval_v4.json").read_text())["episodes"], "v4-")]
    all_rows, by = [], {}
    for name, eps, sub in sets:
        specs = load_specs(eps)
        for m, label in METHODS:
            run = f"{a.prefix}{sub}{m}"
            d = RUNS / run
            if not (d / "results.jsonl").exists():
                continue
            res = {}
            for line in (d / "results.jsonl").read_text().splitlines():
                if line.strip():
                    j = json.loads(line)
                    res[j["episode_id"]] = j
            rows = []
            for e in eps:
                p = d / "episodes" / f"{e['episode_id']}.json"
                det = json.loads(p.read_text()) if p.exists() else None
                spot = None
                if e["group"] == "pair_unclear":
                    twin = next(x for x in eps if x.get("pair_id") == e["pair_id"] and x["group"] == "pair_clear")
                    spot = specs[twin["episode_id"]]["goal"]["xy"]
                r = score(e, specs[e["episode_id"]], res.get(e["episode_id"]), det, spot)
                r.update(method=label, set=name, _run=run)
                r["why_failed"] = None if r.get("success_1m") else reason(r)
                rows.append(r)
            by[(name, m)] = rows
            all_rows += rows
    if not all_rows:
        print("nothing scored yet")
        return
    keys = ["set", "method"] + [k for k in all_rows[0] if k not in ("set", "method", "_run")]
    for r in all_rows:
        for k in r:
            if k not in keys and k != "_run":
                keys.append(k)
    out_csv = HERE / f"{a.prefix}episodes.csv"
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(all_rows)
    md = [f"# Closed-loop mid-review results ({a.prefix or 'full'})", "",
          "Success = STOP within 1 m of the intended target: of its centre or of the spot where the scripted route "
          "stops in front of it (unclear scenes: and not nearer the look-alike). "
          "Counts are of scored episodes. Training-house and unseen-house groups are separate columns and are never "
          "averaged. BiD-VLN r1 asking: main row = model only (episodes rescued by the scripted turn after a 'no' "
          "count as fails); the scripted-recovery row counts them as the success they ended in.", ""]
    main_rows = {m: by[("main", m)] for m, _ in METHODS if ("main", m) in by}
    methods = list(METHODS)
    for m, (_, label) in ASKERS.items():
        if m in main_rows:
            main_rows[m + "+"] = main_rows[m]
            methods.insert([x for x, _ in methods].index(m) + 1, (m + "+", label))
    # success_3m / came_within_3m stay in episodes.csv only: our episodes start a median 2-5 m from the target
    # (core out of view: 26/30 start within 3 m), so a 3 m radius would count standing still as success.
    for key, title in (("success_1m", "within 1 m"), ("success_1.5m", "within 1.5 m")):
        mk = {m: [dict(r, **{key: r.get(key.replace("success_", "success_model_only_"))}) for r in rows] if m in ASKERS
              else rows for m, rows in main_rows.items()}
        md += [f"## Success, STOP {title}", "", table(mk, methods, COLS, key), ""]
        if key == "success_1m":
            mk_main = mk
    n_scored = {m: sum(r.get("status") == "scored" for r in rows) for m, rows in main_rows.items()}
    md += ["## Episodes finished per method", "", "| method | finished | of which copied from r1 asking |", "|---|---|---|"]
    for m, label in methods:
        if m in main_rows:
            md.append(f"| {label} | {n_scored[m]}/{len(main_rows[m])} | "
                      f"{sum(bool(r.get('copied_from')) for r in main_rows[m])} |")
    md.append("")
    if any(n < len(rows) for (m, rows), n in zip(main_rows.items(), n_scored.values())):
        common = set.intersection(*[{r["episode_id"] for r in rows if r.get("status") == "scored"}
                                    for rows in main_rows.values()])
        cm = {m: [dict(r) for r in rows if r["episode_id"] in common] for m, rows in mk_main.items()}
        md += [f"## Success within 1 m, only the {len(common)} episodes every method above finished", "",
               "Not every model finished every episode, so this table compares them on the same episodes.", "",
               table(cm, methods, COLS, "success_1m"), ""]
    for key, title in (("reached_no_stop", "Reached the target (within 1 m) but did not succeed"),
                       ("wrong_object", "Stopped at the wrong object")):
        md += [f"## {title}", "", table(main_rows, [m for m in METHODS], COLS, key), ""]
    md += ["## Why episodes failed (success within 1 m), counts of failed episodes", "",
           "| method | failed | " + " | ".join(KINDS) + " |", "|" + "---|" * (len(KINDS) + 2)]
    for m, label in METHODS:
        rs = [r for r in main_rows.get(m, []) if r.get("status") == "scored"]
        if rs:
            ks = [fail_kind(r) for r in rs]
            md.append(f"| {label} | {sum(k is not None for k in ks)}/{len(rs)} | " +
                      " | ".join(str(ks.count(k)) for k in KINDS) + " |")
    md.append("")
    md += ["## Collisions", "",
           "No method had an obstacle-avoidance layer. The ray method plans a path around props and the person on the "
           "map; the models avoid things only through what they learned. Body hit = the episode ended because the "
           "robot's body touched something (Isaac Lab's base-contact rule, also counted as 'fell'). Near hit = from "
           f"the saved path: centre within {WALL_M} m of a wall (the robot's side touching), {PROP_M} m of a "
           f"non-target prop or {PERSON_M} m of the person. Near hit is an estimate, not a contact sensor.", "",
           "| method | finished | body hit | near hit: wall | near hit: prop | near hit: person | any hit | "
           "success within 1 m | success within 1 m, no hit |", "|---|---|---|---|---|---|---|---|---|"]
    for m, label in METHODS:
        rs = [r for r in main_rows.get(m, []) if r.get("status") == "scored"]
        if not rs:
            continue
        has = lambda w: [dict(r, _w=bool(r["near_hit_what"]) and w in r["near_hit_what"]) for r in rs]
        md.append(f"| {label} | {len(rs)} | {frac(rs, 'body_hit')} | {frac(has('wall'), '_w')} | "
                  f"{frac(has('prop'), '_w')} | {frac(has('person'), '_w')} | {frac(rs, 'any_hit')} | "
                  f"{frac(rs, 'success_1m')} | {frac(rs, 'collision_free_success_1m')} |")
    md += ["", "## Success within 1 m with no hit", "", table(main_rows, METHODS, COLS, "collision_free_success_1m"), ""]
    md += ["## Final distance and first turn (medians)", "", "| method | group | final distance m | first-turn error vs route deg | vs straight line deg |", "|---|---|---|---|---|"]
    for m, label in METHODS:
        for c, f in COLS:
            rs = [r for r in main_rows.get(m, []) if f(r) and r.get("status") == "scored"]
            if not rs:
                continue
            med = lambda xs: f"{sorted(xs)[len(xs) // 2]:.2f}" if xs else "-"
            md.append(f"| {label} | {c} | {med([r['final_dist_m'] for r in rs])} | "
                      f"{med([r['first_turn_err_route_deg'] for r in rs if r['first_turn_err_route_deg'] is not None])} | "
                      f"{med([r['first_turn_err_line_deg'] for r in rs if r['first_turn_err_line_deg'] is not None])} |")
    md += ["", "## Multistep", "", "| method | pointing part done | whole instruction done |", "|---|---|---|"]
    for m, label in METHODS:
        rs = [r for r in main_rows.get(m, []) if r["group"] == "multistep"]
        if rs:
            md.append(f"| {label} | {frac(rs, 'pointing_part_done')} | {frac(rs, 'success_1m')} |")
    for name, asker, title in [(n, a_, t) for a_, t in (("r1ask", "BiD-VLN r1 asking"),
                                                        ("everything-yolo-ask", "6. Everything + YOLO-World ask rule, asking"))
                               for n in ("main", "v4")]:
        rows = by.get((name, asker))
        if not rows:
            continue
        groups = sorted({r["group"] for r in rows})
        md += ["", f"## {title} ({name} set)", "", "| group | asked | answer no | success, model only | success incl. scripted recovery |", "|---|---|---|---|---|"]
        for g in groups:
            rs = [r for r in rows if r["group"] == g]
            md.append(f"| {g} | {frac(rs, 'asked')} | {frac(rs, 'corrected_after_no')} | {frac(rs, 'success_model_only_1m')} | {frac(rs, 'success_1m')} |")
    md += ask_rates(by)
    v4 = {m: by[("v4", m)] for m in ("r1ask", "r1block", "everything-yolo-ask") if ("v4", m) in by}
    if v4:
        mk = dict(v4)
        for m in ASKERS:
            if m in v4:
                mk[m] = [dict(r, success_1m=r.get("success_model_only_1m")) for r in v4[m]]
                mk[m + "+"] = v4[m]
        md += ["", "## SYN-v4 confirm pairs (unseen house, separate test)", "",
               table(mk, [("r1ask", "BiD-VLN r1, asking (model only)"), ("r1ask+", "BiD-VLN r1, asking + scripted recovery"),
                          ("r1block", "BiD-VLN r1, ? blocked"),
                          ("everything-yolo-ask", "Everything + YOLO ask (model only)"),
                          ("everything-yolo-ask+", "Everything + YOLO ask + scripted recovery")], V4COLS, "success_1m")]
    (HERE / f"{a.prefix}tables.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    print(f"\nwrote {out_csv} ({len(all_rows)} rows), {HERE / (a.prefix + 'tables.md')}")
    if a.videos:
        for (name, m), rows in by.items():
            n = failures_video(dict(METHODS)[m], rows, RUNS / rows[0]["_run"] / "failures.mp4")
            print(f"{rows[0]['_run']}/failures.mp4: {n} failures")


if __name__ == "__main__":
    main()
