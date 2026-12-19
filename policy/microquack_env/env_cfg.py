"""Configs for the Microquack tasks (Isaac Lab 3.0, direct workflow).

Four locomotion tasks share one environment class:

* ``Microquack-Walk-v0``: omnidirectional walking, standing still included.
* ``Microquack-Walk10D-v0``: ten leg actions with an independent head controller.
* ``Microquack-Run-v0``: fast forward gaits. The speed range is a guess for a 17 cm robot on
  STS3215 servos; tune it once walking works.
* ``Microquack-Rough-v0``: the walk task on outdoor-like ground (bumps, slopes, low steps and blocks,
  scaled to a 17 cm robot), for the park and real floors with rugs and thresholds. Same observation
  and action as walking: the duck feels the ground, it does not see it.

Two posture tasks (posture_env.py) use the same observation layout, a larger action scale and self-collision:

* ``Microquack-Sit-v0``: sit down on command, stay seated, stand up again.
* ``Microquack-GetUp-v0``: stand up from any fallen position, then keep standing.

Timing: physics at 200 Hz, policy at 50 Hz (decimation 4), the same rate as the walk-cycle capture
and Open Duck's runtime loop.
"""

from __future__ import annotations

from isaaclab_physx.physics import PhysxCfg

import isaaclab.envs.mdp as mdp
import isaaclab.sim as sim_utils
from isaaclab.assets import AssetBaseCfg
from isaaclab.envs import DirectRLEnvCfg
from isaaclab.managers import EventTermCfg as EventTerm
from isaaclab.managers import SceneEntityCfg
from isaaclab.scene import InteractiveSceneCfg
from isaaclab.sensors import ContactSensorCfg
from isaaclab.sim import SimulationCfg
import isaaclab.terrains as terrain_gen
from isaaclab.terrains import TerrainGeneratorCfg, TerrainImporterCfg
from isaaclab.utils import configclass, replace

from . import motors
from .robot import MICROQUACK_CFG, MICROQUACK_SELF_COLLIDING_CFG

# Observation layout, in order. The policy sees only what the robot can measure; the critic also
# gets privileged simulator state (asymmetric actor-critic). Keep claude_policy.py's export in sync.
POLICY_OBS_TERMS = (
    ("gyro", 3),  # trunk angular velocity in the trunk frame [rad/s] * obs_scales.gyro (BNO055 gyro)
    ("gravity", 3),  # unit gravity direction in the trunk frame; (0, 0, -1) when upright
    ("command", 3),  # vx [m/s], vy [m/s], yaw rate [rad/s]
    ("joint_pos", motors.NUM_MOTORS),  # joint position - default [rad], motor order
    ("joint_vel", motors.NUM_MOTORS),  # joint velocity [rad/s] * obs_scales.joint_vel, motor order
    ("last_action", motors.NUM_MOTORS),  # previous policy output (clipped, before scaling)
)
PRIVILEGED_OBS_TERMS = (
    ("lin_vel", 3),  # trunk linear velocity in the trunk frame [m/s]
    ("height", 1),  # trunk height above the ground [m]
    ("foot_contact", 2),  # left, right: 1 if in contact
)
POLICY_OBS_DIM = sum(n for _, n in POLICY_OBS_TERMS)
CRITIC_OBS_DIM = POLICY_OBS_DIM + sum(n for _, n in PRIVILEGED_OBS_TERMS)


@configclass
class EventCfg:
    """Domain randomization. Masses are estimates and the motor model is borrowed, so randomize both."""

    physics_material = EventTerm(
        func=mdp.randomize_rigid_body_material,
        mode="startup",
        params={
            "asset_cfg": SceneEntityCfg("robot", body_names=".*"),
            "static_friction_range": (0.5, 1.2),
            "dynamic_friction_range": (0.4, 1.0),
            "restitution_range": (0.0, 0.0),
            "num_buckets": 64,
            "make_consistent": True,
        },
    )

    # Twist grip of the soles, per foot. PhysX has no twisting friction for a foot standing on one corner, but
    # it lets every corner closer to the ground than the contact offset grip. With the thin ground offset below,
    # 0.1 mm leaves a tilted foot free to pivot and 2 mm or more holds it as if the whole sole were down.
    foot_grip = EventTerm(
        func=mdp.randomize_rigid_body_collider_offsets,
        mode="startup",
        params={
            "asset_cfg": SceneEntityCfg("robot"),
            "contact_offset_distribution_params": (1e-4, 3e-3),
            "distribution": "log_uniform",  # most feet get less than full grip
        },
    )

    body_mass = EventTerm(
        func=mdp.randomize_rigid_body_mass,
        mode="startup",
        params={
            "asset_cfg": SceneEntityCfg("robot", body_names=".*"),
            "mass_distribution_params": (0.85, 1.15),
            "operation": "scale",
        },
    )

    motor_gains = EventTerm(
        func=mdp.randomize_actuator_gains,
        mode="reset",
        params={
            "asset_cfg": SceneEntityCfg("robot", joint_names=".*"),
            "stiffness_distribution_params": (0.8, 1.2),
            "damping_distribution_params": (0.8, 1.2),
            "operation": "scale",
        },
    )

    push = EventTerm(
        func=mdp.push_by_setting_velocity,
        mode="interval",
        interval_range_s=(5.0, 10.0),
        params={"velocity_range": {"x": (-0.2, 0.2), "y": (-0.2, 0.2)}},
    )


