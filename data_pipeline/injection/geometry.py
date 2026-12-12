"""Geometry of a pointing gesture seen by Roxy's camera. Pure numpy, no MediaPipe.

Frames: the camera's optical frame, x right, y down, z forward (OpenCV). MediaPipe's pose world
landmarks use the same axes, in metres, with the origin between the hips; image landmarks are pixels.

The chain, for one frame (docs/injection_study.md, "Estimated bearing"):

  image + world landmarks --solve_translation--> body in the camera frame
  eye midpoint E, fingertip F               --> ray F + s (F - E)
  lowest visible foot                       --> floor plane y = y_floor
  ray x floor                               --> target T          --bearing_deg--> angle, left positive
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

# Pose landmark indices (MediaPipe BlazePose, 33 points)
NOSE, L_EYE, R_EYE = 0, 2, 5
SHOULDER = {"left": 11, "right": 12}
ELBOW = {"left": 13, "right": 14}
WRIST = {"left": 15, "right": 16}
PINKY = {"left": 17, "right": 18}
INDEX = {"left": 19, "right": 20}
THUMB = {"left": 21, "right": 22}
HIP = {"left": 23, "right": 24}
FEET = (27, 28, 29, 30, 31, 32)  # ankles, heels, foot tips
BODY = tuple(range(11, 33))     # face points are left out of the translation fit: tiny, noisy baselines


@dataclass(frozen=True)
class Intrinsics:
    fx: float
    fy: float
    cx: float
    cy: float
    width: int
    height: int

    def square_crop(self, size: int = 512, cut_bottom: float = 0.0) -> "Intrinsics":
        """After navila_node's crop: cut_bottom of the rows off the bottom (the dome; top rows and cy
        stay put), then the centre square of what is left, resized to size x size."""
        h = int(round(self.height * (1 - cut_bottom))) if cut_bottom > 0 else self.height
        s = min(self.width, h)
        ox, oy, k = (self.width - s) / 2, (h - s) // 2, size / s
        return Intrinsics(self.fx * k, self.fy * k, (self.cx - ox) * k, (self.cy - oy) * k, size, size)

    def mirrored(self) -> "Intrinsics":
        """For frames flipped left-right (the export's _flip episodes)."""
        return Intrinsics(self.fx, self.fy, self.width - 1 - self.cx, self.cy, self.width, self.height)

    def project(self, p: np.ndarray) -> np.ndarray | None:
        """3D camera point -> pixel; None behind the camera."""
        if p[2] <= 1e-3:
            return None
        return np.array([self.fx * p[0] / p[2] + self.cx, self.fy * p[1] / p[2] + self.cy])

    def backproject(self, uv, z: float) -> np.ndarray:
        return np.array([(uv[0] - self.cx) * z / self.fx, (uv[1] - self.cy) * z / self.fy, z])


def solve_translation(img: np.ndarray, world: np.ndarray, weights: np.ndarray, K: Intrinsics,
                      idx=BODY) -> tuple[np.ndarray, float]:
    """Where the body is: t such that world + t projects onto the image landmarks.

    Per landmark (X, Y, Z) at pixel (u, v):  fx (X + tx) = (u - cx)(Z + tz)  and the same in y.
    Both are linear in t, so all visible landmarks give one weighted least-squares problem. The body's
    size comes from MediaPipe (an average adult), so the distance is as good as that assumption.
    Returns t and the RMS reprojection error in pixels."""
    rows, rhs, w = [], [], []
    for i in idx:
        if weights[i] <= 0:
            continue
        X, Y, Z = world[i]
        du, dv = img[i, 0] - K.cx, img[i, 1] - K.cy
        rows += [[K.fx, 0.0, -du], [0.0, K.fy, -dv]]
        rhs += [du * Z - K.fx * X, dv * Z - K.fy * Y]
        w += [weights[i]] * 2
    if len(rows) < 12:  # 6 landmarks
        raise ValueError("too few visible landmarks to place the body")
    A, b, sw = np.array(rows), np.array(rhs), np.sqrt(np.array(w))
    t = np.linalg.lstsq(A * sw[:, None], b * sw, rcond=None)[0]
    cam = world + t
    err = [np.linalg.norm(K.project(cam[i]) - img[i]) for i in idx if weights[i] > 0 and cam[i, 2] > 1e-3]
    return t, float(np.sqrt(np.mean(np.square(err)))) if err else float("inf")


def angle_deg(a: np.ndarray, b: np.ndarray) -> float:
    c = np.dot(a, b) / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-9)
    return math.degrees(math.acos(float(np.clip(c, -1.0, 1.0))))


