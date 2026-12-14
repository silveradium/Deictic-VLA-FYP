"""Episode specs following the real collection taxonomy (docs: Session 1 protocol) and the sim targets.

Pure numpy, no Isaac. One spec = one episode: environment, props (target, distractors, clutter), the person
(digital human, where, which arm, gesture), the robot's start, the instruction (exact real wording), the gesture /
speech timeline, the expected response (go / ask) and the reference path.

Taxonomy kept from the real sessions (they are extended, not re-collected):
  condition  T0 floor spot (pure deictic) | T1 dustbin | T2 chair | T3 shoes | T4 standing fan | T5 broom (with
             distractor brooms of other colours) | T6 door (scan doors; start pose varies) | TX other household
             objects sim can add (basket, bucket, stool, plant, box, sign, vase)
  block      A in view, gesture only | B in view, gesture + name | C out of view, gesture only | D out of view,
             gesture + name   (in view = target inside the camera image at the start pose)
  distance   near: target within ~1 m of the person -> "Come ..." | far: > 2 m -> "Go ..."
  wording    exactly the real ones: "Come here and stop", "Go there and stop", "Come to that <noun> and stop",
             "Go to that <noun> and stop" ("those shoes"); no paraphrases (augmentation comes later)
Sim categories (targets: core 3000, long horizon 1000, ambiguity 1500, person present not pointing 300, test 500
on unseen scenes incl. 200 clear vs ambiguous pairs):
  core          the taxonomy above, short / medium paths (<= 4.5 m)
  long_horizon  far targets, 4.5-14 m paths, often out of view and around corners
  ambiguity     2-3 candidates; labelled from geometry: the second-best candidate's angle from the person's
                pointing line < 10 deg = ambiguous, > 25 deg = clear. Ambiguous + gesture only (or a name shared
                by the candidates) -> response "ask" (the robot turns to the candidates, stops and asks);
                clear, or a name that singles one out -> "go". Balanced ask / go.
  no_pointing   the person is in view but does not point (idle or waving); "Go to the <noun> and stop" names a
                unique object.
"""

from __future__ import annotations

import math
from collections import Counter

import numpy as np

from characters import CHARACTERS
from props import NOUNS, PLURAL, REAL_TAXONOMY, by_category, load_catalog
from scene_geom import SceneGeom, unit

CAMERA = {"width": 640, "height": 480, "fx": 461.3, "fy": 461.3, "cx": 320.0, "cy": 240.0, "hz": 15.0,
          "height_m": 0.68, "x_offset_m": 0.20, "pitch_deg": 0.0}
T_CODES = {"floor": "T0", "dustbin": "T1", "chair": "T2", "shoes": "T3", "fan": "T4", "broom": "T5", "door": "T6"}
EXTRA = ("basket", "bucket", "stool", "plant", "box", "sign", "vase")
SECONDS_PER_WORD = 0.30
HALF_HFOV = math.degrees(math.atan(CAMERA["cx"] / CAMERA["fx"]))     # 34.7 deg


def instruction(kind: str, near: bool, named: bool, noun: str | None, door: bool = False) -> str:
    """The exact real wording. Doors always use "Go" (the real T6 does, the person stands by the door)."""
    verb = "Come" if near and not door else "Go"
    if kind == "no_pointing":
        return f"Go to the {noun} and stop"
    if not named or noun is None:
        return "Come here and stop" if verb == "Come" else "Go there and stop"
    det = "those" if noun in PLURAL else "that"
    return f"{verb} to {det} {noun} and stop"


def bearing(frm, yaw, to) -> float:
    d = np.asarray(to)[:2] - np.asarray(frm)[:2]
    return float((math.atan2(d[1], d[0]) - yaw + math.pi) % (2 * math.pi) - math.pi)


def camera_pose(xy, yaw):
    return np.r_[np.asarray(xy)[:2] + CAMERA["x_offset_m"] * np.array([math.cos(yaw), math.sin(yaw)]), CAMERA["height_m"]]


def in_image(cam, yaw, p, margin=30.0) -> bool:
    d = np.asarray(p, float) - cam
    c, s = math.cos(yaw), math.sin(yaw)
    fwd, left, up = c * d[0] + s * d[1], -s * d[0] + c * d[1], d[2]
    if fwd < 0.25:
        return False
    u, v = CAMERA["cx"] - CAMERA["fx"] * left / fwd, CAMERA["cy"] - CAMERA["fy"] * up / fwd
    return margin <= u <= CAMERA["width"] - margin and margin <= v <= CAMERA["height"] - margin


def _seg_dist(p, a, b) -> float:
    """Distance from point p to the segment a-b (x, y)."""
    p, a, b = (np.asarray(v, float)[:2] for v in (p, a, b))
    ab = b - a
    t = float(np.clip(np.dot(p - a, ab) / max(float(np.dot(ab, ab)), 1e-9), 0.0, 1.0))
    return float(np.linalg.norm(p - (a + t * ab)))


