"""Convert the Microquack assembly GLB into a MuJoCo MJCF model.

Kinematics come straight from the GLB: every node whose extras carry `microduck_joint`
is a revolute joint rotating about its local +Y, with the node's rest transform as the
zero position. Masses are ESTIMATES - replace them with weighed values: printed parts use the
slicer's filament weight (print_weights.json), the rest MASS_RULES, and WIRES_G adds the cables.
The `imu` site sits on the BNO055 chip of the `electronics__imu` stand-in, unrotated.

Usage, from the repo root (needs trimesh numpy scipy pygltflib mujoco fast_simplification):
    python sim/glb_to_mjcf.py            # reads frontend/models/microquack-e5.glb and walk_cycle.json
    python sim/glb_to_mjcf.py MODEL.glb WALK.json
microquack-e5.glb is the current hardware (E5), written by hardware/experimental/E5/make_site_model.py.
The older V5 model is hardware/experimental/E5/source/microquack-v5.glb; its battery pack and button still have mass rules below.
Writes microquack.xml, scene.xml and meshes/*.stl in this folder.
"""
import collections, json, os, sys
import numpy as np, trimesh
from pygltflib import GLTF2
from scipy.spatial.transform import Rotation as R

OUT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(OUT)
GLB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "frontend", "models", "microquack-e5.glb")
WALK = sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO, "frontend", "models", "walk_cycle.json")
os.makedirs(os.path.join(OUT, "meshes"), exist_ok=True)

# glTF is +Y up, +X forward, +Z = robot right, millimetres.
# MuJoCo convention used here: +Z up, +X forward, +Y = robot left, metres.
C = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)
MM = 1e-3

# ---- mass rules (grams). Printed parts: filament weight per part from Bambu Studio, without
# supports, at the settings of hardware/make_bambu_plates.py. A part missing from the file, or whose
# shape has changed since it was sliced, falls back to volume * density * effective fill. ---------
PRINT_WEIGHTS = json.load(open(os.path.join(OUT, "print_weights.json"), encoding="utf-8"))["parts"]
ONE_PIECE = {f"ankle_bearing_outer_keeper_{s}": "ankle_keeper_base" for s in ("left", "right")}  # printed as base + shim
SHIM_G = 0.1
PRINT_DENSITY = 1.24e-3      # g/mm^3 (PLA). PETG ~1.27, TPU ~1.21
PRINT_FILL = 0.60            # effective solid fraction (walls + infill); tune to weighed parts
STEEL_DENSITY = 7.85e-3      # g/mm^3: screws, bearings, fastener sets, steel caps
TPU_PARTS = ("jaw_soft", "soft_mouth_top", "sole_")
STEEL_PARTS = ("bearing_inner_cap",)   # part__ nodes cut from 1 mm steel, not printed (docs/BUILD.md)
MASS_RULES = [               # (substring in node name, fixed mass in g); first match wins
    # Electronics stand-ins in the GLB. Weigh yours and edit.
    ("electronics__pack", 100.0),     # 2S1P: 2 x Molicel P30B (47 g max each) + ~6 g BMS, nickel strip, leads
    ("electronics__pi", 12.0),        # Pi Zero 2 W (10 g bare) + soldered GPIO leads + SD card
    ("electronics__adapter", 16.0),   # Waveshare Bus Servo Adapter (A), Waveshare spec
    ("electronics__imu", 3.0),        # Adafruit BNO055 (2472)
    ("electronics__cell", 47.0),      # Molicel P30B, 47 g max each
    ("electronics__holder", 12.0),    # 2 x 18650 spring holder (guess)
    ("electronics__bms", 5.0),        # 2S BMS (guess)
    ("electronics__switch", 3.0),     # slide switch (guess)
    ("electronics__ubec", 11.0),      # 4 A UBEC (guess, from similar ones)
    ("electronics__wago_3", 4.0),     # WAGO 221-415, data sheet
    ("electronics__wago", 2.5),       # WAGO 221-413, data sheet
    ("electronics__speaker", 3.0),    # Adafruit 3923; its page says 3 g, its data sheet 1.4 g
    ("electronics__amp", 3.0),        # Adafruit 3006: 1.2 g, plus screw terminal and header (guess)
    ("electronics__camera", 3.0),     # Camera Module 2
    ("electronics__charger", 3.0),    # 2S USB-C charger board (guess)
    ("electronics__button", 12.0),    # 16 mm metal LED push button with nut (guess)
    ("SG92R", 9.0),
    ("camera lens", 3.0),
]
# Cables and plugs, not drawn as model nodes (guesses): body -> (grams, centre in the GLB's frame, mm).
WIRES_G = {
    "trunk": (14.0, (-25, 130, 0)), "neck_pitch": (8.0, (25, 210, 0)), "head_roll": (10.0, (25, 300, 0)),
    "left_hip_pitch": (3.0, (-20, 90, -80)), "right_hip_pitch": (3.0, (-20, 90, 80)),
    "left_knee": (2.0, (-42, 45, -60)), "right_knee": (2.0, (-42, 45, 60)),
}
WIRE_SPREAD = 0.010          # m, radius of gyration given to each cable bundle
STS3215_BODY_G = 55.0        # STS3215 bodies; horns and horn discs are 2 g (component_mass)
IMU_NODE = "electronics__imu"  # BNO055 stand-in: board + chip + parts, one vertex-coloured mesh

