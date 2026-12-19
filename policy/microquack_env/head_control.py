"""Walk10D training helpers. Torch only, so the command schedule can be checked without Isaac Lab."""

import torch


class HeadCommands:
    """Per-robot goals in radians relative to home. Sample before the actor sees its observation."""

    def __init__(self, num_envs, device, limits_deg, yaw_index, cfg):
        self.cfg = cfg
        self.offset = torch.zeros(num_envs, len(limits_deg), device=device)
        self.time_left = torch.zeros(num_envs, device=device)
        self.limits = torch.deg2rad(self.offset.new_tensor(limits_deg))
        self.yaw_only = torch.zeros_like(self.limits)
        self.yaw_only[yaw_index] = 1

    def reset(self, ids):
        self.offset[ids] = 0
        self.time_left[ids] = 0

    def update(self, dt):
        self.time_left -= dt
        ids = (self.time_left <= 0).nonzero(as_tuple=True)[0]
        if not len(ids):
            return
        c = self.cfg
        sample = torch.rand(len(ids), len(self.limits) + 2, device=self.offset.device)
        mode = sample[:, :1]
        offset = (2 * sample[:, 2:] - 1) * self.limits
        offset = torch.where(mode < c.neutral_fraction + c.yaw_only_fraction, offset * self.yaw_only, offset)
        self.offset[ids] = torch.where(mode < c.neutral_fraction, 0.0, offset)
        low, high = c.resample_time_s
        self.time_left[ids] = low + (high - low) * sample[:, 1]


def merge_targets(default, previous, legs, head, leg_offsets, head_offsets, head_step):
    """Produce one full motor target. A new goal may jump, but the physical head target cannot."""
    target = default.clone()
    target[:, legs] += leg_offsets
    old = previous[:, head]
    target[:, head] = old + (default[:, head] + head_offsets - old).clamp(-head_step, head_step)
    return target