class Sampler:
    """Samples specs for one environment. `G` is reset between specs (planning blocks)."""

    def __init__(self, env: str, rng):
        self.env, self.rng = env, rng
        self.G = SceneGeom(env)
        self.cat = load_catalog()
        self.by_cat = by_category(self.cat)
        self.doors = [o for o in self.G.objects.values() if o.get("target_class") == "door" and o.get("nav_goal")]
        self.why = Counter()
        G = self.G
        cells = G.nav_cells
        clear = G.dist[cells[:, 0], cells[:, 1]]
        self.person_xy = G.to_xy(cells[clear >= 0.35])
        self.robot_xy = G.to_xy(cells[clear >= 0.40])
        for n in list(self.by_cat):              # big props (the 1.5 m office plant) never fit as targets
            self.by_cat[n] = [x for x in self.by_cat[n] if self.footprint(x)[0] < 0.75]

    # ---------------------------------------------------------------- helpers
    def u(self, lo, hi):
        return float(self.rng.uniform(lo, hi))

    def h3(self, p):     # sim (z above floor) -> HM3D frame for voxel ray casts
        return np.r_[p[:2], p[2] + self.G.floor_z]

    def los(self, a, b, margin=0.3):
        return self.G.line_of_sight(self.h3(a), self.h3(b), margin=margin)

    def prop_entry(self, category, colour_not=()):
        names = [n for n in self.by_cat.get(category, []) if self.cat[n]["colour"] not in colour_not]
        return names[int(self.rng.integers(len(names)))] if names else None

    def footprint(self, name):
        e = self.cat[name]
        lo, hi = np.array(e["placed_bbox_min"]), np.array(e["placed_bbox_max"])
        return 0.5 * float(np.hypot(*(hi - lo)[:2])), float(hi[2] - lo[2])

    def free_spot(self, xy, radius, taken):
        """xy on the floor with room for a prop of `radius`, clear of the other props / people in `taken`."""
        if not self.G.is_nav(xy) and self.G.clearance(xy) < radius:
            return False
        if self.G.clearance(xy) < max(radius - 0.1, 0.15):
            return False
        return all(np.linalg.norm(np.asarray(xy) - np.asarray(p)) > r + radius + 0.15 for p, r in taken)

    def stop_pose(self, obj_xy, obj_r, start_xy):
        """Where the robot stops for an object: centre 0.45-0.75 m beyond the object's footprint radius,
        on a navigable cell, preferring the side the robot comes from."""
        best = None
        d0 = obj_r + self.u(0.45, 0.75)
        for k in range(24):
            a = math.atan2(start_xy[1] - obj_xy[1], start_xy[0] - obj_xy[0]) + (k // 2) * (1 if k % 2 else -1) * math.radians(15)
            g = np.asarray(obj_xy) + d0 * np.array([math.cos(a), math.sin(a)])
            if self.G.is_nav(g):
                best = g
                break
        return best

    # ---------------------------------------------------------------- one episode
    def sample(self, category: str, cond: str | None = None, block: str | None = None, near: bool | None = None,
               ambiguity: str | None = None, tries: int = 20000, twin: bool = False):
        rng = self.rng
        cats_avail = [c for c in ("dustbin", "chair", "shoes", "fan", "broom") + EXTRA if c in self.by_cat]
        if category == "no_pointing":
            cond = cond or str(rng.choice(cats_avail))
        if cond is None:
            w = {"floor": 0.12, "door": 0.12 if self.doors else 0.0, **{c: 0.11 for c in ("dustbin", "chair", "shoes", "fan", "broom")},
                 **{c: 0.21 / len(EXTRA) for c in EXTRA}}
            if category == "ambiguity":
                w["floor"], w["door"] = 0.0, 0.0
            ks = [k for k in w if w[k] > 0 and (k in ("floor", "door") or k in self.by_cat)]
            p = np.array([w[k] for k in ks])
            cond = ks[int(rng.choice(len(ks), p=p / p.sum()))]
        if cond == "door" and not self.doors:
            raise ValueError(f"{self.env}: no annotated doors")
        if block is None:
            block = str(rng.choice(["A", "C"] if cond == "floor" else ["A", "B", "C", "D"]))
        if category == "no_pointing":
            block = "B"
        iv, named = block in ("A", "B"), block in ("B", "D")
        if cond == "floor":
            named = False
        if near is None:
            near = bool(rng.random() < (0.25 if category in ("core", "ambiguity") else 0.0))
        if category == "long_horizon":
            near = False
        if ambiguity is None and category == "ambiguity":
            ambiguity = str(rng.choice(["ambiguous", "clear", "name_resolves"], p=[0.5, 0.35, 0.15]))
        if ambiguity == "name_resolves":
            named = True
        path_rng = {"core": (0.8, 4.5), "ambiguity": (0.8, 6.0), "no_pointing": (0.8, 6.0), "long_horizon": (4.5, 14.0)}[category]
        char = list(CHARACTERS)[int(rng.integers(len(CHARACTERS)))]
        if twin:
            category, ambiguity = "ambiguity", "ambiguous"
            if cond is None or cond in ("floor", "door"):
                cond = str(rng.choice([c for c in ("dustbin", "chair", "shoes", "fan", "broom") if c in self.by_cat]))
        stature = CHARACTERS[char][3]
        eye_h = stature - 0.11

        for _ in range(tries):
            G = self.G
            G.clear_blocks()
            taken = []        # (xy, radius) of placed props and people
            # ---- robot start, person in front of it
            h = self.person_xy[int(rng.integers(len(self.person_xy)))] + rng.uniform(-0.025, 0.025, 2)
            dd = np.linalg.norm(self.robot_xy - h, axis=1)
            ring = np.flatnonzero((dd > 2.0) & (dd < 3.6))
            if not len(ring):
                self.why["person spot"] += 1
                continue
            r = self.robot_xy[ring[int(rng.integers(len(ring)))]] + rng.uniform(-0.025, 0.025, 2)
            D = float(np.linalg.norm(h - r))
            b = math.radians(self.u(-16, 16))
            yaw_r = math.atan2(h[1] - r[1], h[0] - r[0]) - b
            cam = camera_pose(r, yaw_r)
            if not (in_image(cam, yaw_r, np.r_[h, stature + 0.04], 6) and in_image(cam, yaw_r, np.r_[h, 0.03], 6)):
                self.why["person not fully in frame"] += 1
                continue
            if not all(self.los(cam, np.r_[h, z]) for z in (eye_h, 0.9, 0.2)):
                self.why["person hidden"] += 1
                continue
            yaw_h = math.atan2(r[1] - h[1], r[0] - h[0]) + math.radians(rng.normal(0, 15))
            taken += [(r, 0.40), (h, 0.35)]
            fwd_h, left_h = np.array([math.cos(yaw_h), math.sin(yaw_h)]), np.array([-math.sin(yaw_h), math.cos(yaw_h)])
            props, target, tgt_r, door = [], None, 0.0, None
            # ---- the target
            if cond == "floor":
                if near:
                    q = h + fwd_h * self.u(0.5, 1.0) + left_h * self.u(-0.4, 0.4)
                else:
                    q = G.sample_nav(rng, 0.30)
                if not G.is_nav(q):
                    self.why["target spot"] += 1
                    continue
                target = np.r_[q, 0.0]
            elif cond == "door":
                door = self.doors[int(rng.integers(len(self.doors)))]
                c = np.array(door["centroid"], float)
                target = np.r_[c[:2], min(max(c[2] - G.floor_z, 0.8), 1.2)]
            else:
                name = self.prop_entry(cond)
                tgt_r, height = self.footprint(name)
                if near:
                    q = h + fwd_h * self.u(0.45, 1.0) + left_h * self.u(-0.6, 0.6)
                else:
                    q = G.sample_nav(rng, min(tgt_r, 0.5))
                if not self.free_spot(q, tgt_r, taken):
                    self.why["target spot"] += 1
                    continue
                target = np.r_[q, 0.5 * height]
                props.append({"name": name, "role": "target", "xy": q.tolist(), "yaw": self.u(-math.pi, math.pi)})
            dist_h = float(np.linalg.norm(target[:2] - h))
            if near and not (0.35 <= dist_h <= 1.05):
                self.why["near distance"] += 1
                continue
            if not near and dist_h < 2.0:
                self.why["far distance"] += 1
                continue
            if cond != "floor" or near:
                taken.append((target[:2], max(tgt_r, 0.2)))
            # in view / out of view at the start
            br = abs(math.degrees(bearing(r, yaw_r, target)))
            if iv and not (in_image(cam, yaw_r, target) and self.los(cam, target, 0.35)):
                self.why["IV: target not in image"] += 1
                continue
            if not iv and br < HALF_HFOV + 12:
                self.why["OV: target in view"] += 1
                continue
            # pointing reads sideways, not at the camera, and the target is not hidden behind the person
            a_pt = abs(math.degrees(bearing(h, 0.0, target) - bearing(h, 0.0, r)))
            a_pt = min(a_pt, 360 - a_pt)
            if not near and a_pt < 35:
                self.why["points at the camera"] += 1
                continue
            if iv and abs(math.degrees(bearing(r, yaw_r, target) - bearing(r, yaw_r, h))) < 8 and np.linalg.norm(target[:2] - r) > D - 0.4:
                self.why["target behind person"] += 1
                continue
            if not near and not self.los(np.r_[h, eye_h], target, 0.35):
                self.why["person can't see target"] += 1
                continue
            # ---- clutter: other objects elsewhere in the room (names must matter)
            for _ in range(int(rng.integers(1, 4))):
                c = str(rng.choice([x for x in cats_avail if x != cond]))
                nm = self.prop_entry(c)
                rr, _ = self.footprint(nm)
                for _k in range(30):
                    q = G.sample_nav(rng, min(rr, 0.5))
                    if self.free_spot(q, rr, taken) and np.linalg.norm(q - target[:2]) > 1.2:
                        props.append({"name": nm, "role": "clutter", "xy": q.tolist(), "yaw": self.u(-math.pi, math.pi)})
                        taken.append((q, rr))
                        break
            ctx = dict(category=category, cond=cond, block=block, iv=iv, named=named, near=near, char=char, r=r,
                       yaw_r=yaw_r, h=h, yaw_h=yaw_h, left_h=left_h, target=target, tgt_r=tgt_r, door=door,
                       path_rng=path_rng)
            # ---- distractors (the T5 broom set; the ambiguity candidates), then everything else
            wants = [ambiguity] if not twin else ["ambiguous", "clear"]
            out = []
            for want in wants:
                pr, tk = [dict(p) for p in props], list(taken)
                amb = None
                if cond == "broom" or category == "ambiguity":
                    amb = self.place_distractors(cond, target, tgt_r, pr, tk, h, eye_h, category, want)
                    if amb is None or (twin and amb["geometry"] != want):
                        break
                spec = self.finish(ctx, pr, tk, amb)
                if spec is None:
                    break
                out.append(spec)
            if len(out) == len(wants):
                return out if twin else out[0]
        raise RuntimeError(f"{self.env}: no {category}/{cond}/{block}/{'near' if near else 'far'}"
                           f"{'/' + ambiguity if ambiguity else ''} episode; rejected {dict(self.why.most_common(6))}")

    def finish(self, c, props, taken, amb):
        """Response, goal, path, words, timeline -> the spec (None if no valid path)."""
        G, rng = self.G, self.rng
        cond, r, target, tgt_r, door = c["cond"], c["r"], c["target"], c["tgt_r"], c["door"]
        response = "ask" if amb and amb["label"] == "ask" else "go"
        face = None
        if cond == "floor":
            goal = target[:2]
        elif cond == "door":
            goal, face = np.array(door["nav_goal"][:2]), target.copy()
        else:
            goal, face = self.stop_pose(target[:2], tgt_r, r), target.copy()
        if response == "ask":
            goal, face = r.copy(), np.r_[amb["cluster_xy"], 0.3]
        if goal is None:
            self.why["no stop pose"] += 1
            return None
        G.clear_blocks()
        for k, (p, rad) in enumerate(taken[1:]):   # everything but the robot is an obstacle (+ robot half-width);
            G.block_disc(p, rad + 0.25 + (0.1 if k == 0 else 0.0))   # a bit more room around the person
        if response == "go":
            if not G.is_nav(goal):
                self.why["goal blocked"] += 1
                G.clear_blocks()
                return None
            path = G.astar(r, goal)
            if path is None:
                self.why["no path"] += 1
                G.clear_blocks()
                return None
            L = float(np.sum(np.linalg.norm(np.diff(path, axis=0), axis=1)))
            if not (c["path_rng"][0] <= L <= c["path_rng"][1]):
                self.why["path length"] += 1
                G.clear_blocks()
                return None
            wps = G.simplify(path).tolist()
        else:
            L, wps = 0.0, [r.tolist()]
        G.clear_blocks()
        h, near, category = c["h"], c["near"], c["category"]
        # a target far behind the person: they half-turn toward it (nobody points backwards over the shoulder)
        az = (math.atan2(target[1] - h[1], target[0] - h[0]) - c["yaw_h"] + math.pi) % (2 * math.pi) - math.pi
        if abs(az) > math.radians(75) and not (near and cond == "floor") and category != "no_pointing":
            c["yaw_h"] += math.copysign(abs(az) - math.radians(75) + math.radians(self.u(0, 10)), az)
            c["left_h"] = np.array([-math.sin(c["yaw_h"]), math.cos(c["yaw_h"])])
        side = float(np.dot(target[:2] - h, c["left_h"]))
        same = rng.random() < 0.85
        arm = ("left" if side > 0 else "right") if same else ("right" if side > 0 else "left")
        if near and cond == "floor":
            arm = "left" if side > 0 else "right"
        noun = NOUNS.get(cond) if cond != "floor" else None
        words = instruction(category, near, c["named"], noun, door=cond == "door")
        tl = self.timeline(words, category)
        gesture = "point" if category != "no_pointing" else str(rng.choice(["idle", "wave"], p=[0.6, 0.4]))
        horizon = "short" if L < 2.0 else ("medium" if L < 4.5 else "long")
        spec = {
            "env": self.env, "scene": G.scene, "floor_z_hm3d": G.floor_z, "category": category,
            "condition": T_CODES.get(cond, "TX"), "target_class": cond, "block": c["block"], "in_view": c["iv"],
            "named": c["named"], "near": near, "horizon": horizon, "instruction": words, "response": response,
            "camera": dict(CAMERA),
            "robot": {"start_xy": r.tolist(), "start_yaw": c["yaw_r"], "lin_speed": self.u(0.35, 0.5),
                      "ang_speed": self.u(0.6, 0.8)},
            "human": {"character": c["char"], "meta": dict(zip(("gender", "age", "ethnicity", "stature_m", "outfit"),
                                                               CHARACTERS[c["char"]])),
                      "xy": h.tolist(), "yaw": c["yaw_h"], "arm": arm, "gesture": gesture,
                      "extension": self.u(0.92, 0.99), "intent_noise_deg": float(abs(rng.normal(0, 3.0)))},
            "target": {"type": cond, "point": target.tolist(), "door_object_id": door["object_id"] if door else None,
                       "bbox_min": (np.array(door["bbox_min"]) - [0, 0, G.floor_z]).tolist() if door else None,
                       "bbox_max": (np.array(door["bbox_max"]) - [0, 0, G.floor_z]).tolist() if door else None},
            "props": [dict(p, category=self.cat[p["name"]]["category"], colour=self.cat[p["name"]]["colour"]) for p in props],
            "ambiguity": amb,
            "goal": {"xy": np.asarray(goal).tolist(), "face_point": None if face is None else face.tolist(),
                     "waypoints": wps, "path_length_m": L},
            "timeline": tl,
            "look": {"emissive_gain": self.u(1.15, 1.45), "diffuse_gain": self.u(0.3, 0.4),
                     "dome_intensity": self.u(700, 1300), "key_light_intensity": self.u(2.5e4, 5.5e4),
                     "color_temp_k": self.u(4000, 6500)},
        }
        if response == "ask":
            spec["question"] = amb["question"]
        return spec
    def place_distractors(self, cond, target, tgt_r, props, taken, h, eye_h, category, ambiguity):
        """Distractors beside the target. Brooms (T5): 1-3 brooms of other colours as in the real broom set.
        Ambiguity: candidates placed so that, from the person's eye, the nearest one is < 10 deg (ambiguous) or
        > 25 deg (clear) off the eye->target line. Returns the geometry label, or None to resample."""
        rng = self.rng
        eye = np.r_[h, eye_h]
        d_t = unit(target - eye)
        tcol = self.cat[props[0]["name"]]["colour"]
        n = int(rng.integers(1, 3)) if category == "ambiguity" else int(rng.integers(1, 4))
        want = ambiguity or "clear"
        cand = []
        for _ in range(n):
            if ambiguity == "name_resolves":
                c = str(rng.choice([x for x in self.by_cat if x not in (cond, "door")]))
                nm = self.prop_entry(c)
            else:
                used = (tcol,) + tuple(c["colour"] for c in cand)
                nm = self.prop_entry(cond, colour_not=used) or self.prop_entry(cond, colour_not=(tcol,)) or self.prop_entry(cond)
            rr, hh = self.footprint(nm)
            ok = False
            for _k in range(60):
                if want == "clear":
                    ang = math.radians(self.u(30, 70)) * (1 if rng.random() < 0.5 else -1)
                else:
                    ang = math.radians(self.u(3, 9)) * (1 if rng.random() < 0.5 else -1)
                dh = np.linalg.norm(target[:2] - h) * self.u(0.8, 1.25)
                base = math.atan2(target[1] - h[1], target[0] - h[0]) + ang
                q = h + dh * np.array([math.cos(base), math.sin(base)])
                if self.free_spot(q, rr, taken):
                    ok = True
                    break
            if not ok:
                self.why["distractor spot"] += 1
                return None
            props.append({"name": nm, "role": "distractor", "xy": q.tolist(), "yaw": self.u(-math.pi, math.pi)})
            taken.append((q, rr))
            cand.append({"name": nm, "category": self.cat[nm]["category"], "colour": self.cat[nm]["colour"],
                         "point": [float(q[0]), float(q[1]), 0.5 * hh],
                         "angle_from_pointing_deg": float(np.degrees(np.arccos(np.clip(np.dot(unit(np.r_[q, 0.5 * hh] - eye), d_t), -1, 1))))})
        gap = min(c["angle_from_pointing_deg"] for c in cand)
        geo = "ambiguous" if gap < 10 else ("clear" if gap > 25 else "borderline")
        if geo == "borderline":
            self.why["borderline geometry"] += 1
            return None
        same_cat = [c for c in cand if c["category"] == cond and c["angle_from_pointing_deg"] < 10]
        resolved_by_name = geo == "ambiguous" and not same_cat
        label = "ask" if geo == "ambiguous" and not resolved_by_name else "go"
        if category != "ambiguity":           # core broom set: keep it clear
            if label == "ask":
                self.why["core broom set ambiguous"] += 1
                return None
        allc = [{"name": props[0]["name"], "colour": tcol, "category": cond}] + same_cat
        cl = np.mean([np.asarray(target[:2])] + [np.asarray(c["point"][:2]) for c in same_cat], axis=0)
        noun = NOUNS.get(cond, cond)
        if len({c["colour"] for c in allc}) == len(allc):
            question = "Do you mean the " + " or the ".join(f"{c['colour']} {noun}" for c in allc) + "?"
        else:
            question = f"Which {noun} do you mean?" if noun not in PLURAL else f"Which {noun} do you mean?"
        return {"geometry": geo, "label": label, "min_gap_deg": gap, "resolved_by_name": resolved_by_name,
                "candidates": cand, "cluster_xy": cl.tolist(),
                "question": question if label == "ask" else None}

    # ---------------------------------------------------------------- multi-step (SYN-v2)
    def sample_multistep(self, category: str, tries: int = 6000):
        """A long task: a first leg, then 1-2 spoken legs to named landmarks, e.g.
        "Go to that chair, then turn left and go to the red stool and stop".

        multistep        first leg pointed, exactly as a core episode (any condition and block, far)
        multistep_named  first leg named, the person present but not pointing (the no_pointing episode) - the
                         plain-instruction baseline
        Each spoken leg adds a prop of a category not yet in the scene (so "the red stool" is unique), 1.5-7 m
        on from the previous stop, and says the turn the route takes there (from the path geometry: under 35 deg
        no turn phrase, 35-140 deg left / right, more = turn around). The turn is drawn first (left / right 42%
        each, straight 6%, around 10%) and only landmarks whose route makes it are kept: the first stop faces the
        pointed object, so unguided most next landmarks would be "turn around". The robot drives through the earlier stops
        without stopping and stops only at the last landmark. The person keeps pointing through the whole
        sentence (the arm is up until the robot moves, as in every pointing episode)."""
        base_cat = "core" if category == "multistep" else "no_pointing"
        for _ in range(max(1, tries // 400)):
            try:
                spec = self.sample(base_cat, near=False if base_cat == "core" else None, tries=400)
            except RuntimeError:
                continue
            n_legs = 1 if self.rng.random() < 0.55 else 2
            out = self._extend(spec, n_legs, category)
            if out is not None:
                return out
        raise RuntimeError(f"{self.env}: no {category} episode; rejected {dict(self.why.most_common(6))}")

    def _extend(self, spec, n_legs: int, category: str):
        G, rng = self.G, self.rng
        taken = [(np.asarray(spec["human"]["xy"]), 0.35)] + \
                [(np.asarray(p["xy"]), self.footprint(p["name"])[0]) for p in spec["props"]]
        if spec["target_class"] == "door":
            taken.append((np.asarray(spec["target"]["point"][:2]), 0.3))
        used = {p["category"] for p in spec["props"]} | {spec["target_class"]}
        wps = [np.asarray(w, float) for w in spec["goal"]["waypoints"]]
        if len(wps) < 2:
            return None
        cur, total = np.asarray(spec["goal"]["xy"], float), spec["goal"]["path_length_m"]
        heading = math.atan2(*(wps[-1] - wps[-2])[::-1])
        legs, props, face = [], [dict(p) for p in spec["props"]], None
        for k in range(n_legs):
            avail = [c for c in self.by_cat if c not in used and c != "door"]
            want = str(rng.choice(["left", "right", "straight", "around"], p=[0.42, 0.42, 0.06, 0.10]))
            found = None
            for _ in range(250):
                cat = str(rng.choice(avail))
                name = self.prop_entry(cat)
                rad, hgt = self.footprint(name)
                q = G.sample_nav(rng, min(rad, 0.5))
                if not (1.5 <= float(np.linalg.norm(q - cur)) <= 7.0) or not self.free_spot(q, rad, taken):
                    continue
                if any(_seg_dist(q, a, b) < rad + 0.25 for a, b in zip(wps, wps[1:])):
                    continue                                   # would stand on the route planned so far
                goal = self.stop_pose(q, rad, cur)
                if goal is None:
                    continue
                # cheap pre-filter on the straight-line direction (the route's first segment is checked below)
                t0 = math.degrees((math.atan2(goal[1] - cur[1], goal[0] - cur[0]) - heading + math.pi) % (2 * math.pi) - math.pi)
                lo, hi = {"straight": (0, 55), "around": (120, 180), "left": (20, 160), "right": (20, 160)}[want]
                if not (lo <= abs(t0) <= hi) or (want == "left" and t0 < -20) or (want == "right" and t0 > 20):
                    continue
                G.clear_blocks()
                for p, r_ in taken + [(q, rad)]:
                    G.block_disc(p, r_ + 0.25)
                path = G.astar(cur, goal) if G.is_nav(goal) and G.is_nav(cur) else None
                # simplify while the props are still blocked (as sample() does), or the straightened route can
                # cut through a prop the A* path went around
                seg = G.simplify(path) if path is not None else None
                G.clear_blocks()
                if path is None:
                    continue
                L = float(np.sum(np.linalg.norm(np.diff(path, axis=0), axis=1)))
                if not (1.2 <= L <= 8.0):
                    continue
                if len(seg) < 2:
                    continue
                out_dir = math.atan2(*(np.asarray(seg[1]) - np.asarray(seg[0]))[::-1])
                turn = math.degrees((out_dir - heading + math.pi) % (2 * math.pi) - math.pi)
                kind = ("straight" if abs(turn) < 35 else "around" if abs(turn) > 140
                        else "left" if turn > 0 else "right")
                if kind != want:
                    continue
                found = (cat, name, rad, hgt, q, goal, seg, L, turn)
                break
            if found is None:
                self.why["multistep: no landmark leg"] += 1
                return None
            cat, name, rad, hgt, q, goal, seg, L, turn = found
            colour = self.cat[name]["colour"]
            noun = NOUNS.get(cat, cat)
            what = f"the {colour} {noun}"
            if abs(turn) < 35:
                phrase = f"then go to {what}"
            elif abs(turn) <= 140:
                phrase = f"then turn {'left' if turn > 0 else 'right'} and go to {what}"
            else:
                phrase = f"then turn around and go to {what}"
            legs.append({"landmark": name, "category": cat, "colour": colour, "xy": q.tolist(), "stop_xy": goal.tolist(),
                         "turn_deg": round(turn, 1), "phrase": phrase, "path_length_m": L})
            props.append({"name": name, "role": f"landmark{k + 1}", "xy": q.tolist(), "yaw": self.u(-math.pi, math.pi),
                          "category": cat, "colour": colour})
            taken.append((q, rad))
            used.add(cat)
            wps += [np.asarray(w, float) for w in seg[1:]]
            heading = math.atan2(*(np.asarray(seg[-1]) - np.asarray(seg[-2]))[::-1])
            cur, total, face = np.asarray(goal, float), total + L, np.r_[q, 0.5 * hgt]
        if total > 18.0:
            self.why["multistep: too long"] += 1
            return None
        first = spec["instruction"]
        if first.endswith(" and stop"):
            first = first[: -len(" and stop")]
        words = first + ", " + ", ".join(leg["phrase"] for leg in legs) + " and stop"
        base_cat = "core" if category == "multistep" else "no_pointing"
        spec = dict(spec)
        spec.update(category=category, instruction=words, horizon="long", props=props,
                    timeline=self.timeline(words, base_cat),
                    goal={"xy": cur.tolist(), "face_point": face.tolist(), "waypoints": [w.tolist() for w in wps],
                          "path_length_m": total,
                          "first_leg": {"xy": spec["goal"]["xy"], "path_length_m": spec["goal"]["path_length_m"]}},
                    legs=legs, n_legs=1 + len(legs))
        return spec

    # ---------------------------------------------------------------- recovery (SYN-v3)
    RECOVERY_BASES = (("core", 0.45), ("long_horizon", 0.20), ("multistep", 0.25), ("multistep_named", 0.10))

    def sample_recovery(self, tries: int = 6000):
        """A normal "go" episode (core / long_horizon / multistep) with a detour: somewhere along the route, at p,
        the robot turns 25-75 deg off the route and walks 0.6-1.8 m to q, then goes straight back to the next
        route vertex R and finishes the task. Closed-loop runs failed from off-course states the perfect SYN-v1/v2
        routes never show (turned the wrong amount, drifted, stopped early); to_streamvln relabels every step
        between p and q with the expert's correcting move (turn toward R / forward), DAgger-style, so the model
        learns the way back without learning the detour. 25% of detours start at the start pose (the first turn
        overshoots or undershoots)."""
        names, p_ = zip(*self.RECOVERY_BASES)
        for _ in range(max(1, tries // 400)):
            base = str(self.rng.choice(names, p=p_))
            try:
                if base.startswith("multistep"):
                    spec = self.sample_multistep(base, tries=1200)
                else:
                    spec = self.sample(base, tries=400)
            except RuntimeError:
                continue
            if spec["response"] != "go":
                continue
            out = self.add_detour(spec)
            if out is not None:
                return out
        raise RuntimeError(f"{self.env}: no recovery episode; rejected {dict(self.why.most_common(6))}")

    def _seg_nav(self, a, b) -> bool:
        a, b = np.asarray(a, float)[:2], np.asarray(b, float)[:2]
        n = max(2, int(np.ceil(np.linalg.norm(b - a) / (self.G.gr * 0.5))))
        return all(self.G.is_nav(a + f * (b - a)) for f in np.linspace(0, 1, n + 1))

    def add_detour(self, spec, tries: int = 60):
        G, rng = self.G, self.rng
        wps = [np.asarray(w, float)[:2] for w in spec["goal"]["waypoints"]]
        if len(wps) < 2:
            return None
        lens = [float(np.linalg.norm(b - a)) for a, b in zip(wps, wps[1:])]
        total = float(sum(lens))
        if total < 1.0:
            self.why["recovery: route too short"] += 1
            return None
        taken = [(np.asarray(spec["human"]["xy"]), 0.35)] + \
                [(np.asarray(p["xy"]), self.footprint(p["name"])[0]) for p in spec["props"]]
        G.clear_blocks()
        for k, (p, rad) in enumerate(taken):
            G.block_disc(p, rad + 0.25 + (0.1 if k == 0 else 0.0))
        try:
            for _ in range(tries):
                if rng.random() < 0.25:
                    i, p = 0, wps[0].copy()                      # the first turn goes wrong
                else:
                    s = self.u(0.4, total - 0.4)
                    i = 0
                    while i < len(lens) - 1 and s > lens[i]:
                        s -= lens[i]
                        i += 1
                    if s < 0.4 or lens[i] - s < 0.3:           # keep p clear of the route's corners
                        continue
                    p = wps[i] + (wps[i + 1] - wps[i]) * (s / lens[i])
                R = wps[i + 1]
                th = math.atan2(R[1] - p[1], R[0] - p[0])
                delta = math.radians(self.u(25, 75)) * (1 if rng.random() < 0.5 else -1)
                d = self.u(0.6, 1.8)
                q = p + d * np.array([math.cos(th + delta), math.sin(th + delta)])
                if np.linalg.norm(R - q) < 0.8:
                    continue
                # p->q and q->R walkable, and the lines from the detour back to R (the expert's correction) too
                if not (self._seg_nav(p, q) and self._seg_nav(q, R)
                        and all(self._seg_nav(p + f * (q - p), R) for f in (0.33, 0.66))):
                    continue
                new = wps[:i + 1] + ([] if i == 0 and np.allclose(p, wps[0]) else [p]) + [q] + wps[i + 1:]
                extra = d + float(np.linalg.norm(R - q)) - float(np.linalg.norm(R - p))
                out = dict(spec)
                goal = dict(spec["goal"])
                goal.update(waypoints=[w.tolist() for w in new], path_length_m=spec["goal"]["path_length_m"] + extra)
                out.update(base_category=spec["category"], category="recovery", goal=goal,
                           recovery={"p": p.tolist(), "q": q.tolist(), "rejoin": R.tolist(), "segment": i,
                                     "off_route_deg": round(math.degrees(delta), 1), "detour_m": round(d, 2),
                                     "at_start": bool(i == 0 and np.allclose(p, wps[0]))})
                return out
            self.why["recovery: no free detour"] += 1
            return None
        finally:
            G.clear_blocks()

    def timeline(self, words: str, category: str) -> dict:
        """Gesture and speech: the arm is up and held >= 3 s before the robot moves (the VLA's gesture window), the
        instruction is said while pointing, the arm comes down 0.8-1.5 s after the robot starts."""
        n = len(words.split())
        if category == "no_pointing":
            t_speak = self.u(0.8, 1.5)
            t_end = t_speak + SECONDS_PER_WORD * n + 0.2
            return {"t_raise": None, "t_up": None, "t_speak": t_speak, "t_speech_end": t_end, "t_go": t_end + self.u(0.4, 0.8),
                    "t_lower": None, "t_down": None, "wave": [self.u(0.3, 0.8), self.u(2.0, 2.8)], "end_hold": self.u(0.6, 1.0)}
        t_raise = self.u(0.5, 1.0)
        t_up = t_raise + self.u(0.6, 0.9)
        t_speak = t_up + self.u(0.2, 0.6)
        t_end = t_speak + SECONDS_PER_WORD * n + 0.2
        t_go = max(t_end + self.u(0.3, 0.7), t_up + self.u(3.0, 3.4))
        t_lower = t_go + self.u(0.8, 1.5)
        return {"t_raise": t_raise, "t_up": t_up, "t_speak": t_speak, "t_speech_end": t_end, "t_go": t_go,
                "t_lower": t_lower, "t_down": t_lower + self.u(0.6, 0.9), "end_hold": self.u(0.6, 1.0)}
