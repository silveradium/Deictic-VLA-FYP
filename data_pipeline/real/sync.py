"""Camera and odometry on one clock.

The recorder stamps every message with its arrival time, and the two streams arrive with different
delays: odometry (Go2 over WebRTC) reaches the recording machine later than the Orbbec frames (Pi
over DDS). In session S1-R1 the odometry was about 2.6 s late (most episodes 2.35-2.85 s, a few early
ones under 1.5 s). Uncorrected, the frame taken "when a 15 degree unit was completed" shows the robot
seconds later, and the bag's first seconds of odometry show the robot being put in place before the
episode.

The lag is measured per episode. Turning the robot slides the whole picture sideways, so the
horizontal image shift between consecutive frames (phase correlation) follows the odometry's yaw rate;
the delay at which the two curves agree best is the lag. Walking forward barely shifts the picture
sideways, and a person moving in view is a small part of it, so turning dominates. Episodes that never
turn give a weak correlation: estimate_lag reports it, and the caller decides.

Pure numpy + OpenCV, no ROS.
"""

from __future__ import annotations

import cv2
import numpy as np

SIZE = (160, 120)          # frames are compared at this size (px)
STEP_S = 0.05              # resampling step of both curves
SMOOTH_S = 0.3             # moving average over both curves
SEARCH_S = (-2.0, 5.0)     # lags tried: odometry time = camera time + lag
MIN_CORR = 0.5             # below this the measured lag is not trusted

# Standing still, from the camera alone: the median image shift over STILL_WINDOW_S below STILL_SHIFT.
# Calibrated on S1-R1 against the odometry where it covers the episode (every other episode, 0.5 s
# windows): at 6 px/s 93% of still windows pass and 5% of moving ones do (3 px/s: 88% / 2%). Moving
# windows have a median of 35 px/s. The 16 episodes whose odometry saw the stop end at 0.4-14 px/s, 13 of
# them under 6.2: someone walking close to the camera moves the picture. 6 rather than 3 because the
# recordings were ended after the robot stopped, so a still end is by far the likelier one.
# Walking forward barely shifts the picture, but the Go2's gait shakes it, which is why the shift is taken
# in any direction. Pixel differences don't separate the two: the person walking in view changes as many
# pixels as the robot moving.
STILL_WINDOW_S = 0.5
STILL_SHIFT = 6.0          # px/s at SIZE


def _shifts(frames) -> list[tuple[float, float, float]]:
    """[(t, dx px/s, dy px/s)] image shift between consecutive JPEG frames [(t, bytes)], t the midpoint."""
    win = cv2.createHanningWindow(SIZE, cv2.CV_32F)
    out, prev = [], None
    for t, jpeg in frames:
        gray = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            continue
        gray = cv2.resize(gray, SIZE).astype(np.float32)
        if prev is not None and t > prev[0]:
            (dx, dy), _ = cv2.phaseCorrelate(prev[1], gray, win)
            dt = t - prev[0]
            out.append(((prev[0] + t) / 2, dx / dt, dy / dt))
        prev = (t, gray)
    return out


def shift_rate(frames) -> list[tuple[float, float]]:
    """[(t, horizontal image shift in px/s)] between consecutive JPEG frames [(t, bytes)]."""
    return [(t, dx) for t, dx, _ in _shifts(frames)]


def still_from(frames, window_s: float = STILL_WINDOW_S, max_shift: float = STILL_SHIFT) -> float | None:
    """The first time t from which the camera has looked still for window_s, every window from there
    to the last frame passing too; None if the last window_s of frames doesn't look still.

    "Looks still": median image shift (any direction, px/s) over the window below max_shift."""
    shifts = [(t, float(np.hypot(dx, dy))) for t, dx, dy in _shifts(frames)]
    if not shifts or shifts[-1][0] - shifts[0][0] < window_s:
        return None
    ts = np.array([t for t, _ in shifts])
    speed = np.array([s for _, s in shifts])

    def still_until(t_end: float) -> bool:
        sel = speed[(ts > t_end - window_s) & (ts <= t_end)]
        return len(sel) > 0 and float(np.median(sel)) < max_shift

    first = None
    for t_end in ts[::-1]:  # window ends, back from the last one, while they all look still
        if t_end - window_s < ts[0]:
            break
        if not still_until(t_end):
            break
        first = float(t_end)
    return first


def _smooth(x: np.ndarray) -> np.ndarray:
    k = max(1, round(SMOOTH_S / STEP_S))
    return np.convolve(x, np.ones(k) / k, "same")


def estimate_lag(frames, odom) -> tuple[float | None, float]:
    """(lag_s, corr) with odometry time = camera time + lag; corr is the correlation at that lag
    (positive: the image shifts the way the robot turns). (None, 0.0) without enough data.

    frames: [(t, jpeg bytes)]; odom: [(t, x, y, yaw_deg)], both in time order, same clock.
    """
    rate = shift_rate(frames)
    if len(rate) < 10 or len(odom) < 10:
        return None, 0.0
    cam_t = np.arange(rate[0][0], rate[-1][0], STEP_S)
    cam = _smooth(np.interp(cam_t, [r[0] for r in rate], [r[1] for r in rate]))
    ot = np.array([o[0] for o in odom])
    yaw = np.degrees(np.unwrap(np.radians([o[3] for o in odom])))
    odo_t = np.arange(ot[0], ot[-1], STEP_S)
    if len(odo_t) < 10 or np.std(cam) < 1e-6:
        return None, 0.0
    odo = _smooth(np.gradient(np.interp(odo_t, ot, yaw), STEP_S))
    best = (None, 0.0)
    for lag in np.arange(SEARCH_S[0], SEARCH_S[1] + 1e-9, STEP_S):
        shifted = np.interp(cam_t + lag, odo_t, odo, left=0.0, right=0.0)
        if np.std(shifted) < 1e-6:
            continue
        c = float(np.corrcoef(cam, shifted)[0, 1])
        if best[0] is None or c > best[1]:
            best = (round(float(lag), 2), c)
    return best[0], round(best[1], 3)


def to_camera_clock(odom, lag: float) -> list:
    """Odometry poses moved onto the camera's clock."""
    return [(t - lag, *rest) for t, *rest in odom]
