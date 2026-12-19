"""Microquack velocity-tracking environment (Isaac Lab 3.0, direct workflow).

One step at 50 Hz:

1. The action (14 motors or ten legs plus external head targets) becomes a position target: ``default + action_scale * a``,
   clipped to the joint limits and rate-limited to the servo's top speed.
2. Four 200 Hz physics steps track that target with the STS3215 model from robot.py.
3. Rewards, terminations and resets are computed; then observations.

Observation dict:
    "policy": noisy, robot-measurable terms (env_cfg.POLICY_OBS_TERMS)
    "critic": the same terms without noise, plus privileged state (env_cfg.PRIVILEGED_OBS_TERMS)
"""

from __future__ import annotations

import gymnasium as gym
import torch
import warp as wp

import isaaclab.utils.math as math_utils
from isaaclab.envs import DirectRLEnv
from isaaclab.utils import index_fill_

from . import motors
from .env_cfg import MicroquackWalkEnvCfg
from .head_control import HeadCommands, merge_targets


class MicroquackEnv(DirectRLEnv):
    cfg: MicroquackWalkEnvCfg

    def __init__(self, cfg: MicroquackWalkEnvCfg, render_mode: str | None = None, **kwargs):
        super().__init__(cfg, render_mode, **kwargs)

        self._robot = self.scene["robot"]
        self._contact = self.scene["contact_sensor"]
        self._terrain = self.scene["terrain"]

        # --- motor order <-> Isaac Lab joint order -------------------------------------------
        regexes = [motors.name_regex(n) for n in motors.JOINT_NAMES]
        ids, names = self._robot.find_joints(regexes, preserve_order=True)
        if len(ids) != motors.NUM_MOTORS:
            raise RuntimeError(f"expected {motors.NUM_MOTORS} motor joints, found {names} in {self._robot.joint_names}")
        self._motor_ids_list = list(ids)
        self._motor_ids = torch.tensor(ids, dtype=torch.long, device=self.device)
        self.motor_joint_names = list(names)  # as named in the USD, motor order

        data = self._robot.data
        self._default_q = data.default_joint_pos.torch[:, self._motor_ids].clone()
        limits = data.soft_joint_pos_limits.torch[:, self._motor_ids].clone()
        self._q_lo, self._q_hi = limits[..., 0], limits[..., 1]

        def motor_index(names: list[str]) -> torch.Tensor:
            return torch.tensor([motors.JOINT_NAMES.index(n) for n in names], dtype=torch.long, device=self.device)

        self._hip_idx = motor_index([n for n in motors.JOINT_NAMES if "hip_yaw" in n or "hip_roll" in n])
        self._head_idx = motor_index(motors.HEAD_JOINTS)

        # --- bodies -------------------------------------------------------------------------
        foot_regex = [motors.name_regex(n) for n in motors.FOOT_BODIES]
        self._feet_sensor_ids, _ = self._contact.find_sensors(foot_regex, preserve_order=True)
        self._feet_body_ids, _ = self._robot.find_bodies(foot_regex, preserve_order=True)
        self._sole_normals = torch.tensor(motors.SOLE_NORMALS, device=self.device).expand(self.num_envs, -1, -1)
        self._fall_sensor_ids, _ = self._contact.find_sensors(
            [motors.name_regex(n) for n in self.cfg.fall_bodies], preserve_order=True
        )
        self._undesired_sensor_ids = [
            i for i in range(len(self._contact.body_names)) if i not in set(self._feet_sensor_ids)
        ]

        # --- buffers ------------------------------------------------------------------------
        n_act = gym.spaces.flatdim(self.single_action_space)
        self._actions = torch.zeros(self.num_envs, n_act, device=self.device)
        self._prev_actions = torch.zeros_like(self._actions)
        self._targets = self._default_q.clone()
        self._commands = torch.zeros(self.num_envs, 3, device=self.device)
        self._cmd_time_left = torch.zeros(self.num_envs, device=self.device)
        self.head_commands = None
        if hasattr(cfg, "head_commands"):
            self._legs = motor_index(motors.LEG_JOINTS)
            self._leg_ids = self._motor_ids[self._legs]
            self.head_commands = HeadCommands(
                self.num_envs, self.device, [motors.HEAD_LIMITS_DEG[n] for n in motors.HEAD_JOINTS],
                motors.HEAD_JOINTS.index("head_yaw"), cfg.head_commands,
            )

        self._reward_names = [
            "track_lin_vel_xy", "track_ang_vel_z", "feet_air_time", "feet_slide", "feet_flat", "stand_still",
            "lin_vel_z", "ang_vel_xy", "flat_orientation", "trunk_height", "joint_torque", "joint_acc",
            "action_rate", "joint_limits", "hip_deviation", "head_deviation", "undesired_contacts", "termination",
        ]  # fmt: skip
        self._episode_sums = {k: torch.zeros(self.num_envs, device=self.device) for k in self._reward_names}

        # Off flat ground the env origin says nothing about the ground under the robot, so height is
        # measured from the lower foot and offset to read HOME_TRUNK_HEIGHT in the home pose.
        self._foot_to_trunk = None
        if self.cfg.height_from_feet:
            feet_z = data.body_pos_w.torch[0, self._feet_body_ids, 2]
            self._foot_to_trunk = float(data.root_pos_w.torch[0, 2] - feet_z.min())
            if not 0.05 < self._foot_to_trunk < 0.3:
                raise RuntimeError(f"foot-to-trunk height at start is {self._foot_to_trunk:.3f} m; expected ~0.15")

    def _setup_scene(self):
        """Give the ground a thin contact offset, so only the part of a foot that touches it grips."""
        super()._setup_scene()
        from pxr import Sdf, Usd, UsdPhysics

        stage = self.sim.stage
        ground = [
            prim
            for prim in Usd.PrimRange(stage.GetPrimAtPath(self.cfg.scene.terrain.prim_path), Usd.TraverseInstanceProxies())
            if prim.HasAPI(UsdPhysics.CollisionAPI)
        ]
        if not ground:
            raise RuntimeError(f"no ground collider under {self.cfg.scene.terrain.prim_path}")
        for prim in ground:
            prim.AddAppliedSchema("PhysxCollisionAPI")
            for name, value in (("contactOffset", self.cfg.ground_contact_offset), ("restOffset", 0.0)):
                prim.CreateAttribute(f"physxCollision:{name}", Sdf.ValueTypeNames.Float).Set(value)

    # ------------------------------------------------------------------------------------------
    # actions
    # ------------------------------------------------------------------------------------------

    def _pre_physics_step(self, actions: torch.Tensor):
        self._prev_actions.copy_(self._actions)
        self._actions = actions.clamp(-self.cfg.action_clip, self.cfg.action_clip)
        offsets = self.cfg.action_scale * self._actions
        if self.head_commands is None:
            target = self._default_q + offsets
        else:
            target = merge_targets(
                self._default_q, self._targets, self._legs, self._head_idx, offsets,
                self.head_commands.offset, motors.HEAD_TARGET_RATE * self.step_dt,
            )
        target = torch.clamp(target, self._q_lo, self._q_hi)
        if self.cfg.target_rate_limit:
            step = self.cfg.target_rate_limit * self.step_dt
            target = torch.clamp(target, self._targets - step, self._targets + step)
        self._targets = target

    def _apply_action(self):
        self._robot.set_joint_position_target_index(target=self._targets, joint_ids=self._motor_ids_list)

    # ------------------------------------------------------------------------------------------
    # observations
    # ------------------------------------------------------------------------------------------

    def _motor_state(self) -> tuple[torch.Tensor, torch.Tensor]:
        data = self._robot.data
        return data.joint_pos.torch[:, self._motor_ids], data.joint_vel.torch[:, self._motor_ids]

    def _trunk_height(self) -> torch.Tensor:
        data = self._robot.data
        if self._foot_to_trunk is None:
            return data.root_pos_w.torch[:, 2] - self._terrain.env_origins[:, 2]
        lowest_foot = data.body_pos_w.torch[:, self._feet_body_ids, 2].min(dim=1)[0]
        return data.root_pos_w.torch[:, 2] - lowest_foot - self._foot_to_trunk + motors.HOME_TRUNK_HEIGHT

    def _foot_contact(self) -> torch.Tensor:
        return self._contact.data.current_contact_time.torch[:, self._feet_sensor_ids] > 0.0

    def _get_observations(self) -> dict:
        self._update_commands()
        data = self._robot.data
        q, dq = self._motor_state()
        gyro = data.root_ang_vel_b.torch
        gravity = data.projected_gravity_b.torch
        s = self.cfg.obs_scales

        terms = [gyro, gravity, self._commands, q - self._default_q, dq, self._actions]
        clean = self._assemble(terms, s)

        noise = self.cfg.obs_noise
        if noise.enable:
            amp = [noise.gyro, noise.gravity, 0.0, noise.joint_pos, noise.joint_vel, 0.0]
            noisy = [t + a * (2.0 * torch.rand_like(t) - 1.0) if a else t for t, a in zip(terms, amp)]
            policy = self._assemble(noisy, s)
        else:
            policy = clean

        if self.head_commands is not None:
            # Both networks see the same requested offset that the next physics step will track.
            self.head_commands.update(self.step_dt)
            policy = torch.cat([policy, self.head_commands.offset], dim=-1)
            clean = torch.cat([clean, self.head_commands.offset], dim=-1)

        privileged = torch.cat(
            [data.root_lin_vel_b.torch, self._trunk_height().unsqueeze(1), self._foot_contact().float()], dim=-1
        )
        return {"policy": policy, "critic": torch.cat([clean, privileged], dim=-1)}

    @staticmethod
    def _assemble(terms: list[torch.Tensor], s) -> torch.Tensor:
        gyro, gravity, command, q_rel, dq, last_action = terms
        return torch.cat([gyro * s.gyro, gravity, command, q_rel, dq * s.joint_vel, last_action], dim=-1)

    # ------------------------------------------------------------------------------------------
    # commands
    # ------------------------------------------------------------------------------------------

    def _resample_commands(self, env_ids: torch.Tensor):
        c = self.cfg.commands
        n = len(env_ids)
        lo = torch.tensor([c.lin_vel_x[0], c.lin_vel_y[0], c.ang_vel_z[0]], device=self.device)
        hi = torch.tensor([c.lin_vel_x[1], c.lin_vel_y[1], c.ang_vel_z[1]], device=self.device)
        cmd = lo + (hi - lo) * torch.rand(n, 3, device=self.device)
        standing = torch.rand(n, device=self.device) < c.standing_fraction
        cmd[standing] = 0.0
        self._commands[env_ids] = cmd
        t0, t1 = c.resample_time_s
        self._cmd_time_left[env_ids] = t0 + (t1 - t0) * torch.rand(n, device=self.device)

    def _update_commands(self):
        self._cmd_time_left -= self.step_dt
        ids = (self._cmd_time_left <= 0.0).nonzero(as_tuple=False).flatten()
        if len(ids) > 0:
            self._resample_commands(ids)

    # ------------------------------------------------------------------------------------------
    # rewards
    # ------------------------------------------------------------------------------------------

    def _get_rewards(self) -> torch.Tensor:
        w = self.cfg.rewards
        data = self._robot.data
        cmd = self._commands
        v = data.root_lin_vel_b.torch
        omega = data.root_ang_vel_b.torch
        q, _ = self._motor_state()
        deviation = (q - self._default_q).abs()
        moving = (torch.linalg.norm(cmd, dim=1) > self.cfg.commands.small_command).float()

        # velocity tracking
        lin_err = torch.sum(torch.square(cmd[:, :2] - v[:, :2]), dim=1)
        ang_err = torch.square(cmd[:, 2] - omega[:, 2])

        # gait: reward time spent in single stance (one foot down), capped; biped version of feet_air_time
        air = self._contact.data.current_air_time.torch[:, self._feet_sensor_ids]
        contact_time = self._contact.data.current_contact_time.torch[:, self._feet_sensor_ids]
        in_contact = contact_time > 0.0
        mode_time = torch.where(in_contact, contact_time, air)
        single_stance = torch.sum(in_contact.int(), dim=1) == 1
        air_time = torch.min(torch.where(single_stance.unsqueeze(1), mode_time, 0.0), dim=1)[0]
        air_time = air_time.clamp(max=w.feet_air_time_threshold) * moving

        foot_speed = torch.linalg.norm(data.body_lin_vel_w.torch[:, self._feet_body_ids, :2], dim=-1)
        feet_slide = torch.sum(foot_speed * in_contact.float(), dim=1)

        sole = math_utils.quat_apply(data.body_quat_w.torch[:, self._feet_body_ids], self._sole_normals)
        feet_flat = torch.sum(torch.linalg.norm(sole[..., :2], dim=-1) * in_contact.float(), dim=1)

        # anything but a foot pressing on the floor
        forces = self._contact.data.net_normal_forces_w_history.torch[:, :, self._undesired_sensor_ids]
        undesired = torch.sum(
            torch.max(torch.linalg.norm(forces, dim=-1), dim=1)[0] > self.cfg.contact_force_threshold, dim=1
        ).float()

        out_low = (self._q_lo - q).clamp(min=0.0)
        out_high = (q - self._q_hi).clamp(min=0.0)
        stand_error = deviation
        effort = self._robot.actuators.applied_effort.torch
        acceleration = data.joint_acc.torch
        if self.head_commands is not None:
            # The actor cannot choose the head motion. Keep whole-body fall/contact checks.
            stand_error = deviation[:, self._legs]
            effort = effort[:, self._leg_ids]
            acceleration = acceleration[:, self._leg_ids]

        terms = {
            "track_lin_vel_xy": torch.exp(-lin_err / w.lin_vel_sigma) * w.track_lin_vel_xy,
            "track_ang_vel_z": torch.exp(-ang_err / w.ang_vel_sigma) * w.track_ang_vel_z,
            "feet_air_time": air_time * w.feet_air_time,
            "feet_slide": feet_slide * w.feet_slide,
            "feet_flat": feet_flat * w.feet_flat,
            "stand_still": torch.sum(stand_error, dim=1) * (1.0 - moving) * w.stand_still,
            "lin_vel_z": torch.square(v[:, 2]) * w.lin_vel_z,
            "ang_vel_xy": torch.sum(torch.square(omega[:, :2]), dim=1) * w.ang_vel_xy,
            "flat_orientation": torch.sum(torch.square(data.projected_gravity_b.torch[:, :2]), dim=1)
            * w.flat_orientation,
            "trunk_height": torch.square(self._trunk_height() - motors.HOME_TRUNK_HEIGHT) * w.trunk_height,
            "joint_torque": torch.sum(torch.square(effort), dim=1) * w.joint_torque,
            "joint_acc": torch.sum(torch.square(acceleration), dim=1) * w.joint_acc,
            "action_rate": torch.sum(torch.square(self._actions - self._prev_actions), dim=1) * w.action_rate,
            "joint_limits": torch.sum(out_low + out_high, dim=1) * w.joint_limits,
            "hip_deviation": torch.sum(deviation[:, self._hip_idx], dim=1) * w.hip_deviation,
            "head_deviation": torch.sum(deviation[:, self._head_idx], dim=1) * w.head_deviation,
            "undesired_contacts": undesired * w.undesired_contacts,
            "termination": self.reset_terminated.float() * w.termination,
        }
        return self._sum_rewards(terms)

    def _sum_rewards(self, terms: dict[str, torch.Tensor]) -> torch.Tensor:
        """Add up the weighted terms over one policy step and keep the per-episode totals for the log."""
        reward = torch.zeros(self.num_envs, device=self.device)
        for name, value in terms.items():
            value = value * self.step_dt
            reward += value
            self._episode_sums[name] += value
        return reward

    # ------------------------------------------------------------------------------------------
    # terminations and resets
    # ------------------------------------------------------------------------------------------

    def _get_dones(self) -> tuple[torch.Tensor, torch.Tensor]:
        time_out = self.episode_length_buf >= self.max_episode_length - 1
        forces = self._contact.data.net_normal_forces_w_history.torch[:, :, self._fall_sensor_ids]
        body_contact = torch.any(
            torch.max(torch.linalg.norm(forces, dim=-1), dim=1)[0] > self.cfg.contact_force_threshold, dim=1
        )
        too_low = self._trunk_height() < self.cfg.min_trunk_height
        tilted = self._robot.data.projected_gravity_b.torch[:, 2] > -self.cfg.max_tilt_cos
        self._fell_contact, self._fell_low, self._fell_tilt = body_contact, too_low, tilted
        return body_contact | too_low | tilted, time_out

    def _reset_idx(self, env_ids: torch.Tensor | None):
        if env_ids is None or len(env_ids) == self.num_envs:
            env_ids = wp.to_torch(self._robot._ALL_INDICES)
        self._robot.reset(env_ids)
        super()._reset_idx(env_ids)
        if len(env_ids) == self.num_envs:
            # spread resets out so the whole batch does not time out on the same step
            self.episode_length_buf[:] = torch.randint_like(self.episode_length_buf, high=int(self.max_episode_length))

        index_fill_(self._actions, env_ids, 0.0)
        index_fill_(self._prev_actions, env_ids, 0.0)
        if self.head_commands is not None:
            self.head_commands.reset(env_ids)
        self._resample_commands(env_ids)
        self._reset_pose(env_ids)

        # logging: mean per-second reward of each term over the finished episodes
        log = {}
        for key, total in self._episode_sums.items():
            log["Episode_Reward/" + key] = (torch.mean(total[env_ids]) / self.max_episode_length_s).item()
            index_fill_(total, env_ids, 0.0)
        if hasattr(self, "_fell_contact"):
            log["Episode_Termination/body_contact"] = torch.count_nonzero(self._fell_contact[env_ids]).item()
            log["Episode_Termination/too_low"] = torch.count_nonzero(self._fell_low[env_ids]).item()
            log["Episode_Termination/tilted"] = torch.count_nonzero(self._fell_tilt[env_ids]).item()
        log["Episode_Termination/time_out"] = torch.count_nonzero(self.reset_time_outs[env_ids]).item()
        self.extras["log"] = log

    def _reset_pose(self, env_ids: torch.Tensor):
        """Put the robots back in the standing pose with a random heading."""
        data = self._robot.data
        # joints: default pose plus a little noise, inside the soft limits
        joint_pos = data.default_joint_pos.torch[env_ids].clone()
        joint_pos += self.cfg.reset_joint_noise * (2.0 * torch.rand_like(joint_pos) - 1.0)
        limits = data.soft_joint_pos_limits.torch[env_ids]
        joint_pos = torch.clamp(joint_pos, limits[..., 0], limits[..., 1])
        joint_vel = data.default_joint_vel.torch[env_ids].clone()
        self._targets[env_ids] = joint_pos[:, self._motor_ids]

        # root: default pose at the env origin, random heading (Isaac Lab 3.0 quaternions are x, y, z, w)
        root_pose = data.default_root_pose.torch[env_ids].clone()
        root_vel = data.default_root_vel.torch[env_ids].clone()
        root_pose[:, :3] += self._terrain.env_origins[env_ids]
        if self.cfg.reset_random_yaw:
            root_pose[:, 3:7] = math_utils.quat_mul(self._random_yaw(len(env_ids)), root_pose[:, 3:7])
        self._write_state(env_ids, root_pose, root_vel, joint_pos, joint_vel)

    def _random_yaw(self, n: int) -> torch.Tensor:
        yaw = (2.0 * torch.rand(n, device=self.device) - 1.0) * torch.pi
        zero = torch.zeros_like(yaw)
        return math_utils.quat_from_euler_xyz(zero, zero, yaw)

    def _write_state(self, env_ids, root_pose, root_vel, joint_pos, joint_vel):
        self._robot.write_root_pose_to_sim_index(root_pose=root_pose, env_ids=env_ids)
        self._robot.write_root_velocity_to_sim_index(root_velocity=root_vel, env_ids=env_ids)
        self._robot.write_joint_position_to_sim_index(position=joint_pos, env_ids=env_ids)
        self._robot.write_joint_velocity_to_sim_index(velocity=joint_vel, env_ids=env_ids)
