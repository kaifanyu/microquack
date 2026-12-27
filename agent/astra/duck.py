"""Local, fixed-step MuJoCo controls. No device, network or microphone access."""

from __future__ import annotations

import random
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
HEAD_PRESETS = {
    "向左看": {"head_yaw": 25}, "向右看": {"head_yaw": -25},
    "抬头": {"head_pitch": -12}, "低头": {"head_pitch": 12},
    "看前方": {"neck_pitch": 0, "head_pitch": 0, "head_yaw": 0, "head_roll": 0},
}
NUDGES = {"微左转": ("左转", .3), "小步前进": ("前进", .5), "微右转": ("右转", .3)}
COLORS = {
    "红色": (.96, .045, .07), "紫色": (.52, .09, .94), "黄色": (1, .83, .01),
    "绿色": (.04, .80, .28), "蓝色": (.035, .32, 1), "橙色": (1, .33, .025),
}
ANGLES = np.arange(len(COLORS)) * (2 * np.pi / len(COLORS))
MARKERS = 1.45 * np.column_stack([np.cos(ANGLES), np.sin(ANGLES)])
ALIASES = {
    "向前走": "前进", "往前走": "前进", "前走": "前进", "向前": "前进", "直走": "前进",
    "往后走": "后退", "向后走": "后退", "倒退": "后退",
    "向左转": "左转", "向右转": "右转", "往左转": "左转", "往右转": "右转",
    "向左移": "左移", "向右移": "右移", "向左横移": "左移", "向右横移": "右移",
    "左看": "向左看", "右看": "向右看", "回正": "看前方", "向前看": "看前方",
    "停下": "停止", "停": "停止", "停下来": "停止", "站住": "停止",
    "坐": "坐下", "坐下来": "坐下", "坐好": "坐下",
    "站起来": "站起", "起立": "站起", "起身": "站起", "站立": "站起",
    "向左微调": "微左转", "向右微调": "微右转", "前进一步": "小步前进",
    "左转一点": "微左转", "右转一点": "微右转", "前进一点": "小步前进",
}
NUMBERS = str.maketrans("一二两三四五", "122345")


def parse(text: str) -> list[tuple[str, float]]:
    """Accept complete, bounded commands only. Reject the entire sequence on an unknown clause."""
    text = re.sub(r"\s+", "", text).strip("。！!").removeprefix("请").removeprefix("先")
    parts = re.split(r"[，,、。]?(?:然后再?|再|接着)|[，,、。]", text)
    if len(parts) > 4:
        raise ValueError("一次最多执行四个动作")
    plan = []
    for part in parts:
        match = re.fullmatch(r"(.+?)(?:([1-5一二两三四五])秒钟?)?", part)
        if not match:
            raise ValueError("请填写动作")
        word, seconds = match.groups()
        name = ALIASES.get(word, word)
        if name in NUDGES and seconds is None:
            plan.append(NUDGES[name])
        elif name in MOTION:
            plan.append((name, int(seconds.translate(NUMBERS)) if seconds else (1 if name.endswith("转") else 2)))
        elif (name in HEAD_PRESETS or name in {"坐下", "站起"}) and seconds is None:
            plan.append((name, 0))
        elif name in {"停止", "复位", "换一局"} and seconds is None and (len(parts) == 1 or
                (name == "停止" and len(plan) == len(parts) - 1)):
            plan.append((name, 0))
        else:
            raise ValueError("试试「前进两秒，再左转一秒」。每段行走可选 1 到 5 秒。")
    return plan


