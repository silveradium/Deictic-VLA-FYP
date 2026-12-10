"""Environment geometry for sampling and planning (pure numpy: usable without Isaac).

An environment is one storey of one scan (HM3D example scans, Habitat's free MP3D scan), cached by scene_prep.py
in data/synthetic/_assets/scenes/<env>/ (env = "<scan>@<storey>"):
  geometry.npz   floor_z, 5 cm navigable grid (eroded by the robot radius), clearance, 5 cm occupancy voxels
  objects.json   annotated objects on the storey (HM3D semantics for 00861, MP3D .house boxes) + the scan's USD
The scans' USDs with triangle-mesh colliders: ~/unitree_pointing_research (HM3D, Kit asset converter) and
_assets/scenes/17DRP5sb8fy (prepare_assets.py).

Frames: the simulator puts the storey's floor at z = 0, i.e. sim = scan - (0, 0, floor_z). This module works in
scan coordinates for x, y and in sim coordinates for z (heights above the floor) unless noted.
"""

from __future__ import annotations

import heapq
import json
from pathlib import Path

import numpy as np

from props import ASSETS

SCENES_DIR = ASSETS / "scenes"
TEST_ENVS = ("mp3d-17DRP5sb8fy@0",)      # held out: unseen scan (another dataset, MP3D) for the test split


def environments() -> list[str]:
    return sorted(p.name for p in SCENES_DIR.iterdir() if (p / "geometry.npz").exists())


def scan_usd(env: str) -> Path:
    return Path(json.loads((SCENES_DIR / env / "objects.json").read_text())["scan_usd"])


def unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-9)


