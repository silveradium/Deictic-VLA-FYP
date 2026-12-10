"""Go2 walking policy (rsl_rl actor MLP), copied from ~/go2-highrise-sim/sim/go2_policy.py.

Default checkpoint: ~/go2-highrise-sim/assets/policies/go2_delivery.pt (SYNTH_GO2_POLICY to override), trained in
Isaac Lab on mildly uneven ground (docs/locomotion_policy.md there): body height 0.32 m, turns on the spot at
the commanded rate, tracks 0.1-1.0 m/s. Input: the 48-value observation of Isaac Lab's Go2 flat velocity env;
output: 12 joint position offsets (x 0.25 rad) for the DC-motor actuator model.

Original notes:
Go2 locomotion policies (rsl_rl actor MLPs) for the flat-terrain Isaac Lab env used by the mission.

Checkpoints (old rsl_rl `model_state_dict` with `actor.*`, or rsl_rl 5 `actor_state_dict` with `mlp.*`):
  * flat, 48 obs: base_lin_vel, base_ang_vel, projected_gravity, velocity command, joint_pos_rel,
    joint_vel_rel, last action. NVIDIA's (300 iterations) or assets/policies/flat_model_6800.pt.
  * rough, 235 obs: the same 48 + a 17 x 11 height scan (1.6 m x 1.0 m grid, 0.1 m, yaw-aligned under the
    base). assets/policies/rough_model_7850.pt (from the isaac-go2-ros2 project, Isaac Lab <= 2.1).
    The scan is synthesised: every floor in the building is flat, so each ray reads
    clip(base_z - floor_z - 0.5, -1, 1) - the value Isaac Lab <= 2.1 computed (sensor height = base height;
    the develop branch adds the 20 m ray offset and would saturate it). floor_z is the car floor in the lift.
"""

import os
from pathlib import Path

import torch

DEFAULT_POLICY = Path(os.environ.get("SYNTH_GO2_POLICY", Path.home() / "go2-highrise-sim/assets/policies/go2_delivery.pt"))

N_SCAN = 17 * 11


class Go2Policy:
    def __init__(self, path, device):
        ck = torch.load(path, map_location="cpu", weights_only=False)
        sd = ck.get("model_state_dict") or ck["actor_state_dict"]
        pref = "actor." if any(k.startswith("actor.") for k in sd) else "mlp."
        idx = sorted({int(k.split(".")[1]) for k in sd if k.startswith(pref) and k.endswith(".weight")})
        mods = []
        for i, li in enumerate(idx):
            w = sd[f"{pref}{li}.weight"]
            lin = torch.nn.Linear(w.shape[1], w.shape[0])
            lin.weight.data.copy_(w)
            lin.bias.data.copy_(sd[f"{pref}{li}.bias"])
            mods += [lin] + ([torch.nn.ELU()] if i < len(idx) - 1 else [])
        self.net = torch.nn.Sequential(*mods).to(device).eval()
        self.n_in = mods[0].in_features
        if self.n_in not in (48, 48 + N_SCAN):
            raise ValueError(f"{path}: unexpected policy input size {self.n_in}")
        self.uses_scan = self.n_in == 48 + N_SCAN
        self.path, self.iterations = path, ck.get("iter")
        self.layers = [m.out_features for m in mods if isinstance(m, torch.nn.Linear)]

    def __call__(self, obs48, base_z=None, floor_z=None):
        if not self.uses_scan:
            return self.net(obs48)
        h = torch.clamp(torch.as_tensor(base_z - floor_z - 0.5, dtype=obs48.dtype, device=obs48.device), -1.0, 1.0)
        scan = h.reshape(-1, 1).expand(obs48.shape[0], N_SCAN)
        return self.net(torch.cat([obs48, scan], dim=1))

    def describe(self):
        kind = "rough (synthetic height scan)" if self.uses_scan else "flat"
        return f"{self.path} [{kind}, {self.iterations} iterations, layers {self.layers}]"
