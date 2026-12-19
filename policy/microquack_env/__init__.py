"""Microquack tasks for Isaac Lab 3.0.

Importing this package only registers the Gymnasium ids; it does not touch Isaac Sim, so it is safe
before ``launch_simulation``. The environment module itself (env.py) loads simulation modules and is
imported by ``gym.make`` after launch, through the string entry point.

    import microquack_env
    env_cfg = microquack_env.load_env_cfg("Microquack-Walk-v0")   # before launch
    with launch_simulation(env_cfg, args_cli):
        env = gym.make("Microquack-Walk-v0", cfg=env_cfg)
"""

from __future__ import annotations

import importlib

import gymnasium as gym

TASKS = {
    "Microquack-Walk-v0": f"{__name__}.env_cfg:MicroquackWalkEnvCfg",
    "Microquack-Walk10D-v0": f"{__name__}.env_cfg:MicroquackWalk10DEnvCfg",
    "Microquack-Run-v0": f"{__name__}.env_cfg:MicroquackRunEnvCfg",
    "Microquack-Rough-v0": f"{__name__}.env_cfg:MicroquackRoughEnvCfg",
    "Microquack-Sit-v0": f"{__name__}.env_cfg:MicroquackSitEnvCfg",
    "Microquack-GetUp-v0": f"{__name__}.env_cfg:MicroquackGetUpEnvCfg",
}
_ENVS = {
    "Microquack-Sit-v0": f"{__name__}.posture_env:MicroquackSitEnv",
    "Microquack-GetUp-v0": f"{__name__}.posture_env:MicroquackGetUpEnv",
}  # every other task is the velocity-tracking environment

for _task, _cfg in TASKS.items():
    if _task not in gym.registry:
        gym.register(
            id=_task,
            entry_point=_ENVS.get(_task, f"{__name__}.env:MicroquackEnv"),
            disable_env_checker=True,
            kwargs={"env_cfg_entry_point": _cfg},
        )


def load_env_cfg(task: str):
    """Return a fresh config instance for ``task`` (one of :data:`TASKS`)."""
    if task not in TASKS:
        raise KeyError(f"unknown task {task!r}; choose from {sorted(TASKS)}")
    module, cls = TASKS[task].split(":")
    return getattr(importlib.import_module(module), cls)()
