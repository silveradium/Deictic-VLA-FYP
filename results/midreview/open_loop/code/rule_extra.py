"""Classical pointing baselines on the StreamVLN test sets' frame 0 (CPU, MediaPipe). Env: deictic_export, run from
wt-streamvln-train:  python /home/agra/deictic/review/pointing_baselines.py

Each rule gives a ray; its floor hit gives a bearing; the bearing gives the first move with StreamVLN's 15-degree
step: |bearing| < 7.5 -> forward, else left / right (fixed beforehand, not tuned on these sets). No person found = no
answer = wrong. arm_ok = the repo check that the arm is really pointing (scored with and without). legs_gesture is our re-implementation of the LEGS-POMDP paper's gesture
direction only (mean of eye, shoulder and elbow to wrist, from the wrist), not their POMDP, language or detector."""
import json, sys
from multiprocessing import Pool
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, ".")
from data_pipeline.injection import geometry as G, streamvln_sets as ss
from data_pipeline.injection.landmarks import Landmarks
REPO = Path("/home/agra/deictic/Diectic-VLA-FYP"); SV = REPO / "data/streamvln"
SETS = ["inj/raw/test/ambiguity", "SYN-v2/test/multistep"]
unit = lambda v: v / max(np.linalg.norm(v), 1e-9)
LM = CFG = None
def init():
    global LM, CFG
    cv2.setNumThreads(1); CFG = ss.study_config(); LM = Landmarks(CFG["mediapipe"], REPO)
def synthetic_k():
    return G.Intrinsics(461.3, 461.3, 320.0, 240.0, 640, 480)
def one(job):
    sub, uid, path, acts, named = job
    im = cv2.imread(path); h, w = im.shape[:2]
    K = synthetic_k() if sub.startswith("SYN") else ss.k_real(CFG)
    assert (K.width, K.height) == (w, h), (uid, w, h, K)
    out = {"subset": sub, "episode_id": uid, "named": named, "turn": ss.leading_deg(acts), "first": int(acts[1]), "size": [w, h], "bearing": {}}
    b = LM.body(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
    if b is None: return {**out, "why": "no person"}
    p = CFG["pointing"]
    a = G.arms(b.world, b.vis, p["min_vis"], p["min_elbow_deg"], p["min_raise_deg"], p.get("arm_by", "upper"))[0]
    out["arm_ok"] = bool(a.pointing)
    if not a.pointing: out["why"] = "no pointing arm"   # bearing still computed, from the more raised arm
    try: t, _ = G.solve_translation(b.img, b.world, np.where(b.vis >= p["min_vis"], b.vis, 0), K)
    except ValueError as e: return {**out, "why": str(e)}
    c = b.world + t; fl = G.floor_y(c, b.vis, p["min_vis"], K, b.img); fl = CFG["camera"]["height_m"] if fl is None else fl
    s = a.side; eye = G.eye_point(c, "midpoint"); sh, el, wr, ix = (c[j[s]] for j in (G.SHOULDER, G.ELBOW, G.WRIST, G.INDEX))
    rays = {"eye_fingertip": (ix, ix - eye), "forearm": (wr, wr - el), "shoulder_wrist": (wr, wr - sh),
            "legs_gesture": (wr, unit(wr - eye) + unit(wr - sh) + unit(wr - el))}
    for n, (o, d) in rays.items(): out["bearing"][n] = round(G.bearing_deg(G.ray_floor(o, d, fl, p["far_m"])[0]), 1)
    return out
if __name__ == "__main__":
    jobs = []
    for sub in SETS:
        d = SV / sub
        for e in json.loads((d / "annotations.json").read_text()):
            rgb = sorted((d / e["video"] / "rgb").resolve().iterdir())
            jobs.append((sub, e["meta"]["episode_id"], str(rgb[0]), e["actions"], bool(e["meta"].get("named"))))
    with Pool(8, initializer=init) as pool: R = pool.map(one, jobs, chunksize=4)
    Path("/home/agra/deictic/Diectic-VLA-FYP/results/midreview/open_loop/runs/D_rule_extra.json").write_text(json.dumps(R, indent=0))
    from collections import Counter
    print(len(R), Counter(r.get("why", "ok") for r in R))
