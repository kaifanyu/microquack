"""CPU contract checks only. No Isaac Lab, simulator, or training. Run from the repo root."""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "microquack_env"))
import motors
from head_control import HeadCommands, merge_targets


class Walk10D(unittest.TestCase):
    def test_layout(self):
        spec = motors.walk10d_spec()
        old = json.loads((HERE / "trained/Walk_spec.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["joint_names"], old["joint_names"])
        self.assertEqual(spec["default_joint_pos"], old["default_joint_pos"])
        self.assertEqual(spec["obs_terms"][:-2], old["obs_terms"][:-1])
        self.assertEqual(spec["obs_terms"][-2:], [["last_action", 10], ["head_target", 4]])
        self.assertEqual((spec["obs_dim"], spec["action_dim"]), (51, 10))
        self.assertEqual(old["action_dim"], 14)
        self.assertEqual(spec["action_joint_names"], old["joint_names"][:5] + old["joint_names"][9:])
        self.assertEqual(spec["head_joint_names"], old["joint_names"][5:9])

    def test_schedule_and_partial_reset(self):
        torch.manual_seed(8)
        cfg = SimpleNamespace(neutral_fraction=.2, yaw_only_fraction=.3, resample_time_s=(.8, 2.5))
        goals = HeadCommands(256, "cpu", [10, 15, 35, 12], 2, cfg)
        goals.update(.02)
        self.assertTrue((goals.offset.abs() <= goals.limits).all())
        self.assertTrue(((goals.time_left >= .8) & (goals.time_left <= 2.5)).all())
        axes = (goals.offset != 0).sum(dim=1)
        self.assertEqual(set(axes.tolist()), {0, 1, 4})
        self.assertTrue((goals.offset[axes == 1, 2] != 0).all())
        before = goals.offset.clone()
        goals.reset(torch.tensor([1]))
        self.assertFalse(goals.offset[1].any())
        self.assertEqual(goals.time_left[1], 0)
        goals.update(.02)
        torch.testing.assert_close(goals.offset[2:], before[2:])

    def test_scatter_and_head_rate(self):
        spec = motors.walk10d_spec()
        home = torch.tensor([spec["default_joint_pos"]])
        legs = torch.tensor([motors.JOINT_NAMES.index(n) for n in motors.LEG_JOINTS])
        head = torch.tensor([motors.JOINT_NAMES.index(n) for n in motors.HEAD_JOINTS])
        leg_offsets = torch.arange(1, 11).float()[None] / 100
        goal = torch.tensor([[.1, -.2, .5, -.01]])
        target = merge_targets(home, home.clone(), legs, head, leg_offsets, goal, .032)
        torch.testing.assert_close(target[:, legs] - home[:, legs], leg_offsets)
        torch.testing.assert_close(target[:, head] - home[:, head], goal.clamp(-.032, .032))
        for _ in range(20):
            target = merge_targets(home, target, legs, head, leg_offsets, goal, .032)
        torch.testing.assert_close(target[:, head], home[:, head] + goal)


if __name__ == "__main__":
    unittest.main()