def garden(spec):
    """Visual landmarks only. Keep terrain, trees, bench and rocks physical."""
    def shape(kind, pos, size, color, **attrs):
        spec.worldbody.add_geom(type=kind, pos=pos, size=size, rgba=[*color, 1],
                                contype=0, conaffinity=0, **attrs)

    leaf = [.11, .52, .13]
    oval = mujoco.mjtGeom.mjGEOM_ELLIPSOID
    stem = mujoco.mjtGeom.mjGEOM_CYLINDER
    for x, y, height, color in [
        (.88, .47, .34, [1, .73, .015]), (.79, .6, .23, [1, .88, .12]),
        (1.1, -.41, .3, [.93, .055, .29]), (1, -.55, .21, [1, .33, .54]),
        (-.85, .44, .32, [.55, .19, 1]), (-.81, -.46, .28, [1, .97, .85])]:
        shape(stem, [x, y, height/2-.025], [.009, height/2+.025], leaf)
        sign = np.sign(x)
        for side in (-1, 1):
            shape(oval, [x, y+.047*side, height*.52], [.017, .063, .023],
                  leaf, euler=[side*.5, 0, 0])
        for a in np.arange(8)*np.pi/4:
            shape(oval, [x, y+.055*np.cos(a), height+.055*np.sin(a)],
                  [.018, .044, .024], color, euler=[a, 0, 0])
        shape(oval, [x-.018*sign, y, height], [.021, .042, .042], [.54, .23, .025])

    for x, y, scale in [(.76, .01, 1), (.68, -.11, .65), (.07, .97, 1.2)]:
        cream = [1, .92, .73]
        shape(stem, [x, y, .048*scale], [.027*scale, .08*scale], cream)
        shape(oval, [x, y, .135*scale], np.array([.088, .088, .056])*scale, [.96, .045, .025])
        for a in np.arange(7)*2*np.pi/7:
            shape(mujoco.mjtGeom.mjGEOM_SPHERE,
                  [x+.069*scale*np.cos(a), y+.069*scale*np.sin(a), .167*scale],
                  [.012*scale], cream)


def layout(scene="flat") -> mujoco.MjSpec:
    spec, _ = scenes.park_spec() if scene == "park" else scenes.flat_spec()
    # GLB lens front at (112.25, 301.5, 0) mm, trunk origin (0, 120, 0).
    # Local X points up, -Y forward, Z right. Place the lens just outside the visual mesh.
    spec.body("head_roll").add_camera(name="lens", pos=[.02092, -.10207, 0],
                                      xyaxes=[0, 0, 1, 1, 0, 0], fovy=64)
    if scene == "park":
        # Static scenery adds no joints or actuators. Reuse the robot's authored pose.
        flat, _ = scenes.flat_spec()
        home = flat.key("home")
        spec.add_key(name="home", qpos=home.qpos, ctrl=home.ctrl)
        spec.geom("terrain").name = "floor"  # posture contact checks
        garden(spec)
        return spec
    # Visual targets only. Geometry and scoring never enter the policies' observations.
    for i, ((x, y), color) in enumerate(zip(MARKERS, COLORS.values())):
        for name, kind, z, size in (
            ("base", mujoco.mjtGeom.mjGEOM_CYLINDER, .012, [.095, .012, 0]),
            ("post", mujoco.mjtGeom.mjGEOM_CYLINDER, .15, [.022, .15, 0]),
            ("ball", mujoco.mjtGeom.mjGEOM_SPHERE, .30, [.089, 0, 0]),
        ):
            spec.worldbody.add_geom(name=f"{name}_{i}", type=kind, pos=[x, y, z], size=size,
                                    contype=0, conaffinity=0, rgba=[*color, 1])
    return spec


def seated_at(position, forward, colors):
    """Identify a nearby marker in front of the seated duck. Never provide steering cues."""
    delta = MARKERS - position
    distances = np.linalg.norm(delta, axis=1)
    i = int(np.argmin(distances))
    if .30 <= distances[i] <= .65 and delta[i] @ forward >= distances[i] * np.cos(np.deg2rad(20)):
        return colors[i]
    return None


