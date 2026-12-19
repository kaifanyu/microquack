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

LEG_JOINTS = [n for n in JOINT_NAMES if "hip" in n or "knee" in n or "ankle" in n]
HEAD_JOINTS = [n for n in JOINT_NAMES if n.startswith(("neck", "head"))]
FOOT_BODIES = ["left_ankle", "right_ankle"]
"""The foot boxes are geoms of the ankle bodies."""
SOLE_NORMALS: list[tuple[float, float, float]] = [_M["soles"][n] for n in FOOT_BODIES]
"""Unit vector across each sole (up or down), in the frame of its ankle body."""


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
