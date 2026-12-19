"""Microquack's motors, read from the MuJoCo model so there is one source of truth.

Everything here is plain Python (no Isaac Lab, no torch), so the trainer, the ONNX export and the
robot-side runtime can all import it. If you regenerate ``sim/microquack.xml`` with
``sim/glb_to_mjcf.py``, these values follow automatically.

Motor order is the MJCF ``<actuator>`` order. Actions, joint observations and the exported policy
all use this order, never Isaac Lab's internal joint order:

    0 left_hip_yaw    1 left_hip_roll   2 left_hip_pitch  3 left_knee   4 left_ankle
    5 neck_pitch      6 head_pitch      7 head_yaw        8 head_roll
    9 right_hip_yaw  10 right_hip_roll 11 right_hip_pitch 12 right_knee 13 right_ankle
"""

from __future__ import annotations

import math
import os
import xml.etree.ElementTree as ET

POLICY_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO_DIR = os.path.dirname(POLICY_DIR)
MJCF_PATH = os.path.join(REPO_DIR, "sim", "microquack.xml")
SCENE_PATH = os.path.join(REPO_DIR, "sim", "scene.xml")
USD_DIR = os.path.join(POLICY_DIR, "assets", "usd")

# STS3215 no-load speed at 7.4 V is about 0.222 s per 60 degrees, i.e. ~4.7 rad/s. The environment
# limits how fast the position target may move so the policy never asks for more than the servo can do;
# the robot-side runtime must apply the same limit (it is written into policy_spec.json on export).
SERVO_MAX_SPEED = math.radians(60.0) / 0.222


def _floats(text: str) -> list[float]:
    return [float(v) for v in text.split()]


def _read() -> dict:
    model = ET.parse(MJCF_PATH).getroot()
    sts = model.find("./default/default[@class='sts3215']")
    if sts is None:
        raise RuntimeError(f"{MJCF_PATH}: no <default class='sts3215'>")
    joint = sts.find("joint").attrib
    position = sts.find("position").attrib
    force_lo, force_hi = _floats(position["forcerange"])

    motors = [act.get("joint") for act in model.find("actuator")]

    degrees = model.find("compiler").get("angle", "degree") == "degree"
    ranges = {}
    for j in model.iter("joint"):
        if j.get("name") in motors and j.get("range"):
            lo, hi = _floats(j.get("range"))
            ranges[j.get("name")] = (math.radians(lo), math.radians(hi)) if degrees else (lo, hi)

    scene = ET.parse(SCENE_PATH).getroot()
    key = scene.find("./keyframe/key[@name='home']")
    qpos = _floats(key.get("qpos"))
    ctrl = _floats(key.get("ctrl"))
    if len(ctrl) != len(motors):
        raise RuntimeError(f"home keyframe has {len(ctrl)} ctrl values for {len(motors)} motors")

    soles = {}
    for body in model.iter("body"):
        geom = body.find("geom[@class='foot']")
        if geom is not None:
            w, x, y, z = _floats(geom.get("quat", "1 0 0 0"))
            soles[body.get("name")] = (2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y))

    return {
        "motors": motors,
        "soles": soles,
        "default": dict(zip(motors, ctrl)),
        "ranges": ranges,
        "home_height": qpos[2],
        "kp": float(position["kp"]),
        "kv": float(position.get("kv", 0.0)),
        "damping": float(joint.get("damping", 0.0)),
        "armature": float(joint.get("armature", 0.0)),
        "frictionloss": float(joint.get("frictionloss", 0.0)),
        "max_torque": max(abs(force_lo), abs(force_hi)),
    }


_M = _read()

JOINT_NAMES: list[str] = _M["motors"]
"""The 14 joints in motor (action) order."""

NUM_MOTORS = len(JOINT_NAMES)

DEFAULT_JOINT_POS: dict[str, float] = _M["default"]
"""Standing pose from the ``home`` keyframe in sim/scene.xml [rad]."""

JOINT_RANGES: dict[str, tuple[float, float]] = _M["ranges"]
"""MJCF joint ranges [rad]. Several are placeholders until measured on hardware (see the XML comments)."""

HOME_TRUNK_HEIGHT: float = _M["home_height"]
"""Trunk origin height when standing in the home pose [m]."""

KP: float = _M["kp"]
"""Position gain [N*m/rad], Open Duck Mini v2's identified STS3215 value."""

DAMPING: float = _M["damping"] + _M["kv"]
"""Velocity damping [N*m*s/rad]. MuJoCo joint damping plus actuator kv (0 here)."""