@configclass
class MicroquackSceneCfg(InteractiveSceneCfg):
    terrain = TerrainImporterCfg(
        prim_path="/World/ground",
        terrain_type="plane",
        collision_group=-1,
        physics_material=sim_utils.RigidBodyMaterialCfg(
            friction_combine_mode="multiply",
            restitution_combine_mode="multiply",
            static_friction=1.0,
            dynamic_friction=1.0,
            restitution=0.0,
        ),
        debug_vis=False,
    )
    robot = replace(MICROQUACK_CFG, prim_path="{ENV_REGEX_NS}/Robot")
    # Every rigid body of the robot, at any depth (the converted USD nests bodies along the tree).
    contact_sensor = ContactSensorCfg(
        prim_path="{ENV_REGEX_NS}/Robot/.*", history_length=3, update_period=0.005, track_air_time=True
    )
    light = AssetBaseCfg(
        prim_path="/World/Light", spawn=sim_utils.DomeLightCfg(intensity=2000.0, color=(0.75, 0.75, 0.75))
    )


# Isaac Lab's ROUGH_TERRAINS_CFG is sized for a 50 cm quadruped; this is about a third of it.
# 10 rows of rising difficulty x 10 columns of 3 m tiles; every robot starts on a random tile.
DUCK_ROUGH_TERRAINS_CFG = TerrainGeneratorCfg(
    size=(3.0, 3.0),
    border_width=5.0,
    num_rows=10,
    num_cols=10,
    horizontal_scale=0.025,
    vertical_scale=0.001,
    slope_threshold=0.75,
    use_cache=False,
    sub_terrains={
        "flat": terrain_gen.MeshPlaneTerrainCfg(proportion=0.15),
        "grass": terrain_gen.HfRandomUniformTerrainCfg(
            proportion=0.25, noise_range=(0.0, 0.015), noise_step=0.001, downsampled_scale=0.05, border_width=0.1
        ),
        "slope_up": terrain_gen.HfPyramidSlopedTerrainCfg(
            proportion=0.15, slope_range=(0.0, 0.18), platform_width=0.6, border_width=0.1
        ),
        "slope_down": terrain_gen.HfInvertedPyramidSlopedTerrainCfg(
            proportion=0.15, slope_range=(0.0, 0.18), platform_width=0.6, border_width=0.1
        ),
        "blocks": terrain_gen.MeshRandomGridTerrainCfg(
            # 14 cm, not 15: Isaac Lab needs a border, so 3 m must not divide into whole blocks
            proportion=0.15, grid_width=0.14, grid_height_range=(0.002, 0.02), platform_width=0.6
        ),
        "steps": terrain_gen.MeshPyramidStairsTerrainCfg(
            proportion=0.15, step_height_range=(0.005, 0.025), step_width=0.15, platform_width=0.6, border_width=0.2
        ),
    },
)
"""Slopes up to 10 deg, bumps up to 1.5 cm, blocks and steps up to 2-2.5 cm: grass, rugs, door sills, curbs."""


@configclass
class CommandCfg:
    """Velocity commands, resampled per environment at random intervals."""

    lin_vel_x: tuple[float, float] = (-0.15, 0.3)
    lin_vel_y: tuple[float, float] = (-0.15, 0.15)
    ang_vel_z: tuple[float, float] = (-1.0, 1.0)
    standing_fraction: float = 0.1
    """Share of commands that are exactly zero, so the policy also learns to stand still."""
    resample_time_s: tuple[float, float] = (4.0, 8.0)
    small_command: float = 0.05
    """Commands below this norm are treated as standing (gait rewards off, stand-still reward on)."""