# ---- actuator prior: Open Duck Mini v2 identified STS3215 params (7.4 V) ---------------
STS = dict(damping=0.56, frictionloss=0.068, armature=0.027, kp=17.11, force=3.23)

# Limits not present in the GLB are placeholders - measure on hardware.
PLACEHOLDER_LIMITS_DEG = {
    "hip_yaw": (-45, 45), "ankle": (-90, 90), "neck_pitch": (-60, 90),
    "head_pitch": (-90, 90), "head_yaw": (-90, 90), "head_roll": (-45, 45),
}

g = GLTF2().load(GLB)
par = {c: i for i, n in enumerate(g.nodes) for c in (n.children or [])}


def local(n):
    M = np.eye(4)
    if n.matrix:
        return np.array(n.matrix).reshape(4, 4).T
    if n.rotation:
        M[:3, :3] = R.from_quat(n.rotation).as_matrix()
    if n.scale:
        M[:3, :3] = M[:3, :3] @ np.diag(n.scale)
    if n.translation:
        M[:3, 3] = n.translation
    return M


def world(i):
    M = local(g.nodes[i]); p = par.get(i)
    while p is not None:
        M = local(g.nodes[p]) @ M; p = par.get(p)
    return M


def to_mj(W):
    """glTF world 4x4 (mm) -> (R, p) in MuJoCo world (m)."""
    return C @ W[:3, :3], C @ W[:3, 3] * MM


def joint_ancestor(i):
    p = i
    while p is not None and "microduck_joint" not in (g.nodes[p].extras or {}):
        p = par.get(p)
    return p


# ---- bodies ------------------------------------------------------------------------
root_idx = next(i for i, n in enumerate(g.nodes) if (n.extras or {}).get("microduck_root"))
frames, parent, limits = {}, {}, {}
_, p_root = to_mj(world(root_idx))
frames["trunk"] = (np.eye(3), p_root)   # trunk frame aligned with world: x fwd, y left, z up
for i, n in enumerate(g.nodes):
    e = n.extras or {}
    if "microduck_joint" in e:
        name = e["microduck_joint"]
        assert e.get("microduck_axis") == "y" and abs(e.get("microduck_rest_rad", 0)) < 1e-9
        frames[name] = to_mj(world(i))
        pa = joint_ancestor(par.get(i))
        parent[name] = g.nodes[pa].extras["microduck_joint"] if pa is not None else "trunk"
        if "validated_motion_limits_deg" in e:
            limits[name] = tuple(e["validated_motion_limits_deg"])

name_to_idx = {}
for i, n in enumerate(g.nodes):
    name_to_idx.setdefault(n.name, i)

