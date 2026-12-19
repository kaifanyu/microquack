"""Run from the repository root: python -m unittest discover -s agent/astra."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

import numpy as np

from duck import COLORS, MARKERS, Duck, parse, seated_at
from serve import snapshot


def translate_inputs(inputs):
    """Pass the page's short English commands through its actual translation script."""
    page = Path(__file__).with_name("index.html").read_text(encoding="utf-8")
    script = page.split('<script id="commands">', 1)[1].split('</script>', 1)[0]
    script += f"\nconsole.log(JSON.stringify({json.dumps(inputs)}.map(commandText)));"
    return json.loads(subprocess.check_output(["node", "-"], input=script.encode("utf-8")))


class Commands(unittest.TestCase):
    def test_chain(self):
        self.assertEqual(parse("请先往前走两秒，再向左转1秒，然后向右看。"),
                         [("前进", 2), ("左转", 1), ("向右看", 0)])
        self.assertEqual(parse("前进再停止"), [("前进", 2), ("停止", 0)])
        self.assertEqual(parse("坐下来，然后站起来"), [("坐下", 0), ("站起", 0)])
        self.assertEqual(parse("换一局"), [("换一局", 0)])
        self.assertEqual(parse("微左转，再小步前进，再微右转"), [("左转", .3), ("前进", .5), ("右转", .3)])

    def test_reject_whole_command(self):
        for text in ["", "不要前进", "前进，飞起来", "后退0秒", "向前走6秒",
                     "坐下两秒", "前进一米", "右转再复位", "换一局再坐下", "走到红色目标前",
                     "停再走", "左移，前进，左转，右移，前进"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(text)

    @unittest.skipUnless(shutil.which("node"), "The browser script test requires Node.js")
    def test_english_equivalents(self):
        examples = [
            ("Please walk forward for two seconds, then turn left 1s and sit down.", "前进两秒，再左转一秒，再坐下"),
            ("TURN RIGHT for 3 seconds, move left, look right", "右转三秒，左移，向右看"),
            ("Move right and then back up for five seconds and stop", "右移，再后退五秒，再停止"),
            ("Slight left, short step, slight right", "微左转，再小步前进，再微右转"),
            ("Stand up, look left, look ahead", "站起，再向左看，再看前方"),
            ("Forward 2s, then sit", "前进两秒，再坐下"),
            ("new round", "换一局"), ("reset", "复位"),
        ]
        translations = translate_inputs([english for english, _ in examples])
        for (english, chinese), translated in zip(examples, translations, strict=True):
            with self.subTest(english=english):
                self.assertEqual(parse(translated), parse(chinese))

    @unittest.skipUnless(shutil.which("node"), "The browser script test requires Node.js")
    def test_parallel_english(self):
        self.assertEqual(translate_inputs(["Forward 5s while looking left", "Look up", "Look down"]),
                         ["前进5秒，同时向左看", "抬头", "低头"])

    @unittest.skipUnless(shutil.which("node"), "The browser script test requires Node.js")
    def test_invalid_english_rejects_the_whole_plan(self):
        examples = ["do not walk forward", "forward and fly", "walk forward for 6 seconds",
                    "turn left 0s", "sit down for 2s", "turn left, reset", "new round and sit",
                    "stop and walk forward", "sit, stand, sit, stand, sit", "go to the green marker"]
        for text in translate_inputs(examples):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(text)

    def test_only_score_in_front_and_within_range(self):
        colors = list(COLORS)
        for i, marker in enumerate(MARKERS):
            direction = marker / np.linalg.norm(marker)
            position = marker - .45 * direction
            self.assertEqual(seated_at(position, direction, colors), colors[i])
            self.assertIsNone(seated_at(position, -direction, colors))
            for distance in (.29, .66):
                self.assertIsNone(seated_at(marker - distance * direction, direction, colors))
        for degrees, hit in [(19, colors[0]), (21, None)]:
            rad = np.radians(degrees)
            self.assertEqual(seated_at([1, 0], [np.cos(rad), np.sin(rad)], colors), hit)

    def test_head_only_has_no_pose_or_external_camera(self):
        images = {True: "head", False: "external"}
        state = dict(status="站立", active=False, remaining=0, result="", x=1, y=2, yaw=3, head=4, message="debug")
        head = json.loads(snapshot("/eyes", state, images))
        self.assertEqual(head, dict(status="站立", active=False, remaining=0, result="", jpeg="head"))
        dual = json.loads(snapshot("/dual", state, images))
        self.assertEqual((dual["jpeg"], dual["lens"]), ("external", "head"))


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

    def test_walk_sit_and_stand_in_place(self):
        d = self.duck
        d.submit("前进两秒，再坐下")
        self.assertEqual(self.advance(2.2)["status"], "站稳")
        self.assertEqual(self.advance(4)["status"], "已坐下")
        self.assertTrue(d.seated())
        self.assertGreater(d.state()["x"], .35)
        d.submit("站起")
        self.assertEqual(self.advance(3)["status"], "站立")
        self.assertTrue(d.standing() and d.both_feet())
        self.assertGreater(d.state()["x"], .30)

    def test_stop_mid_sit_then_auto_stand(self):
        d = self.duck
        d.submit("向左看，再坐下，再右转")
        self.assertEqual(self.advance(3)["status"], "坐下")
        d.submit("停止")
        self.assertFalse(d.plan)
        self.assertEqual(self.advance(2)["status"], "已坐下")
        self.assertTrue(d.seated())
        d.submit("前进")
        self.assertEqual(d.status, "站起")
        self.assertGreater(self.advance(5)["x"], .3)

    def test_shuffle_reset_and_report_only_after_sitting(self):
        d = self.duck
        before = d.colors.copy()
        d.submit("换一局")
        after = d.colors.copy()
        self.assertCountEqual(after, COLORS)
        self.assertTrue(all(a != b for a, b in zip(before, after)))
        for i, name in enumerate(after):
            np.testing.assert_allclose(d.model.geom(f"ball_{i}").rgba[:3], COLORS[name])
        d.submit("复位")
        self.assertEqual(d.colors, after)
        self.advance(1)
        d.submit("前进五秒，再坐下")
        self.assertEqual(self.advance(7)["result"], "")
        self.assertEqual(self.advance(2)["result"], f"已坐在{after[0]}目标前")
        d.submit("复位")
        self.assertEqual(d.state()["result"], "")
        d.submit("坐下")
        self.assertIn("未正对", self.advance(3)["result"])

    def test_stalled_reverse(self):
        self.duck.submit("后退两秒")
        state = self.advance(3)
        if abs(state["x"]) < .015:
            self.assertIn("位移不足", state["message"])
        else:
            self.assertLess(state["x"], -.05)


if __name__ == "__main__":
    unittest.main()
