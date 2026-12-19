"""Run from the repository root: python -m unittest discover -s agent/astra."""

import unittest

import numpy as np

from duck import Duck, parse


class Commands(unittest.TestCase):
    def test_chain(self):
        self.assertEqual(parse("请先往前走两秒，再向左转1秒，然后向右看。"),
                         [("前进", 2), ("左转", 1), ("向右看", 0)])
        self.assertEqual(parse("前进再停止"), [("前进", 2), ("停止", 0)])

    def test_reject_whole_command(self):
        for text in ["", "不要前进", "前进，飞起来", "后退0秒", "向前走6秒",
                     "前进一米", "右转再复位", "停再走", "左移，前进，左转，右移，前进"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(text)


class Simulation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.duck = Duck()

    def advance(self, seconds):
        for _ in range(round(seconds * self.duck.hz)):
            self.duck.step()
        self.assertFalse(self.duck.fallen)
        return self.duck.state()

    def setUp(self):
        self.duck.reset()
        self.advance(3)

    def test_walk_turn_and_gaze(self):
        self.duck.submit("前进两秒，再左转一秒，然后向左看")
        state = self.advance(5.1)
        self.assertGreater(state["x"], .3)
        self.assertTrue(35 < state["yaw"] < 65)
        self.assertAlmostEqual(state["head"], 25, delta=2)

    def test_camera_and_return_to_walk(self):
        d = self.duck
        def heading():
            axis = -d.data.camera("lens").xmat.reshape(3, 3)[:, 2]
            return np.degrees(np.arctan2(axis[1], axis[0]))
        for text, angle in [("向左看", 25), ("向右看", -25)]:
            d.submit(text)
            self.assertAlmostEqual(self.advance(1)["yaw"], 0, delta=3)
            self.assertAlmostEqual(heading(), angle, delta=2)
        d.submit("前进")
        self.assertLess(abs(self.advance(.85)["head"]), 2)
        self.assertGreater(self.advance(2.5)["x"], .3)

    def test_stop_clears_plan(self):
        d = self.duck
        d.submit("前进5秒，再左转")
        self.advance(.6)
        d.submit("停下")
        self.assertFalse(d.plan)
        self.assertFalse(d.target.any())
        d.submit("向左看")
        self.assertEqual(d.status, "站稳")
        self.assertLess(abs(self.advance(2)["yaw"]), 6)
        d.submit("复位")
        self.assertEqual(d.state()["x"], 0)
        self.assertIsNone(d.gaze)

    def test_fall_cancels_motion_until_reset(self):
        d = self.duck
        d.submit("前进五秒，再右转")
        self.advance(.8)
        d.data.qpos[3:7] = [np.sqrt(.5), np.sqrt(.5), 0, 0]  # Tip the trunk 90°.
        d.step()
        self.assertTrue(d.fallen)
        self.assertEqual(d.state()["remaining"], 0)
        self.assertFalse(d.target.any())
        self.assertFalse(d.plan)
        with self.assertRaisesRegex(ValueError, "复位"):
            d.submit("前进")
        d.submit("复位")
        self.advance(1)
        d.submit("前进")
        self.assertGreater(self.advance(2)["x"], .3)

    def test_stalled_reverse(self):
        self.duck.submit("后退两秒")
        state = self.advance(3)
        if abs(state["x"]) < .015:
            self.assertIn("位移不足", state["message"])
        else:
            self.assertLess(state["x"], -.05)


if __name__ == "__main__":
    unittest.main()
