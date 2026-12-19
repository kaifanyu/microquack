"""Reference PPO for Microquack: how I (Claude) would train it. A worked example, not a dependency.

Your own trainer only needs the environment interface (see policy/README.md, "Write your own trainer").
This file shows one complete, single-file way to do it, with the choices that matter for this robot:

* Action = offset from the standing pose, scaled by 0.25 rad and rate-limited to the STS3215's ~4.7 rad/s
  (done inside the env, so the robot runtime must apply the same rule; it is written to policy_spec.json).
* The actor sees only what the robot can measure (BNO055 gyro + gravity, servo positions/velocities,
  last action, command). The critic also sees privileged sim state (asymmetric actor-critic).
* Observation normalization is part of the model and baked into the ONNX export.
* A small actor (256-128-128, ~64k parameters) so it runs at 50 Hz on the robot's Pi with onnxruntime.

Modes (from policy/, using the wrappers for these scripts):

    ./run.sh claude_policy.py --task Microquack-Walk-v0 --iterations 1500       # train
    ./run.sh claude_policy.py --task Microquack-Walk10D-v0 --iterations 1500    # independent head, new weights
    ./run.sh claude_policy.py --task Microquack-Walk-v0 --video --video_interval 10000   # train + clips
    ./run.sh claude_policy.py --resume runs/<run>/model_1000.pt --iterations 500
    ./run.sh claude_policy.py --task Microquack-Rough-v0 --init runs/<walk run>/model_1500.pt   # new run, walk weights
    ./run.sh claude_policy.py --play runs/<run>/model_1500.pt --video           # MP4 of the policy
    ./run.sh claude_policy.py --play runs/<run>/model_1500.pt --video --command 0.2 0 0
    python  claude_policy.py --export runs/<run>/model_1500.pt                   # ONNX, torch only

Runs go to policy/runs/<task>_<date>/: model_<it>.pt, progress.jsonl, videos/, and TensorBoard
events if tensorboard is installed.
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import os
import sys
import time
from dataclasses import asdict, dataclass

import torch
from torch import nn
from torch.distributions import Normal

POLICY_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "policy"))
sys.path.insert(0, POLICY_DIR)


# ==================================================================================================
# Hyperparameters
# ==================================================================================================


@dataclass
class PPOConfig:
    actor_hidden: tuple[int, ...] = (256, 128, 128)
    critic_hidden: tuple[int, ...] = (512, 256, 128)
    init_std: float = 0.6  # in action units; x action_scale 0.25 = ~0.15 rad of exploration per joint
    min_std: float = 0.05
    steps_per_env: int = 24  # rollout length; 4096 envs x 24 = 98k samples per iteration
    epochs: int = 5
    minibatches: int = 4
    clip: float = 0.2
    gamma: float = 0.99
    lam: float = 0.95
    lr: float = 1e-3
    desired_kl: float | None = 0.01  # adapt the learning rate to this KL; None keeps lr fixed
    value_coef: float = 1.0
    entropy_coef: float = 0.005
    max_grad_norm: float = 1.0
    save_every: int = 100
    imitation_iterations: int = 0  # first copy env.expert_actions(), if the task has one, then run PPO
    critic_iterations: int = 0  # PPO iterations after that in which only the critic learns


# Both posture tasks start by copying a known motion and then improve on it. From random weights they settle in
# poses that lead nowhere, such as leaning on the head. The low noise keeps PPO from forgetting the motion at once.
TASK_PPO = {
    "Microquack-Sit-v0": {
        "init_std": 0.2, "entropy_coef": 0.001, "imitation_iterations": 150, "critic_iterations": 30
    },
    "Microquack-GetUp-v0": {
        "init_std": 0.2, "entropy_coef": 0.001, "imitation_iterations": 300, "critic_iterations": 30
    },
}  # fmt: skip


# ==================================================================================================
# Model
# ==================================================================================================


class RunningNorm(nn.Module):
    """Running mean/variance of observations (parallel Welford). Saved with the model and exported."""

    def __init__(self, dim: int, clip: float = 10.0):
        super().__init__()
        self.clip = clip
        self.register_buffer("mean", torch.zeros(dim))
        self.register_buffer("var", torch.ones(dim))
        self.register_buffer("count", torch.zeros((), dtype=torch.float64))

    @torch.no_grad()
    def update(self, x: torch.Tensor) -> None:
        n = x.shape[0]
        b_mean, b_var = x.mean(0), x.var(0, unbiased=False)
        total = self.count + n
        w = (n / total).float()
        delta = b_mean - self.mean
        self.mean += delta * w
        self.var = self.var * (1 - w) + b_var * w + delta.square() * w * (1 - w)
        self.count.copy_(total)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return ((x - self.mean) / (torch.sqrt(self.var) + 1e-2)).clamp(-self.clip, self.clip)


def mlp(inp: int, hidden: tuple[int, ...], out: int) -> nn.Sequential:
    layers: list[nn.Module] = []
    for h in hidden:
        layers += [nn.Linear(inp, h), nn.ELU()]
        inp = h
    layers.append(nn.Linear(inp, out))
    return nn.Sequential(*layers)


class ActorCritic(nn.Module):
    """Gaussian actor and value critic. Both take *normalized* observations; the norms live here too."""

    def __init__(self, obs_dim: int, critic_dim: int, act_dim: int, cfg: PPOConfig):
        super().__init__()
        self.actor_norm = RunningNorm(obs_dim)
        self.critic_norm = RunningNorm(critic_dim)
        self.actor = mlp(obs_dim, cfg.actor_hidden, act_dim)
        self.critic = mlp(critic_dim, cfg.critic_hidden, 1)
        self.log_std = nn.Parameter(torch.full((act_dim,), math.log(cfg.init_std)))
        self.min_log_std = math.log(cfg.min_std)
        # Start near zero action, i.e. near the standing pose, instead of random joint offsets.
        nn.init.orthogonal_(self.actor[-1].weight, gain=0.01)
        nn.init.zeros_(self.actor[-1].bias)

    def dist(self, obs_n: torch.Tensor) -> Normal:
        mean = self.actor(obs_n)
        std = self.log_std.clamp(min=self.min_log_std).exp().expand_as(mean)
        return Normal(mean, std)

    def value(self, critic_n: torch.Tensor) -> torch.Tensor:
        return self.critic(critic_n).squeeze(-1)

    def act_inference(self, obs: torch.Tensor) -> torch.Tensor:
        """Deterministic action from a raw observation (what runs on the robot)."""
        return self.actor(self.actor_norm(obs))


# ==================================================================================================
# PPO
# ==================================================================================================


class PPO:
    """Clipped PPO with GAE, value clipping, adaptive learning rate and timeout bootstrapping.

    Works with any vectorized env whose ``step`` returns ``(obs, reward, terminated, truncated, extras)``
    as torch tensors, with ``obs = {"policy": ..., "critic": ...}``. Isaac Lab's DirectRLEnv does.
    """

    def __init__(self, env, cfg: PPOConfig, device: str | torch.device, log_dir: str | None = None):
        self.env, self.cfg, self.device = env, cfg, torch.device(device)
        self.num_envs = env.unwrapped.num_envs
        obs, _ = env.reset()
        self.obs = obs
        self.obs_dim = obs["policy"].shape[-1]
        self.critic_dim = obs["critic"].shape[-1]
        self.act_dim = env.unwrapped.single_action_space.shape[-1]
        self.model = ActorCritic(self.obs_dim, self.critic_dim, self.act_dim, cfg).to(self.device)
        self.opt = torch.optim.Adam(self.model.parameters(), lr=cfg.lr)
        self.lr = cfg.lr
        self.iteration = 0
        self.log_dir = log_dir
        self.spec: dict = {}

        T, N = cfg.steps_per_env, self.num_envs
        z = lambda *shape: torch.zeros(T, N, *shape, device=self.device)  # noqa: E731
        self.buf = {
            "obs": z(self.obs_dim), "critic": z(self.critic_dim), "actions": z(self.act_dim),
            "logp": z(), "mu": z(self.act_dim), "sigma": z(self.act_dim), "values": z(),
            "rewards": z(), "dones": z(),
        }  # fmt: skip

        # episode statistics
        self.ep_return = torch.zeros(N, device=self.device)
        self.ep_length = torch.zeros(N, device=self.device)
        self.finished_returns: collections.deque = collections.deque(maxlen=200)
        self.finished_lengths: collections.deque = collections.deque(maxlen=200)

        self.writer = None
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)
            try:
                from torch.utils.tensorboard import SummaryWriter

                self.writer = SummaryWriter(log_dir)
            except Exception:  # tensorboard not installed: progress.jsonl is still written
                self.writer = None

    # ---------------------------------------------------------------------------------------------

    @torch.no_grad()
    def collect(self) -> dict[str, float]:
        """Run the policy for steps_per_env steps in every env and fill the rollout buffer."""
        m, b, cfg = self.model, self.buf, self.cfg
        env_logs: dict[str, list[float]] = collections.defaultdict(list)
        for t in range(cfg.steps_per_env):
            obs, critic = self.obs["policy"], self.obs["critic"]
            m.actor_norm.update(obs)
            m.critic_norm.update(critic)
            obs_n, critic_n = m.actor_norm(obs), m.critic_norm(critic)
            dist = m.dist(obs_n)
            actions = dist.sample()
            values = m.value(critic_n)

            self.obs, reward, terminated, truncated, extras = self.env.step(actions)
            reward = reward.to(self.device).float()
            terminated, truncated = terminated.to(self.device).bool(), truncated.to(self.device).bool()
            done = terminated | truncated

            # Time-outs are not failures: bootstrap them with the current value estimate.
            bootstrap = (truncated & ~terminated).float()
            b["obs"][t], b["critic"][t], b["actions"][t] = obs_n, critic_n, actions
            b["logp"][t] = dist.log_prob(actions).sum(-1)
            b["mu"][t], b["sigma"][t] = dist.mean, dist.stddev
            b["values"][t] = values
            b["rewards"][t] = reward + cfg.gamma * values * bootstrap
            b["dones"][t] = done.float()

            self.ep_return += reward
            self.ep_length += 1
            ids = done.nonzero(as_tuple=False).flatten()
            if len(ids):
                self.finished_returns.extend(self.ep_return[ids].tolist())
                self.finished_lengths.extend(self.ep_length[ids].tolist())
                self.ep_return[ids] = 0.0
                self.ep_length[ids] = 0.0
                for k, v in (extras.get("log") or {}).items():  # set by the env at reset
                    env_logs[k].append(float(v))

        # GAE
        last_value = m.value(m.critic_norm(self.obs["critic"]))
        adv = torch.zeros(self.num_envs, device=self.device)
        b["advantages"] = torch.zeros_like(b["rewards"])
        for t in reversed(range(cfg.steps_per_env)):
            next_value = last_value if t == cfg.steps_per_env - 1 else b["values"][t + 1]
            not_done = 1.0 - b["dones"][t]
            delta = b["rewards"][t] + cfg.gamma * next_value * not_done - b["values"][t]
            adv = delta + cfg.gamma * cfg.lam * not_done * adv
            b["advantages"][t] = adv
        b["returns"] = b["advantages"] + b["values"]
        return {k: sum(v) / len(v) for k, v in env_logs.items()}

    def imitate(self, iterations: int) -> None:
        """Copy the task's expert (DAgger): the policy drives more and more robots, the expert labels every step."""
        m, cfg, env = self.model, self.cfg, self.env.unwrapped
        opt = torch.optim.Adam(m.actor.parameters(), lr=1e-3)
        noise = cfg.init_std
        for it in range(iterations):
            by_expert = torch.rand(self.num_envs, 1, device=self.device) >= it / (0.7 * iterations)
            seen, labels, ended, resets = [], [], 0, 0
            with torch.no_grad():
                for _ in range(cfg.steps_per_env):
                    obs = self.obs["policy"]
                    m.actor_norm.update(obs)
                    m.critic_norm.update(self.obs["critic"])
                    expert = env.expert_actions()
                    seen.append(obs)
                    labels.append(expert)
                    act = torch.where(by_expert, expert, m.act_inference(obs))
                    self.obs, _, terminated, truncated, _ = self.env.step(act + noise * torch.randn_like(act))
                    ended += int(terminated.sum())
                    resets += int((terminated | truncated).sum())
            x, y = m.actor_norm(torch.cat(seen)), torch.cat(labels)
            total = 0.0
            for idx in torch.randperm(len(x), device=self.device).chunk(8):
                loss = (m.actor(x[idx]) - y[idx]).square().mean()
                opt.zero_grad()
                loss.backward()
                opt.step()
                total += loss.item() / 8
            if it % 10 == 0 or it == iterations - 1:
                print(f"imitate {it:4d} | error {total ** 0.5:.3f} | policy drives {1 - by_expert.float().mean():4.0%}"
                      f" | falls {ended} of {resets} ended episodes", flush=True)  # fmt: skip

    def update(self) -> dict[str, float]:
        cfg, m = self.cfg, self.model
        flat = {k: v.flatten(0, 1) for k, v in self.buf.items()}
        adv = flat["advantages"]
        flat["advantages"] = (adv - adv.mean()) / (adv.std() + 1e-8)
        n = flat["rewards"].shape[0]
        stats = collections.defaultdict(float)
        updates = 0
        for _ in range(cfg.epochs):
            for idx in torch.randperm(n, device=self.device).chunk(cfg.minibatches):
                dist = m.dist(flat["obs"][idx])
                logp = dist.log_prob(flat["actions"][idx]).sum(-1)
                entropy = dist.entropy().sum(-1).mean()

                if cfg.desired_kl is not None:
                    with torch.no_grad():
                        mu0, s0 = flat["mu"][idx], flat["sigma"][idx]
                        mu1, s1 = dist.mean, dist.stddev
                        kl = torch.sum(
                            torch.log(s1 / s0) + (s0.square() + (mu0 - mu1).square()) / (2 * s1.square()) - 0.5, -1
                        ).mean()
                        if kl > 2.0 * cfg.desired_kl:
                            self.lr = max(1e-5, self.lr / 1.5)
                        elif 0.0 < kl < 0.5 * cfg.desired_kl:
                            self.lr = min(1e-2, self.lr * 1.5)
                        for g in self.opt.param_groups:
                            g["lr"] = self.lr
                    stats["kl"] += kl.item()

                a = flat["advantages"][idx]
                ratio = torch.exp(logp - flat["logp"][idx])
                policy_loss = -torch.min(ratio * a, ratio.clamp(1 - cfg.clip, 1 + cfg.clip) * a).mean()

                v = m.value(flat["critic"][idx])
                v_old, ret = flat["values"][idx], flat["returns"][idx]
                v_clipped = v_old + (v - v_old).clamp(-cfg.clip, cfg.clip)
                value_loss = torch.max((v - ret).square(), (v_clipped - ret).square()).mean()

                loss = policy_loss + cfg.value_coef * value_loss - cfg.entropy_coef * entropy
                if self.iteration < cfg.critic_iterations:
                    loss = value_loss
                self.opt.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(m.parameters(), cfg.max_grad_norm)
                self.opt.step()

                stats["policy_loss"] += policy_loss.item()
                stats["value_loss"] += value_loss.item()
                stats["entropy"] += entropy.item()
                updates += 1
        out = {k: v / updates for k, v in stats.items()}
        out["lr"] = self.lr
        out["action_std"] = self.model.log_std.exp().mean().item()
        return out

    # ---------------------------------------------------------------------------------------------

    def learn(self, iterations: int) -> None:
        log_path = os.path.join(self.log_dir, "progress.jsonl") if self.log_dir else None
        end = self.iteration + iterations
        samples = self.cfg.steps_per_env * self.num_envs
        while self.iteration < end:
            t0 = time.time()
            env_logs = self.collect()
            t1 = time.time()
            stats = self.update()
            t2 = time.time()
            self.iteration += 1

            row = {
                "iteration": self.iteration,
                "mean_return": _mean(self.finished_returns),
                "mean_episode_s": _mean(self.finished_lengths) * self.env.unwrapped.step_dt,
                "fps": samples / (t2 - t0),
                "collect_s": t1 - t0,
                "update_s": t2 - t1,
                **stats,
                **env_logs,
            }
            self._log(row, log_path)
            if self.iteration % self.cfg.save_every == 0 or self.iteration == end:
                self.save(os.path.join(self.log_dir, f"model_{self.iteration}.pt"))

    def _log(self, row: dict, log_path: str | None) -> None:
        print(
            f"it {row['iteration']:5d} | return {row['mean_return']:8.3f} | episode {row['mean_episode_s']:5.1f} s"
            f" | fps {row['fps']:8.0f} | lr {row['lr']:.1e} | std {row['action_std']:.3f}"
            f" | v_loss {row['value_loss']:.4f}"
        )
        if self.writer:
            for k, v in row.items():
                if k != "iteration":
                    self.writer.add_scalar(k if "/" in k else f"Train/{k}", v, row["iteration"])
        if log_path:  # one JSON object per line: pandas.read_json(path, lines=True)
            with open(log_path, "a") as f:
                f.write(json.dumps(row) + "\n")

    def save(self, path: str) -> None:
        torch.save(
            {
                "model": self.model.state_dict(),
                "optimizer": self.opt.state_dict(),
                "iteration": self.iteration,
                "lr": self.lr,
                "ppo": asdict(self.cfg),
                "dims": {"obs": self.obs_dim, "critic": self.critic_dim, "act": self.act_dim},
                "spec": self.spec,
            },
            path,
        )
        print(f"[saved] {path}")

    def load(self, path: str, with_optimizer: bool = True) -> None:
        ckpt = torch.load(path, map_location=self.device, weights_only=False)
        self.model.load_state_dict(ckpt["model"])
        if with_optimizer:
            self.opt.load_state_dict(ckpt["optimizer"])
            self.lr = ckpt.get("lr", self.lr)
            self.iteration = ckpt.get("iteration", 0)
        print(f"[loaded] {path} (iteration {ckpt.get('iteration')})")


