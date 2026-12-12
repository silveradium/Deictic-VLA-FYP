"""The scripted operator: drives the robot to the goal the way the real episodes were driven with the remote
(docs/collection_protocol.md): turn on the spot, walk forward, no strafing, no reversing.

Velocity commands (vx, wz) go to the walking policy, like the remote's go to Unitree's controller. Pure Python.
"""

from __future__ import annotations

import math

import numpy as np


def wrap(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


class Driver:
    """WAIT -> (TURN -> DRIVE) per waypoint -> FACE (turn toward face_point, if any) -> STOPPED."""

    TURN_TOL = math.radians(6)      # turn on the spot until the heading error is below this
    REALIGN = math.radians(35)      # while walking, stop and turn again past this error
    WP_RADIUS = 0.30                # an intermediate waypoint counts as reached within this
    GOAL_RADIUS = 0.10
    FACE_TOL = math.radians(5)

    def __init__(self, waypoints, face_point, t_go: float, lin: float, ang: float,
                 lin_acc: float = 0.8, ang_acc: float = 2.5):
        self.wps = [np.asarray(w, float) for w in waypoints[1:]]   # waypoints[0] is the start
        self.face = None if face_point is None else np.asarray(face_point, float)[:2]
        self.t_go, self.lin, self.ang = t_go, lin, ang
        self.lin_acc, self.ang_acc = lin_acc, ang_acc
        self.state, self.k = "WAIT", 0
        self.v = np.zeros(2)            # last command (vx, wz), for the acceleration limits
        self.t_prev = None
        self.t_stopped = None
        self.best = math.inf            # closest approach to the final goal (stops on overshoot)

    @property
    def done(self) -> bool:
        return self.state == "STOPPED"

    def _ramp(self, want, t):
        dt = 0.02 if self.t_prev is None else max(t - self.t_prev, 1e-3)
        self.t_prev = t
        dv = np.clip(want[0] - self.v[0], -self.lin_acc * dt, self.lin_acc * dt)
        dw = np.clip(want[1] - self.v[1], -self.ang_acc * dt, self.ang_acc * dt)
        self.v = self.v + np.array([dv, dw])
        return float(self.v[0]), float(self.v[1])

    def _turn_cmd(self, err):
        return math.copysign(float(np.clip(1.8 * abs(err), 0.30, self.ang)), err)

    def __call__(self, t: float, x: float, y: float, yaw: float):
        """Command (vx m/s, wz rad/s) for the robot at (x, y, yaw) at episode time t."""
        if self.state == "WAIT":
            if t < self.t_go:
                return self._ramp((0.0, 0.0), t)
            self.state = "TURN" if self.wps else ("FACE" if self.face is not None else "STOPPED")
        if self.state in ("TURN", "DRIVE"):
            w = self.wps[self.k]
            last = self.k == len(self.wps) - 1
            dx, dy = w[0] - x, w[1] - y
            dist = math.hypot(dx, dy)
            err = wrap(math.atan2(dy, dx) - yaw)
            if last:
                if dist < self.GOAL_RADIUS or (dist < 0.30 and dist > self.best + 0.02):
                    self.state = "FACE" if self.face is not None else "STOPPED"
                    return self.__call__(t, x, y, yaw)
                self.best = min(self.best, dist)
            elif dist < self.WP_RADIUS:
                self.k += 1
                return self.__call__(t, x, y, yaw)
            if self.state == "DRIVE" and abs(err) > self.REALIGN and dist > 0.25:
                self.state = "TURN"
            if self.state == "TURN":
                if abs(err) < self.TURN_TOL or dist < 0.12:
                    self.state = "DRIVE"
                else:
                    return self._ramp((0.0, self._turn_cmd(err)), t)
            # DRIVE: forward, steering toward the waypoint, slowing down for the final goal
            remaining = dist + sum(np.linalg.norm(self.wps[i + 1] - self.wps[i]) for i in range(self.k, len(self.wps) - 1))
            vx = float(np.clip(0.9 * remaining, 0.12, self.lin)) * max(0.0, math.cos(err))
            wz = float(np.clip(1.6 * err, -0.5, 0.5))
            return self._ramp((vx, wz), t)
        if self.state == "FACE":
            err = wrap(math.atan2(self.face[1] - y, self.face[0] - x) - yaw)
            if abs(err) < self.FACE_TOL:
                self.state = "STOPPED"
            else:
                return self._ramp((0.0, self._turn_cmd(err)), t)
        if self.t_stopped is None and self.state == "STOPPED":
            self.t_stopped = t
        return self._ramp((0.0, 0.0), t)


class GaitSupervisor:
    """From go2-highrise-sim: the learned walking policy can freeze in its stance under a constant moderate
    command after standing still. Commanded to move but no motion for 0.8 s -> a 0.4 s kick (command amplified,
    if that fails the reverse). Every kick is logged in the episode's ground truth."""

    def __init__(self, log):
        self.ref, self.kick_until, self.kick_v, self.n, self.log = None, -1.0, None, 0, log

    def __call__(self, v, x, y, yaw, t):
        if t < self.kick_until:
            return self.kick_v
        if not (abs(v[0]) > 0.1 or abs(v[2]) > 0.15):
            self.ref, self.n = None, 0
            return v
        if self.ref is None or math.hypot(x - self.ref[0], y - self.ref[1]) > 0.03 or abs(wrap(yaw - self.ref[2])) > 0.05:
            self.ref = (x, y, yaw, t)
            if self.n and t - self.kick_until > 2.0:
                self.n = 0
            return v
        if t - self.ref[3] < 0.8:
            return v
        sgn = 1.0 if self.n % 2 == 0 else -1.0
        k = np.zeros(3)
        if abs(v[0]) > 0.1:
            k[0] = sgn * math.copysign(0.6, v[0])
        if abs(v[2]) > 0.15 or abs(v[0]) <= 0.1:
            k[2] = sgn * math.copysign(1.0, v[2] if abs(v[2]) > 0.05 else 1.0)
        self.kick_v, self.kick_until, self.ref = k, t + 0.4, None
        self.n += 1
        self.log.append({"t": round(t, 3), "cmd": [round(float(c), 3) for c in v], "kick": k.tolist()})
        return k