@dataclass
class Arm:
    side: str            # "left" / "right": the person's own side
    elbow_deg: float     # 180 = straight
    raise_deg: float     # upper arm (or forearm, by="forearm") vs torso: ~10 hanging, 90 horizontal
    pointing: bool


def arms(world: np.ndarray, vis: np.ndarray, min_vis: float, min_elbow: float, min_raise: float,
         by: str = "upper") -> list[Arm]:
    """Both arms, measured in 3D (world landmarks), the more raised first.

    by: what "raised" is measured on. The upper arm of a relaxed arm can stand 30 degrees off the torso,
    more than an arm pointing low, so "upper" then picks the hanging arm; its forearm still hangs."""
    out = []
    for side in ("left", "right"):
        s, e, w, h = (world[j[side]] for j in (SHOULDER, ELBOW, WRIST, HIP))
        seen = min(vis[SHOULDER[side]], vis[ELBOW[side]], vis[WRIST[side]]) >= min_vis
        elbow = angle_deg(s - e, w - e)
        raise_ = angle_deg((w - e) if by == "forearm" else (e - s), h - s)
        out.append(Arm(side, elbow, raise_, seen and elbow >= min_elbow and raise_ >= min_raise))
    return sorted(out, key=lambda a: (a.pointing, a.raise_deg), reverse=True)


def eye_point(pts: np.ndarray, which: str = "midpoint") -> np.ndarray:
    if which == "left":
        return pts[L_EYE]
    if which == "right":
        return pts[R_EYE]
    return (pts[L_EYE] + pts[R_EYE]) / 2


def floor_y(cam: np.ndarray, vis: np.ndarray, min_vis: float, K: Intrinsics, img: np.ndarray) -> float | None:
    """y of the floor (camera frame, y down) from the lowest visible foot landmark inside the frame."""
    ys = [cam[i, 1] for i in FEET
          if vis[i] >= min_vis and 0 <= img[i, 0] < K.width and 0 <= img[i, 1] < K.height]
    return max(ys) if ys else None


def ray_floor(origin: np.ndarray, direction: np.ndarray, y_floor: float, far_m: float) -> tuple[np.ndarray, str]:
    """Where the ray origin + s d (s > 0) meets the floor y = y_floor.

    A ray that is level or points up never does: the target is then taken far_m along the ray's
    horizontal direction, at floor height ("level"). Pointing over Roxy's head at something behind it
    looks like that."""
    d = direction / max(np.linalg.norm(direction), 1e-9)
    if d[1] > 0.05:  # going down by more than ~3 degrees
        s = (y_floor - origin[1]) / d[1]
        if s > 0:
            return origin + s * d, "floor"
    h = np.array([d[0], 0.0, d[2]])
    n = np.linalg.norm(h)
    if n < 1e-6:  # straight up or down: no direction at all
        return np.array([origin[0], y_floor, origin[2]]), "vertical"
    return np.array([origin[0], y_floor, origin[2]]) + far_m * h / n, "level"


def bearing_deg(target: np.ndarray, robot_centre_behind_m: float = 0.0) -> float:
    """Angle of a camera-frame point seen from the robot, degrees, left positive, in (-180, 180]."""
    b = math.degrees(math.atan2(-target[0], target[2] + robot_centre_behind_m))
    return 180.0 if b <= -180.0 else b


def circular_mean_deg(angles) -> float | None:
    angles = [a for a in angles if a is not None]
    if not angles:
        return None
    r = np.radians(angles)
    return math.degrees(math.atan2(np.mean(np.sin(r)), np.mean(np.cos(r))))


def wrap_deg(a: float) -> float:
    return (a + 180.0) % 360.0 - 180.0


def to_edge(p, through, width: int, height: int) -> np.ndarray | None:
    """The point where the ray from p through `through` leaves the width x height frame."""
    p, q = np.asarray(p, float), np.asarray(through, float)
    d = q - p
    if np.linalg.norm(d) < 1e-6:
        return None
    ts = []
    for k, lim in ((0, width - 1), (1, height - 1)):
        if abs(d[k]) > 1e-9:
            ts += [(0 - p[k]) / d[k], (lim - p[k]) / d[k]]
    ts = [t for t in ts if t > 0]
    best = None
    for t in sorted(ts):
        e = p + t * d
        if -0.5 <= e[0] <= width - 0.5 and -0.5 <= e[1] <= height - 0.5:
            best = e
    return best
