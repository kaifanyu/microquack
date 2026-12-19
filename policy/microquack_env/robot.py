"""Isaac Lab articulation config for Microquack.

The robot is spawned straight from ``sim/microquack.xml``. Isaac Lab converts the MJCF to USD the
first time (a minute or so) and caches it in ``policy/assets/usd/``; it converts again only when the
MJCF changes. The motor model mirrors the MuJoCo one: a stiff position servo (kp) with joint damping,
armature, dry friction and a torque limit, all read from the XML by :mod:`motors`.
"""

from __future__ import annotations

import math

from isaaclab_physx.sim.schemas import PhysxArticulationCfg, PhysxRigidBodyCfg

import isaaclab.sim as sim_utils
from isaaclab.actuators import ImplicitActuatorCfg
from isaaclab.assets.articulation import ArticulationCfg
from isaaclab.utils import replace

from . import motors

MICROQUACK_CFG = ArticulationCfg(
    spawn=sim_utils.MjcfFileCfg(
        asset_path=motors.MJCF_PATH,
        usd_dir=motors.USD_DIR,
        # MJCF collision geoms (13 hulls + 2 foot boxes) touch the floor only, as in MuJoCo.
        collision_type="Convex Hull",
        self_collision=False,
        activate_contact_sensors=True,
        rigid_props=PhysxRigidBodyCfg(
            disable_gravity=False,
            retain_accelerations=False,
            linear_damping=0.0,
            angular_damping=0.0,
            max_linear_velocity=100.0,
            # In deg/s, unlike everything else here. A cap of 100 stops a falling or rolling robot at 1.7 rad/s.
            max_angular_velocity=math.degrees(100.0),
            max_depenetration_velocity=1.0,
        ),
        articulation_props=[
            PhysxArticulationCfg(
                enabled_self_collisions=False, solver_position_iteration_count=4, solver_velocity_iteration_count=0
            ),
        ],
    ),
    init_state=ArticulationCfg.InitialStateCfg(
        # 1 cm above the keyframe height so the feet settle instead of starting in the floor.
        pos=(0.0, 0.0, motors.HOME_TRUNK_HEIGHT + 0.01),
        joint_pos={motors.name_regex(n): q for n, q in motors.DEFAULT_JOINT_POS.items()},
        joint_vel={".*": 0.0},
    ),
    actuators={
        "sts3215": ImplicitActuatorCfg(
            joint_names_expr=[".*"],
            stiffness=motors.KP,
            damping=motors.DAMPING,
            armature=motors.ARMATURE,
            friction=motors.FRICTION,
            dynamic_friction=motors.FRICTION,
            joint_effort_limit=motors.MAX_TORQUE,
            actuator_effort_limit=motors.MAX_TORQUE,
        ),
    },
    soft_joint_pos_limit_factor=0.95,
)
"""Microquack, 14 STS3215 position servos. Use ``replace(MICROQUACK_CFG, prim_path=...)`` in a scene."""


def spawn_self_colliding(prim_path, cfg, translation=None, orientation=None, **kwargs):
    """Spawn the robot, then exempt the body pairs whose hulls overlap by design from self-collision."""
    from pxr import Usd, UsdPhysics

    from isaaclab.sim.spawners.from_files import spawn_from_mjcf

    robot = spawn_from_mjcf(prim_path, cfg, translation, orientation, **kwargs)
    bodies = {p.GetName(): p for p in Usd.PrimRange(robot) if p.HasAPI(UsdPhysics.RigidBodyAPI)}
    for a, b in motors.OVERLAPPING_BODIES:
        UsdPhysics.FilteredPairsAPI.Apply(bodies[a]).CreateFilteredPairsRel().AddTarget(bodies[b].GetPath())
    return robot


MICROQUACK_SELF_COLLIDING_CFG = replace(
    MICROQUACK_CFG,
    spawn=replace(
        MICROQUACK_CFG.spawn,
        func=spawn_self_colliding,
        articulation_props=[
            PhysxArticulationCfg(
                enabled_self_collisions=True, solver_position_iteration_count=4, solver_velocity_iteration_count=0
            ),
        ],
    ),
)
"""The same robot with legs, trunk and head colliding with each other, for tasks that fold the body."""