@configclass
class ObsScaleCfg:
    gyro: float = 0.25
    joint_vel: float = 0.05


@configclass
class ObsNoiseCfg:
    """Uniform noise added to the policy observation (not the critic's). Units before scaling."""

    enable: bool = True
    gyro: float = 0.2  # rad/s
    gravity: float = 0.05
    joint_pos: float = 0.02  # rad (STS3215 resolution is 0.0015 rad; this also covers backlash)
    joint_vel: float = 1.0  # rad/s


@configclass
class RewardCfg:
    """Reward weights. Each term is multiplied by its weight and by the policy dt (0.02 s)."""

    # task
    track_lin_vel_xy: float = 2.0
    track_ang_vel_z: float = 1.0
    lin_vel_sigma: float = 0.05  # (m/s)^2; exp(-err^2 / sigma). Small because the commands are small.
    ang_vel_sigma: float = 0.25  # (rad/s)^2
    # gait
    feet_air_time: float = 1.0  # single-stance time per step, capped at feet_air_time_threshold
    feet_air_time_threshold: float = 0.25  # s
    feet_slide: float = -0.25
    feet_flat: float = -4.0  # sine of the sole's tilt from level, for each foot on the ground
    stand_still: float = -1.0  # joint deviation from default when the command is ~0
    # posture and smoothness
    lin_vel_z: float = -2.0
    ang_vel_xy: float = -0.05
    flat_orientation: float = -5.0
    trunk_height: float = -20.0
    joint_torque: float = -2e-3
    joint_acc: float = -2.5e-7
    action_rate: float = -0.02
    joint_limits: float = -2.0
    hip_deviation: float = -0.5  # hip yaw / roll away from default
    head_deviation: float = -0.5  # neck and head joints away from default
    undesired_contacts: float = -1.0  # anything but a foot touching the floor
    # episode
    termination: float = -200.0


@configclass
class MicroquackWalkEnvCfg(DirectRLEnvCfg):
    # env
    episode_length_s = 20.0
    decimation = 4
    action_space = motors.NUM_MOTORS
    observation_space = POLICY_OBS_DIM
    state_space = CRITIC_OBS_DIM

    # simulation: 200 Hz physics, 50 Hz policy
    sim: SimulationCfg = SimulationCfg(
        dt=1 / 200,
        render_interval=decimation,
        physics=PhysxCfg(gpu_max_rigid_patch_count=2**20),
        physics_material=sim_utils.RigidBodyMaterialCfg(
            friction_combine_mode="multiply",
            restitution_combine_mode="multiply",
            static_friction=1.0,
            dynamic_friction=1.0,
            restitution=0.0,
        ),
    )

    scene: MicroquackSceneCfg = MicroquackSceneCfg(num_envs=4096, env_spacing=1.0, replicate_physics=True)
    events: EventCfg = EventCfg()

    # actions: target = default + action_scale * clip(action, -action_clip, action_clip)
    action_scale = 0.25
    action_clip = 4.0
    target_rate_limit = motors.SERVO_MAX_SPEED
    """Max speed of the position target [rad/s]; None disables. The robot runtime must apply the same limit."""

    commands: CommandCfg = CommandCfg()
    obs_scales: ObsScaleCfg = ObsScaleCfg()
    obs_noise: ObsNoiseCfg = ObsNoiseCfg()
    rewards: RewardCfg = RewardCfg()

    # resets
    reset_joint_noise = 0.05  # rad, uniform, around the default pose
    reset_random_yaw = True

    ground_contact_offset = 1e-4
    """Contact offset of the ground [m]. PhysX's own default lets the raised corners of a tilted foot grip."""

    height_from_feet = False
    """Measure trunk height above the lower foot instead of above the env origin (needed off flat ground)."""

    # terminations
    min_trunk_height = 0.09  # m; standing is ~0.17
    max_tilt_cos = 0.5  # end when the trunk's up axis tilts more than 60 degrees
    fall_bodies = ("trunk", "neck_pitch", "head_pitch", "head_yaw", "head_roll")
    """Bodies whose contact with the floor ends the episode."""
    contact_force_threshold = 1.0  # N


@configclass
class HeadCommandCfg:
    """Each robot changes its head goal independently of the velocity command."""

    resample_time_s: tuple[float, float] = (0.8, 2.5)
    neutral_fraction: float = 0.2
    yaw_only_fraction: float = 0.3


