"""Sitting down and getting up from a fall (Isaac Lab 3.0, direct workflow).

Both tasks reuse the walking environment's actions, observations, randomization and reset bookkeeping, and
replace the command, the start poses, the rewards and the terminations. The observation layout is the same
51 values; the three command values mean something else:

* ``MicroquackSitEnv``: (1, 0, 0) sit, (0, 0, 0) stand.
* ``MicroquackGetUpEnv``: (progress, side, 0) from a clock, see ``motors.recovery_clock``.
"""

from __future__ import annotations

import math

import torch

import isaaclab.utils.math as math_utils

from . import motors
from .env import MicroquackEnv
from .env_cfg import MicroquackGetUpEnvCfg, MicroquackSitEnvCfg


class _PostureEnv(MicroquackEnv):
    """Quantities both posture tasks reward."""

    reward_names: tuple[str, ...] = ()

    def __init__(self, cfg, render_mode: str | None = None, **kwargs):
        super().__init__(cfg, render_mode, **kwargs)
        self._reward_names = list(self.reward_names)
        self._episode_sums = {k: torch.zeros(self.num_envs, device=self.device) for k in self._reward_names}
        progress, heights, poses = motors.sit_path()
        self._path_s = torch.tensor(progress, device=self.device)
        self._path_z = torch.tensor(heights, device=self.device)
        self._path_q = torch.tensor(poses, device=self.device)

    def _on_path(self, progress: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """Trunk height and joint positions between standing (progress 0) and sitting (1)."""
        k = torch.searchsorted(self._path_s, progress.contiguous(), right=True).clamp(1, len(self._path_s) - 1)
        f = (progress - self._path_s[k - 1]) / (self._path_s[k] - self._path_s[k - 1])
        z = torch.lerp(self._path_z[k - 1], self._path_z[k], f)
        return z, torch.lerp(self._path_q[k - 1], self._path_q[k], f.unsqueeze(1))

    def _start_on_path(self, ids: torch.Tensor, progress: torch.Tensor):
        """Put robots somewhere between standing and sitting, with joint noise and a random heading."""
        if len(ids) == 0:
            return
        data = self._robot.data
        z, q = self._on_path(progress)
        q = q + self.cfg.reset_joint_noise * (2.0 * torch.rand_like(q) - 1.0)
        q = torch.clamp(q, self._q_lo[ids], self._q_hi[ids])
        joint_pos = data.default_joint_pos.torch[ids].clone()
        joint_pos[:, self._motor_ids] = q
        self._targets[ids] = q
        root_pose = data.default_root_pose.torch[ids].clone()
        root_pose[:, :3] += self._terrain.env_origins[ids]
        root_pose[:, 2] += z + 0.004 - data.default_root_pose.torch[ids, 2]
        if self.cfg.reset_random_yaw:
            root_pose[:, 3:7] = math_utils.quat_mul(self._random_yaw(len(ids)), root_pose[:, 3:7])
        zero = torch.zeros_like(joint_pos)
        self._write_state(ids, root_pose, data.default_root_vel.torch[ids].clone(), joint_pos, zero)

    def _sensor_id(self, name: str) -> int:
        return self._contact.find_sensors([motors.name_regex(name)])[0][0]

    def _sensor_ids(self, names) -> list[int]:
        return [self._sensor_id(n) for n in names]

    def _peak_force(self, ids: list[int]) -> torch.Tensor:
        """Largest contact force on each body over the last policy step [N]."""
        forces = self._contact.data.net_normal_forces_w_history.torch[:, :, ids]
        return torch.max(torch.linalg.norm(forces, dim=-1), dim=1)[0]

    def _sole_terms(self) -> tuple[torch.Tensor, torch.Tensor]:
        """(tilt of the soles on the ground, speed of the feet on the ground), summed over both feet."""
        data = self._robot.data
        down = self._foot_contact().float()
        sole = math_utils.quat_apply(data.body_quat_w.torch[:, self._feet_body_ids], self._sole_normals)
        tilt = torch.sum(torch.linalg.norm(sole[..., :2], dim=-1) * down, dim=1)
        speed = torch.linalg.norm(data.body_lin_vel_w.torch[:, self._feet_body_ids, :2], dim=-1)
        return tilt, torch.sum(speed * down, dim=1)

    def _effort_terms(self, q: torch.Tensor) -> dict[str, torch.Tensor]:
        w = self.cfg.rewards
        data = self._robot.data
        over = (self._q_lo - q).clamp(min=0.0) + (q - self._q_hi).clamp(min=0.0)
        self._torque_sq = torch.sum(torch.square(self._robot.actuators.applied_effort.torch), dim=1)
        return {
            "joint_torque": self._torque_sq * w.joint_torque,
            "joint_acc": torch.sum(torch.square(data.joint_acc.torch), dim=1) * w.joint_acc,
            "action_rate": torch.sum(torch.square(self._actions - self._prev_actions), dim=1) * w.action_rate,
            "joint_limits": torch.sum(over, dim=1) * w.joint_limits,
        }


class MicroquackSitEnv(_PostureEnv):
    cfg: MicroquackSitEnvCfg
    reward_names = (
        "track_height", "track_pose", "flat_orientation", "lin_vel_xy", "ang_vel", "fast_descent", "hard_landing",
        "feet_slide", "feet_flat", "joint_torque", "seated_torque", "joint_acc", "holding_still", "action_rate",
        "joint_limits", "undesired_contacts", "termination",
    )  # fmt: skip

    def __init__(self, cfg: MicroquackSitEnvCfg, render_mode: str | None = None, **kwargs):
        super().__init__(cfg, render_mode, **kwargs)
        self._progress = torch.zeros(self.num_envs, device=self.device)  # 0 standing, 1 sitting; the reference
        self._seat_ids = self._sensor_ids(motors.SEAT_BODIES)
        allowed = set(self._seat_ids) | set(self._feet_sensor_ids)
        self._never_ids = [i for i in range(len(self._contact.body_names)) if i not in allowed]
        self._full_rewards = {name: getattr(cfg.rewards, name) for name in cfg.gentle_rewards}
        push = self.event_manager.get_term_cfg("push") if cfg.events.push is not None else None
        self._full_push = (push.interval_range_s, push.params) if push else None
        self._set_gentle(cfg.gentle_steps > 0)

    def _set_gentle(self, gentle: bool):
        """Switch between the easy first part of training and the full pushes and penalties."""
        cfg = self.cfg
        self._gentle = gentle
        for name, full in self._full_rewards.items():
            setattr(cfg.rewards, name, cfg.gentle_rewards[name] if gentle else full)
        if self._full_push:
            push = self.event_manager.get_term_cfg("push")
            push.interval_range_s, push.params = self._full_push
            if gentle:
                v = (-cfg.gentle_push_speed, cfg.gentle_push_speed)
                push.interval_range_s, push.params = cfg.gentle_push_interval_s, {"velocity_range": {"x": v, "y": v}}
            self.event_manager.set_term_cfg("push", push)

    def _resample_commands(self, env_ids: torch.Tensor):
        """Flip between sitting and standing; a reset picks one at random."""
        n = len(env_ids)
        self._commands[env_ids, 0] = 1.0 - self._commands[env_ids, 0]
        t0, t1 = self.cfg.commands.resample_time_s
        self._cmd_time_left[env_ids] = t0 + (t1 - t0) * torch.rand(n, device=self.device)

    def _pre_physics_step(self, actions: torch.Tensor):
        super()._pre_physics_step(actions)
        if self._gentle and self.common_step_counter >= self.cfg.gentle_steps:
            self._set_gentle(False)
            print("[microquack] full pushes and smoothness penalties from here on", flush=True)
        step = self.step_dt / self.cfg.sit_time_s
        self._progress += (self._commands[:, 0] - self._progress).clamp(-step, step)

    def expert_actions(self) -> torch.Tensor:
        """Actions that replay the sit path one step ahead, with no feedback. The trainer starts by copying them."""
        step = self.step_dt / self.cfg.sit_time_s
        ahead = self._progress + (self._commands[:, 0] - self._progress).clamp(-step, step)
        _, q = self._on_path(ahead)
        return (q - self._default_q) / self.cfg.action_scale

    def _get_observations(self) -> dict:
        obs = super()._get_observations()
        obs["critic"] = torch.cat([obs["critic"], self._progress.unsqueeze(1)], dim=-1)
        return obs

    def _get_rewards(self) -> torch.Tensor:
        w = self.cfg.rewards
        data = self._robot.data
        v, omega = data.root_lin_vel_b.torch, data.root_ang_vel_b.torch
        vz = data.root_lin_vel_w.torch[:, 2]
        q, dq = self._motor_state()
        holding = (self._progress == self._commands[:, 0]).float()
        z_ref, q_ref = self._on_path(self._progress)
        tilt, slide = self._sole_terms()
        effort = self._effort_terms(q)
        seat = self._peak_force(self._seat_ids)
        standing = (self._progress < 0.5).float()
        seated = (self._progress > 0.99).float()
        touching = self.cfg.contact_force_threshold
        undesired = (self._peak_force(self._never_ids) > touching).float().sum(1)
        undesired += (seat > touching).float().sum(1) * standing

        terms = {
            "track_height": torch.exp(-torch.square(self._trunk_height() - z_ref) / w.height_sigma) * w.track_height,
            "track_pose": torch.exp(-torch.sum(torch.square(q - q_ref), dim=1) / w.pose_sigma) * w.track_pose,
            "flat_orientation": torch.sum(torch.square(data.projected_gravity_b.torch[:, :2]), dim=1)
            * w.flat_orientation,
            "lin_vel_xy": torch.sum(torch.square(v[:, :2]), dim=1) * w.lin_vel_xy,
            "ang_vel": torch.sum(torch.square(omega), dim=1) * w.ang_vel,
            "fast_descent": torch.square((vz.abs() - w.fast_descent_limit).clamp(min=0.0)) * w.fast_descent,
            "hard_landing": (seat / w.hard_landing_limit - 1.0).clamp(0.0, 5.0).sum(1) * w.hard_landing,
            "feet_slide": slide * w.feet_slide,
            "feet_flat": tilt * w.feet_flat,
            "holding_still": torch.sum(torch.square(dq), dim=1).clamp(max=50.0) * holding * w.holding_still,
            "seated_torque": self._torque_sq * seated * w.seated_torque,
            "undesired_contacts": undesired * w.undesired_contacts,
            "termination": self.reset_terminated.float() * w.termination,
            **effort,
        }
        return self._sum_rewards(terms)

    def _reset_pose(self, env_ids: torch.Tensor):
        """Start standing or already seated, whichever it is, with the command drawn independently."""
        super()._reset_pose(env_ids)
        n = len(env_ids)
        self._commands[env_ids, 0] = (torch.rand(n, device=self.device) < 0.5).float()
        seated = torch.rand(n, device=self.device) < self.cfg.start_seated_fraction
        self._progress[env_ids] = seated.float()
        self._start_on_path(env_ids[seated], self._progress[env_ids[seated]])


class MicroquackGetUpEnv(_PostureEnv):
    cfg: MicroquackGetUpEnvCfg
    reward_names = (
        "upright", "upright_sharp", "height", "standing", "standing_pose", "standing_motion", "holding_still",
        "feet_flat", "ang_vel", "fell_again", "head_support", "head_impact", "joint_torque", "joint_vel", "joint_acc", "action_rate", "joint_limits",
    )  # fmt: skip

    def __init__(self, cfg: MicroquackGetUpEnvCfg, render_mode: str | None = None, **kwargs):
        super().__init__(cfg, render_mode, **kwargs)
        self._head_ids = self._sensor_ids(["neck_pitch", "head_pitch", "head_yaw", "head_roll"])
        self._standing = torch.zeros(self.num_envs, dtype=torch.bool, device=self.device)
        self._has_stood = torch.zeros(self.num_envs, dtype=torch.bool, device=self.device)  # since the last fall
        self._time_to_stand = torch.full((self.num_envs,), float("nan"), device=self.device)
        self._started_fallen = torch.zeros(self.num_envs, dtype=torch.bool, device=self.device)
        # the scripted recovery the trainer starts from: one timeline per robot, on the front (0) or back (1) path
        paths = [motors.recovery_path(side) for side in ("front", "back")]
        self._script_times = torch.tensor([times for times, _ in paths], device=self.device)
        self._script_poses = torch.tensor([poses for _, poses in paths], device=self.device)
        self._script_end = self._script_times[:, -1]
        self._clock = motors.recovery_clock()
        self._script_t = torch.zeros(self.num_envs, device=self.device)
        self._script_side = torch.zeros(self.num_envs, dtype=torch.long, device=self.device)
        self._fallen = self._make_fallen_states()

    def _script_pose(self, t: torch.Tensor) -> torch.Tensor:
        times, poses = self._script_times[self._script_side], self._script_poses[self._script_side]
        k = torch.searchsorted(times, t.unsqueeze(1), right=True).clamp(1, times.shape[1] - 1)
        t0, t1 = times.gather(1, k - 1), times.gather(1, k)
        f = ((t.unsqueeze(1) - t0) / (t1 - t0)).clamp(0.0, 1.0)
        rows = torch.arange(len(t), device=self.device)
        return torch.lerp(poses[rows, k[:, 0] - 1], poses[rows, k[:, 0]], f)

    def expert_actions(self) -> torch.Tensor:
        """The scripted recovery (motors.recovery_path), one step ahead. The trainer starts by copying it."""
        return (self._script_pose(self._script_t + self.step_dt) - self._default_q) / self.cfg.action_scale

    def _pre_physics_step(self, actions: torch.Tensor):
        super()._pre_physics_step(actions)
        self._advance_script()

    def _get_observations(self) -> dict:
        side = (2.0 * self._script_side - 1.0) * (self._script_t >= self._clock["choose_side_at_s"])
        self._commands[:, 0] = (self._script_t / self._script_end[self._script_side]).clamp(max=1.0)
        self._commands[:, 1] = side
        return super()._get_observations()

    def _make_fallen_states(self) -> dict[str, torch.Tensor]:
        """Drop the robots at random angles and keep the poses they come to rest in.

        Half of them hold a random pose, as after a fall with the servos tracking something odd; half hold a pose
        near standing, as after a trip.
        """
        n, origins = self.num_envs, self._terrain.env_origins
        steps = int(self.cfg.fall_settle_s / self.physics_dt)
        all_ids = torch.arange(n, device=self.device)
        rounds = min(32, -(-self.cfg.fallen_states // n))
        kept: dict[str, list[torch.Tensor]] = {"pos": [], "quat": [], "q": [], "target": []}
        self._script_states: list[dict[str, torch.Tensor]] = []
        data = self._robot.data
        for _ in range(rounds):
            anywhere = self._q_lo + (self._q_hi - self._q_lo) * torch.rand_like(self._q_lo)
            near = self._default_q + 0.3 * (2.0 * torch.rand_like(self._q_lo) - 1.0)
            target = torch.where(torch.rand(n, 1, device=self.device) < 0.5, anywhere, near)
            target = torch.clamp(target, self._q_lo, self._q_hi)
            joint_pos = data.default_joint_pos.torch.clone()
            joint_pos[:, self._motor_ids] = target
            root_pose = data.default_root_pose.torch.clone()
            root_pose[:, :3] += origins
            root_pose[:, 2] = origins[:, 2] + 0.32  # clear of the floor at any angle
            root_pose[:, 3:7] = math_utils.random_orientation(n, device=self.device)
            zero = torch.zeros_like(joint_pos)
            self._write_state(all_ids, root_pose, torch.zeros_like(data.default_root_vel.torch), joint_pos, zero)
            for _ in range(steps):
                self._robot.set_joint_position_target_index(target=target, joint_ids=self._motor_ids_list)
                self.scene.write_data_to_sim()
                self.sim.step(render=False)
                self.scene.update(dt=self.physics_dt)
            pose = data.root_pose_w.torch
            still = (data.root_lin_vel_w.torch.norm(dim=1) < 0.05) & (data.root_ang_vel_w.torch.norm(dim=1) < 0.3)
            height = pose[:, 2] - origins[:, 2]
            good = still & torch.isfinite(pose).all(1) & (height > 0.0) & (height < 0.3)
            kept["pos"].append((pose[:, :3] - origins)[good].clone())
            kept["quat"].append(pose[good, 3:7].clone())
            kept["q"].append(data.joint_pos.torch[good].clone())
            kept["target"].append(target[good].clone())
            if len(self._script_states) < 2:
                self._record_script(target, good)
        self._script_bank = {k: torch.cat([s[k] for s in self._script_states]) for k in self._script_states[0]}
        bank = {k: torch.cat(v) for k, v in kept.items()}
        bank["pos"][:, :2] = 0.0
        up = -math_utils.quat_apply_inverse(
            bank["quat"], torch.tensor([0.0, 0.0, -1.0], device=self.device).expand(len(bank["quat"]), 3)
        )[:, 2]
        print(
            f"[microquack] {len(up)} fallen poses: {(up > 0.5).float().mean():.0%} within 60 deg of upright, "
            f"{(up.abs() <= 0.5).float().mean():.0%} on a side, front or back, {(up < -0.5).float().mean():.0%} upside down"
        )
        if len(up) == 0:
            raise RuntimeError("no robot came to rest while making the fallen poses")
        return bank

    def _record_script(self, target: torch.Tensor, usable: torch.Tensor):
        """Play the scripted recovery from the fallen poses and keep moments from the runs that end standing."""
        data, origins = self._robot.data, self._terrain.env_origins
        self._script_t[:] = 0.0
        step, moments = self.cfg.target_rate_limit * self.step_dt, []
        for i in range(int((self._script_end.max().item() + 1.5) / self.step_dt)):
            if i % 5 == 0:
                moments.append({
                    "pos": data.root_pos_w.torch - origins, "quat": data.root_pose_w.torch[:, 3:7].clone(),
                    "vel": data.root_vel_w.torch.clone(), "q": data.joint_pos.torch.clone(),
                    "dq": data.joint_vel.torch.clone(), "target": target.clone(), "t": self._script_t.clone(),
                    "side": self._script_side.clone(),
                })  # fmt: skip
            goal = self._script_pose(self._script_t + self.step_dt)
            target = torch.clamp(goal, target - step, target + step).clamp(self._q_lo, self._q_hi)
            self._advance_script()
            for _ in range(self.cfg.decimation):
                self._robot.set_joint_position_target_index(target=target, joint_ids=self._motor_ids_list)
                self.scene.write_data_to_sim()
                self.sim.step(render=False)
                self.scene.update(dt=self.physics_dt)
        up = -data.projected_gravity_b.torch[:, 2]
        stood = usable & (up > self.cfg.standing_tilt_cos) & (self._trunk_height() > self.cfg.standing_height)
        rate = stood.sum().item() / max(1, usable.sum().item())
        print(f"[microquack] the scripted recovery works from {rate:.0%} of the fallen poses", flush=True)
        if stood.any():
            self._script_states.append({k: torch.cat([m[k][stood] for m in moments]) for k in moments[0]})

    def _advance_script(self):
        """Move each robot's clock on by one policy step (motors.recovery_clock).

        It picks the side once the robot lies still in the home pose, and starts over when it has run out and the
        robot is still tilted.
        """
        gravity, before, at = self._robot.data.projected_gravity_b.torch, self._script_t, self._clock["choose_side_at_s"]
        self._script_t = before + self.step_dt
        choose = (before < at) & (self._script_t >= at)
        on_back = gravity[:, 0] < 0.0  # up points out of the chest
        self._script_side = torch.where(choose, on_back.long(), self._script_side)
        over = self._script_t > self._script_end[self._script_side] + self._clock["restart_after_s"]
        tilted = -gravity[:, 2] < math.cos(math.radians(self._clock["restart_tilt_deg"]))
        self._script_t = torch.where(over & tilted, 0.0, self._script_t)

    def _resample_commands(self, env_ids: torch.Tensor):
        self._commands[env_ids] = 0.0
        self._cmd_time_left[env_ids] = 1e9

    def _get_rewards(self) -> torch.Tensor:
        w = self.cfg.rewards
        data = self._robot.data
        gravity = data.projected_gravity_b.torch
        up = -gravity[:, 2]  # cosine of the trunk's tilt
        q, dq = self._motor_state()
        height = self._trunk_height()
        tilt, _ = self._sole_terms()
        # Counted from the seated height and squared in the tilt, so being propped up halfway earns little.
        rise = ((height - self._path_z[-1]) / (motors.HOME_TRUNK_HEIGHT - self._path_z[-1])).clamp(0.0, 1.0)
        rise = rise * up.clamp(min=0.0).square()

        others = (self._peak_force(self._undesired_sensor_ids) > self.cfg.contact_force_threshold).any(dim=1)
        both_feet = self._foot_contact().all(dim=1)
        at_home = (q - self._default_q).abs().amax(dim=1) < self.cfg.standing_joint_tolerance
        self._standing = (up > self.cfg.standing_tilt_cos) & (height > self.cfg.standing_height) & ~others & both_feet
        self._standing &= at_home
        self._has_stood |= self._standing
        fell_again = self._has_stood & (up < 0.64)  # 50 degrees
        self._has_stood &= ~fell_again
        near = ((up - 0.8) / 0.15).clamp(0.0, 1.0) * ((height - 0.10) / 0.05).clamp(0.0, 1.0)
        now = self.episode_length_buf * self.step_dt
        first = self._standing & torch.isnan(self._time_to_stand)
        self._time_to_stand = torch.where(first, now, self._time_to_stand)

        pose = torch.exp(-torch.sum(torch.square(q - self._default_q), dim=1) / w.pose_sigma)
        motion = torch.sum(torch.square(data.root_lin_vel_b.torch[:, :2]), dim=1) * 5.0
        motion += 0.1 * torch.sum(torch.square(data.root_ang_vel_b.torch), dim=1)
        head = self._peak_force(self._head_ids)
        impact = (head - w.head_impact_limit).clamp(0.0, 100.0).sum(1)
        on_head = (head > self.cfg.contact_force_threshold).any(dim=1).float()
        # Leaning on the head is stable both front and back, and a dead end: height and tilt earn nothing there.
        free = 1.0 - on_head

        terms = {
            "upright": 0.5 * (up + 1.0) * w.upright,
            "upright_sharp": torch.exp(-4.0 * (1.0 - up)) * free * w.upright_sharp,
            "height": rise * free * w.height,
            "standing": self._standing.float() * w.standing,
            "standing_pose": pose * near * w.standing_pose,
            "standing_motion": motion.clamp(max=2.0) * near * w.standing_motion,
            "holding_still": torch.sum(torch.square(dq), dim=1).clamp(max=50.0) * near * w.holding_still,
            "feet_flat": tilt * near * w.feet_flat,
            "ang_vel": torch.sum(torch.square(data.root_ang_vel_b.torch), dim=1).clamp(max=200.0) * w.ang_vel,
            "fell_again": fell_again.float() * w.fell_again,
            "head_support": on_head * w.head_support,
            "head_impact": impact * w.head_impact,
            "joint_vel": torch.sum(torch.square(dq), dim=1) * w.joint_vel,
            **self._effort_terms(q),
        }
        return self._sum_rewards(terms)

    def _get_dones(self) -> tuple[torch.Tensor, torch.Tensor]:
        """Nothing ends an episode early: lying on the floor is where the task starts."""
        time_out = self.episode_length_buf >= self.max_episode_length - 1
        return torch.zeros_like(time_out), time_out

    def _reset_idx(self, env_ids: torch.Tensor | None):
        done = slice(None) if env_ids is None else env_ids
        fallen = self._started_fallen[done]
        stats = {}
        if fallen.any():
            times = self._time_to_stand[done][fallen]
            stats["Episode/ends_standing"] = self._standing[done][fallen].float().mean().item()
            stats["Episode/ever_stood"] = (~torch.isnan(times)).float().mean().item()
            if (~torch.isnan(times)).any():
                stats["Episode/time_to_stand_s"] = torch.nanmean(times).item()
        super()._reset_idx(env_ids)
        self.extras["log"].update(stats)

    def _reset_pose(self, env_ids: torch.Tensor):
        super()._reset_pose(env_ids)
        self._time_to_stand[env_ids] = float("nan")
        self._has_stood[env_ids] = False
        draw = torch.rand(len(env_ids), device=self.device)
        standing, on_path = self.cfg.start_standing_fraction, self.cfg.start_on_path_fraction
        part_way = env_ids[(draw >= standing) & (draw < standing + on_path)]
        progress = torch.rand(len(part_way), device=self.device)
        self._start_on_path(part_way, progress)
        # line the script up with the start: at its end when standing, on the way up when between seat and standing
        rise_s = self._script_times[0, -1] - self._script_times[0, -len(self._path_s)]
        self._script_side[env_ids] = torch.randint(2, (len(env_ids),), device=self.device)
        self._script_t[env_ids] = self._script_end[self._script_side[env_ids]]
        self._script_t[part_way] -= progress * rise_s
        on_script = standing + on_path + self.cfg.start_on_script_fraction
        mid = env_ids[(draw >= standing + on_path) & (draw < on_script)]
        if len(mid) > 0:
            bank, data = self._script_bank, self._robot.data
            pick = torch.randint(len(bank["t"]), (len(mid),), device=self.device)
            root_pose = torch.cat([bank["pos"][pick], bank["quat"][pick]], dim=1)
            root_pose[:, :2] = 0.0
            root_pose[:, :3] += self._terrain.env_origins[mid]
            self._targets[mid] = bank["target"][pick]
            self._script_t[mid], self._script_side[mid] = bank["t"][pick], bank["side"][pick]
            self._write_state(mid, root_pose, bank["vel"][pick], bank["q"][pick], bank["dq"][pick])
        fallen = draw >= on_script
        self._started_fallen[env_ids] = fallen
        ids = env_ids[fallen]
        self._script_t[ids] = 0.0
        n = len(ids)
        if n == 0:
            return
        data = self._robot.data
        pick = torch.randint(len(self._fallen["pos"]), (n,), device=self.device)
        root_pose = torch.cat([self._fallen["pos"][pick], self._fallen["quat"][pick]], dim=1)
        root_pose[:, :3] += self._terrain.env_origins[ids]
        root_pose[:, 3:7] = math_utils.quat_mul(self._random_yaw(n), root_pose[:, 3:7])
        joint_pos = self._fallen["q"][pick]
        self._targets[ids] = self._fallen["target"][pick]
        zero = torch.zeros_like(joint_pos)
        self._write_state(ids, root_pose, torch.zeros_like(data.default_root_vel.torch[ids]), joint_pos, zero)
