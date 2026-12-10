"""The pointing person: an NVIDIA digital human (Isaac 5.1 People/DH_Characters, UsdSkel) animated by IK.

Import only after the SimulationApp exists (pxr). The person is a visual (not simulated); a kinematic capsule
around it (run_episode.py) lets the robot's physics and lidar treat it as an obstacle.

The gesture, solved on the character's own skeleton so the ground-truth joints are the rendered ones:
  * relaxed: arms down, fingers loosely curled, looking at the robot;
  * pointing: torso turned a little toward the target, the arm on the target's side raised by 2-link IK,
    index finger out and the other fingers curled, eyes on the target. Where the fingertip goes:
      - target ahead / to the side: on the eye->target line (eye-finger alignment, the strategy most people
        use: Herbort & Kunde 2016, Mayer et al. CHI 2018), with |N(0, intent_noise)| aiming error;
      - target steeply below (the floor at their feet, "come here"): along shoulder->target, arm extended,
        which is how people point down; blended between the two from -20 to -50 deg elevation.
  * the head follows a gaze point given per frame (target while pointing, then the robot it talks to).
pose_at(t) blends relaxed -> pointing -> relaxed on the episode's timeline (slerp per joint).
"""

from __future__ import annotations

import numpy as np
from pxr import Gf, Usd, UsdGeom, UsdSkel, Vt
from scipy.spatial.transform import Rotation

from characters import CHARACTERS, DH_DIR  # noqa: F401  (re-exported)

GEAR_GARMENTS = ("vest_highVis", "highVis", "apron")   # outfit garments hidden with hide_gear

KP_MAP = {  # ground-truth keypoint -> DH skeleton joint
    "head": "Head", "neck": "Neck1", "chest": "Chest", "pelvis": "Hips",
    "r_shoulder": "RightArm", "r_elbow": "RightForeArm", "r_wrist": "RightHand",
    "l_shoulder": "LeftArm", "l_elbow": "LeftForeArm", "l_wrist": "LeftHand",
    "r_hip": "RightLeg", "r_knee": "RightShin", "r_ankle": "RightFoot",
    "l_hip": "LeftLeg", "l_knee": "LeftShin", "l_ankle": "LeftFoot",
    "r_index_tip": "RightHandIndexEnd", "l_index_tip": "LeftHandIndexEnd",
}
FINGERS = ("Index", "Middle", "Ring", "Pinky")
# flexion (deg) of joints 1..4 (1 = metacarpal base, 2 = knuckle, 3, 4) per finger; thumb joints 1..3
CURL_RELAXED = {"Index": (0, 12, 18, 10), "Middle": (0, 16, 22, 12), "Ring": (0, 20, 26, 14),
                "Pinky": (0, 24, 30, 16), "Thumb": (6, 10, 12)}
CURL_POINTING = {"Index": (0, 0, 4, 2), "Middle": (0, 82, 95, 55), "Ring": (0, 86, 95, 55),
                 "Pinky": (0, 90, 95, 55), "Thumb": (22, 28, 38)}
SIDE = {"right": "Right", "left": "Left"}


def _m(gfm) -> np.ndarray:
    return np.array(gfm, dtype=float).T          # USD row-vector -> column-vector convention


def _unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-9)


def rot_between(a, b, frac: float = 1.0) -> np.ndarray:
    """Minimal rotation taking direction a to direction b (or `frac` of it)."""
    a, b = _unit(a), _unit(b)
    ax = np.cross(a, b)
    s, c = np.linalg.norm(ax), float(np.clip(np.dot(a, b), -1, 1))
    if s < 1e-9:
        if c > 0:
            return np.eye(3)
        ax = np.cross(a, [1, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1, 0])
    return Rotation.from_rotvec(_unit(ax) * np.arctan2(s, c) * frac).as_matrix()


def two_link_ik(S, G, l1, l2, pole):
    """Elbow for shoulder S and hand goal G (clamped to reach), bent toward `pole`."""
    d = G - S
    L = float(np.clip(np.linalg.norm(d), abs(l1 - l2) + 1e-3, l1 + l2 - 1e-4))
    u = _unit(d)
    G = S + u * L
    a = (l1 ** 2 - l2 ** 2 + L ** 2) / (2 * L)
    h = np.sqrt(max(l1 ** 2 - a ** 2, 0.0))
    p = pole - np.dot(pole, u) * u
    p = _unit(p if np.linalg.norm(p) > 1e-6 else np.cross(u, [1.0, 0.0, 0.0]))
    return S + a * u + h * p, G


