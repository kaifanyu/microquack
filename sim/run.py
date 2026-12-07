"""Run the Microquack MuJoCo model.

    python sim/run.py           # stand on the floor in the home pose; drag parts with the mouse
    python sim/run.py --walk    # play the website's walk cycle with the trunk held in the air
    python sim/run.py --check   # no window: run both for a few seconds and print the results

Needs `pip install mujoco`. The model is open loop: no balance controller runs, so the
walk cycle is shown on a held trunk, as in the website's Floating mode.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
WALK = HERE.parent / "frontend" / "models" / "walk_cycle.json"
FLOAT_HEIGHT = 0.05  # m the trunk is raised above the home pose in --walk


def load() -> tuple[mujoco.MjModel, mujoco.MjData]:
    model = mujoco.MjModel.from_xml_path(str(HERE / "scene.xml"))
    data = mujoco.MjData(model)
    mujoco.mj_resetDataKeyframe(model, data, model.key("home").id)
    mujoco.mj_forward(model, data)
    return model, data


def walk_targets(model: mujoco.MjModel):
    """Return f(t) -> actuator targets (rad), looping the walk cycle with linear interpolation."""
    walk = json.loads(WALK.read_text(encoding="utf-8"))
    column = {track["joint"]: track["frame_index"] for track in walk["tracks"]}
    names = [model.actuator(i).name for i in range(model.nu)]
    frames = np.array(walk["frames_rad"])[:, [column[name] for name in names]]
    rate = walk["sample_rate_hz"]

    def at(t: float) -> np.ndarray:
        x = (t * rate) % len(frames)
        i = int(x)
        f = x - i
        return (1 - f) * frames[i] + f * frames[(i + 1) % len(frames)]

    return at


def make_stepper(model: mujoco.MjModel, data: mujoco.MjData, walk: bool):
    """One physics step. In walk mode the trunk is held still above the floor."""
    if not walk:
        return lambda: mujoco.mj_step(model, data)
    at = walk_targets(model)
    root = data.qpos[:7].copy()
    root[2] += FLOAT_HEIGHT
    data.qpos[:7] = root
    mujoco.mj_forward(model, data)

    def step() -> None:
        data.ctrl[:] = at(data.time)
        mujoco.mj_step(model, data)
        data.qpos[:7] = root
        data.qvel[:6] = 0

    return step


def check() -> bool:
    ok = True

    # Stand: hold the home pose on the floor for 3 s.
    model, data = load()
    step = make_stepper(model, data, walk=False)
    trunk = model.body("trunk").id
    z0 = data.qpos[2]
    tilt, accel_z = 0.0, []
    for _ in range(int(3.0 / model.opt.timestep)):
        step()
        tilt = max(tilt, np.degrees(np.arccos(np.clip(data.xmat[trunk][8], -1, 1))))
        if data.time > 2.0:
            accel_z.append(data.sensor("accelerometer").data[2])
    feet = [data.sensor(f"{side}_foot_contact").data[0] for side in ("left", "right")]
    drop = (z0 - data.qpos[2]) * 1000
    warnings = {mujoco.mjtWarning(i).name: int(w.number) for i, w in enumerate(data.warning) if w.number}
    stand_ok = np.isfinite(data.qpos).all() and tilt < 10 and abs(drop) < 20 and min(feet) > 0 and not warnings
    ok &= stand_ok
    print(f"stand {'PASS' if stand_ok else 'FAIL'}: 3 s on the floor, trunk {data.qpos[2] * 1000:.1f} mm high "
          f"(settled {drop:.1f} mm), max tilt {tilt:.1f} deg, foot contact L {feet[0]:.1f} N / R {feet[1]:.1f} N, "
          f"accelerometer z {np.mean(accel_z):.2f} m/s^2, warnings {warnings or 'none'}")

    # Walk: two cycles on a held trunk; how closely the joints follow the targets.
    model, data = load()
    step = make_stepper(model, data, walk=True)
    at = walk_targets(model)
    joints = [model.jnt_qposadr[model.actuator(i).trnid[0]] for i in range(model.nu)]
    errors = []
    cycle = json.loads(WALK.read_text(encoding="utf-8"))["duration_s"]
    for _ in range(int(2 * cycle / model.opt.timestep)):
        step()
        if data.time > 0.5:
            errors.append(np.abs(data.qpos[joints] - at(data.time)))
    errors = np.array(errors)
    warnings = {mujoco.mjtWarning(i).name: int(w.number) for i, w in enumerate(data.warning) if w.number}
    walk_ok = np.isfinite(data.qpos).all() and not warnings
    ok &= walk_ok
    worst = model.actuator(int(errors.max(axis=0).argmax())).name
    print(f"walk  {'PASS' if walk_ok else 'FAIL'}: 2 cycles on a held trunk, joint tracking error "
          f"mean {np.degrees(errors.mean()):.1f} deg, max {np.degrees(errors.max()):.1f} deg ({worst}), "
          f"warnings {warnings or 'none'}")
    return bool(ok)


def view(walk: bool) -> None:
    import mujoco.viewer

    model, data = load()
    step = make_stepper(model, data, walk)
    with mujoco.viewer.launch_passive(model, data) as viewer:
        with viewer.lock():
            viewer.cam.lookat[:] = [0, 0, 0.2]
            viewer.cam.distance, viewer.cam.azimuth, viewer.cam.elevation = 0.9, 140, -15
        while viewer.is_running():
            start = time.perf_counter()
            for _ in range(8):  # 8 x 2 ms physics steps per 16 ms frame
                step()
            viewer.sync()
            time.sleep(max(0.0, 8 * model.opt.timestep - (time.perf_counter() - start)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--walk", action="store_true", help="play the walk cycle on a held trunk")
    parser.add_argument("--check", action="store_true", help="run headless checks and exit")
    args = parser.parse_args()
    if args.check:
        raise SystemExit(0 if check() else 1)
    view(args.walk)


if __name__ == "__main__":
    main()