def _mean(values) -> float:
    return sum(values) / len(values) if values else 0.0


# ==================================================================================================
# Spec for the robot runtime (written into every checkpoint and next to the ONNX file)
# ==================================================================================================


COMMAND_MEANING = {
    "Microquack-Sit-v0": "(1, 0, 0) sit, (0, 0, 0) stand; nothing in between",
    "Microquack-GetUp-v0": "(progress 0..1 on the recovery clock, side: 0 undecided, -1 front, +1 back, 0); see clock",
}


def command_meaning(task: str) -> str:
    """What the three command values in the observation are, for the robot runtime."""
    return COMMAND_MEANING.get(task, "desired vx [m/s], vy [m/s], yaw rate [rad/s]")


def policy_spec(env_cfg, task: str) -> dict:
    """Everything the robot needs to build the observation and turn the output into servo targets."""
    from microquack_env import motors
    from microquack_env.env_cfg import POLICY_OBS_TERMS

    clock = {"clock": motors.recovery_clock()} if task == "Microquack-GetUp-v0" else {}
    spec = {
        **clock,
        "task": task,
        "control_hz": 1.0 / (env_cfg.sim.dt * env_cfg.decimation),
        "joint_names": motors.JOINT_NAMES,
        "default_joint_pos": [motors.DEFAULT_JOINT_POS[n] for n in motors.JOINT_NAMES],
        "action_scale": env_cfg.action_scale,
        "action_clip": env_cfg.action_clip,
        "target_rate_limit_rad_s": env_cfg.target_rate_limit,
        "obs_terms": [[name, size] for name, size in POLICY_OBS_TERMS],
        "obs_scales": {"gyro": env_cfg.obs_scales.gyro, "joint_vel": env_cfg.obs_scales.joint_vel},
        "how_to_build_obs": {
            "gyro": "BNO055 gyro [rad/s] in the imu site frame (x forward, y left, z up), times obs_scales.gyro",
            "gravity": "unit vector of gravity in that frame: -accel/|accel| at rest, (0, 0, -1) upright",
            "command": command_meaning(task),
            "joint_pos": "servo position minus default_joint_pos [rad], joint_names order",
            "joint_vel": "servo velocity [rad/s] times obs_scales.joint_vel",
            "last_action": "previous network output after clipping to +-action_clip",
        },
        "how_to_apply_action": (
            "a = clip(output, -action_clip, action_clip); target = default_joint_pos + action_scale * a; "
            "clip target to the joint limits; limit |target - previous_target| to target_rate_limit_rad_s / control_hz"
        ),
    }
    if task == motors.WALK10D_TASK:
        spec.update(motors.walk10d_spec())
        spec["how_to_build_obs"].update(
            last_action="10 clipped previous outputs in action_joint_names order",
            head_target="4 requested offsets from home [rad] in head_joint_names order, before rate limiting",
        )
        spec["how_to_apply_action"] = (
            "Legs in action_joint_names order: home + action_scale * clipped output. "
            "Head in head_joint_names order: home + head_target, limited to head_rate_limit_rad_s. "
            "Clamp all 14 targets to soft joint limits and limit changes to target_rate_limit_rad_s / control_hz."
        )
    return spec


