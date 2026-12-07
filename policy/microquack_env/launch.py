"""Command-line plumbing shared by every Microquack script: env overrides and headless MP4 recording.

Call order matters in Isaac Lab 3.0:

    parser = argparse.ArgumentParser(); launch.add_args(parser); add_launcher_args(parser)
    args = parser.parse_args()
    env_cfg = microquack_env.load_env_cfg(args.task)
    launch.prepare(env_cfg, args, run_dir)          # BEFORE launch: may add a headless Kit visualizer
    with launch_simulation(env_cfg, args):
        env = gym.make(args.task, cfg=env_cfg)
"""

from __future__ import annotations

import argparse
import os

from . import TASKS


def add_args(parser: argparse.ArgumentParser, *, default_envs: int | None = 4096) -> None:
    parser.add_argument("--task", default="Microquack-Walk-v0", choices=sorted(TASKS))
    parser.add_argument("--num_envs", type=int, default=default_envs)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--video", action="store_true", help="record MP4 clips (headless, needs an RTX GPU)")
    parser.add_argument("--video_length", type=int, default=400, help="clip length in policy steps (50 per second)")
    parser.add_argument(
        "--video_interval", type=int, default=0, help="policy steps between clip starts; 0 records one clip"
    )


def prepare(env_cfg, args: argparse.Namespace, run_dir: str, *, video_prefix: str = "clip") -> None:
    """Apply CLI overrides to ``env_cfg`` and, with ``--video``, set up headless recording into run_dir/videos."""
    env_cfg.scene.num_envs = args.num_envs
    env_cfg.seed = args.seed
    if getattr(args, "device", None):
        env_cfg.sim.device = args.device
    if args.video:
        enable_video(
            env_cfg,
            args,
            os.path.join(run_dir, "videos"),
            length=args.video_length,
            interval=args.video_interval,
            prefix=video_prefix,
        )


def enable_video(
    env_cfg,
    args: argparse.Namespace,
    output_dir: str,
    *,
    length: int = 400,
    interval: int = 0,
    prefix: str = "clip",
    eye: tuple[float, float, float] = (0.55, -0.55, 0.3),
    lookat: tuple[float, float, float] = (0.0, 0.0, 0.08),
) -> None:
    """Render env 0 from a camera that follows the robot and write MP4s to ``output_dir``.

    Adds a headless Kit visualizer (Isaac Sim's RTX renderer, no display needed) and a video recorder
    that grabs its frames. Must run before ``launch_simulation`` so the launcher starts Kit with
    rendering. ``eye`` and ``lookat`` are metres relative to the robot's root.
    """
    from isaaclab.envs.utils.video_recorder_cfg import VideoRecorderCfg
    from isaaclab_visualizers.kit import KitVisualizerCfg

    sim = env_cfg.sim
    if not isinstance(getattr(sim, "visualizer_cfgs", None), list):
        sim.visualizer_cfgs = []
    sim.visualizer_cfgs.append(
        KitVisualizerCfg(headless=True, origin_type="asset", origin_track_path="robot", eye=eye, lookat=lookat)
    )
    env_cfg.video_recorders = [
        VideoRecorderCfg(
            source="visualizer:kit",
            output_dir=output_dir,
            video_length=length,
            video_interval=interval,
            output_filename_prefix=prefix,
        )
    ]
    # A Kit visualizer in the config would otherwise make Kit open a window, which fails over SSH.
    # Headless + cameras selects Isaac Lab's headless-rendering app; the launcher keeps the viewport
    # rendering because args.video is set.
    args.headless = True
    args.enable_cameras = True
    print(f"[microquack] recording {length}-step clips every {interval or 'once'} steps to {output_dir}")
