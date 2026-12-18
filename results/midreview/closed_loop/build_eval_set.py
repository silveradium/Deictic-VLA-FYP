"""Build the fixed mid-review closed-loop eval set (180 episodes) -> eval_set.json.

Run once. Refuses to overwrite an existing eval_set.json.

  python3 results/midreview/closed_loop/build_eval_set.py

Groups (all held out from every model we test):
  core          60  SYN-v1 test core (unseen house mp3d-17DRP5sb8fy), 15 per block A/B/C/D
  long_horizon  20  SYN-v1 test long_horizon
  multistep     25  SYN-v2 test multistep (all start with a pointed target: "that/those/there")
  no_pointing   15  SYN-v1 test no_pointing
  pairs         60  30 SYN-v2 ambiguity pairs (unclear scene + clear twin), held out of every training set;
                    only pairs whose unclear scene has 2 objects (target + 1 look-alike): 91 of the 150 qualify
                    (user, 17 Dec: "choose pairs with 2 objects where possible")
Every episode is labelled house = "unseen house" (mp3d-17DRP5sb8fy, never trained on) or "training house"
(the SYN-v2 pairs: held-out episodes in the 3 HM3D training houses). The two are never averaged.

eval_v4.json (separate set, separate table): 20 SYN-v4 test confirm pairs (40 episodes, unseen house),
2 objects per unclear scene (35 of the 40 pairs qualify), same seed.

Selection: seeded shuffle, then a greedy pick that always takes the episode whose target class and
person are least used so far, so targets and people come out as even as the pool allows.
"""
import glob
import json
import random
import sys
from collections import Counter
from pathlib import Path

SEED = 18
REPO = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "eval_set.json"
OUT_V4 = Path(__file__).resolve().parent / "eval_v4.json"
SYN4_PLAN = REPO / "data/synthetic/SYN-v4/plan"
SYN1_PLAN = REPO / "data/synthetic/SYN-v1-specs/plan"
SYN2_PLAN = REPO / "data/synthetic/SYN-v2/plan"


def load_plans(plan_dir, pattern):
    """episode_id -> (spec, chunk file)."""
    out = {}
    for f in sorted(glob.glob(str(plan_dir / pattern))):
        if f.endswith(".done.jsonl"):
            continue
        for line in open(f):
            if line.strip():
                s = json.loads(line)
                out[s["episode_id"]] = (s, str(Path(f).relative_to(REPO)))
    return out


def balanced_pick(pool, n, keys, rng):
    """Greedy: repeatedly take the candidate whose key values are least used so far (ties: seeded order)."""
    pool = list(pool)
    rng.shuffle(pool)
    counts = [Counter() for _ in keys]
    picked = []
    for _ in range(n):
        best = min(range(len(pool)), key=lambda i: (sum(c[k(pool[i])] for c, k in zip(counts, keys)), i))
        e = pool.pop(best)
        for c, k in zip(counts, keys):
            c[k(e)] += 1
        picked.append(e)
    return picked


def row(group, spec, chunk, **extra):
    h = spec["human"]
    house = "unseen house" if spec["env"].startswith("mp3d-") else "training house"
    return {"episode_id": spec["episode_id"], "group": group, "house": house, "category": spec["category"], "env": spec["env"],
            "chunk": chunk, "person": h["character"], "gesture": h.get("gesture"),
            "condition": spec["condition"], "target_class": spec["target_class"], "block": spec["block"],
            "in_view": spec["in_view"], "named": spec["named"], "near": spec["near"],
            "instruction": spec["instruction"], "target_point": spec["target"]["point"],
            "start_xy": spec["robot"]["start_xy"], "start_yaw": spec["robot"]["start_yaw"], **extra}


