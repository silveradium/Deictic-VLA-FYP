"""Geometry caches for every usable storey of every scan: each storey is one environment. No Isaac needed.

  python3 data_pipeline/synthetic/scene_prep.py            # all scans in SOURCES, writes _assets/scenes/<env>/

Adapted from ~/unitree_pointing_research/scripts/02_scene_geometry.py (same floor detection, 5 cm navigable grid
eroded by the robot radius, 5 cm occupancy voxels), but per storey and with object annotations from either HM3D
(semantic GLB + txt, 00861 only in the example release) or MP3D (.house file object boxes).

Per environment: geometry.npz (as before), objects.json (objects on that storey with a navigation goal), navmap.png.
An environment is kept when its navigable area is at least MIN_NAV_M2.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from glb_io import _accessor, _read, load_glb  # noqa: E402
from props import ASSETS, REPO  # noqa: E402

HM3D = Path.home() / "unitree_pointing_research" / "simulation"
SOURCES = {   # scan id -> GLB, collider USD, semantics
    "00861-GLAQ4DNUx5U": {"glb": HM3D / "environments/hm3d_example/00861-GLAQ4DNUx5U/GLAQ4DNUx5U.glb",
                          "usd": HM3D / "scenes/00861-GLAQ4DNUx5U/00861-GLAQ4DNUx5U_raw.usd",
                          "hm3d_sem": ("GLAQ4DNUx5U.semantic.glb", "GLAQ4DNUx5U.semantic.txt")},
    "00770-NBg5UqG3di3": {"glb": HM3D / "environments/hm3d_example/00770-NBg5UqG3di3/NBg5UqG3di3.glb",
                          "usd": HM3D / "scenes/00770-NBg5UqG3di3/00770-NBg5UqG3di3_raw.usd"},
    "00337-CFVBbU9Rsyb": {"glb": HM3D / "environments/hm3d_example/00337-CFVBbU9Rsyb/CFVBbU9Rsyb.glb",
                          "usd": HM3D / "scenes/00337-CFVBbU9Rsyb/00337-CFVBbU9Rsyb_raw.usd"},
    "mp3d-17DRP5sb8fy": {"glb": REPO / "data/habitat/scene_datasets/mp3d/17DRP5sb8fy/17DRP5sb8fy.glb",
                         "usd": ASSETS / "scenes/17DRP5sb8fy/17DRP5sb8fy_raw.usd",
                         "house": REPO / "data/habitat/scene_datasets/mp3d/17DRP5sb8fy/17DRP5sb8fy.house"},
}
GRID, VOX, ROBOT_RADIUS = 0.05, 0.05, 0.25
OBST_BAND = (0.10, 1.20)
MIN_NAV_M2 = 12.0
TARGETS = {   # raw annotation category -> target class (door is what the real T6 uses)
    "door": "door", "doorway": "door", "door frame": "door", "trash can": "dustbin", "recycle bin": "dustbin",
    "garbage bin": "dustbin", "wastebin": "dustbin", "chair": "chair", "armchair": "chair", "plant": "plant",
    "flowerpot": "plant", "potted plant": "plant", "stool": "stool", "fan": "fan",
}


def sample_surface(V, F, n, rng, ids=None):
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    cr = np.cross(b - a, c - a)
    area = 0.5 * np.linalg.norm(cr, axis=1)
    nrm = cr / np.maximum(2 * area[:, None], 1e-12)
    fi = rng.choice(len(F), size=n, p=area / area.sum())
    r1, r2 = rng.random(n), rng.random(n)
    s = np.sqrt(r1)
    P = (1 - s)[:, None] * a[fi] + (s * (1 - r2))[:, None] * b[fi] + (s * r2)[:, None] * c[fi]
    return P, nrm[fi], (ids[fi] if ids is not None else None)


def storeys_of(P, N, V):
    up = N[:, 2] > 0.9
    zb = np.arange(V[:, 2].min(), V[:, 2].max() + 0.02, 0.02)
    h, _ = np.histogram(P[up, 2], bins=zb)
    peaks = sorted([i for i in range(1, len(h) - 1) if h[i] >= h[i - 1] and h[i] >= h[i + 1] and h[i] > 0.04 * h.sum()],
                   key=lambda i: -h[i])
    out = []
    for i in peaks:
        z = zb[i] + 0.01
        if all(abs(z - s) > 1.5 for s in out):
            out.append(z)
    return sorted(out)


def nav_goal(mask_fp, navigable, xy0):
    d_obj = ndimage.distance_transform_edt(~mask_fp) * GRID
    cand = navigable & (d_obj > 0.25) & (d_obj < 1.0)
    if not cand.any():
        return None, None
    ij = np.argwhere(cand)
    k = np.argmin(d_obj[ij[:, 0], ij[:, 1]])
    g = xy0 + (ij[k] + 0.5) * GRID
    return [float(g[0]), float(g[1])], float(d_obj[ij[k][0], ij[k][1]])


def house_objects(path):
    cats, objs = {}, []
    for line in Path(path).read_text().splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "C":
            cats[int(t[1])] = t[3].replace("_", " ")
        elif t[0] == "O":
            c, a0, a1, r = np.array(t[4:7], float), np.array(t[7:10], float), np.array(t[10:13], float), np.array(t[13:16], float)
            objs.append({"object_id": int(t[1]), "region_id": int(t[2]), "cat": int(t[3]), "c": c, "a0": a0, "a1": a1, "r": r})
    for o in objs:
        o["category"] = cats.get(o["cat"], "unknown")
        a2 = np.cross(o["a0"], o["a1"])
        corners = np.array([o["c"] + sx * o["r"][0] * o["a0"] + sy * o["r"][1] * o["a1"] + sz * o["r"][2] * a2
                            for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
        o["lo"], o["hi"] = corners.min(0), corners.max(0)
    return objs


def build(scan: str, info: dict, rng) -> list[str]:
    V, F, _ = load_glb(info["glb"])
    print(f"[{scan}] V={len(V)} F={len(F)} bounds {V.min(0).round(2)}..{V.max(0).round(2)}", flush=True)
    P, N, _ = sample_surface(V, F, 6_000_000, rng)
    v0 = V.min(0) - 0.1
    dims = np.ceil((V.max(0) + 0.1 - v0) / VOX).astype(int)
    occ = np.zeros(dims, bool)
    vi = np.floor((P - v0) / VOX).astype(int)
    occ[vi[:, 0], vi[:, 1], vi[:, 2]] = True
    # semantics: (id, category, points) per object
    sem_vox = np.zeros(dims, np.int16)
    sem_objs = []
    if "hm3d_sem" in info:
        d = Path(info["glb"]).parent
        rows = (d / info["hm3d_sem"][1]).read_text().splitlines()[1:]
        hex2obj = {}
        for r_ in rows:
            p = r_.split(",")
            hex2obj[int(p[1], 16)] = (int(p[0]), ",".join(p[2:-1]).strip('"'), int(p[-1]))
        Vs, Fs, _ = load_glb(d / info["hm3d_sem"][0])
        js, buf = _read(d / info["hm3d_sem"][0])
        cl = np.concatenate([_accessor(js, buf, p["attributes"]["COLOR_0"])[:, :3] for m in js["meshes"] for p in m["primitives"]])
        s8 = np.round(np.where(cl <= 0.0031308, 12.92 * cl, 1.055 * np.power(cl, 1 / 2.4) - 0.055) * 255).astype(np.int64)
        vid = np.array([hex2obj.get(int(k), (0,))[0] for k in s8[:, 0] * 65536 + s8[:, 1] * 256 + s8[:, 2]])
        Ps, _, pid = sample_surface(Vs, Fs, 3_000_000, rng, ids=vid[Fs[:, 0]])
        vi = np.floor((Ps - v0) / VOX).astype(int)
        ok = np.all((vi >= 0) & (vi < dims), axis=1)
        sem_vox[vi[ok, 0], vi[ok, 1], vi[ok, 2]] = pid[ok]
        id2 = {v[0]: v for v in hex2obj.values()}
        for oid in np.unique(pid):
            if oid and oid in id2 and (pid == oid).sum() >= 30:
                pts = Ps[pid == oid]
                sem_objs.append({"object_id": int(oid), "category": id2[oid][1], "region_id": id2[oid][2],
                                 "lo": np.percentile(pts, 2, 0), "hi": np.percentile(pts, 98, 0), "pts": pts})
    elif "house" in info:
        for o in house_objects(info["house"]):
            g = np.stack(np.meshgrid(*[np.linspace(-1, 1, 7)] * 3), -1).reshape(-1, 3)
            a2 = np.cross(o["a0"], o["a1"])
            pts = o["c"] + (g * o["r"]) @ np.stack([o["a0"], o["a1"], a2])
            sem_objs.append({"object_id": o["object_id"], "category": o["category"], "region_id": o["region_id"],
                             "lo": o["lo"], "hi": o["hi"], "pts": pts})
    envs = []
    for k, floor_z0 in enumerate(storeys_of(P, N, V)):
        sel = (N[:, 2] > 0.9) & (np.abs(P[:, 2] - floor_z0) < 0.05)
        floor_z = float(np.median(P[sel, 2]))
        xy0 = V[:, :2].min(0) - 0.5
        W, H = np.ceil((V[:, :2].max(0) + 0.5 - xy0) / GRID).astype(int)

        def cell(p):
            return np.floor((p[:, :2] - xy0) / GRID).astype(int)
        floor, obst = np.zeros((W, H), bool), np.zeros((W, H), bool)
        c = cell(P[sel])
        floor[c[:, 0], c[:, 1]] = True
        c = cell(P[(P[:, 2] > floor_z + OBST_BAND[0]) & (P[:, 2] < floor_z + OBST_BAND[1])])
        obst[c[:, 0], c[:, 1]] = True
        floor = ndimage.binary_closing(floor, iterations=2)
        obst = ndimage.binary_dilation(obst, iterations=1)
        free = floor & ~obst
        lab, n = ndimage.label(free)
        if n > 1:
            free = lab == (1 + int(np.argmax(ndimage.sum(free, lab, range(1, n + 1)))))
        dist = ndimage.distance_transform_edt(free) * GRID
        navigable = dist > ROBOT_RADIUS
        nav_m2 = float(navigable.sum() * GRID ** 2)
        env = f"{scan}@{k}"
        print(f"[{env}] floor z {floor_z:.2f}: free {free.sum() * GRID ** 2:.1f} m2, navigable {nav_m2:.1f} m2", flush=True)
        if nav_m2 < MIN_NAV_M2:
            continue
        objects = []
        for o in sem_objs:
            if o["hi"][2] < floor_z - 0.2 or o["lo"][2] > floor_z + 1.8:
                continue
            ob = {"object_id": o["object_id"], "category": o["category"], "region_id": o["region_id"],
                  "target_class": TARGETS.get(o["category"].lower()),
                  "centroid": ((o["lo"] + o["hi"]) / 2).tolist(), "bbox_min": o["lo"].tolist(), "bbox_max": o["hi"].tolist()}
            if ob["target_class"]:
                fp = cell(o["pts"][o["pts"][:, 2] < floor_z + 1.5])
                fp = fp[(fp[:, 0] >= 0) & (fp[:, 0] < W) & (fp[:, 1] >= 0) & (fp[:, 1] < H)]
                m = np.zeros((W, H), bool)
                m[fp[:, 0], fp[:, 1]] = True
                g, dg = nav_goal(m, navigable, xy0)
                if g:
                    ob["nav_goal"], ob["nav_goal_dist_to_object"] = [g[0], g[1], floor_z], dg
            objects.append(ob)
        out = ASSETS / "scenes" / env
        out.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(out / "geometry.npz", floor_z=floor_z, grid_origin=xy0, grid_res=GRID, navigable=navigable,
                            free=free, dist=dist.astype(np.float32), vox_origin=v0, vox_size=VOX, occ=occ, sem_vox=sem_vox)
        (out / "objects.json").write_text(json.dumps({"scene": scan, "env": env, "storey": k, "floor_z": floor_z,
                                                      "navigable_m2": nav_m2, "scan_usd": str(info["usd"]),
                                                      "objects": objects}, indent=1) + "\n")
        import cv2
        img = np.zeros((H, W, 3), np.uint8)
        img[free.T] = (90, 90, 90)
        img[navigable.T] = (200, 200, 200)
        cv2.imwrite(str(out / "navmap.png"), cv2.resize(cv2.flip(img, 0), (W * 2, H * 2), interpolation=cv2.INTER_NEAREST))
        tg = sum(1 for o in objects if o.get("nav_goal"))
        print(f"[{env}] kept: {len(objects)} objects, {tg} targetable", flush=True)
        envs.append(env)
    return envs


if __name__ == "__main__":
    rng = np.random.default_rng(0)
    only = sys.argv[1:]
    all_envs = []
    for scan, info in SOURCES.items():
        if (only and scan not in only) or not Path(info["glb"]).exists():
            continue
        all_envs += build(scan, info, rng)
    print("environments:", all_envs)
