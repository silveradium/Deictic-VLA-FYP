"""MediaPipe pose and hand landmarks for the pointing frames, behind one interface.

Two backends give the same numbers:
  tasks      PoseLandmarker / HandLandmarker from .task files (mediapipe >= 0.10.x). The default: heavy
             models, `make injection-models` puts them in models/mediapipe/.
  solutions  mp.solutions.pose / hands (mediapipe <= 0.10.18), whose wheel ships the "full" models.
             For machines that can't download the .task files.

Hands are small in a 512 px frame (~20 px at 3 m), and the palm detector misses most of them on the
full frame. So the hand is searched in a box around the pose's wrist and index point, upscaled first.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from data_pipeline.injection.geometry import ELBOW, INDEX, WRIST, angle_deg

HAND_CONNECTIONS = ((0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
                    (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (0, 17), (17, 18), (18, 19),
                    (19, 20))
HAND_INDEX_MCP, HAND_INDEX_TIP = 5, 8


@dataclass
class Body:
    img: np.ndarray    # (33, 2) pixels
    world: np.ndarray  # (33, 3) metres, hip-centred, x right / y down / z away from the camera
    vis: np.ndarray    # (33,) visibility 0..1


@dataclass
class Hand:
    img: np.ndarray    # (21, 2) pixels in the full frame
    score: float


class Landmarks:
    def __init__(self, cfg: dict, repo: Path):
        self.cfg = cfg
        self.backend = cfg.get("backend", "tasks")
        import mediapipe as mp

        self.mp = mp
        if self.backend == "tasks":
            from mediapipe.tasks.python import BaseOptions, vision

            def model(key):
                p = Path(cfg[key])
                p = p if p.is_absolute() else repo / p
                if not p.exists():
                    raise SystemExit(f"{p} not found: make injection-models, or mediapipe.backend: solutions")
                return BaseOptions(model_asset_path=str(p))

            self.pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
                base_options=model("pose_model"), running_mode=vision.RunningMode.IMAGE,
                min_pose_detection_confidence=cfg.get("min_pose_confidence", 0.5)))
            self.hands = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
                base_options=model("hand_model"), running_mode=vision.RunningMode.IMAGE, num_hands=2,
                min_hand_detection_confidence=0.3))
        elif self.backend == "solutions":
            self.pose = mp.solutions.pose.Pose(
                static_image_mode=True, model_complexity=cfg.get("solutions_complexity", 2),
                min_detection_confidence=cfg.get("min_pose_confidence", 0.5))
            self.hands = mp.solutions.hands.Hands(static_image_mode=True, max_num_hands=2, model_complexity=1,
                                                  min_detection_confidence=0.3)
        else:
            raise SystemExit(f"mediapipe.backend {self.backend!r}: tasks or solutions")

    @property
    def name(self) -> str:
        if self.backend == "tasks":
            return f"tasks:{Path(self.cfg['pose_model']).name}+{Path(self.cfg['hand_model']).name}"
        return f"solutions:complexity{self.cfg.get('solutions_complexity', 2)}"

    def body(self, rgb: np.ndarray) -> Body | None:
        h, w = rgb.shape[:2]
        if self.backend == "tasks":
            r = self.pose.detect(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
            if not r.pose_landmarks:
                return None
            lm, wl = r.pose_landmarks[0], r.pose_world_landmarks[0]
        else:
            r = self.pose.process(rgb)
            if r.pose_landmarks is None:
                return None
            lm, wl = r.pose_landmarks.landmark, r.pose_world_landmarks.landmark
        img = np.array([[p.x * w, p.y * h] for p in lm])
        world = np.array([[p.x, p.y, p.z] for p in wl])
        vis = np.array([p.visibility if p.visibility is not None else 1.0 for p in lm])
        return Body(img, world, vis)

    def _detect_hands(self, rgb: np.ndarray) -> list[tuple[np.ndarray, float]]:
        """All hands in an RGB image, as (21 x 2 pixel array, score)."""
        h, w = rgb.shape[:2]
        if self.backend == "tasks":
            r = self.hands.detect(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
            return [(np.array([[p.x * w, p.y * h] for p in lm]), hd[0].score)
                    for lm, hd in zip(r.hand_landmarks, r.handedness)]
        r = self.hands.process(rgb)
        return [(np.array([[p.x * w, p.y * h] for p in lm.landmark]), hd.classification[0].score)
                for lm, hd in zip(r.multi_hand_landmarks or [], r.multi_handedness or [])]

    def hand(self, rgb: np.ndarray, body: Body, side: str) -> tuple[Hand | None, str]:
        """The pointing hand, if Hand Landmarker finds one that agrees with the pose; else (None, reason).

        Tried on the full frame, then on an upscaled box around the pose's wrist. A hand is kept only
        if its wrist is near the pose's wrist, its index finger is long enough to have a direction,
        and that direction is within max_angle of the forearm. On S1-R1 (person 2-3 m away, finger
        3-20 px) most raw detections fail this: false hands on door handles, or finger directions off
        by 90 degrees and more."""
        h, w = rgb.shape[:2]
        wrist, index = body.img[WRIST[side]], body.img[INDEX[side]]
        elbow = body.img[ELBOW[side]]
        forearm = float(np.linalg.norm(wrist - elbow))
        candidates = list(self._detect_hands(rgb))

        size = max(self.cfg.get("hand_crop_min_px", 96), self.cfg.get("hand_crop_scale", 6.0) * forearm / 2)
        c = (wrist + index) / 2
        x0, y0 = int(max(0, c[0] - size / 2)), int(max(0, c[1] - size / 2))
        x1, y1 = int(min(w, c[0] + size / 2)), int(min(h, c[1] + size / 2))
        if x1 - x0 >= 16 and y1 - y0 >= 16:
            up = self.cfg.get("hand_upscale_px", 256)
            crop = cv2.resize(rgb[y0:y1, x0:x1], (up, up), interpolation=cv2.INTER_CUBIC)
            candidates += [(pts * [(x1 - x0) / up, (y1 - y0) / up] + [x0, y0], sc)
                           for pts, sc in self._detect_hands(crop)]
        if not candidates:
            return None, "no hand detected"

        near = self.cfg.get("hand_max_wrist_dist", 0.5) * max(forearm, 10.0)
        why = "hand far from the pose wrist"
        for pts, score in sorted(candidates, key=lambda c: np.linalg.norm(c[0][0] - wrist)):
            if np.linalg.norm(pts[0] - wrist) > near:
                break
            finger = pts[HAND_INDEX_TIP] - pts[HAND_INDEX_MCP]
            if np.linalg.norm(finger) < self.cfg.get("hand_min_finger_px", 6):
                why = "finger too short"
                continue
            if angle_deg(finger, wrist - elbow) > self.cfg.get("hand_max_angle_deg", 45):
                why = "finger disagrees with the forearm"
                continue
            return Hand(pts, float(score)), "ok"
        return None, why