@configclass
class MicroquackWalk10DEnvCfg(MicroquackWalkEnvCfg):
    action_space = len(motors.LEG_JOINTS)
    observation_space = sum(n for _, n in motors.WALK10D_OBS_TERMS)
    state_space = observation_space + sum(n for _, n in PRIVILEGED_OBS_TERMS)
    head_commands: HeadCommandCfg = HeadCommandCfg()
    rewards: RewardCfg = RewardCfg(head_deviation=0.0)


@configclass
class MicroquackRunEnvCfg(MicroquackWalkEnvCfg):
    commands: CommandCfg = CommandCfg(
        lin_vel_x=(0.2, 0.6), lin_vel_y=(-0.1, 0.1), ang_vel_z=(-0.5, 0.5), standing_fraction=0.0
    )
    rewards: RewardCfg = RewardCfg(
        track_lin_vel_xy=3.0,
        lin_vel_sigma=0.1,
        feet_air_time=1.5,
        feet_air_time_threshold=0.15,
        flat_orientation=-2.0,
        trunk_height=-5.0,
        stand_still=0.0,
    )


@configclass
class MicroquackRoughSceneCfg(MicroquackSceneCfg):
    terrain = TerrainImporterCfg(
        prim_path="/World/ground",
        terrain_type="generator",
        terrain_generator=DUCK_ROUGH_TERRAINS_CFG,
        max_init_terrain_level=None,
        collision_group=-1,
        physics_material=sim_utils.RigidBodyMaterialCfg(
            friction_combine_mode="multiply",
            restitution_combine_mode="multiply",
            static_friction=1.0,
            dynamic_friction=1.0,
            restitution=0.0,
        ),
        visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=(0.32, 0.45, 0.25)),
        debug_vis=False,
    )


@configclass
class MicroquackRoughEnvCfg(MicroquackWalkEnvCfg):
    scene: MicroquackRoughSceneCfg = MicroquackRoughSceneCfg(num_envs=4096, env_spacing=1.0, replicate_physics=True)
    height_from_feet = True
    rewards: RewardCfg = RewardCfg(
        flat_orientation=-2.0,  # slopes tilt the trunk on purpose
        feet_slide=-0.1,
        feet_flat=0.0,  # slopes tilt the soles too; even -1 made the duck stand still at 0.1 m/s sideways
    )


@configclass
class PostureSceneCfg(MicroquackSceneCfg):
    robot = replace(MICROQUACK_SELF_COLLIDING_CFG, prim_path="{ENV_REGEX_NS}/Robot")


@configclass
class SitRewardCfg:
    """Weights for Microquack-Sit-v0, per second. The reference is motors.sit_path()."""

    track_height: float = 2.0
    height_sigma: float = 6e-4  # m^2; 2.4 cm off the reference height gives 37 %
    track_pose: float = 2.0
    pose_sigma: float = 0.5  # rad^2, summed over all joints
    flat_orientation: float = -5.0
    lin_vel_xy: float = -2.0
    ang_vel: float = -0.1
    fast_descent: float = -20.0  # squared vertical speed beyond fast_descent_limit
    fast_descent_limit: float = 0.12  # m/s; the reference moves at up to 0.07
    hard_landing: float = -1.0  # seat force beyond hard_landing_limit, in units of that limit
    hard_landing_limit: float = 12.0  # N on one body; the whole robot weighs 14.7 N
    feet_slide: float = -0.25
    feet_flat: float = -2.0
    joint_torque: float = -2e-3
    seated_torque: float = -0.02  # extra while seated, so the servos rest
    joint_acc: float = -1e-6
    holding_still: float = -0.08  # squared joint speed while sitting or standing, not on the way
    action_rate: float = -0.2
    joint_limits: float = -2.0
    undesired_contacts: float = -1.0  # seat on the floor while told to stand; knees and shins at any time
    termination: float = -200.0


@configclass
class SitEventCfg(EventCfg):
    # Often enough that most sits and stands are disturbed somewhere on the way.
    push = EventTerm(
        func=mdp.push_by_setting_velocity,
        mode="interval",
        interval_range_s=(1.5, 4.0),
        params={"velocity_range": {"x": (-0.3, 0.3), "y": (-0.3, 0.3)}},
    )


