"""Previews of a synthetic episode, for checking it by eye (no Isaac needed):

  topdown.png   the scene's navigable map: planned waypoints (blue), driven path (green), the person (orange,
                facing arrow), the pointed-at target (red), the goal (red x), the robot's start (black)
  preview.mp4   the Orbbec frames as recorded (nothing drawn on them), with a caption band below: instruction,
                time, gesture / speech phase, driver state and command
  contact.jpg   8 frames across the episode

  python3 data_pipeline/synthetic/preview.py data/synthetic/SYN-v0/ep_001     # rebuild from the bag + gt.json
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

SKELETON_UNUSED = [("r_shoulder", "r_elbow"), ("r_elbow", "r_wrist"), ("r_wrist", "r_index_tip"), ("l_shoulder", "l_elbow"),
            ("l_elbow", "l_wrist"), ("l_wrist", "l_index_tip"), ("r_shoulder", "l_shoulder"), ("neck", "pelvis"),
            ("r_hip", "r_knee"), ("r_knee", "r_ankle"), ("l_hip", "l_knee"), ("l_knee", "l_ankle"), ("r_hip", "l_hip"),
            ("neck", "head")]


def topdown(spec: dict, gt: dict, G, px_per_m: int = 60) -> np.ndarray:
    pts = [spec["robot"]["start_xy"], spec["human"]["xy"], spec["target"]["point"][:2], spec["goal"]["xy"]]
    pts += [r[1:3] for r in gt.get("trajectory_50hz", [])] + spec["goal"]["waypoints"]
    P = np.array(pts, float)
    lo, hi = P.min(0) - 1.5, P.max(0) + 1.5
    W, H = (int((hi - lo)[0] * px_per_m), int((hi - lo)[1] * px_per_m))
    img = np.full((H, W, 3), 40, np.uint8)
    xs = lo[0] + (np.arange(W) + 0.5) / px_per_m
    ys = hi[1] - (np.arange(H) + 0.5) / px_per_m
    gx, gy = np.meshgrid(xs, ys)
    ij = np.floor((np.stack([gx, gy], -1) - G.go) / G.gr).astype(int)
    ok = (ij[..., 0] >= 0) & (ij[..., 0] < G.nav.shape[0]) & (ij[..., 1] >= 0) & (ij[..., 1] < G.nav.shape[1])
    free = np.zeros((H, W), bool)
    nav = np.zeros((H, W), bool)
    free[ok] = G.free[ij[ok][:, 0], ij[ok][:, 1]]
    nav[ok] = G.nav[ij[ok][:, 0], ij[ok][:, 1]]
    img[free] = (150, 150, 150)
    img[nav] = (215, 215, 215)

    def uv(p):
        return int((p[0] - lo[0]) * px_per_m), int((hi[1] - p[1]) * px_per_m)

    for p in spec.get("props", []):
        col = {"target": (40, 40, 240), "distractor": (40, 160, 240), "clutter": (120, 120, 120)}.get(p["role"], (40, 170, 40))
        cv2.circle(img, uv(p["xy"]), 7, col, 2)
        if p["role"].startswith("landmark"):        # multi-step (SYN-v2): spoken landmarks, numbered in order
            cv2.putText(img, p["role"][-1], (uv(p["xy"])[0] + 8, uv(p["xy"])[1] - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1)
    t = spec["target"]
    if t.get("bbox_min"):
        cv2.rectangle(img, uv(t["bbox_min"]), uv(t["bbox_max"]), (60, 60, 230), 2)
    wps = spec["goal"]["waypoints"]
    for a, b in zip(wps[:-1], wps[1:]):
        cv2.line(img, uv(a), uv(b), (230, 140, 40), 2)
    traj = gt.get("trajectory_50hz", [])
    for a, b in zip(traj[:-1], traj[1:]):
        cv2.line(img, uv(a[1:3]), uv(b[1:3]), (60, 190, 60), 2)
    h, hy = spec["human"]["xy"], spec["human"]["yaw"]
    cv2.circle(img, uv(h), int(0.22 * px_per_m), (40, 140, 250), -1)
    cv2.arrowedLine(img, uv(h), uv((h[0] + 0.5 * math.cos(hy), h[1] + 0.5 * math.sin(hy))), (40, 140, 250), 2)
    cv2.drawMarker(img, uv(t["point"]), (40, 40, 240), cv2.MARKER_STAR, 22, 2)
    cv2.drawMarker(img, uv(spec["goal"]["xy"]), (40, 40, 240), cv2.MARKER_TILTED_CROSS, 18, 2)
    r, ry = spec["robot"]["start_xy"], spec["robot"]["start_yaw"]
    tri = np.array([[0.35, 0], [-0.25, 0.18], [-0.25, -0.18]])
    c, s = math.cos(ry), math.sin(ry)
    tri = tri @ np.array([[c, s], [-s, c]]) + np.array(r)
    cv2.fillPoly(img, [np.array([uv(p) for p in tri], np.int32)], (20, 20, 20))
    if traj:
        f = traj[-1]
        cv2.circle(img, uv(f[1:3]), 6, (60, 190, 60), -1)
    cv2.putText(img, f"{spec['instruction']}  ({spec['scene']})", (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                (255, 255, 255), 1, cv2.LINE_AA)
    return img


def annotate(rgb: np.ndarray, fr: dict, spec: dict) -> np.ndarray:
    """The frame untouched, with a caption band underneath."""
    tl = spec["timeline"]
    t = fr["t"]
    g = fr["gesture"]
    phase = ("pointing" if g["arm_blend"] > 0.99 else "arm moving" if g["arm_blend"] > 0.01 else "")
    if tl.get("wave") and tl["wave"][0] <= t <= tl["wave"][1]:
        phase = "waving"
    if tl["t_speak"] <= t <= tl["t_speech_end"]:
        phase += (" + " if phase else "") + "speaking"
    band = np.full((58, rgb.shape[1], 3), 24, np.uint8)
    lines = [f'"{spec["instruction"]}"  [{spec.get("category", "")} {spec.get("condition", "")}{spec.get("block", "")}'
             f' {"near" if spec.get("near") else "far"} -> {spec.get("response", "go")}]',
             f"t {t:5.2f} s  {phase or 'idle':22s} driver {fr['driver']:8s} vx {fr['cmd']['vx']:+.2f} m/s  "
             f"wz {math.degrees(fr['cmd']['wz']):+4.0f} deg/s"]
    for i, s_ in enumerate(lines):
        cv2.putText(band, s_, (6, 22 + 24 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (235, 235, 235), 1, cv2.LINE_AA)
    return np.vstack([rgb, band])


def write_all(ep_dir: Path, spec: dict, gt: dict, video: list, G, video_file: bool = True) -> None:
    ep_dir = Path(ep_dir)
    td = topdown(spec, gt, G)
    cv2.imwrite(str(ep_dir / "topdown.png"), td)
    if not video:
        return
    frames = gt["frames"]
    idx = np.linspace(0, len(video) - 1, 8).astype(int)
    tiles = [cv2.resize(annotate(video[i], frames[i], spec), (320, 269)) for i in idx]
    sheet = np.vstack([np.hstack(tiles[:4]), np.hstack(tiles[4:])])
    cv2.imwrite(str(ep_dir / "contact.jpg"), cv2.cvtColor(sheet, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not video_file:
        return
    inset_h = 150
    s = inset_h / td.shape[0]
    inset = cv2.cvtColor(cv2.resize(td, (max(1, int(td.shape[1] * s)), inset_h)), cv2.COLOR_BGR2RGB)
    import imageio.v2 as imageio

    with imageio.get_writer(ep_dir / "preview.mp4", fps=spec["camera"]["hz"], codec="libx264", quality=8,
                            macro_block_size=8) as w:
        for rgb, fr in zip(video, frames):
            img = annotate(rgb, fr, spec)
            ih, iw = inset.shape[:2]
            if iw < img.shape[1] // 3:          # small map in the caption band's corner area, not on the image
                img = np.vstack([img, np.zeros((ih + 8, img.shape[1], 3), np.uint8)])
                img[-ih - 4:-4, -iw - 4:-4] = inset
            w.append_data(img)


def main(ep_dir: str) -> None:
    here = Path(__file__).resolve().parent
    sys.path[:0] = [str(here), str(here / ".deps")]
    from mcap_ros2.reader import read_ros2_messages

    from scene_geom import SceneGeom

    ep = Path(ep_dir)
    import gzip
    gt = json.load(gzip.open(ep / "gt.json.gz", "rt")) if (ep / "gt.json.gz").exists() else json.loads((ep / "gt.json").read_text())
    video = [cv2.cvtColor(cv2.imdecode(np.frombuffer(bytes(m.ros_msg.data), np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
             for m in read_ros2_messages(str(next(ep.glob("*.mcap"))), topics=["/orbbec/color/image_raw/compressed"])]
    write_all(ep, gt["spec"], gt, video, SceneGeom(gt["spec"]["scene"]))
    print(f"wrote {ep}/topdown.png, preview.mp4, contact.jpg ({len(video)} frames)")


if __name__ == "__main__":
    main(sys.argv[1])
