"""Run a policy trained in Isaac Lab (policy/) in MuJoCo, with the inputs the robot will have.

    python sim/play_policy.py                       # the Walk policy in a window; keys steer it
    python sim/play_policy.py --check               # no window: a fixed list of commands, prints how it tracks
    python sim/play_policy.py --check --video walk.mp4
    python sim/play_policy.py --scene park --check  # any scene from sim/scenes.py
    python sim/play_policy.py policy/trained/Rough.onnx --scene park  # another .onnx file or run folder

Without a file it plays your newest Walk run in policy/runs/, or policy/trained/Walk.onnx if you have not trained one.

Keys in the window: up/down forward speed, left/right turn, comma/period sideways, space stop.

Needs `pip install mujoco zstandard onnxruntime imageio imageio-ffmpeg`. The observation and action follow
the policy's `*_spec.json`, written by `claude_policy.py export`, so this is the same loop the robot runs:
nothing here reads simulator state the robot cannot measure.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import mujoco
import numpy as np
import onnxruntime as ort

import scenes

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent / "policy" / "runs"
TRAINED = HERE.parent / "policy" / "trained"  # the best policy of each task, kept in the repository
SOFT_LIMIT = 0.95  # Isaac Lab's soft_joint_pos_limit_factor in policy/microquack_env/robot.py
FALL_TILT_DEG = 60.0  # the training episode ends past this tilt
FALL_DROP = 0.08  # m below the start height: the training episode ends below 9 cm of a 17 cm trunk

# (seconds, vx m/s, vy m/s, yaw rate rad/s), inside the Walk task's command ranges
CHECK = [
    (3.0, 0.0, 0.0, 0.0),
    (5.0, 0.2, 0.0, 0.0),
    (4.0, 0.3, 0.0, 0.0),
    (4.0, -0.1, 0.0, 0.0),
    (4.0, 0.0, 0.1, 0.0),
    (4.0, 0.0, -0.1, 0.0),
    (4.0, 0.0, 0.0, 0.8),
    (4.0, 0.15, 0.0, -0.5),
    (3.0, 0.0, 0.0, 0.0),
]


def find_policy(path: str | None, task: str = "Walk") -> Path:
    if path is None:
        runs = sorted(RUNS.glob(f"Microquack-{task}-v0_*"), key=lambda p: p.stat().st_mtime)
        runs = [r for r in runs if list(r.glob("model_*.onnx"))]
        path = str(runs[-1] if runs else TRAINED / f"{task}.onnx")
    p = Path(path)
    if p.is_dir():
        p = max(p.glob("model_*.onnx"), key=lambda f: int(f.stem.split("_")[1]))
    return p


class Policy:
    """The robot-side loop from the spec: build the observation, run the network, turn it into targets."""

    def __init__(self, onnx: Path, model: mujoco.MjModel):
        self.spec = json.loads(onnx.with_name(onnx.stem + "_spec.json").read_text(encoding="utf-8"))
        self.session = ort.InferenceSession(str(onnx), providers=["CPUExecutionProvider"])
        self.input = self.session.get_inputs()[0].name
        names = self.spec["joint_names"]
        self.independent_head = self.spec.get("task") == "Microquack-Walk10D-v0"
        if self.independent_head:
            self._configure_head()
        elif self.spec.get("action_dim", len(names)) != len(names):
            raise ValueError("This task needs one output per motor. Check the ONNX and spec pair.")
        joints = [model.joint(n) for n in names]
        self.qadr = np.array([model.jnt_qposadr[j.id] for j in joints])
        self.vadr = np.array([model.jnt_dofadr[j.id] for j in joints])
        self.acts = np.array([model.actuator(n).id for n in names])
        lo, hi = np.array([model.jnt_range[j.id] for j in joints]).T
        mid, half = (lo + hi) / 2, (hi - lo) / 2 * SOFT_LIMIT
        self.lo, self.hi = mid - half, mid + half
        self.default = np.array(self.spec["default_joint_pos"])
        self.imu = model.site("imu").id
        self.gyro = model.sensor("gyro").adr[0]
        self.substeps = round(1.0 / self.spec["control_hz"] / model.opt.timestep)
        self.max_step = self.spec["target_rate_limit_rad_s"] / self.spec["control_hz"]
        self.action = np.zeros(len(self.legs) if self.independent_head else len(names))
        self.target = self.default.copy()

    def _configure_head(self):
        # motors.py reads the same MJCF as the trainer without importing Gymnasium or Isaac Lab.
        motor_dir = str(HERE.parent / "policy" / "microquack_env")
        if motor_dir not in sys.path:
            sys.path.insert(0, motor_dir)
        import motors

        expected = motors.walk10d_spec()
        for field, value in expected.items():
            if self.spec.get(field) != value:
                raise ValueError(f"Walk10D spec mismatch: {field}")
        if (self.spec["control_hz"] != 50 or self.session.get_inputs()[0].shape[-1] != expected["obs_dim"]
                or self.session.get_outputs()[0].shape[-1] != expected["action_dim"]):
            raise ValueError("Walk10D needs a 51-input, 10-output ONNX at 50 Hz")
        names = self.spec["joint_names"]
        self.legs = np.array([names.index(n) for n in self.spec["action_joint_names"]])
        self.head_indices = np.array([names.index(n) for n in self.spec["head_joint_names"]])
        self.head_offset = np.zeros(len(self.head_indices))
        self.head_step = self.spec["head_rate_limit_rad_s"] / self.spec["control_hz"]

    def set_head(self, degrees: dict):
        """Patch only the specified axes. Reject an invalid command before changing any axis."""
        if not self.independent_head or not isinstance(degrees, dict) or not degrees:
            raise ValueError("需要 Walk10D 和有效的头部指令")
        names = self.spec["head_joint_names"]
        limits = self.spec["head_offset_limits_deg"]
        for key, value in degrees.items():
            if key not in names or type(value) not in (float, int) or not abs(value) <= limits[names.index(key)]:
                raise ValueError("头部关节或角度超出范围")
        for key, value in degrees.items():
            self.head_offset[names.index(key)] = np.deg2rad(value)

    def observe(self, data: mujoco.MjData, command) -> np.ndarray:
        s = self.spec["obs_scales"]
        gyro = data.sensordata[self.gyro : self.gyro + 3]
        gravity = data.site_xmat[self.imu].reshape(3, 3).T @ np.array([0.0, 0.0, -1.0])
        q = data.qpos[self.qadr] - self.default
        dq = data.qvel[self.vadr]
        terms = [gyro * s["gyro"], gravity, command, q, dq * s["joint_vel"], self.action]
        if self.independent_head:
            terms.append(self.head_offset)
        return np.concatenate(terms)

    def act(self, data: mujoco.MjData, command) -> None:
        obs = self.observe(data, np.asarray(command, dtype=float)).astype(np.float32)[None]
        out = self.session.run(None, {self.input: obs})[0][0]
        clip = self.spec["action_clip"]
        self.action = np.clip(out, -clip, clip)
        offsets = self.spec["action_scale"] * self.action
        if self.independent_head:
            idx = self.head_indices
            target = self.default.copy()
            target[self.legs] += offsets
            error = self.default[idx] + self.head_offset - self.target[idx]
            target[idx] = self.target[idx] + np.clip(error, -self.head_step, self.head_step)
        else:
            target = self.default + offsets
        target = np.clip(target, self.lo, self.hi)
        self.target = np.clip(target, self.target - self.max_step, self.target + self.max_step)
        data.ctrl[self.acts] = self.target


def trunk_state(model, data, trunk: int) -> tuple[np.ndarray, float, float]:
    """Velocity in the trunk frame (vx, vy, yaw rate), tilt in degrees, height.

    Read from the free joint: its linear velocity is in world axes, its angular velocity in trunk axes.
    """
    q, v = scenes.robot_root(model)
    R = data.xmat[trunk].reshape(3, 3)
    lin = R.T @ data.qvel[v : v + 3]
    tilt = np.degrees(np.arccos(np.clip(R[2, 2], -1, 1)))
    return np.array([lin[0], lin[1], data.qvel[v + 5]]), tilt, data.xpos[trunk][2]


def check(onnx: Path, scene: str, video: str | None) -> bool:
    model, data, _ = scenes.load(scene)
    policy = Policy(onnx, model)
    trunk = model.body("trunk").id
    z0 = data.xpos[trunk][2]
    writer = renderer = cam = None
    if video:
        import imageio.v2 as imageio

        writer = imageio.get_writer(video, fps=policy.spec["control_hz"], quality=8, macro_block_size=8)
        renderer = mujoco.Renderer(model, 480, 640)
        cam = mujoco.MjvCamera()
        cam.distance, cam.azimuth, cam.elevation = 0.9, 150, -18

    print(f"{onnx.relative_to(HERE.parent) if onnx.is_relative_to(HERE.parent) else onnx} in {scene}")
    print("   s |  command vx   vy   yaw |  measured vx   vy   yaw | max tilt")
    t, fell, ok = 0.0, None, True
    for seconds, *command in CHECK:
        measured, tilts = [], []
        for i in range(round(seconds * policy.spec["control_hz"])):
            policy.act(data, command)
            for _ in range(policy.substeps):
                mujoco.mj_step(model, data)
            v, tilt, z = trunk_state(model, data, trunk)
            tilts.append(tilt)
            if i * 2 >= seconds * policy.spec["control_hz"]:  # second half: past the change of command
                measured.append(v)
            if fell is None and (tilt > FALL_TILT_DEG or z < z0 - FALL_DROP):
                fell = data.time
            if writer:
                cam.lookat[:] = data.xpos[trunk]
                renderer.update_scene(data, cam)
                writer.append_data(renderer.render())
        m = np.mean(measured, axis=0)
        print(f"{t:4.0f} |  {command[0]:+.2f} {command[1]:+.2f} {command[2]:+.2f} |  "
              f"{m[0]:+.2f} {m[1]:+.2f} {m[2]:+.2f} | {max(tilts):4.1f} deg")
        # Moving in the commanded direction at half the speed or more, and still when told to stand.
        for c, got, still in ((command[0], m[0], 0.06), (command[1], m[1], 0.06), (command[2], m[2], 0.3)):
            ok &= abs(got) < still if c == 0 else got * c > 0 and abs(got) >= abs(c) / 2
        t += seconds
    if writer:
        writer.close()
        renderer.close()
        print(f"video: {video}")
    if fell is not None:
        print(f"FELL at {fell:.1f} s")
    passed = ok and fell is None and np.isfinite(data.qpos).all()
    print("PASS" if passed else "FAIL", "(no fall; every motion in the commanded direction at half the speed or more)")
    return bool(passed)


def view(onnx: Path, scene: str) -> None:
    import mujoco.viewer

    model, data, _ = scenes.load(scene)
    policy = Policy(onnx, model)
    command = np.zeros(3)
    keys = {265: (0, 0.05), 264: (0, -0.05), 263: (2, 0.2), 262: (2, -0.2), 44: (1, 0.05), 46: (1, -0.05)}

    def key(code: int) -> None:
        if code == 32:
            command[:] = 0
        elif code in keys:
            i, step = keys[code]
            command[i] = np.clip(command[i] + step, -1.0, 1.0)
        print(f"command vx {command[0]:+.2f} m/s  vy {command[1]:+.2f} m/s  yaw {command[2]:+.2f} rad/s")

    dt = 1.0 / policy.spec["control_hz"]
    with mujoco.viewer.launch_passive(model, data, key_callback=key) as viewer:
        viewer.cam.trackbodyid = model.body("trunk").id
        viewer.cam.type = mujoco.mjtCamera.mjCAMERA_TRACKING
        viewer.cam.distance = 0.9
        while viewer.is_running():
            start = time.time()
            policy.act(data, command)
            for _ in range(policy.substeps):
                mujoco.mj_step(model, data)
            viewer.sync()
            time.sleep(max(0.0, dt - (time.time() - start)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("policy", nargs="?",
                        help="run folder or .onnx file (default: your newest Walk run, else policy/trained/Walk.onnx)")  # fmt: skip
    parser.add_argument("--scene", default="flat", help="flat, park or ithor/FloorPlan<N>")
    parser.add_argument("--check", action="store_true", help="no window: run the fixed commands and print tracking")
    parser.add_argument("--video", metavar="MP4", help="with --check: record the run")
    args = parser.parse_args()
    onnx = find_policy(args.policy)
    if args.check:
        raise SystemExit(0 if check(onnx, args.scene, args.video) else 1)
    view(onnx, args.scene)


if __name__ == "__main__":
    main()