@configclass
class MicroquackSitEnvCfg(MicroquackWalkEnvCfg):
    state_space = CRITIC_OBS_DIM + 1  # the critic also sees where the reference is on the way down
    scene: PostureSceneCfg = PostureSceneCfg(num_envs=4096, env_spacing=1.0, replicate_physics=True)
    events: SitEventCfg = SitEventCfg()
    commands: CommandCfg = CommandCfg(resample_time_s=(3.0, 7.0))  # seconds between sit/stand commands
    rewards: SitRewardCfg = SitRewardCfg()

    action_scale = 0.5
    """Sitting turns the hips 1.9 rad from the standing pose; the walking scale of 0.25 reaches only 1."""
    sit_time_s = 2.0
    """How long the reference takes from standing to sitting, and back."""
    start_seated_fraction = 0.4
    gentle_steps = 600 * 24
    """Policy steps per robot before the full pushes and smoothness penalties above apply. With those from the
    start the robot never learns the motion; without them it taps its feet while standing and falls more easily."""
    gentle_rewards: dict = {"joint_acc": -2.5e-7, "holding_still": 0.0, "action_rate": -0.02}
    gentle_push_interval_s: tuple[float, float] = (5.0, 10.0)
    gentle_push_speed = 0.2  # m/s along x and y
    min_trunk_height = 0.0  # sitting is low on purpose; falls are caught by tilt and by head contact
    fall_bodies = ("neck_pitch", "head_pitch", "head_yaw", "head_roll")


@configclass
class GetUpRewardCfg:
    """Weights for Microquack-GetUp-v0, per second."""

    upright: float = 1.0  # rises all the way from upside down to upright
    upright_sharp: float = 1.0
    height: float = 2.0  # trunk height above the seated height, counted only as far as the trunk is upright
    standing: float = 2.0  # trunk up, at full height, on the feet alone, in the home pose
    standing_pose: float = 3.0  # joints back in the home pose, counted only when nearly standing
    pose_sigma: float = 1.0  # rad^2, summed over all joints
    standing_motion: float = -1.0  # drift and turning once up
    holding_still: float = -0.02  # squared joint speed once up; without it the joints shake more and more
    feet_flat: float = -1.0
    ang_vel: float = -0.03  # squared turn rate; without it the robot learns to flip itself upright
    fell_again: float = -1000.0  # once, for one step, on a fall after having stood; a hasty jump costs more than it saves
    head_support: float = -1.0  # neck or head resting on the floor
    head_impact: float = -0.15  # N beyond head_impact_limit on the neck or head
    head_impact_limit: float = 25.0
    joint_torque: float = -2e-3
    joint_vel: float = -2e-3
    joint_acc: float = -2.5e-7
    action_rate: float = -0.03
    joint_limits: float = -2.0


@configclass
class GetUpEventCfg(EventCfg):
    # Hard enough to knock some standing robots over, so falls also happen with the policy running.
    push = EventTerm(
        func=mdp.push_by_setting_velocity,
        mode="interval",
        interval_range_s=(4.0, 8.0),
        params={
            "velocity_range": {"x": (-0.6, 0.6), "y": (-0.6, 0.6), "roll": (-2.0, 2.0), "pitch": (-2.0, 2.0)}
        },
    )


@configclass
class MicroquackGetUpEnvCfg(MicroquackWalkEnvCfg):
    episode_length_s = 12.0
    scene: PostureSceneCfg = PostureSceneCfg(num_envs=4096, env_spacing=1.0, replicate_physics=True)
    events: GetUpEventCfg = GetUpEventCfg()
    rewards: GetUpRewardCfg = GetUpRewardCfg()

    action_scale = 0.5
    start_standing_fraction = 0.1
    start_on_path_fraction = 0.1
    """Share of episodes that start between standing and sitting (motors.sit_path)."""
    start_on_script_fraction = 0.4
    """Share that start at a random moment of a scripted recovery that worked (motors.recovery_path). Without such
    starts the robot learns to prop itself up on its head and never finds out that a way to standing exists."""
    fallen_states = 8192
    """Size of the library of fallen poses, made at startup by dropping limp and stiff robots at random angles."""
    fall_settle_s = 2.0
    standing_height = 0.15  # m; with standing_tilt_cos and no body but the feet on the floor this is "standing"
    standing_tilt_cos = 0.94  # 20 degrees
    standing_joint_tolerance = 0.3
    """Furthest any joint may be from the home pose to count as standing [rad]. Without this limit the robot learns to
    jump up into a staggered stance, from which the next policy cannot take over."""