class Duck(posture.Duck):
    """Advance one physical robot. Exactly one controller writes the 14 targets per tick."""

    def __init__(self, walk10d: Path | None = None, scene="flat"):
        self.scene = scene
        super().__init__(layout(scene))
        self.policy = walk.Policy(walk10d or walk.TRAINED / "Walk.onnx", self.model)
        if (walk10d is not None) != self.policy.independent_head:
            raise ValueError("--walk10d requires a Walk10D ONNX and its matching *_spec.json")
        self.sit = walk.Policy(walk.TRAINED / "Sit.onnx", self.model)
        self.hz = int(self.policy.spec["control_hz"])
        if self.sit.spec["control_hz"] != self.hz:
            raise ValueError("Walk and Sit must use the same control frequency")
        self.head = self.model.actuator("head_yaw").id
        self.origin = self.model.key("home")
        self.colors = list(COLORS)
        self.reset()

    def _handover(self, policy):
        policy.action.fill(0)
        policy.target[:] = self.data.ctrl[policy.acts]
        if policy.independent_head:
            policy.head_offset.fill(0)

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

    def set_head(self, offsets: dict):
        """A separate channel. It never touches the current walking command, timer or queue."""
        if self.fallen:
            raise ValueError(self.message)
        if not self.policy.independent_head:
            raise ValueError("独立转头需要加载 Walk10D")
        if self.pose is not None or self.status == "回正" or (
                self.status == "站稳" and self.plan and self.plan[0][0] == "坐下"):
            raise ValueError("坐站期间由 Sit 控制头部，请等站稳")
        self.policy.set_head(offsets)

    def submit(self, text: str):
        # “再” schedules a later action. “同时” starts a motion and a head command together.
        body, simultaneous, gaze = text.partition("同时")
        plan = parse(body.rstrip("，, ") if simultaneous else body)
        if simultaneous:
            head = parse(gaze)
            if len(plan) != 1 or plan[0][0] not in MOTION or len(head) != 1 or head[0][0] not in HEAD_PRESETS:
                raise ValueError("同时指令需要一个行走动作和一个头部动作")
            self.set_head(HEAD_PRESETS[head[0][0]])
        if not self.policy.independent_head and any(n in HEAD_PRESETS and n not in LOOK for n, _ in plan):
            raise ValueError("独立转头需要加载 Walk10D")
        if self.policy.independent_head and len(plan) == 1 and plan[0][0] in HEAD_PRESETS:
            self.set_head(HEAD_PRESETS[plan[0][0]])
            return
        if plan[0][0] == "换一局":
            if self.scene != "flat":
                raise ValueError("公园请使用复位")
            # Move every color so repeating a memorized sequence cannot solve the same trial.
            previous = self.colors.copy()
            while any(a == b for a, b in zip(previous, self.colors)):
                random.shuffle(self.colors)
            for i, color in enumerate(self.colors):
                for part in ("base", "post", "ball"):
                    self.model.geom(f"{part}_{i}").rgba[:3] = COLORS[color]
            self.reset()
            return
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
        if (name == "坐下" or (name in LOOK and not self.policy.independent_head)) and self.settle:
            self.status, self.remaining = "站稳", self.settle
            return
        p = self.policy
        if name == "坐下" and p.independent_head:
            idx = p.head_indices
            if p.head_offset.any() or np.max(np.abs(p.target[idx] - p.default[idx])) > 1e-5:
                p.head_offset.fill(0)
                self.status, self.remaining = "回正", self.hz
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
        elif name in HEAD_PRESETS and p.independent_head:
            p.set_head(HEAD_PRESETS[name])
            self.status = "站立"
            self.remaining = self.hz if self.plan else 0
        elif name in LOOK:
            self.gaze = np.deg2rad(LOOK[name])
            self.remaining = self.hz if self.plan else 0
        elif name == "停止":
            self.remaining = 0
            self.plan.clear()
            if p.independent_head:
                idx = p.head_indices
                p.head_offset[:] = p.target[idx] - p.default[idx]
            if self.gaze is not None:
                self.gaze = float(self.data.ctrl[self.head])
        else:
            self.start = self.data.xpos[self.trunk, :2].copy()
            self.remaining = round(seconds * self.hz)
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
                if self.status == "回正" and not p.independent_head:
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
        result = ""
        if self.scene == "flat" and self.status == "已坐下" and self.seated():
            forward = R[:2, 0] / np.linalg.norm(R[:2, 0])
            color = seated_at(np.array([x, y]), forward, self.colors)
            result = f"已坐在{color}目标前" if color else "已坐下，未正对近处目标"
        state = dict(status=self.status, message=self.message, result=result, remaining=round(self.remaining / self.hz, 1),
                    x=round(float(x), 3), y=round(float(y), 3),
                    yaw=round(float(np.degrees(np.arctan2(R[1, 0], R[0, 0]))), 1),
                    head=round(float(np.degrees(d.joint("head_yaw").qpos[0])), 1))
        if self.policy.independent_head:
            state["head_goal"] = dict(zip(self.policy.spec["head_joint_names"],
                                          np.rad2deg(self.policy.head_offset).round(1).tolist()))
        return state