scene = trimesh.load(GLB, force="scene")
parts = collections.defaultdict(list)    # body -> [(mesh name, mesh in MuJoCo world m)]
for nm in scene.graph.nodes_geometry:
    T, geom = scene.graph[nm]
    m = scene.geometry[geom].copy()
    m.apply_transform(T)
    m.vertices = (C @ m.vertices.T).T * MM
    pa = joint_ancestor(name_to_idx[nm])
    body = g.nodes[pa].extras["microduck_joint"] if pa is not None else "trunk"
    parts[body].append((nm, m))


def component_mass(nm, m):
    """Mass (g) of one GLB mesh node."""
    if nm.startswith("STS3215 servo"):
        if "output horn" in nm or m.extents.max() < 0.03:
            return 2.0                                   # horn / passive horn disc
        return STS3215_BODY_G
    for key, grams in MASS_RULES:
        if key in nm:
            return grams
    if nm.startswith("electronics__"):
        raise SystemExit(f"no mass rule for {nm}: add one to MASS_RULES")
    vol_mm3 = abs(m.volume) / MM**3
    # part__ before the steel test: printed parts named "*bearing*" (trunk bearing frames,
    # outer keepers) are PLA, not steel.
    if nm.startswith("part__"):
        if any(t in nm for t in STEEL_PARTS):
            return vol_mm3 * STEEL_DENSITY
        part = nm.removeprefix("part__")
        w = PRINT_WEIGHTS.get(ONE_PIECE.get(part, part))
        if part in ONE_PIECE and w:
            return w["grams"] + SHIM_G
        if w and abs(vol_mm3 - w["volume_mm3"]) < 0.01 * w["volume_mm3"]:
            return w["grams"]
        print(f"  {part}: no slicer weight for this shape, using {PRINT_FILL:.0%} fill")
        dens = 1.21e-3 if any(t in nm for t in TPU_PARTS) else PRINT_DENSITY
        return vol_mm3 * dens * PRINT_FILL
    if any(k in nm.lower() for k in ("screw", "bearing", "washer", " nut")) or nm.startswith("reference__"):
        return min(vol_mm3 * STEEL_DENSITY, 15.0)        # steel hardware (reference__ = fastener sets)
    return vol_mm3 * PRINT_DENSITY * PRINT_FILL


def body_inertial(body):
    Rb, pb = frames[body]
    tot, com_acc, comps = 0.0, np.zeros(3), []
    for nm, m in parts[body]:
        mass = component_mass(nm, m) * 1e-3              # kg
        hull = m.convex_hull                              # robust solid for distribution
        c = hull.center_mass
        I = hull.moment_inertia / max(hull.volume, 1e-12) * mass   # about c, world axes
        comps.append((mass, c, I)); tot += mass; com_acc += mass * c
    if body in WIRES_G:
        grams, at = WIRES_G[body]
        mass, c = grams * 1e-3, C @ np.array(at, float) * MM
        comps.append((mass, c, np.eye(3) * mass * WIRE_SPREAD**2)); tot += mass; com_acc += mass * c
    com = com_acc / tot
    Itot = np.zeros((3, 3))
    for mass, c, I in comps:
        d = c - com
        Itot += I + mass * (np.dot(d, d) * np.eye(3) - np.outer(d, d))
    Il = Rb.T @ Itot @ Rb
    return tot, Rb.T @ (com - pb), Il


STL_MAX_FACES = 195_000      # MuJoCo's STL reader takes at most 200 000 faces per file


def decimate(m, faces):
    m = m.copy()
    m.merge_vertices(merge_tex=True, merge_norm=True)       # no seams locking the decimation
    return m.simplify_quadric_decimation(face_count=faces)  # needs `pip install fast_simplification`


PRINTED_SHARE = 8            # a printed part may keep this many times the faces of a servo, board or screw


