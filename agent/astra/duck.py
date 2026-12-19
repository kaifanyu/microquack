"""Local, fixed-step MuJoCo controls. No device, network or microphone access."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import mujoco
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sim"))
import play_policy as walk  # noqa: E402
import play_posture as posture  # noqa: E402
import scenes  # noqa: E402

# Commands are expressed in the trunk frame, in m/s and rad/s.
MOTION = {
    "前进": (0.20, 0, 0), "后退": (-0.10, 0, 0),
    "左移": (0, 0.10, 0), "右移": (0, -0.10, 0),
    "左转": (0, 0, 0.80), "右转": (0, 0, -0.80),
}
LOOK = {"向左看": 25, "看前方": 0, "向右看": -25}
ALIASES = {
    "向前走": "前进", "往前走": "前进", "前走": "前进", "向前": "前进", "直走": "前进",
    "往后走": "后退", "向后走": "后退", "倒退": "后退",
    "向左转": "左转", "向右转": "右转", "往左转": "左转", "往右转": "右转",
    "向左移": "左移", "向右移": "右移", "向左横移": "左移", "向右横移": "右移",
    "左看": "向左看", "右看": "向右看", "回正": "看前方", "向前看": "看前方",
    "停下": "停止", "停": "停止", "停下来": "停止", "站住": "停止",
    "坐": "坐下", "坐下来": "坐下", "坐好": "坐下",
    "站起来": "站起", "起立": "站起", "起身": "站起", "站立": "站起",
}
NUMBERS = str.maketrans("一二两三四五", "122345")


def parse(text: str) -> list[tuple[str, int]]:
    """Accept complete, bounded commands only. Reject the entire sequence on an unknown clause."""
    text = re.sub(r"\s+", "", text).strip("。！!").removeprefix("请").removeprefix("先")
    parts = re.split(r"[，,、。]?(?:然后再?|再|接着)|[，,、。]", text)
    if len(parts) > 4:
        raise ValueError("一次最多执行四个动作")
    plan = []
    for part in parts:
        match = re.fullmatch(r"(.+?)(?:([1-5])秒钟?)?", part.translate(NUMBERS))
        if not match:
            raise ValueError("请填写动作")
        word, seconds = match.groups()
        name = ALIASES.get(word, word)
        if name in MOTION:
            plan.append((name, int(seconds or (1 if name.endswith("转") else 2))))
        elif (name in LOOK or name in {"坐下", "站起"}) and seconds is None:
            plan.append((name, 0))
        elif name in {"停止", "复位"} and seconds is None and (len(parts) == 1 or
                (name == "停止" and len(plan) == len(parts) - 1)):
            plan.append((name, 0))
        else:
            raise ValueError("试试「前进两秒，再左转一秒」。每段行走可选 1 到 5 秒。")
    return plan


def layout() -> mujoco.MjSpec:
    spec, _ = scenes.flat_spec()
    # GLB lens front at (112.25, 301.5, 0) mm, trunk origin (0, 120, 0).
    # Local X points up, -Y forward, Z right. Place the lens just outside the visual mesh.
    spec.body("head_roll").add_camera(name="lens", pos=[.02092, -.10207, 0],
                                      xyaxes=[0, 0, 1, 1, 0, 0], fovy=64)
    # Visual landmarks outside the starting area. No contacts or new sensor inputs.
    palette = ((1, .47, .18), (.13, .80, .68), (.96, .76, .25), (.52, .54, .97))
    for i in range(4):
        for j in range(3):
            color = palette[(i * 3 + j) % len(palette)]
            angle = (i * 3 + j - 1) * np.pi / 6
            x, y = 2.2 * np.cos(angle), 2.2 * np.sin(angle)
            options = dict(contype=0, conaffinity=0, rgba=[*color, 1])
            spec.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_CYLINDER,
                                    pos=[x, y, .15], size=[.025, .15, 0], **options)
            spec.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_SPHERE,
                                    pos=[x, y, .34], size=[.075, 0, 0], **options)
    return spec


class Duck(posture.Duck):
    """Advance one physical robot. Exactly one controller writes the 14 targets per tick."""

    def __init__(self):
        super().__init__(layout())
        self.policy = walk.Policy(walk.TRAINED / "Walk.onnx", self.model)
        self.sit = walk.Policy(walk.TRAINED / "Sit.onnx", self.model)
        self.hz = int(self.policy.spec["control_hz"])
        if self.sit.spec["control_hz"] != self.hz:
            raise ValueError("Walk and Sit must use the same control frequency")
        self.head = self.model.actuator("head_yaw").id
        self.origin = self.model.key("home")
        self.reset()

    def _handover(self, policy):
        policy.action.fill(0)
        policy.target[:] = self.data.ctrl[policy.acts]

    def reset(self):
        self.home()
        self._handover(self.policy)
        self._handover(self.sit)
        self.pose = None
        self.stable = 0
        self.plan = []
        self.remaining = 0
        self.target = np.zeros(3)
        self.gaze = None
        self.settle = 0
        self.status = "站立"
        self.fallen = False
        self.message = ""

    def submit(self, text: str):
        plan = parse(text)
        if plan[0][0] == "复位":
            self.reset()
            return
        if self.fallen:
            raise ValueError(self.message)
        self.plan = plan
        self.message = ""
        if self.status in {"坐下", "站起"}:
            # Finish a weight transfer before starting another movement, even on stop.
            if plan[0][0] == "停止":
                self.plan.clear()
            return
        self._next()

    def _posture(self, command):
        if self.pose is None:
            self._handover(self.sit)
        self.pose = command
        self.status = "坐下" if command == posture.SIT else "站起"
        self.remaining = 4 * self.hz
        self.stable = 0

    def _next(self):
        self.target.fill(0)
        if self.pose == posture.SIT:
            while self.plan and self.plan[0][0] in {"坐下", "停止"}:
                self.plan.pop(0)
            if not self.plan:
                self.status, self.remaining = "已坐下", 0
                return
            if self.plan[0][0] == "站起":
                self.plan.pop(0)
            self._posture(posture.STAND)
            return
        if not self.plan:
            self.status, self.remaining = "站立", 0
            return
        name, seconds = self.plan[0]
        if (name in LOOK or name == "坐下") and self.settle:
            self.status, self.remaining = "站稳", self.settle
            return
        if (name in MOTION or name in {"坐下", "站起"}) and self.gaze is not None:
            self.status, self.remaining, self.gaze = "回正", self.hz, 0
            return
        self.plan.pop(0)
        self.status = name
        if name == "坐下":
            self._posture(posture.SIT)
        elif name == "站起":
            self._next()
        elif name in LOOK:
            self.gaze = np.deg2rad(LOOK[name])
            self.remaining = self.hz if self.plan else 0
        elif name == "停止":
            self.remaining = 0
            self.plan.clear()
            if self.gaze is not None:
                self.gaze = float(self.data.ctrl[self.head])
        else:
            self.start = self.data.xpos[self.trunk, :2].copy()
            self.remaining = seconds * self.hz
            self.target[:] = MOTION[name]

    def _cancel(self, status, message):
        self.fallen, self.status = True, status
        self.plan.clear()
        self.remaining = 0
        self.target.fill(0)
        self.gaze = None
        self.message = message

    def _check_posture(self):
        down = self.pose == posture.SIT
        ready = self.seated() if down else self.standing() and self.both_feet()
        self.stable = self.stable + 1 if ready and self.shake() < .2 else 0
        self.remaining -= 1
        if self.stable >= round(.3 * self.hz):
            if down:
                self._next()
            else:
                self.pose = None
                self._handover(self.policy)
                self.status, self.remaining = "站稳", self.hz // 2
        elif not self.remaining:
            self._cancel("姿态异常", "没有坐稳或站稳，请复位")

    def step(self):
        if self.fallen:
            return
        m, d, p = self.model, self.data, self.policy
        self.settle = self.hz if self.status in MOTION else max(0, self.settle - 1)
        if self.pose is not None:
            self.sit.act(d, self.pose)
        elif self.gaze is None:
            p.act(d, self.target)
        else:
            # Move to a complete standing pose, including the requested head yaw, at a bounded rate.
            target = self.origin.ctrl.copy()
            target[self.head] = self.gaze
            d.ctrl[:] += np.clip(target - d.ctrl, -1.6 / self.hz, 1.6 / self.hz)
        mujoco.mj_step(m, d, nstep=p.substeps)
        _, tilt, height = walk.trunk_state(m, d, self.trunk)
        if tilt > walk.FALL_TILT_DEG or (self.pose is None and height < self.origin.qpos[2] - walk.FALL_DROP):
            self._cancel("摔倒", "请复位后再走")
            return
        if self.pose is not None:
            if self.remaining:
                self._check_posture()
            return
        if self.remaining:
            self.remaining -= 1
            if not self.remaining:
                if self.status == "回正":
                    self.gaze = None
                    self._handover(p)
                elif self.status in MOTION and not self.status.endswith("转"):
                    if np.linalg.norm(d.xpos[self.trunk, :2] - self.start) < .02:
                        self.message = f"{self.status}位移不足 2 厘米"
                self._next()

    def state(self) -> dict:
        d = self.data
        x, y = d.xpos[self.trunk, :2]
        R = d.xmat[self.trunk].reshape(3, 3)
        return dict(status=self.status, message=self.message, remaining=round(self.remaining / self.hz, 1),
                    x=round(float(x), 3), y=round(float(y), 3),
                    yaw=round(float(np.degrees(np.arctan2(R[1, 0], R[0, 0]))), 1),
                    head=round(float(np.degrees(d.joint("head_yaw").qpos[0])), 1))
