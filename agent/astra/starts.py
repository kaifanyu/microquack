"""Measure starting from rest on flat ground. Pass a Walk-compatible ONNX file or run folder."""

import argparse
from pathlib import Path

import mujoco
import numpy as np

from duck import MOTION, scenes, walk


def trial(model, data, policy, delay, target):
    mujoco.mj_resetDataKeyframe(model, data, model.key("home").id)
    mujoco.mj_forward(model, data)
    policy.action.fill(0)
    policy.target[:] = policy.default
    trunk = model.body("trunk").id
    z0 = data.xpos[trunk, 2]
    hz = int(policy.spec["control_hz"])
    axis = int(np.argmax(np.abs(target)))
    measured = []
    for i in range(-delay, 2 * hz):
        policy.act(data, target if i >= 0 else (0, 0, 0))
        mujoco.mj_step(model, data, nstep=policy.substeps)
        speed, tilt, z = walk.trunk_state(model, data, trunk)
        if tilt > walk.FALL_TILT_DEG or z < z0 - walk.FALL_DROP or not np.isfinite(speed).all():
            return None
        if i >= hz:
            measured.append(speed[axis])
    return float(np.mean(measured))


def evaluate(path: Path, count: int):
    model, data, _ = scenes.load("flat")
    policy = walk.Policy(path, model)
    if policy.spec["task"] not in {"Microquack-Walk-v0", "Microquack-Rough-v0"}:
        raise ValueError("Only Walk and Rough use this command range")
    hz = policy.spec["control_hz"]
    delays = np.rint(np.linspace(2 * hz, 4 * hz, count)).astype(int)
    print(f"{path.name}  flat, {count} standing durations, no perturbations")
    for name, command in MOTION.items():
        target = next(v for v in command if v)
        trials = [trial(model, data, policy, delay, command) for delay in delays]
        values = [v for v in trials if v is not None]
        success = sum(v / target >= .5 for v in values)
        median = f"{np.median(values):+.3f}" if values else "n/a"
        print(f"{name}  {success:2}/{count}  target {target:+.2f}  median {median}  falls {count-len(values)}",
              flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", nargs="*", default=[str(walk.TRAINED / f"{task}.onnx") for task in ("Walk", "Rough")])
    parser.add_argument("--count", type=int, default=24)
    args = parser.parse_args()
    if not 1 <= args.count <= 101:
        parser.error("Use 1 to 101 distinct start times")
    for path in args.policy:
        evaluate(walk.find_policy(path), args.count)