def fit_faces(meshes, share, budget):
    """Decimate only the densest part meshes, to one shared face cap, until the total fits `budget`.

    `share` scales the cap for each part, so the visible shells stay smooth and the screws give way.

    Parts under the cap stay exact. The decimator can stop short of a cap (one pass takes the
    STS3215 cases from 159 k to about 28 k faces, not lower), so such a part keeps what it reached
    and the other parts share the remaining budget. Used for the exported visual/hull mesh only;
    inertials use the full-resolution parts.
    """
    meshes, stuck, share = list(meshes), set(), np.asarray(share)
    for _ in range(8):
        n = np.array([len(m.faces) for m in meshes])
        if n.sum() <= budget:
            return meshes
        free = [i for i in range(len(meshes)) if i not in stuck]
        if not free:
            break
        room, nf, sf = budget - n[list(stuck)].sum(), n[free], share[free]
        lo, hi = 1, int(nf.max())
        while lo < hi:                               # largest cap with sum(min(nf, cap * sf)) <= room
            mid = (lo + hi + 1) // 2
            lo, hi = (mid, hi) if np.minimum(nf, mid * sf).sum() <= room else (lo, mid - 1)
        for i in free:
            cap = int(lo * share[i])
            if n[i] > cap:
                meshes[i] = decimate(meshes[i], cap)
                if len(meshes[i].faces) > cap:
                    stuck.add(i)
    raise SystemExit(f"could not decimate the mesh to {budget} faces")


def export_mesh(body):
    Rb, pb = frames[body]
    meshes = fit_faces([mm for _, mm in parts[body]],
                       [PRINTED_SHARE if nm.startswith("part__") else 1 for nm, _ in parts[body]], STL_MAX_FACES)
    m = trimesh.util.concatenate(meshes)
    m.vertices = (Rb.T @ (m.vertices - pb).T).T
    n_full = sum(len(mm.faces) for _, mm in parts[body])
    if len(m.faces) < n_full:
        assert len(m.faces) <= 200_000, (body, len(m.faces))
        print(f"  {body}: {n_full} -> {len(m.faces)} faces (MuJoCo STL limit; densest parts decimated)")
    fn = f"{body}.stl"
    m.export(os.path.join(OUT, "meshes", fn))
    return fn


def rel(child):
    Rp, pp = frames[parent[child]]
    Rc, pc = frames[child]
    return Rp.T @ (pc - pp), Rp.T @ Rc


def fmt(v):
    return " ".join(f"{x:.6g}" for x in v)


def quat(Rm):
    x, y, z, w = R.from_matrix(Rm).as_quat()
    return fmt([w, x, y, z])


# A touch sensor counts a contact whose point lies inside its site, or whose normal ray, cast from
# the point away from the body, hits it. Floor contacts sit on the foot box's bottom corners, so the
# site is the foot box grown by this margin (m), which also reaches a little below the sole.
FOOT_SITE_MARGIN = 0.002


def foot_box(body):
    """Axis-aligned (world) box around the sole, expressed in the ankle body frame."""
    sole = next(m for nm, m in parts[body] if nm.startswith("part__sole"))
    lo, hi = sole.bounds
    c, half = (lo + hi) / 2, (hi - lo) / 2
    Rb, pb = frames[body]
    return Rb.T @ (c - pb), Rb.T, half


def imu_site_pos():
    """BNO055 chip centre in the trunk frame (m), from the IMU_NODE stand-in.

    The stand-in is one vertex-coloured mesh (board, chip, other parts, pads); its chip is
    the darkest colour. The site stays unrotated: trunk frame = x forward, y left, z up, as Open Duck's.
    """
    if IMU_NODE not in name_to_idx:
        raise SystemExit(f"{IMU_NODE} is not in the GLB: cannot place the imu site")
    if joint_ancestor(name_to_idx[IMU_NODE]) is not None:
        raise SystemExit(f"{IMU_NODE} is not on the trunk")
    T, geom = scene.graph[IMU_NODE]
    src = scene.geometry[geom]                    # .copy() would drop the vertex colours
    v = (C @ trimesh.transform_points(src.vertices, T).T).T * MM
    va = getattr(src.visual, "vertex_attributes", None) or {}
    col = va["color"] if "color" in va else (src.visual.vertex_colors if src.visual.kind == "vertex" else None)
    if col is None:
        print(f"WARNING: {IMU_NODE} has no vertex colours; imu site at the board's bounding-box centre")
        chip = v
    else:
        shade = np.asarray(col, float)[:, :3].sum(axis=1)
        chip = v[np.isclose(shade, shade.min())]
    Rt, pt = frames["trunk"]
    return Rt.T @ ((chip.min(axis=0) + chip.max(axis=0)) / 2 - pt)


