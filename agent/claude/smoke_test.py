"""Check the Microquack environment on the GPU server before training anything.

    ./run.sh smoke_test.py                 # 16 envs, stand + random actions, prints a report
    ./run.sh smoke_test.py --video         # same, plus an MP4 of env 0 in runs/smoke/videos/

What it checks:
  * the MJCF converts and spawns (first run converts to policy/assets/usd/, about a minute)
  * all 14 motors are found and mapped to the motor order; the default pose matches the keyframe
  * foot and fall bodies are found by the contact sensor
  * observations have the declared sizes and stay finite
  * with zero actions the robot stands for 3 s (the MuJoCo sim does the same: sim/run.py --check)
  * with random actions the env keeps stepping and resetting

The report (joint and body names as Isaac Lab sees them, masses, pass/fail) is also written to
runs/smoke/report.json. If something fails, that file is the thing to look at.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

POLICY_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "policy"))
sys.path.insert(0, POLICY_DIR)

import microquack_env  # noqa: E402  (registers the tasks; no simulator imports)
from microquack_env import launch, motors  # noqa: E402

from isaaclab.app import add_launcher_args, launch_simulation  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    launch.add_args(parser, default_envs=16)
    parser.add_argument("--stand_seconds", type=float, default=3.0)
    parser.add_argument("--random_seconds", type=float, default=5.0)
    add_launcher_args(parser)
    args = parser.parse_args()

    run_dir = os.path.join(POLICY_DIR, "runs", "smoke_walk10d" if args.task == motors.WALK10D_TASK else "smoke")
    os.makedirs(run_dir, exist_ok=True)
    env_cfg = microquack_env.load_env_cfg(args.task)
    env_cfg.events.push = None  # no pushes while checking that it stands
    env_cfg.reset_random_yaw = False
    env_cfg.obs_noise.enable = False
    for share, value in (("start_standing_fraction", 1.0), ("start_on_path_fraction", 0.0),
                         ("start_on_script_fraction", 0.0), ("start_seated_fraction", 0.0)):
        if hasattr(env_cfg, share):  # Sit and GetUp: the standing check needs every robot to start on its feet
            setattr(env_cfg, share, value)
    if args.video:
        args.video_length = int((args.stand_seconds + args.random_seconds) * 50)
    launch.prepare(env_cfg, args, run_dir, video_prefix="smoke")

    report: dict = {"task": args.task, "num_envs": args.num_envs, "checks": {}}
    checks = report["checks"]

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks[name] = {"ok": bool(ok), "detail": detail}
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail else ""))

    with launch_simulation(env_cfg, args):
        import gymnasium as gym
        import torch

        t0 = time.time()
        env = gym.make(args.task, cfg=env_cfg)
        u = env.unwrapped
        robot = u.scene["robot"]
        contact = u.scene["contact_sensor"]
        report["startup_s"] = round(time.time() - t0, 1)

        report["isaac_joint_names"] = list(robot.joint_names)
        report["isaac_body_names"] = list(robot.body_names)
        report["contact_sensor_bodies"] = list(contact.body_names)
        report["motor_joint_names"] = u.motor_joint_names
        masses = robot.data.body_mass.torch[0].flatten().tolist()
        report["body_masses_kg"] = dict(zip(robot.body_names, [round(m, 4) for m in masses]))

        print("\n=== Microquack smoke test ===")
        print(f"startup {report['startup_s']} s, {args.num_envs} envs on {env_cfg.sim.device}")
        print("Isaac Lab joints:", robot.joint_names)
        print("Isaac Lab bodies:", robot.body_names)
        print("contact sensor bodies:", contact.body_names)
        if masses:
            print(f"total mass {sum(masses):.3f} kg (MJCF: 1.497 kg before randomization)")
        print()

        check("motors found", len(u.motor_joint_names) == motors.NUM_MOTORS, ", ".join(u.motor_joint_names))
        expected = torch.tensor([motors.DEFAULT_JOINT_POS[n] for n in motors.JOINT_NAMES], device=u.device)
        err = (u._default_q[0] - expected).abs().max().item()
        check("default pose = home keyframe", err < 1e-4, f"max error {err:.2e} rad")
        check("feet in contact sensor", len(u._feet_sensor_ids) == 2, str([contact.body_names[i] for i in u._feet_sensor_ids]))
        check("fall bodies in contact sensor", len(u._fall_sensor_ids) == len(env_cfg.fall_bodies))

        head = u.head_commands
        if head is not None:
            # Isolate the home-pose test from external head motion.
            neutral = head.cfg.neutral_fraction
            head.cfg.neutral_fraction = 1.0
        obs, _ = env.reset(seed=args.seed)
        check(
            "observation sizes",
            obs["policy"].shape[-1] == env_cfg.observation_space and obs["critic"].shape[-1] == env_cfg.state_space,
            f"policy {tuple(obs['policy'].shape)}, critic {tuple(obs['critic'].shape)}",
        )

        # 1) stand with zero actions
        zeros = torch.zeros(args.num_envs, u.single_action_space.shape[-1], device=u.device)
        heights, finite, resets = [], True, 0
        for _ in range(int(args.stand_seconds * 50)):
            obs, rew, term, trunc, _ = env.step(zeros)
            heights.append(u._trunk_height().mean().item())
            finite &= bool(torch.isfinite(obs["policy"]).all() and torch.isfinite(obs["critic"]).all())
            resets += int(term.sum().item())
        level = env_cfg.scene.terrain.terrain_type == "plane"  # on bumps a rigid pose topples: only a policy balances there
        check(
            f"stands {args.stand_seconds:g} s with zero action",
            (resets == 0 or not level) and min(heights) > env_cfg.min_trunk_height,
            f"trunk height {heights[0]:.3f} -> {heights[-1]:.3f} m (keyframe {motors.HOME_TRUNK_HEIGHT:.3f}), "
            f"{resets} falls" + ("" if level else " (allowed on uneven ground)"),
        )
        report["stand_height_m"] = [round(h, 4) for h in heights[::10]]

        # 2) random actions: must keep stepping and resetting without NaNs
        if head is not None:
            head.cfg.neutral_fraction = neutral
            head.time_left.zero_()
            check("ten leg actions", zeros.shape[1] == 10)
            head_ok, head_moved = True, False
        steps, falls, rew_sum = int(args.random_seconds * 50), 0, 0.0
        for _ in range(steps):
            actions = torch.randn_like(zeros)
            obs, rew, term, trunc, extras = env.step(actions)
            if head is not None:
                head_ok &= torch.equal(obs["policy"][:, -4:], head.offset)
                head_ok &= bool((head.offset.abs() <= head.limits).all())
                head_moved |= bool(head.offset.any())
            finite &= bool(torch.isfinite(obs["policy"]).all() and torch.isfinite(rew).all())
            falls += int(term.sum().item())
            rew_sum += rew.mean().item()
        check("observations and rewards finite", finite)
        if head is not None:
            check("random head commands visible and bounded", head_ok and head_moved)
        check("random actions run", True, f"{falls} falls over {steps} steps, mean reward/step {rew_sum / steps:.4f}")

        env.close()  # flushes the video recorder

        if args.video:
            video_dir = os.path.join(run_dir, "videos")
            clips = sorted(f for f in os.listdir(video_dir) if f.endswith(".mp4")) if os.path.isdir(video_dir) else []
            check("video written", bool(clips), ", ".join(os.path.join(video_dir, c) for c in clips))

        report["passed"] = all(c["ok"] for c in checks.values())
        with open(os.path.join(run_dir, "report.json"), "w") as f:
            json.dump(report, f, indent=2)
        print(f"\n{'ALL PASSED' if report['passed'] else 'SOME CHECKS FAILED'}; report: {run_dir}/report.json")
        # Closing Kit ends the process, so finish everything inside the block and exit from here.
        sys.exit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
