"""Exercise the real V1 backend without a window or HTTP server."""

import json
import unittest

from serve import Simulation, snapshot


class ConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = Simulation(None)

    def test_scene_change_cancels_motion(self):
        sim = self.sim
        sim.command({"scene": "flat"})
        old = sim.command({"action": "前进"})
        sim.tick()
        new = sim.command({"scene": "park"})
        self.assertGreater(new["action_id"], old["action_id"])
        self.assertEqual(sim.duck.plan, [])
        self.assertEqual(sim.duck.data.time, 0)
        self.assertEqual(sim.duck.model.ngeom, sim.display.ngeom)
        for _ in range(sim.duck.hz):
            sim.tick()
        state = json.loads(snapshot("/eyes", sim.observe(99), {True: "jpeg"}))
        self.assertEqual((state["scene"], state["phase"]), ("park", "finished"))
        self.assertFalse({"x", "y", "yaw", "head", "lens"} & state.keys())
        with self.assertRaises(ValueError):
            sim.command({"text": "换一局"})
        sim.command({"scene": "flat"})
        sim.command({"text": "换一局"})

    def test_camera_does_not_start_motion(self):
        sim = self.sim
        before = sim.observe(1)
        sim.command({"orbit": [90, -40, 2]})
        self.assertEqual(sim.observe(1), before)
        for bad in ({"orbit": [0, 0, 0]}, {"orbit": [0, float("nan"), 1]},
                    {"scene": "real"}, {"action": "复位"}, {"action": "前进", "text": "停止"}):
            with self.assertRaises(ValueError):
                sim.command(bad)
        self.assertEqual(sim.orbit, (90, -40, 2))
