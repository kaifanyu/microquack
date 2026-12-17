"""Run the Microquack MuJoCo model.

    python sim/run.py           # stand on the floor in the home pose; drag parts with the mouse
    python sim/run.py --walk    # play the website's walk cycle with the trunk held in the air
    python sim/run.py --check   # no window: run both for a few seconds and print the results
    python sim/run.py --scene park                 # stand in another scene (see sim/scenes.py)
    python sim/run.py --scene ithor/FloorPlan201   # an iTHOR living room, after `scenes.py fetch`
    python sim/run.py --scene park --snapshot park.png   # no window: save one picture of the start

Needs Python 3.10+ and `pip install mujoco zstandard`. The model is open loop: no balance controller runs, so the
walk cycle is shown on a held trunk, as in the website's Floating mode.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import mujoco
import numpy as np

import scenes

HERE = Path(__file__).resolve().parent
WALK = HERE.parent / "frontend" / "models" / "walk_cycle.json"
FLOAT_HEIGHT = 0.05  # m the trunk is raised above the home pose in --walk


def load(scene: str = "flat") -> tuple[mujoco.MjModel, mujoco.MjData]:
    model, data, _ = scenes.load(scene)
    return model, data


def walk_targets(model: mujoco.MjModel):
    """Return (f(t) -> targets in rad, the robot's actuator ids), looping the walk cycle linearly."""
    walk = json.loads(WALK.read_text(encoding="utf-8"))
    column = {track["joint"]: track["frame_index"] for track in walk["tracks"]}
    names = scenes.home_pose()[3]
    frames = np.array(walk["frames_rad"])[:, [column[name] for name in names]]
    rate = walk["sample_rate_hz"]

    def at(t: float) -> np.ndarray:
        x = (t * rate) % len(frames)
        i = int(x)
        f = x - i
        return (1 - f) * frames[i] + f * frames[(i + 1) % len(frames)]

    return at, [model.actuator(name).id for name in names]


def make_stepper(model: mujoco.MjModel, data: mujoco.MjData, walk: bool):
    """One physics step. In walk mode the trunk is held still above the floor."""
    if not walk:
        return lambda: mujoco.mj_step(model, data)
    at, acts = walk_targets(model)
    q, v = scenes.robot_root(model)
    root = data.qpos[q : q + 7].copy()
    root[2] += FLOAT_HEIGHT
    data.qpos[q : q + 7] = root
    mujoco.mj_forward(model, data)

    def step() -> None:
        data.ctrl[acts] = at(data.time)
        mujoco.mj_step(model, data)
        data.qpos[q : q + 7] = root
        data.qvel[v : v + 6] = 0

    return step


def sim_warnings(data: mujoco.MjData) -> dict:
    return {mujoco.mjtWarning(i).name: int(w.number) for i, w in enumerate(data.warning) if w.number}


def stand(model: mujoco.MjModel, data: mujoco.MjData, seconds: float = 3.0) -> dict:
    """Hold the home pose for a few seconds; the duck should settle on both feet without tipping."""
    step = make_stepper(model, data, walk=False)
    trunk = model.body("trunk").id
    q, _ = scenes.robot_root(model)
    z0 = data.qpos[q + 2]
    tilt, accel_z = 0.0, []
    for _ in range(int(seconds / model.opt.timestep)):
        step()
        tilt = max(tilt, np.degrees(np.arccos(np.clip(data.xmat[trunk][8], -1, 1))))
        if data.time > seconds - 1.0:
            accel_z.append(data.sensor("accelerometer").data[2])
    feet = [data.sensor(f"{side}_foot_contact").data[0] for side in ("left", "right")]
    drop = (z0 - data.qpos[q + 2]) * 1000
    warn = sim_warnings(data)
    ok = bool(np.isfinite(data.qpos).all() and tilt < 10 and abs(drop) < 20 and min(feet) > 0 and not warn)
    height = (data.qpos[q + 2] - (z0 - scenes.home_pose()[0][2])) * 1000
    summary = (f"trunk {height:.1f} mm above the spawn (settled {drop:.1f} mm), max tilt {tilt:.1f} deg, "
               f"foot contact L {feet[0]:.1f} N / R {feet[1]:.1f} N, accelerometer z {np.mean(accel_z):.2f} m/s^2, "
               f"warnings {warn or 'none'}")
    return {"ok": ok, "summary": summary}


def check(scene: str = "flat") -> bool:
    ok = True

    # Stand: hold the home pose on the floor for 3 s.
    model, data = load(scene)
    result = stand(model, data)
    ok &= result["ok"]
    print(f"stand {'PASS' if result['ok'] else 'FAIL'}: 3 s on the floor, {result['summary']}")

    # Walk: two cycles on a held trunk; how closely the joints follow the targets.
    model, data = load(scene)
    step = make_stepper(model, data, walk=True)
    at, acts = walk_targets(model)
    joints = [model.jnt_qposadr[model.actuator_trnid[a][0]] for a in acts]
    errors = []
    cycle = json.loads(WALK.read_text(encoding="utf-8"))["duration_s"]
    for _ in range(int(2 * cycle / model.opt.timestep)):
        step()
        if data.time > 0.5:
            errors.append(np.abs(data.qpos[joints] - at(data.time)))
    errors = np.array(errors)
    warn = sim_warnings(data)
    walk_ok = bool(np.isfinite(data.qpos).all() and not warn)
    ok &= walk_ok
    worst = model.actuator(acts[int(errors.max(axis=0).argmax())]).name
    print(f"walk  {'PASS' if walk_ok else 'FAIL'}: 2 cycles on a held trunk, joint tracking error "
          f"mean {np.degrees(errors.mean()):.1f} deg, max {np.degrees(errors.max()):.1f} deg ({worst}), "
          f"warnings {warn or 'none'}")
    return bool(ok)


def snapshot(path: str, scene: str = "flat") -> None:
    """Save a picture of the duck at its start, from behind and above (works without a display)."""
    from PIL import Image

    model, data = load(scene)
    q, _ = scenes.robot_root(model)
    cam = mujoco.MjvCamera()
    cam.lookat[:] = data.qpos[q : q + 3]
    cam.distance, cam.azimuth, cam.elevation = 1.6, 200, -25
    with mujoco.Renderer(model, 480, 640) as renderer:
        renderer.update_scene(data, cam)
        Image.fromarray(renderer.render()).save(path)
    print(f"saved {path}")


def view(walk: bool, scene: str = "flat") -> None:
    import mujoco.viewer

    model, data = load(scene)
    step = make_stepper(model, data, walk)
    q, _ = scenes.robot_root(model)
    with mujoco.viewer.launch_passive(model, data) as viewer:
        with viewer.lock():
            viewer.cam.lookat[:] = data.qpos[q : q + 3]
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
    parser.add_argument("--scene", default="flat", help="flat (default), park or ithor/FloorPlan<N>; see sim/scenes.py")
    parser.add_argument("--snapshot", metavar="PNG", help="save a picture of the start and exit")
    args = parser.parse_args()
    if args.snapshot:
        return snapshot(args.snapshot, args.scene)
    if args.check:
        raise SystemExit(0 if check(args.scene) else 1)
    view(args.walk, args.scene)


if __name__ == "__main__":
    main()