# ==================================================================================================
# Modes
# ==================================================================================================


def _run_dir(task: str) -> str:
    return os.path.join(POLICY_DIR, "runs", f"{task}_{time.strftime('%Y-%m-%d_%H-%M-%S')}")


def train(args, launcher) -> None:
    import microquack_env
    from microquack_env import launch, motors

    resume = os.path.abspath(args.resume) if args.resume else None
    if resume or args.init:
        # Validate before writing policy_spec.json in an existing run. Both actors take 51 inputs.
        checkpoint = torch.load(resume or args.init, map_location="cpu", weights_only=False)
        stored = checkpoint.get("spec", {})
        if (args.task == motors.WALK10D_TASK or stored.get("task") == motors.WALK10D_TASK
                or checkpoint["dims"]["act"] == 10):
            if (args.task != motors.WALK10D_TASK or checkpoint["dims"]["act"] != 10
                    or any(stored.get(k) != v for k, v in motors.walk10d_spec().items())):
                raise ValueError("Walk10D requires --task Microquack-Walk10D-v0 and a matching 10D checkpoint")
        del checkpoint
    run_dir = os.path.dirname(resume) if resume else _run_dir(args.task)
    os.makedirs(run_dir, exist_ok=True)
    env_cfg = microquack_env.load_env_cfg(args.task)
    if args.video and args.video_interval == 0:
        args.video_interval = PPOConfig.steps_per_env * 250  # a clip every 250 iterations
    launch.prepare(env_cfg, args, run_dir, video_prefix="train")
    torch.manual_seed(args.seed)

    with launcher.launch_simulation(env_cfg, args):
        import gymnasium as gym

        env = gym.make(args.task, cfg=env_cfg)
        ppo = PPO(env, PPOConfig(**TASK_PPO.get(args.task, {})), env.unwrapped.device, log_dir=run_dir)
        ppo.spec = policy_spec(env_cfg, args.task)
        with open(os.path.join(run_dir, "policy_spec.json"), "w") as f:
            json.dump(ppo.spec, f, indent=2)
        if resume:
            ppo.load(resume)
        elif args.init:
            ppo.load(os.path.abspath(args.init), with_optimizer=False)  # weights + normalizer, iteration 0
        if resume:  # tasks that get harder with time go on where they were
            env.unwrapped.common_step_counter = (ppo.cfg.imitation_iterations + ppo.iteration) * ppo.cfg.steps_per_env
        print(f"[train] {args.task}, {ppo.num_envs} envs, run dir {run_dir}")
        if ppo.cfg.imitation_iterations and not resume and not args.init:
            ppo.imitate(ppo.cfg.imitation_iterations)
        try:
            ppo.learn(args.iterations)
        except KeyboardInterrupt:
            ppo.save(os.path.join(run_dir, f"model_{ppo.iteration}.pt"))
        env.close()
        sys.exit(0)  # closing Kit ends the process; leave from inside the block