def main():
    if OUT.exists() or OUT_V4.exists():
        sys.exit(f"{OUT} or {OUT_V4} exists: the eval sets are fixed, not rebuilding them")
    rng = random.Random(SEED)
    person = lambda e: e[0]["human"]["character"]
    target = lambda e: e[0]["condition"]
    episodes = []

    syn1 = load_plans(SYN1_PLAN, "test-*.jsonl")
    for block in "ABCD":
        pool = [v for v in syn1.values() if v[0]["category"] == "core" and v[0]["block"] == block]
        for s, c in sorted(balanced_pick(pool, 15, [target, person], rng), key=lambda e: e[0]["episode_id"]):
            episodes.append(row("core", s, c))
    for cat, n in (("long_horizon", 20), ("no_pointing", 15)):
        pool = [v for v in syn1.values() if v[0]["category"] == cat]
        for s, c in sorted(balanced_pick(pool, n, [target, person], rng), key=lambda e: e[0]["episode_id"]):
            episodes.append(row(cat, s, c))

    syn2 = load_plans(SYN2_PLAN, "*.jsonl")
    pool = [v for v in syn2.values() if v[0]["category"] == "multistep" and v[0]["episode_id"].startswith("SYN2-test-")
            and v[0]["human"]["gesture"] == "point"]
    for s, c in sorted(balanced_pick(pool, 25, [target, person], rng), key=lambda e: e[0]["episode_id"]):
        episodes.append(row("multistep", s, c, legs=s["instruction"].count(" then ") + 1))

    # Pairs: group SYN-v2 ambiguity_pairs by pair_id; both members must be present and face the same way.
    pairs = {}
    for s, c in syn2.values():
        if s["category"] == "ambiguity_pairs":
            pairs.setdefault(s["pair_id"], {})[s["pair_member"]] = (s, c)
    full = []
    for pid, m in pairs.items():
        if set(m) != {"ambiguous", "clear"}:
            continue
        a, b = m["ambiguous"][0], m["clear"][0]
        same = (a["robot"]["start_xy"] == b["robot"]["start_xy"] and a["robot"]["start_yaw"] == b["robot"]["start_yaw"]
                and a["human"]["xy"] == b["human"]["xy"] and a["target"]["point"] == b["target"]["point"])
        if same and a["target"]["point"] is not None and len(a["ambiguity"]["candidates"]) == 1:
            full.append((pid, m))
    env_of = lambda e: e[1]["ambiguous"][0]["env"]
    person_of = lambda e: e[1]["ambiguous"][0]["human"]["character"]
    tgt_of = lambda e: e[1]["ambiguous"][0]["condition"]
    for pid, m in sorted(balanced_pick(full, 30, [env_of, person_of, tgt_of], rng), key=lambda e: str(e[0])):
        for member, group in (("ambiguous", "pair_unclear"), ("clear", "pair_clear")):
            s, c = m[member]
            amb = s.get("ambiguity") or {}
            episodes.append(row(group, s, c, pair_id=pid, pair_member=member,
                                intended_target=s["target"]["point"],
                                candidates=[{k: cd.get(k) for k in ("name", "category", "colour", "point")}
                                            for cd in amb.get("candidates", [])]))

    meta = {"seed": SEED, "built_by": "results/midreview/closed_loop/build_eval_set.py", "n": len(episodes),
            "pools": {"core": sum(v[0]["category"] == "core" for v in syn1.values()),
                      "long_horizon": sum(v[0]["category"] == "long_horizon" for v in syn1.values()),
                      "no_pointing": sum(v[0]["category"] == "no_pointing" for v in syn1.values()),
                      "multistep_pointing": len(pool), "pairs_same_way_2_objects": len(full)}}
    OUT.write_text(json.dumps({"meta": meta, "episodes": episodes}, indent=1))
    print(f"wrote {OUT}: {len(episodes)} episodes")

    # SYN-v4 test confirm pairs (unseen house): ask episode + its go twin, 2 objects
    syn4 = load_plans(SYN4_PLAN, "test-*.jsonl")
    p4 = {}
    for s, c in syn4.values():
        if s["category"] == "confirm_pairs":
            p4.setdefault(s["pair_id"], {})[s["pair_member"]] = (s, c)
    full4 = [(pid, m) for pid, m in p4.items() if set(m) == {"ask", "go"}
             and len(m["ask"][0]["ambiguity"]["candidates"]) == 1 and m["ask"][0]["target"]["point"] is not None]
    v4 = []
    pick = balanced_pick(full4, 20, [lambda e: e[1]["ask"][0]["human"]["character"],
                                     lambda e: e[1]["ask"][0]["condition"]], rng)
    for pid, m in sorted(pick, key=lambda e: str(e[0])):
        for member, group in (("ask", "v4_unclear"), ("go", "v4_clear")):
            s, c = m[member]
            v4.append(row(group, s, c, pair_id=pid, pair_member=member, intended_target=s["target"]["point"],
                          candidates=[{k: cd.get(k) for k in ("name", "category", "colour", "point")}
                                      for cd in s["ambiguity"]["candidates"]]))
    OUT_V4.write_text(json.dumps({"meta": {"seed": SEED, "built_by": meta["built_by"], "n": len(v4),
                                           "pools": {"v4_confirm_pairs_2_objects": len(full4)}},
                                  "episodes": v4}, indent=1))
    print(f"wrote {OUT_V4}: {len(v4)} episodes")


if __name__ == "__main__":
    main()