ARMATURE: float = _M["armature"]
"""Reflected rotor inertia [kg*m^2]."""

FRICTION: float = _M["frictionloss"]
"""Dry joint friction [N*m]."""

MAX_TORQUE: float = _M["max_torque"]
"""Stall torque limit [N*m]."""

HEAD_JOINTS = [n for n in JOINT_NAMES if n.startswith(("neck", "head"))]
LEG_JOINTS = [n for n in JOINT_NAMES if n not in HEAD_JOINTS]
FOOT_BODIES = ["left_ankle", "right_ankle"]
"""The foot boxes are geoms of the ankle bodies."""
SOLE_NORMALS: list[tuple[float, float, float]] = [_M["soles"][n] for n in FOOT_BODIES]
"""Unit vector across each sole (up or down), in the frame of its ankle body."""

# Walk10D observes every joint. The actor controls only the legs, in MJCF order.
WALK10D_TASK = "Microquack-Walk10D-v0"
HEAD_LIMITS_DEG = {"neck_pitch": 10, "head_pitch": 15, "head_yaw": 35, "head_roll": 12}
HEAD_TARGET_RATE = 1.6  # rad/s, separate from the motor's no-load limit
WALK10D_OBS_TERMS = (
    ("gyro", 3), ("gravity", 3), ("command", 3),
    ("joint_pos", NUM_MOTORS), ("joint_vel", NUM_MOTORS),
    ("last_action", len(LEG_JOINTS)), ("head_target", len(HEAD_JOINTS)),
)


def walk10d_spec() -> dict:
    """Shared training/export/player contract. All head commands are offsets from home."""
    if len(LEG_JOINTS) != 10 or set(HEAD_JOINTS) != set(HEAD_LIMITS_DEG):
        raise ValueError("Walk10D needs ten leg motors and four named head motors")
    return {
        "task": WALK10D_TASK,
        "joint_names": JOINT_NAMES,
        "default_joint_pos": [DEFAULT_JOINT_POS[n] for n in JOINT_NAMES],
        "action_joint_names": LEG_JOINTS,
        "head_joint_names": HEAD_JOINTS,
        "head_offset_limits_deg": [HEAD_LIMITS_DEG[n] for n in HEAD_JOINTS],
        "head_rate_limit_rad_s": HEAD_TARGET_RATE,
        "obs_terms": [[name, n] for name, n in WALK10D_OBS_TERMS],
        "obs_dim": sum(n for _, n in WALK10D_OBS_TERMS),
        "action_dim": len(LEG_JOINTS),
    }

# Standing to sitting: (progress, trunk height [m], (hip pitch, knee, ankle, neck pitch, head pitch) [rad]) for
# the left leg; the right leg mirrors it. Found by search in MuJoCo with self-collision on. The knees fold until
# the feet are flat beside the hip servos, then the feet slide back and the robot comes to rest on those servos
# and the bottom of the trunk. The head leans back on the way: without that the robot tips forward on the last
# 2 cm. It stays 5 mm clear of the trunk; leaning further would brace the head against the trunk.
_SIT_KNOTS = (
    (0.20, 0.141, (0.10, 0.55, 0.45, 0.565, 0.405)),
    (0.45, 0.108, (0.80, 0.95, 0.15, 0.782, 0.462)),
    (0.70, 0.081, (1.36, 1.17, -0.18, 0.89, 0.49)),
    (0.85, 0.063, (1.36, 0.61, -0.74, 1.09, -0.01)),
    (1.00, 0.061, (1.33, 0.36, -1.12, 0.67, 0.64)),
)


# Getting from the floor to the seated pose: (seconds, (hip pitch, knee, ankle, neck pitch, head pitch) [rad]),
# starting in the home pose on the front or on the back. Found by search in MuJoCo with self-collision on; each
# ended seated in 400 of 400 runs with random friction, masses, servo strength and starting angle.
_RECOVERY_KNOTS = {
    "front": (
        (0.88, (-0.164, 0.508, 0.119, -0.098, -1.149)),
        (0.55, (-0.397, 0.129, 0.581, 0.367, 0.455)),
        (0.76, (-1.492, -0.400, 1.016, 0.793, 0.754)),
        (0.34, (0.655, -0.454, 1.492, 1.492, -0.225)),
        (0.58, _SIT_KNOTS[-1][2]),
    ),
    "back": (
        (0.58, (-1.492, -0.776, 0.895, 0.058, 0.940)),
        (0.91, (-0.431, -0.730, 0.116, 0.806, 0.612)),
        (0.51, (1.492, -1.492, 0.921, 0.964, 0.038)),
        (0.69, (1.492, -0.818, 0.896, 0.851, 0.150)),
        (1.26, _SIT_KNOTS[-1][2]),
    ),
}


