"""Room for plugs and moving parts, cut into five printed parts. Used by build_e5.py.

Assembly frame, millimetres: X forward, Y up, Z to the duck's right.
right_shell            groove for the plugs of servo 30 while the neck pitches 0-90 deg
ankle_left/right       flat on the rim, so the plugs of 14 and 24 go straight in with the ankle at 0 deg, and a
                       floor that is one arc about the ankle axis, like the original Microduck, for the servo's lower end
bottom/top_head_shell  recess for the jaw's left hinge disc
"""
import json
from pathlib import Path
import numpy as np, trimesh
from glb import Model

HW = Path(__file__).resolve().parents[2]
PLUG = (8.9, 3.9)          # estimated 3-pin plug, width x height. Measure a real one first.
NECK_DEPTH, NECK_GAP = 8.5, .6      # plug plus the first bend of the cable; gap around it
ANKLE_GAP = (.6, .3)       # beside and below the plug
JAW_R = 15.26 + .45        # hinge disc radius plus gap; the disc's inner face is at z -54.0
JAW_Z = {"bottom": (-62.2, -53.0), "top": (-62.2, -52.0)}       # deep enough to leave no paper-thin skin behind
KEEPER_FLOOR = 43.59       # |z| of the ledge the ankle keeper sits on
SERVO_R = 14.3 + .5        # farthest corner of the ankle servo's lower end from the ankle axis, plus gap
FLOOR_Z = (48.5, 82.9)     # |z|: the servo's lower end spans 53.4-82.4, the shin starts at 48.9 here
PAD_Z = 47.8               # |z|: the keeper's screw bosses end here; they rubbed on the shin at 48.2
SERVO_HALF = 12.4 + .5     # half the ankle servo's width, plus gap: its side comes down on the rim near 77 deg
POCKET = (15.9, -9.5, 87.0)      # the V5 floor pocket: half width at the rim, y of the rim's top, |z| of its end wall
LEDGE = (-10.8, 48.5, 52.4)      # y, |z| from, |z| to: the ledge beside the shin, touched only near 77 deg

GLB = Model()              # joint axes only; they are the same in V5 and E5
SOCKETS = {m["motor_id"]: m["sockets"] for m in json.loads((HW / "data/motor_routes.json").read_text(encoding="utf8"))["motors"]}
JOINT = {n["extras"]["microduck_joint"]: n["name"] for n in GLB.doc["nodes"] if "microduck_joint" in (n.get("extras") or {})}
union = trimesh.boolean.union


def turn(joint, deg):
    W = GLB.world(JOINT[joint]); return trimesh.transformations.rotation_matrix(np.radians(deg), W[:3, 1], W[:3, 3])


def plug(i, k, d0, d1, side=0., low=0., high=0.):
    """Box on socket k of servo i, from d0 to d1 above its face."""
    s = SOCKETS[i][k]; F = np.eye(4); v = np.array(s["normal"], float); F[:3, 0] = s["width_axis"]; F[:3, 2] = v; F[:3, 1] = np.cross(v, F[:3, 0]); F[:3, 3] = s["center_mm"]
    up = F[1, 1] > 0; lo, hi = -PLUG[1] / 2 - (low if up else high), PLUG[1] / 2 + (high if up else low)
    b = trimesh.creation.box(bounds=[[-PLUG[0] / 2 - side, lo, d0], [PLUG[0] / 2 + side, hi, d1]]); return b.apply_transform(F)


def neck_tool():
    g = NECK_GAP
    return union([plug(30, k, -1, NECK_DEPTH, g, g, g).apply_transform(turn("neck_pitch", a)) for k in "AB" for a in range(0, 91, 1)])


def ankle_rim(i):
    m = trimesh.util.concatenate([plug(i, k, 4.8, 13, ANKLE_GAP[0], ANKLE_GAP[1], 3) for k in "AB"])
    lo, hi = m.bounds; s = np.sign(lo[2]); a = trimesh.creation.box(bounds=m.bounds)      # one flat across both sockets
    z = sorted((s * 41, s * KEEPER_FLOOR)); b = trimesh.creation.box(bounds=[[lo[0], 9, z[0]], [hi[0], hi[1], z[1]]])
    return a.union(b)         # the 1.1 mm rim round the keeper goes completely, so no sliver stays


def ankle_floor(side):
    s = 1 if side == "right" else -1; cx, cy = GLB.world(JOINT[f"{side}_ankle"])[:2, 3]
    def box(x0, x1, y0, y1, z0, z1):
        z = sorted((s * z0, s * z1)); return trimesh.creation.box(bounds=[[x0, y0, z[0]], [x1, y1, z[1]]])
    arc = trimesh.creation.cylinder(radius=SERVO_R, height=np.ptp(FLOOR_Z), sections=240).apply_translation((cx, cy, s * sum(FLOOR_Z) / 2))
    pads = [box(*sorted((cx + k * 6.5, cx + k * 12)), -3, 3, PAD_Z, 48.6) for k in (-1, 1)]
    ledges = [box(cx - 21, cx - 13, LEDGE[0], -9, *LEDGE[1:]), box(cx + 13, cx + 21, LEDGE[0], -9, *LEDGE[1:])]
    return union([arc, *pads, *ledges])


def arc_floor(m, side):
    """Turn the flat floor beside the servo's arc into the same arc, up to the rim and back to the end wall."""
    s = 1 if side == "right" else -1; cx, cy = GLB.world(JOINT[f"{side}_ankle"])[:2, 3]; half, rim, back = POCKET
    def cylinder(z0, z1): return trimesh.creation.cylinder(radius=SERVO_R, height=z1 - z0, sections=240).apply_translation((cx, cy, s * (z0 + z1) / 2))
    z = sorted((s * (LEDGE[2] + .2), s * (back + .8)))                # reaches into the end wall
    fill = trimesh.creation.box(bounds=[[cx - half, -13.4, z[0]], [cx + half, rim, z[1]]]).difference(cylinder(40, 95))
    for deg in (-77, 77):
        side_face = trimesh.creation.box(bounds=[[-SERVO_HALF, 0, -100], [SERVO_HALF, 40, 100]])
        side_face.apply_transform(trimesh.transformations.rotation_matrix(np.radians(deg), (0, 0, 1))); fill = fill.difference(side_face.apply_translation((cx, cy, 0)))
    return m.union(fill).difference(cylinder(FLOOR_Z[0], back))


def jaw_tool(half):
    c = GLB.world("SG92R_jaw_axis")[:3, 3]; t = trimesh.creation.cylinder(radius=JAW_R, height=np.ptp(JAW_Z[half]), sections=240)
    return t.apply_translation((c[0], c[1], sum(JAW_Z[half]) / 2))


def apply_clearances(P):
    tools = {"right_shell": [neck_tool()], "ankle_left": [ankle_rim(24), ankle_floor("left")], "ankle_right": [ankle_rim(14), ankle_floor("right")],
             "bottom_head_shell": [jaw_tool("bottom")], "top_head_shell": [jaw_tool("top")]}
    for n, cuts in tools.items():
        m, color = P[f"part__{n}"]
        for t in cuts: m = m.difference(t)
        if n.startswith("ankle"): m = arc_floor(m, n[6:])
        assert m.is_volume and m.body_count == 1, n
        P[f"part__{n}"] = (m, color)