def play(args, launcher) -> None:
    import microquack_env
    from microquack_env import launch

    checkpoint = os.path.abspath(args.play)
    run_dir = os.path.dirname(checkpoint)
    ckpt = torch.load(checkpoint, map_location="cpu", weights_only=False)
    task = ckpt.get("spec", {}).get("task", args.task)
    args.task = task
    env_cfg = microquack_env.load_env_cfg(task)
    env_cfg.events.push = None
    env_cfg.reset_random_yaw = False
    if args.command is not None:
        vx, vy, wz = args.command
        env_cfg.commands.lin_vel_x, env_cfg.commands.lin_vel_y, env_cfg.commands.ang_vel_z = (vx, vx), (vy, vy), (wz, wz)
        env_cfg.commands.standing_fraction = 0.0
    stem = os.path.splitext(os.path.basename(checkpoint))[0]
    launch.prepare(env_cfg, args, run_dir, video_prefix=f"play_{stem}")

    with launcher.launch_simulation(env_cfg, args):
        import gymnasium as gym

        env = gym.make(task, cfg=env_cfg)
        dims = ckpt["dims"]
        model = ActorCritic(dims["obs"], dims["critic"], dims["act"], PPOConfig(**_tuples(ckpt["ppo"])))
        model.load_state_dict(ckpt["model"])
        model.to(env.unwrapped.device).eval()
        obs, _ = env.reset()
        steps = args.video_length if args.video else args.play_steps
        falls = 0
        with torch.no_grad():
            for _ in range(steps):
                obs, _, terminated, _, _ = env.step(model.act_inference(obs["policy"]))
                falls += int(terminated.sum().item())
        print(f"[play] {steps} steps, {falls} falls across {env.unwrapped.num_envs} envs")
        env.close()
        if args.video:
            print(f"[play] videos in {os.path.join(run_dir, 'videos')}")
        sys.exit(0)