walk = json.load(open(WALK))
track_order = [t["joint"] for t in sorted(walk["tracks"], key=lambda t: t["frame_index"])]
defaults = {t["joint"]: t["policy_default_rad"] for t in walk["tracks"]}
# The captured policy stands with each hip rolled 5 deg outward, which tilts each sole 5 deg so the duck
# stands on the outer edges of its feet. With no ankle roll, the only way to put the soles flat is hip roll 0.
for j in defaults:
    if j.endswith("_hip_roll"):
        defaults[j] = 0.0
children = collections.defaultdict(list)
for j in track_order:                       # emit children in walk-cycle order => qpos order matches
    children[parent[j]].append(j)


def lim_for(j):
    if j in limits:
        return limits[j], ""
    key = next(k for k in PLACEHOLDER_LIMITS_DEG if k in j)
    return PLACEHOLDER_LIMITS_DEG[key], "  <!-- PLACEHOLDER range: measure on hardware -->"


lines, report = [], []
imu_pos = np.round(imu_site_pos(), 4) + 0.0     # 0.1 mm; "+ 0.0" turns -0 into 0


def emit(body, depth):
    ind = "  " * depth
    if body == "trunk":
        lines.append(f'{ind}<body name="trunk" pos="0 0 0">')
        lines.append(f'{ind}  <freejoint name="root"/>')
        lines.append(f'{ind}  <site name="imu" pos="{fmt(imu_pos)}" size="0.005"/>  '
                     f'<!-- BNO055 chip ({IMU_NODE}), unrotated: x forward, y left, z up -->')
    else:
        p, Rm = rel(body)
        lines.append(f'{ind}<body name="{body}" pos="{fmt(p)}" quat="{quat(Rm)}">')
        (lo, hi), note = lim_for(body)
        lines.append(f'{ind}  <joint name="{body}" class="sts3215" axis="0 1 0" range="{lo} {hi}"/>{note}')
    mass, com, I = body_inertial(body)
    report.append((body, mass, com))
    lines.append(f'{ind}  <inertial pos="{fmt(com)}" mass="{mass:.5g}" '
                 f'fullinertia="{fmt([I[0,0],I[1,1],I[2,2],I[0,1],I[0,2],I[1,2]])}"/>')
    export_mesh(body)
    lines.append(f'{ind}  <geom class="visual" mesh="{body}"/>')
    if body.endswith("ankle"):
        side = body.split("_")[0]
        p, Rm, half = foot_box(body)
        lines.append(f'{ind}  <geom name="{side}_foot" class="foot" type="box" size="{fmt(half)}" '
                     f'pos="{fmt(p)}" quat="{quat(Rm)}"/>')
        lines.append(f'{ind}  <site name="{side}_foot" type="box" size="{fmt(half + FOOT_SITE_MARGIN)}" '
                     f'pos="{fmt(p)}" quat="{quat(Rm)}" group="3" rgba="0.9 0.3 0.3 0.3"/>  '
                     f'<!-- touch zone: foot box + {FOOT_SITE_MARGIN * 1000:g} mm -->')
    else:
        lines.append(f'{ind}  <geom class="collision" mesh="{body}"/>')
    for c in children[body]:
        emit(c, depth + 1)
    lines.append(f"{ind}</body>")