def _symmetric_pose(hip: float, knee: float, ankle: float, neck: float, head: float) -> list[float]:
    """Joint positions in motor order; the right leg mirrors the left."""
    pose = dict(DEFAULT_JOINT_POS, neck_pitch=neck, head_pitch=head)
    for side, sign in (("left", 1.0), ("right", -1.0)):
        pose[f"{side}_hip_pitch"] = sign * hip
        pose[f"{side}_knee"] = sign * knee
        pose[f"{side}_ankle"] = sign * ankle
    return [pose[n] for n in JOINT_NAMES]


def recovery_path(side: str, home_s: float = 0.8, seat_s: float = 0.4, rise_s: float = 2.0):
    """Scripted recovery from lying on the "front" or "back": times [s] and joint positions (motor order).

    Home pose, up to the seat, then the sit path backwards to standing.
    """
    home = [DEFAULT_JOINT_POS[n] for n in JOINT_NAMES]
    times, poses = [0.0, home_s], [home, home]
    for seconds, knot in _RECOVERY_KNOTS[side]:
        times.append(times[-1] + seconds)
        poses.append(_symmetric_pose(*knot))
    times.append(times[-1] + seat_s)
    poses.append(poses[-1])
    progress, _, path = sit_path()
    start = times[-1]
    for at, pose in list(zip(progress, path))[-2::-1]:
        times.append(start + (1.0 - at) * rise_s)
        poses.append(pose)
    return times, poses


def recovery_clock() -> dict:
    """The timeline GetUp follows. The policy sees it in its command slot: (progress 0..1, side, 0).

    It needs only time and the gravity direction, so the robot keeps it the same way.
    """
    return {
        "choose_side_at_s": 0.7,  # side 0 before; then -1 lying on the front, +1 on the back
        "duration_s": {side: recovery_path(side)[0][-1] for side in ("front", "back")},
        "restart_after_s": 0.5,  # past the end and still tilted: start again from 0
        "restart_tilt_deg": 30.0,
    }


def sit_path() -> tuple[list[float], list[float], list[list[float]]]:
    """Standing-to-sitting path: progress (0 standing, 1 sitting), trunk height [m], joint positions (motor order)."""
    progress, heights = [0.0], [HOME_TRUNK_HEIGHT]
    poses = [[DEFAULT_JOINT_POS[n] for n in JOINT_NAMES]]
    for at, height, knot in _SIT_KNOTS:
        progress.append(at)
        heights.append(height)
        poses.append(_symmetric_pose(*knot))
    return progress, heights, poses


# Bodies that are neither parent and child nor apart in the home pose: their collision hulls overlap by design,
# so self-collision must skip them. Every other pair of hulls is at least 9 mm apart when standing.
OVERLAPPING_BODIES = (("trunk", "left_hip_roll"), ("trunk", "right_hip_roll"), ("head_pitch", "head_roll"))
SEAT_BODIES = ["left_hip_yaw", "right_hip_yaw", "trunk"]
"""What the robot sits on."""


def name_regex(name: str) -> str:
    """Regex for a joint or body name after USD conversion.

    The MJCF importer can add a numeric suffix to a joint whose name clashes with a body
    (left_knee -> left_knee_2), so match the name with an optional ``_<n>``.
    """
    return rf"{name}(_\d+)?"


def summary() -> str:
    lines = [f"{'#':>2}  {'joint':<16}{'default':>9}{'min':>8}{'max':>8}   [rad]"]
    for i, n in enumerate(JOINT_NAMES):
        lo, hi = JOINT_RANGES.get(n, (float("nan"), float("nan")))
        lines.append(f"{i:>2}  {n:<16}{DEFAULT_JOINT_POS[n]:>9.4f}{lo:>8.3f}{hi:>8.3f}")
    lines.append(
        f"kp {KP}  damping {DAMPING}  armature {ARMATURE}  friction {FRICTION}  "
        f"max torque {MAX_TORQUE} N*m  max speed {SERVO_MAX_SPEED:.2f} rad/s  home height {HOME_TRUNK_HEIGHT} m"
    )
    return "\n".join(lines)


if __name__ == "__main__":
    print(summary())