def _tuples(d: dict) -> dict:
    return {k: tuple(v) if isinstance(v, list) else v for k, v in d.items()}


def export(checkpoint: str, out_dir: str | None = None) -> str:
    """Write policy.onnx (normalizer + actor, deterministic), policy.pt (TorchScript) and policy_spec.json."""
    ckpt = torch.load(checkpoint, map_location="cpu", weights_only=False)
    dims = ckpt["dims"]
    model = ActorCritic(dims["obs"], dims["critic"], dims["act"], PPOConfig(**_tuples(ckpt["ppo"])))
    model.load_state_dict(ckpt["model"])
    model.eval()

    class Deployed(nn.Module):
        def __init__(self, m: ActorCritic):
            super().__init__()
            self.norm, self.actor = m.actor_norm, m.actor

        def forward(self, obs: torch.Tensor) -> torch.Tensor:
            return self.actor(self.norm(obs))

    policy = Deployed(model).eval()
    out_dir = out_dir or os.path.dirname(os.path.abspath(checkpoint))
    stem = os.path.splitext(os.path.basename(checkpoint))[0]
    onnx_path = os.path.join(out_dir, f"{stem}.onnx")
    example = torch.zeros(1, dims["obs"])
    kwargs = dict(
        input_names=["obs"], output_names=["action"], opset_version=17,
        dynamic_axes={"obs": {0: "batch"}, "action": {0: "batch"}},
    )  # fmt: skip
    try:
        torch.onnx.export(policy, (example,), onnx_path, dynamo=False, **kwargs)
    except TypeError:  # torch < 2.5 has no dynamo argument
        torch.onnx.export(policy, (example,), onnx_path, **kwargs)
    except Exception as legacy_error:  # a torch without the TorchScript exporter: try the dynamo one
        print(f"[export] legacy ONNX exporter failed ({legacy_error}); trying dynamo=True")
        torch.onnx.export(policy, (example,), onnx_path, dynamo=True, **kwargs)
    torch.jit.trace(policy, example).save(os.path.join(out_dir, f"{stem}_jit.pt"))
    spec = dict(ckpt.get("spec", {}))
    if "how_to_build_obs" in spec:
        spec["how_to_build_obs"] = dict(spec["how_to_build_obs"], command=command_meaning(spec["task"]))
    spec = dict(spec, onnx=os.path.basename(onnx_path), obs_dim=dims["obs"], action_dim=dims["act"])
    with open(os.path.join(out_dir, f"{stem}_spec.json"), "w") as f:
        json.dump(spec, f, indent=2)

    try:  # check the ONNX file against torch when onnxruntime is around
        import numpy as np
        import onnxruntime as ort

        x = torch.randn(8, dims["obs"])
        ref = policy(x).detach().numpy()
        got = ort.InferenceSession(onnx_path).run(None, {"obs": x.numpy()})[0]
        print(f"[export] onnxruntime matches torch: max error {np.abs(ref - got).max():.2e}")
    except ImportError:
        pass
    print(f"[export] {onnx_path}")
    return onnx_path