emit("trunk", 2)
bodies_xml = "\n".join(lines)
mesh_assets = "\n".join(f'    <mesh name="{b}" file="{b}.stl"/>' for b, *_ in report)
acts = "\n".join(f'    <position name="{j}" joint="{j}" class="sts3215"/>' for j in track_order)
sensors = "\n".join([
    '    <gyro name="gyro" site="imu"/>',
    '    <accelerometer name="accelerometer" site="imu"/>',
    '    <framequat name="orientation" objtype="site" objname="imu"/>',
    '    <framelinvel name="local_linvel" objtype="site" objname="imu"/>',
    '    <touch name="left_foot_contact" site="left_foot"/>',
    '    <touch name="right_foot_contact" site="right_foot"/>',
])
f = STS
model = f"""<!-- Generated by sim/glb_to_mjcf.py from {os.path.basename(GLB)}. Masses are estimates. -->
<mujoco model="microquack">
  <compiler angle="degree" meshdir="meshes" autolimits="true"/>
  <option timestep="0.002" iterations="10"/>

  <default>
    <mesh inertia="shell"/>
    <default class="sts3215">
      <!-- Prior: Open Duck Mini v2 system-identified STS3215 values. Re-identify for Microquack. -->
      <joint damping="{f['damping']}" frictionloss="{f['frictionloss']}" armature="{f['armature']}"/>
      <position kp="{f['kp']}" kv="0" forcerange="-{f['force']} {f['force']}" inheritrange="1"/>
    </default>
    <default class="visual">
      <geom type="mesh" contype="0" conaffinity="0" group="2" density="0" rgba="0.75 0.85 0.9 1"/>
    </default>
    <default class="collision">
      <!-- hulls touch the floor only (no self-collision); used for falls -->
      <geom type="mesh" contype="0" conaffinity="1" group="3" density="0"/>
    </default>
    <default class="foot">
      <geom contype="0" conaffinity="1" group="3" density="0" friction="0.8 0.02 0.01"
            solref="0.004 1" priority="1" condim="4"/>
    </default>
  </default>

  <asset>
{mesh_assets}
  </asset>

  <worldbody>
{bodies_xml}
  </worldbody>

  <actuator>
{acts}
  </actuator>

  <sensor>
{sensors}
  </sensor>
</mujoco>
"""
open(os.path.join(OUT, "microquack.xml"), "w", encoding="utf-8").write(model)

# ---- scene with floor + standing keyframe (feet on ground) -----------------------------
import mujoco
mdl = mujoco.MjModel.from_xml_path(os.path.join(OUT, "microquack.xml"))
dat = mujoco.MjData(mdl)
for j in track_order:
    dat.qpos[mdl.jnt_qposadr[mdl.joint(j).id]] = defaults[j]
dat.qpos[3:7] = [1, 0, 0, 0]
mujoco.mj_kinematics(mdl, dat)
zs = []
for gname in ("left_foot", "right_foot"):
    gid = mdl.geom(gname).id
    Rg, cg, hs = dat.geom_xmat[gid].reshape(3, 3), dat.geom_xpos[gid], mdl.geom_size[gid]
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                zs.append((cg + Rg @ (hs * [sx, sy, sz]))[2])
z0 = dat.qpos[2] - min(zs) + 0.001
qpos = dat.qpos.copy(); qpos[2] = z0
ctrl = [defaults[j] for j in track_order]
scene_xml = f"""<mujoco model="microquack scene">
  <include file="microquack.xml"/>
  <statistic center="0 0 0.2" extent="0.6"/>
  <visual><headlight diffuse="0.6 0.6 0.6" ambient="0.3 0.3 0.3"/><global azimuth="150" elevation="-20"/></visual>
  <asset>
    <texture type="2d" name="grid" builtin="checker" rgb1="0.2 0.3 0.4" rgb2="0.1 0.2 0.3" width="300" height="300"/>
    <material name="grid" texture="grid" texrepeat="8 8" reflectance="0.1"/>
  </asset>
  <worldbody>
    <light pos="0 0 2" dir="0 0 -1"/>
    <geom name="floor" type="plane" size="0 0 0.05" material="grid" contype="1" conaffinity="1"/>
  </worldbody>
  <keyframe>
    <key name="home" qpos="{fmt(qpos)}" ctrl="{fmt(ctrl)}"/>
  </keyframe>
</mujoco>
"""
open(os.path.join(OUT, "scene.xml"), "w", encoding="utf-8").write(scene_xml)

print("joint/actuator order:", track_order)
print("estimated masses (kg):")
for b, m, _ in report:
    print(f"  {b:16s} {m:.3f}")
print(f"  TOTAL            {sum(m for _, m, _ in report):.3f}")
print("trunk COM in trunk frame (m):", fmt(report[0][2]))
print("imu site in trunk frame (m):", fmt(imu_pos))
print("home trunk height (m):", round(z0, 4))