class SceneGeom:
    def __init__(self, env: str):
        cache = SCENES_DIR / env
        d = np.load(cache / "geometry.npz")
        self.env, self.scene = env, env.split("@")[0]
        self.floor_z = float(d["floor_z"])          # HM3D z of the storey used
        self.go, self.gr = d["grid_origin"], float(d["grid_res"])
        self.nav, self.free, self.dist = d["navigable"], d["free"], d["dist"]
        self.vo, self.vs = d["vox_origin"], float(d["vox_size"])
        self.occ, self.sem = d["occ"], d["sem_vox"]
        meta = json.loads((cache / "objects.json").read_text())
        self.objects = {o["object_id"]: o for o in meta["objects"]}
        self.navigable_m2 = float(meta.get("navigable_m2", self.nav.sum() * self.gr ** 2))
        self.nav_cells = np.argwhere(self.nav)
        self._blocked = np.zeros_like(self.nav)

    # ---------------------------------------------------------------- grid <-> world
    def to_cell(self, xy):
        return tuple(np.floor((np.asarray(xy)[:2] - self.go) / self.gr).astype(int))

    def to_xy(self, ij):
        return self.go + (np.asarray(ij) + 0.5) * self.gr

    def _in(self, ij):
        return 0 <= ij[0] < self.nav.shape[0] and 0 <= ij[1] < self.nav.shape[1]

    def is_nav(self, xy) -> bool:
        ij = self.to_cell(xy)
        return self._in(ij) and bool(self.nav[ij]) and not self._blocked[ij]

    def clearance(self, xy) -> float:
        ij = self.to_cell(xy)
        return float(self.dist[ij]) if self._in(ij) else 0.0

    def sample_nav(self, rng, min_clear: float = 0.0):
        for _ in range(10000):
            ij = self.nav_cells[rng.integers(len(self.nav_cells))]
            if self.dist[ij[0], ij[1]] >= min_clear and not self._blocked[ij[0], ij[1]]:
                return self.to_xy(ij) + rng.uniform(-0.5, 0.5, 2) * self.gr
        raise RuntimeError("no navigable cell with that clearance")

    def snap_to_nav(self, xy, max_r: float = 3.0):
        i, j = self.to_cell(xy)
        ok = ~self._blocked[self.nav_cells[:, 0], self.nav_cells[:, 1]]
        cells = self.nav_cells[ok]
        d = np.hypot(cells[:, 0] - i, cells[:, 1] - j)
        k = int(np.argmin(d))
        return None if d[k] * self.gr > max_r else self.to_xy(cells[k])

    def block_disc(self, xy, r: float) -> None:
        """Mark a disc as an obstacle for planning (e.g. the person: body radius + robot radius)."""
        c = self.to_cell(xy)
        ii, jj = np.ogrid[:self.nav.shape[0], :self.nav.shape[1]]
        self._blocked |= (ii - c[0]) ** 2 + (jj - c[1]) ** 2 <= (r / self.gr) ** 2

    def clear_blocks(self) -> None:
        self._blocked[:] = False

    # ---------------------------------------------------------------- 3D (HM3D coordinates)
    def raycast(self, origin, direction, max_dist: float = 15.0, skip: float = 0.15):
        """March through the occupancy voxels. Returns (hit point, distance, semantic id) or (None, None, 0)."""
        d = unit(direction)
        ts = np.arange(skip, max_dist, self.vs * 0.5)
        P = np.asarray(origin, float)[None] + ts[:, None] * d[None]
        idx = np.floor((P - self.vo) / self.vs).astype(int)
        ok = np.all((idx >= 0) & (idx < self.occ.shape), axis=1)
        hit = np.zeros(len(P), bool)
        hit[ok] = self.occ[idx[ok, 0], idx[ok, 1], idx[ok, 2]]
        below = P[:, 2] < self.floor_z
        hit |= below
        if not hit.any():
            return None, None, 0
        k = int(np.argmax(hit))
        p = P[k]
        if below[k] and d[2] < -1e-6:
            p = np.asarray(origin, float) + (self.floor_z - origin[2]) / d[2] * d
        i = idx[k]
        sid = 0
        if np.all((i >= 0) & (i < self.sem.shape)):
            nb = self.sem[max(i[0] - 1, 0):i[0] + 2, max(i[1] - 1, 0):i[1] + 2, max(i[2] - 1, 0):i[2] + 2]
            v = nb[nb > 0]
            if len(v):
                sid = int(np.bincount(v).argmax())
        return p, float(np.linalg.norm(p - origin)), sid

    def line_of_sight(self, a, b, margin: float = 0.2) -> bool:
        d = np.asarray(b, float) - np.asarray(a, float)
        L = float(np.linalg.norm(d))
        _, t, _ = self.raycast(a, d, max_dist=L, skip=0.1)
        return t is None or t >= L - margin

    # ---------------------------------------------------------------- planning
    def astar(self, start_xy, goal_xy):
        """8-connected A* on the navigable grid, with a cost for passing close to walls."""
        s, g = self.to_cell(start_xy), self.to_cell(goal_xy)
        if not (self.is_nav(start_xy) and self.is_nav(goal_xy)):
            return None
        nav = self.nav & ~self._blocked
        pen = np.clip(0.6 - self.dist, 0, None) * 4.0
        openh, gc, par = [(0.0, s)], {s: 0.0}, {}
        nbr = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414),
               (-1, -1, 1.414)]
        while openh:
            _, c = heapq.heappop(openh)
            if c == g:
                path = [c]
                while c in par:
                    c = par[c]
                    path.append(c)
                return np.array([self.to_xy(p) for p in path[::-1]])
            for di, dj, w in nbr:
                n = (c[0] + di, c[1] + dj)
                if not self._in(n) or not nav[n]:
                    continue
                ng = gc[c] + w + pen[n]
                if ng < gc.get(n, 1e18):
                    gc[n], par[n] = ng, c
                    heapq.heappush(openh, (ng + np.hypot(n[0] - g[0], n[1] - g[1]), n))
        return None

    def simplify(self, path, max_seg: float = 10.0):
        """String pulling: keep a waypoint only where the straight line would leave the navigable grid."""
        if path is None or len(path) < 3:
            return path
        out, i = [path[0]], 0
        while i < len(path) - 1:
            j = len(path) - 1
            while j > i + 1:
                a, b = path[i], path[j]
                n = int(np.ceil(np.linalg.norm(b - a) / (self.gr * 0.5)))
                pts = a[None] + np.linspace(0, 1, n + 1)[:, None] * (b - a)[None]
                if np.linalg.norm(b - a) <= max_seg and all(self.is_nav(p) for p in pts):
                    break
                j -= 1
            out.append(path[j])
            i = j
        return np.array(out)