# ==================================================================================================
# CLI
# ==================================================================================================


def main() -> None:
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--export", metavar="CHECKPOINT")
    known, _ = pre.parse_known_args()
    if known.export:  # no Isaac Lab needed
        export(known.export)
        return

    from isaaclab import app as launcher  # Isaac Lab's launcher; the simulator starts later
    from microquack_env import launch

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    launch.add_args(parser, default_envs=None)
    parser.add_argument("--iterations", type=int, default=1500)
    parser.add_argument("--resume", metavar="CHECKPOINT", help="continue training from a checkpoint")
    parser.add_argument("--init", metavar="CHECKPOINT", help="start a new run from a checkpoint's weights")
    parser.add_argument("--play", metavar="CHECKPOINT", help="run a trained policy instead of training")
    parser.add_argument("--play_steps", type=int, default=500, help="steps to run in --play without --video")
    parser.add_argument("--command", type=float, nargs=3, metavar=("VX", "VY", "WZ"), help="fixed command in --play")
    parser.add_argument("--export", metavar="CHECKPOINT", help="write ONNX + spec next to the checkpoint and exit")
    launcher.add_launcher_args(parser)
    args = parser.parse_args()
    if args.num_envs is None:
        args.num_envs = 4 if args.play else 4096

    if args.play:
        play(args, launcher)
    else:
        train(args, launcher)


if __name__ == "__main__":
    main()
