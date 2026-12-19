"""Test command routing and the ONNX boundary without loading weights or advancing a simulator."""

import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from duck import Duck, ROOT, posture, walk
from serve import snapshot

sys.path.insert(0, str(ROOT / "policy/microquack_env"))
import motors


class Walk10DPanel(unittest.TestCase):
    def setUp(self):
        p = self.p = walk.Policy.__new__(walk.Policy)
        p.spec = json.loads((walk.TRAINED / "Walk_spec.json").read_text(encoding="utf-8"))
        p.spec.update(motors.walk10d_spec())
        self.output = np.arange(1, 11, dtype=float)[None] / 100
        p.input = "obs"
        p.session = SimpleNamespace(
            get_inputs=lambda: [SimpleNamespace(shape=[None, 51])],
            get_outputs=lambda: [SimpleNamespace(shape=[None, 10])],
            run=lambda _, inputs: [self.output],
        )
        p.independent_head = True
        p._configure_head()
        p.default = np.array(p.spec["default_joint_pos"])
        p.acts = p.qadr = p.vadr = np.arange(14)
        p.gyro = p.imu = 0
        p.action, p.target = np.zeros(10), p.default.copy()
        p.lo, p.hi = np.full(14, -2.), np.full(14, 2.)
        p.max_step = p.spec["target_rate_limit_rad_s"] / 50
        p.substeps = 10
        d = self.d = Duck.__new__(Duck)
        d.model, d.hz, d.trunk, d.policy = None, 50, 0, p
        d.data = SimpleNamespace(ctrl=p.default.copy(), xpos=np.zeros((1, 3)), qpos=p.default.copy(),
                                 qvel=np.zeros(14), sensordata=np.zeros(3), site_xmat=np.eye(3)[None])
        d.sit = SimpleNamespace(independent_head=False, action=np.zeros(14), target=p.default.copy(), acts=p.acts)
        d.home = lambda: None
        d.origin = SimpleNamespace(qpos=[0, 0, .166])
        d.reset()

    def test_policy_io(self):
        p, d = self.p, self.d
        p.set_head({"head_yaw": 25, "neck_pitch": -8})
        p.act(d.data, [.2, 0, 0])
        obs = p.observe(d.data, [.2, 0, 0])
        self.assertEqual(obs.shape, (51,))
        np.testing.assert_allclose(obs[37:47], self.output[0])
        np.testing.assert_allclose(obs[47:], np.deg2rad([-8, 0, 25, 0]))
        np.testing.assert_allclose((d.data.ctrl - p.default)[p.legs], self.output[0] * .25)
        np.testing.assert_allclose((d.data.ctrl - p.default)[5:9], [-.032, 0, .032, 0])

    def test_head_preserves_timed_motion_and_queue(self):
        d = self.d
        d.submit("前进五秒，再左转")
        d.remaining = 183
        d.submit("向左看")
        d.set_head({"head_roll": 8})
        d.submit("抬头")
        self.assertEqual((d.status, d.remaining, d.plan), ("前进", 183, [("左转", 1)]))
        np.testing.assert_allclose(d.target, [.2, 0, 0])
        np.testing.assert_allclose(self.p.head_offset, np.deg2rad([0, -12, 25, 8]))
        d.submit("看前方")
        self.assertFalse(self.p.head_offset.any())
        self.assertEqual(d.remaining, 183)

    def test_combined_stop_and_reset(self):
        d = self.d
        d.submit("前进五秒，同时向右看")
        self.assertEqual((d.status, d.remaining), ("前进", 250))
        self.p.act(d.data, d.target)
        self.assertAlmostEqual(d.data.ctrl[7], -.032)
        d.submit("停止")
        self.assertFalse(d.target.any())
        self.assertEqual(d.remaining, 0)
        self.assertAlmostEqual(self.p.head_offset[2], -.032)
        d.submit("复位")
        self.assertFalse(self.p.head_offset.any())

    def test_bad_request_is_atomic(self):
        d = self.d
        d.submit("前进")
        for cmd in [{"head_yaw": 20, "head_roll": 13}, {"left_ankle": 0}, {"head_yaw": True},
                    {"head_pitch": float("nan")}, {}, []]:
            with self.assertRaises(ValueError):
                d.set_head(cmd)
        with self.assertRaises(ValueError):
            d.submit("前进五秒，同时坐下")
        self.p.independent_head = False
        with self.assertRaisesRegex(ValueError, "Walk10D"):
            d.submit("前进五秒，同时向右看")
        self.assertFalse(self.p.head_offset.any())
        self.assertEqual((d.status, d.remaining), ("前进", 100))

    @patch("duck.walk.trunk_state", return_value=(None, 0, .166))
    @patch("duck.mujoco.mj_step")
    def test_sit_owns_all_joints(self, _step, _state):
        d = self.d
        d.submit("前进一秒，再坐下")
        d.submit("向右看")
        for _ in range(150):
            d.step()
        self.assertEqual(d.pose, posture.SIT)
        self.assertFalse(self.p.head_offset.any())
        np.testing.assert_allclose(d.sit.target[5:9], self.p.default[5:9])
        with self.assertRaises(ValueError):
            d.submit("向左看")
        self.assertEqual(d.pose, posture.SIT)

    def test_head_only_hides_measured_pose(self):
        state = dict(status="前进", active=True, remaining=2, result="", head_goal={"head_yaw": 25},
                     x=.3, y=.2, head=24.5, yaw=6)
        frame = json.loads(snapshot("/eyes", state, {True: "lens", False: "body"}))
        self.assertEqual(frame["head_goal"], state["head_goal"])
        self.assertFalse({"x", "y", "head", "yaw", "lens"} & frame.keys())

    def test_rejects_wrong_output_order_or_dimension(self):
        self.p.spec["action_joint_names"] = self.p.spec["action_joint_names"][::-1]
        with self.assertRaisesRegex(ValueError, "action_joint_names"):
            self.p._configure_head()
        self.p.spec.update(motors.walk10d_spec())
        self.p.session.get_outputs = lambda: [SimpleNamespace(shape=[None, 14])]
        with self.assertRaisesRegex(ValueError, "10-output"):
            self.p._configure_head()