def smoothstep(x: float) -> float:
    x = float(np.clip(x, 0.0, 1.0))
    return x * x * (3 - 2 * x)


class PointingHuman:
    def __init__(self, stage, url: str, path: str = "/World/Human", hide_gear: bool = True):
        self.stage, self.path = stage, path
        if stage.GetPrimAtPath(path):
            stage.RemovePrim(path)
        self.root = UsdGeom.Xform.Define(stage, path)
        self.root.GetPrim().GetReferences().AddReference(url)
        try:
            from isaacsim.core.utils.semantics import add_labels
            add_labels(self.root.GetPrim(), ["person"])
        except Exception:   # noqa: BLE001  (labels are a nice-to-have)
            pass
        self.skel_prim = next(p for p in Usd.PrimRange(self.root.GetPrim()) if p.IsA(UsdSkel.Skeleton))
        self.hidden = self._hide_gear() if hide_gear else []
        skel = UsdSkel.Skeleton(self.skel_prim)
        self.joints = [str(j) for j in skel.GetJointsAttr().Get()]
        self.leaf = {j.split("/")[-1]: i for i, j in enumerate(self.joints)}
        self.parent = [self.joints.index(j.rsplit("/", 1)[0]) if "/" in j else -1 for j in self.joints]
        self.rest_local = np.stack([_m(m) for m in skel.GetRestTransformsAttr().Get()])
        anim_path = f"{path}/PointingAnim"
        self.anim = UsdSkel.Animation.Define(stage, anim_path)
        self.anim.CreateJointsAttr().Set(skel.GetJointsAttr().Get())
        self.anim.CreateTranslationsAttr().Set(Vt.Vec3fArray([Gf.Vec3f(*t) for t in self.rest_local[:, :3, 3]]))
        self.anim.CreateScalesAttr().Set(Vt.Vec3hArray([Gf.Vec3h(1, 1, 1)] * len(self.joints)))
        self._rot_attr = self.anim.CreateRotationsAttr()
        UsdSkel.BindingAPI.Apply(self.skel_prim).CreateAnimationSourceRel().SetTargets([anim_path])
        # rest pose facts, in character space (the asset faces -Y, palms down in its T-pose)
        self.pos, self.yaw, self.rest_yaw = np.zeros(3), 0.0, 0.0
        W = self.fk(self.rest_local, world=False)
        f = self._eyes(W) - W[self.leaf["Head"]][:3, 3]
        self.rest_yaw = float(np.arctan2(f[1], f[0]))
        fwd_rest = np.array([np.cos(self.rest_yaw), np.sin(self.rest_yaw), 0.0])
        self.head_fwd_local = W[self.leaf["Head"]][:3, :3].T @ fwd_rest
        self.palm_sign = {}
        for s in ("Right", "Left"):     # sign that makes palm_normal() point down in the T-pose
            self.palm_sign[s] = 1.0
            self.palm_sign[s] = -1.0 if self.palm_normal(W, s)[2] > 0 else 1.0
        self.stature = float(self._eyes(W)[2] + 0.11)
        self.place(np.zeros(3), 0.0)
        self.key = {}
        self._ph = float(np.random.default_rng(abs(hash(url)) % (2 ** 32)).uniform(0, 2 * np.pi))

    # ---------------------------------------------------------------- scene
    def _hide_gear(self) -> list[str]:
        hidden = []
        for p in Usd.PrimRange(self.root.GetPrim()):
            name = p.GetName()
            if (name == "Accessories" and p.GetParent().IsA(UsdSkel.Root)) or \
                    (p.GetParent().GetName() == "Outfit" and any(g in name for g in GEAR_GARMENTS)):
                UsdGeom.Imageable(p).MakeInvisible()
                hidden.append(str(p.GetPath()).replace(self.path, ""))
        return hidden

    def place(self, pos, yaw: float) -> None:
        """Feet at `pos`, facing world yaw `yaw`."""
        self.pos, self.yaw = np.asarray(pos, float), float(yaw)
        c, s = np.cos(yaw - self.rest_yaw), np.sin(yaw - self.rest_yaw)
        M = np.eye(4)
        M[:3, :3] = [[c, -s, 0], [s, c, 0], [0, 0, 1]]
        M[:3, 3] = self.pos
        xf = UsdGeom.Xformable(self.root)
        xf.ClearXformOpOrder()
        xf.AddTransformOp().Set(Gf.Matrix4d(M.T.tolist()))
        self._skel_w = M     # the skeleton sits at the asset root (identity in the DH assets)

    @property
    def axes(self):
        fwd = np.array([np.cos(self.yaw), np.sin(self.yaw), 0.0])
        return fwd, np.array([-fwd[1], fwd[0], 0.0]), np.array([0.0, 0.0, 1.0])   # fwd, left, up

    # ---------------------------------------------------------------- kinematics
    def fk(self, local, world: bool = True) -> np.ndarray:
        W = [None] * len(self.joints)
        for i, p in enumerate(self.parent):
            W[i] = local[i] if p < 0 else W[p] @ local[i]
        W = np.stack(W)
        return np.einsum("ij,njk->nik", self._skel_w, W) if world else W

    def P(self, W, name):
        return W[self.leaf[name]][:3, 3]

    def _eyes(self, W):
        return 0.5 * (self.P(W, "LeftEye") + self.P(W, "RightEye"))

    def palm_normal(self, W, s):
        fdir = self.P(W, f"{s}HandMiddle1") - self.P(W, f"{s}Hand")
        lat = self.P(W, f"{s}HandIndex1") - self.P(W, f"{s}HandPinky1")
        return self.palm_sign[s] * _unit(np.cross(fdir, lat))

    def _rotate_world(self, local, joint: str, R: np.ndarray, W=None):
        """Apply world rotation R to `joint` (its subtree swings about the joint)."""
        W = self.fk(local) if W is None else W
        i = self.leaf[joint]
        Wn = W[i].copy()
        Wn[:3, :3] = R @ W[i][:3, :3]
        pw = W[self.parent[i]] if self.parent[i] >= 0 else self._skel_w
        local = local.copy()
        local[i] = np.linalg.inv(pw) @ Wn
        return local

    def _aim(self, local, joint: str, child: str, desired, frac: float = 1.0):
        W = self.fk(local)
        R = rot_between(self.P(W, child) - self.P(W, joint), desired, frac)
        return self._rotate_world(local, joint, R, W)

    def _curl(self, local, s: str, curls: dict):
        for f in FINGERS + ("Thumb",):
            W = self.fk(local)
            n = self.palm_normal(W, s)
            base = self.P(W, f"{s}Hand{f}2") - self.P(W, f"{s}Hand{f}1")
            ax = _unit(np.cross(base, n))          # flexion axis: rotating +angle moves the finger to the palm
            for k, ang in enumerate(curls[f], start=1):
                if ang:
                    local = self._rotate_world(local, f"{s}Hand{f}{k}", Rotation.from_rotvec(ax * np.radians(ang)).as_matrix())
        return local

    def tip(self, W, s):
        return self.P(W, f"{s}HandIndexEnd")

    # ---------------------------------------------------------------- poses
    def relaxed(self, rng) -> np.ndarray:
        fwd, left, up = self.axes
        L = self.rest_local.copy()
        for s, out in (("Right", -1.0), ("Left", 1.0)):
            ab = rng.uniform(0.08, 0.16)
            L = self._aim(L, f"{s}Arm", f"{s}ForeArm", -up + left * out * ab + fwd * 0.03)
            L = self._aim(L, f"{s}ForeArm", f"{s}Hand", -up + left * out * 0.04 + fwd * rng.uniform(0.2, 0.4))
            L = self._aim(L, f"{s}Hand", f"{s}HandMiddle1", -up + fwd * 0.08)
            L = self._curl(L, s, CURL_RELAXED)
        return L

    def pointing(self, relaxed, target, arm: str, rng, extension: float, intent_noise_deg: float):
        """Pointing pose from the relaxed one. Returns (local, info)."""
        fwd, left, up = self.axes
        s = SIDE[arm]
        L = relaxed.copy()
        # torso turns a little toward the target (30 % of its bearing, at most 25 deg), split over two joints
        rel = target[:2] - self.pos[:2]
        az = np.arctan2(np.dot(rel, left[:2]), np.dot(rel, fwd[:2]))
        twist = float(np.clip(0.3 * az, -np.radians(25), np.radians(25)))
        for j in ("Spine2", "Chest"):
            L = self._rotate_world(L, j, Rotation.from_rotvec(up * twist / 2).as_matrix())
        L = self._curl(self._uncurl(L, s), s, CURL_POINTING)
        W = self.fk(L)
        S, E0, H0, G0 = self.P(W, f"{s}Arm"), self.P(W, f"{s}ForeArm"), self.P(W, f"{s}Hand"), self.tip(W, s)
        l1 = np.linalg.norm(E0 - S)
        l2 = np.linalg.norm(H0 - E0) + np.linalg.norm(G0 - H0)   # forearm + straight wrist to the fingertip
        eye = self._eyes(W)
        d_true = _unit(target - eye)
        ax = _unit(np.cross(d_true, rng.normal(size=3)))
        d_int = Rotation.from_rotvec(ax * np.radians(intent_noise_deg)).apply(d_true)
        reach = extension * (l1 + l2)
        w_ = eye - S
        b, c = np.dot(w_, d_int), np.dot(w_, w_) - reach ** 2
        G_eye = eye + max(-b + np.sqrt(max(b * b - c, 0.0)), 0.05) * d_int
        d_sh = _unit(target - S)
        G_sh = S + reach * d_sh
        elev = np.degrees(np.arcsin(np.clip(d_int[2], -1, 1)))
        w_down = smoothstep((-20.0 - elev) / 30.0)
        G = (1 - w_down) * G_eye + w_down * G_sh
        out = -1.0 if arm == "right" else 1.0
        pole = _unit(-up + left * out * 0.6 - fwd * 0.2)
        E, G = two_link_ik(S, G, l1, l2, pole)
        L = self._aim(L, f"{s}Arm", f"{s}ForeArm", E - S)
        L = self._aim(L, f"{s}ForeArm", f"{s}Hand", G - E)
        L = self._aim(L, f"{s}Hand", f"{s}HandIndexEnd", G - E)      # straight wrist: the tip lands on G
        L = self._palm_down(L, s, 0.8)          # roll about the pointing line: index out, curled fingers under it
        info = {"arm": arm, "extension": float(extension), "intent_noise_deg": float(intent_noise_deg),
                "eye_to_target_dir": d_true.tolist(), "intended_dir_with_noise": d_int.tolist(),
                "elevation_deg": float(elev), "down_blend": float(w_down), "torso_twist_deg": float(np.degrees(twist))}
        return L, info

    def _palm_down(self, L, s, frac):
        """Roll the hand about its pointing line (wrist -> fingertip) so the palm faces down (frac of the way):
        the extended index and the curled fingers then read clearly from the side and the front."""
        W = self.fk(L)
        d = _unit(self.tip(W, s) - self.P(W, f"{s}Hand"))
        n = self.palm_normal(W, s)
        want = np.array([0, 0, -1.0]) - d * np.dot([0, 0, -1.0], d)
        if np.linalg.norm(want) < 0.2:          # pointing straight down: keep the palm toward the body
            return L
        n_p = _unit(n - d * np.dot(n, d))
        ang = np.arctan2(np.dot(np.cross(n_p, _unit(want)), d), np.dot(n_p, _unit(want)))
        return self._rotate_world(L, f"{s}Hand", Rotation.from_rotvec(d * ang * frac).as_matrix(), W)

    def waving(self, relaxed, arm: str, phase: float):
        """A hello wave (not pointing): upper arm out to the side, forearm up, open hand swinging."""
        fwd, left, up = self.axes
        s = SIDE[arm]
        out = -1.0 if arm == "right" else 1.0
        L = self._uncurl(relaxed, s)
        L = self._aim(L, f"{s}Arm", f"{s}ForeArm", _unit(left * out * 0.85 + fwd * 0.35 - up * 0.15))
        swing = 0.35 * np.sin(2 * np.pi * 1.6 * phase)
        L = self._aim(L, f"{s}ForeArm", f"{s}Hand", _unit(up + left * out * swing + fwd * 0.15))
        L = self._aim(L, f"{s}Hand", f"{s}HandMiddle1", _unit(up + left * out * swing * 1.3 + fwd * 0.1))
        return L

    def animate(self, L, t: float, speaking: bool):
        """Life on top of a pose: slow sway and breathing, and the jaw moving while the person speaks."""
        fwd, left, up = self.axes
        L = self._rotate_world(L, "Spine1", Rotation.from_rotvec(up * np.radians(1.2) * np.sin(2 * np.pi * t / 4.3 + self._ph)).as_matrix())
        L = self._rotate_world(L, "Chest", Rotation.from_rotvec(left * np.radians(0.8) * np.sin(2 * np.pi * t / 3.6 + 2 * self._ph)).as_matrix())
        if speaking and "Jaw" in self.leaf:
            W = self.fk(L)
            f = self.head_fwd(W)
            ax = _unit(np.cross(up, f))
            open_deg = 7.0 * abs(np.sin(2 * np.pi * 3.2 * t)) * (0.6 + 0.4 * abs(np.sin(2 * np.pi * 0.9 * t)))
            L = self._rotate_world(L, "Jaw", Rotation.from_rotvec(ax * np.radians(open_deg)).as_matrix(), W)
        return L

    def _uncurl(self, L, s):
        """Back to the rest finger joints of one hand (keep the rest of the pose)."""
        L = L.copy()
        for f in FINGERS + ("Thumb",):
            for k in range(1, 5):
                j = f"{s}Hand{f}{k}"
                if j in self.leaf:
                    L[self.leaf[j]] = self.rest_local[self.leaf[j]]
        return L

    def gaze(self, local, point, max_deg: float = 75.0):
        """Turn neck (40 %) and head (the rest) so the face looks at `point`, at most `max_deg` away."""
        W = self.fk(local)
        f0 = self.head_fwd(W)
        d = _unit(point - self._eyes(W))
        ang = np.degrees(np.arccos(np.clip(np.dot(_unit(f0), d), -1, 1)))
        d_lim = rot_between(f0, d, min(1.0, max_deg / max(ang, 1e-6))) @ _unit(f0)
        local = self._rotate_world(local, "Neck2", rot_between(f0, d_lim, 0.4), W)
        W = self.fk(local)
        return self._rotate_world(local, "Head", rot_between(self.head_fwd(W), d_lim), W)

    def head_fwd(self, W):
        return W[self.leaf["Head"]][:3, :3] @ self.head_fwd_local

    # ---------------------------------------------------------------- animation
    def setup_gesture(self, target, arm: str, rng, extension: float, intent_noise_deg: float):
        self.key["relaxed"] = self.relaxed(rng)
        self.key["pointing"], info = self.pointing(self.key["relaxed"], np.asarray(target, float), arm, rng,
                                                   extension, intent_noise_deg)
        r0 = Rotation.from_matrix(self.key["relaxed"][:, :3, :3])
        r1 = Rotation.from_matrix(self.key["pointing"][:, :3, :3])
        self._r0, self._dr = r0, (r0.inv() * r1).as_rotvec()
        return info

    def blend(self, a: float) -> np.ndarray:
        """Pose between relaxed (0) and pointing (1)."""
        L = self.key["relaxed"].copy()
        L[:, :3, :3] = (self._r0 * Rotation.from_rotvec(self._dr * a)).as_matrix()
        return L

    def write(self, local) -> None:
        q = Rotation.from_matrix(local[:, :3, :3]).as_quat()      # x, y, z, w
        self._rot_attr.Set(Vt.QuatfArray([Gf.Quatf(float(w), float(x), float(y), float(z)) for x, y, z, w in q]))

    def keypoints(self, local) -> dict:
        W = self.fk(local)
        J = {k: self.P(W, v).copy() for k, v in KP_MAP.items()}
        J["eye"] = self._eyes(W)
        J["head_top"] = J["eye"] + np.array([0, 0, 0.11])
        return J
