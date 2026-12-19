"""Scenes for the Microquack MuJoCo model: the flat floor, a generated park and the 120 iTHOR rooms.

    python sim/scenes.py fetch                    # once: download and unpack iTHOR + THOR objects (2.1 GB)
    python sim/scenes.py list                     # every scene name
    python sim/scenes.py check flat park ithor/FloorPlan201
    python sim/scenes.py check all                # every scene: about 10 minutes
    python sim/run.py --scene ithor/FloorPlan201  # open one in the viewer

Scene names:

* ``flat``: ``sim/scene.xml``, the checker floor.
* ``park``: 8 x 8 m of uneven grass, a hill, a 2 cm curb onto a path, trees, a bench and rocks,
  generated here at a 17 cm robot's scale.
* ``ithor/FloorPlan<N>``: AI2-THOR rooms as tuned for MuJoCo by MolmoSpaces (allenai/molmospaces,
  scenes and objects CC BY 4.0). 1-30 kitchens, 201-230 living rooms, 301-330 bedrooms,
  401-430 bathrooms. The duck starts on the most open patch of floor, facing the longest free line.

Downloads go to ``~/.cache/microquack`` (set ``MICROQUACK_ASSETS`` to move them); nothing goes into the
repository. The robot is never edited: each scene attaches ``sim/microquack.xml`` as it is and uses its
physics settings (2 ms step, 10 solver iterations), so the duck behaves the same everywhere.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
ROBOT_XML = HERE / "microquack.xml"
FLAT_XML = HERE / "scene.xml"
ASSETS = Path(os.environ.get("MICROQUACK_ASSETS", Path.home() / ".cache" / "microquack"))
MOLMO = ASSETS / "molmospaces"
HF = "https://huggingface.co/datasets/allenai/molmospaces"
# (folder in the Hugging Face dataset, where it is unpacked under MOLMO)
DATASETS = (
    ("mujoco/scenes/ithor/20251217", "scenes/ithor"),
    ("mujoco/objects/thor/20251117", "objects/thor"),
)
ITHOR = MOLMO / "scenes" / "ithor"

# Collision bits. The robot's own hulls are contype 0 / conaffinity 1 (floor only, no self-collision).
# MolmoSpaces rooms use contype 8 for walls and floors, 1 for loose objects and 0 / conaffinity 7 for
# doors and drawers, so in a room the robot gets contype 4 (seen by all three) and conaffinity 1 | 8.
# 4 & 9 == 0, so the robot still never collides with itself.
ROOM_ROBOT_CONTYPE, ROOM_ROBOT_CONAFFINITY = 4, 9
COLLISION_GROUPS = np.array([0, 0, 0, 1, 1, 0], dtype=np.uint8)  # room collision geoms are groups 3 and 4


# ----------------------------------------------------------------------------------------------
# Download
# ----------------------------------------------------------------------------------------------

_BAD = re.compile(r'[<>:"|?*]')


def safe_part(part: str) -> str:
    """A path segment Windows accepts. Some THOR files have ':' in their names."""
    return _BAD.sub("_", part).rstrip(" .") or "_"


def safe_path(path: str) -> str:
    return "/".join(p if p in ("", ".", "..") else safe_part(p) for p in path.split("/"))


def _get(url: str, dest: Path, size: int) -> None:
    """Download with resume; the shards are 0.5-1.6 GB."""
    have = dest.stat().st_size if dest.exists() else 0
    if have == size:
        return
    if have > size:
        dest.unlink()
        have = 0
    req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
    with urllib.request.urlopen(req) as r, open(dest, "ab" if have else "wb") as f:
        start, done = time.time(), have
        while chunk := r.read(1 << 22):
            f.write(chunk)
            done += len(chunk)
            print(f"\r  {dest.name}: {done / 1e9:.2f} / {size / 1e9:.2f} GB "
                  f"({(done - have) / 1e6 / max(time.time() - start, 1e-3):.0f} MB/s)", end="", flush=True)
    print()
    if dest.stat().st_size != size:
        raise RuntimeError(f"{dest.name}: got {dest.stat().st_size} bytes, expected {size}; run fetch again")


def _unpack(blob: bytes, dest: Path) -> int:
    """Unpack one .tar.zst into dest with Windows-safe names. Returns the number of files."""
    import zstandard

    root = dest.resolve()
    count = 0
    with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(blob)) as raw, tarfile.open(fileobj=raw, mode="r|") as tar:
        for member in tar:
            if not member.isfile():
                continue
            target = (dest / safe_path(member.name)).resolve()
            if root not in target.parents:
                raise RuntimeError(f"archive entry outside {dest}: {member.name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            data = tar.extractfile(member).read()
            if target.suffix == ".xml":  # file="..." paths must match the renamed files
                text = data.decode("utf-8")
                text = re.sub(r'file="([^"]*)"', lambda m: f'file="{safe_path(m.group(1))}"', text)
                data = text.encode("utf-8")
            target.write_bytes(data)
            count += 1
    return count


def fetch(keep_shards: bool = False) -> None:
    shards = MOLMO / "_shards"
    shards.mkdir(parents=True, exist_ok=True)
    for folder, into in DATASETS:
        dest = MOLMO / into
        marker = dest / f".unpacked-{folder.replace('/', '_')}"
        if marker.exists():
            print(f"{folder}: already unpacked in {dest}")
            continue
        with urllib.request.urlopen(f"{HF}/resolve/main/{folder}/arrow_table.json") as r:
            table = json.load(r)
        with urllib.request.urlopen(f"https://huggingface.co/api/datasets/allenai/molmospaces/tree/main/{folder}/shards") as r:
            sizes = {Path(e["path"]).name: (e.get("lfs") or {}).get("size", e["size"]) for e in json.load(r)}
        print(f"{folder}: {len(table)} archives in {len(sizes)} shard(s), {sum(sizes.values()) / 1e9:.2f} GB")
        local = {}
        for name, size in sorted(sizes.items()):
            path = shards / f"{folder.replace('/', '_')}_{name}"
            _get(f"{HF}/resolve/main/{folder}/shards/{name}", path, size)
            local[int(Path(name).stem)] = path
        files = 0
        for i, entry in enumerate(table, 1):
            with open(local[entry["shard_id"]], "rb") as f:
                f.seek(entry["offset"])
                files += _unpack(f.read(entry["size"]), dest)
            print(f"\r  unpacking {i}/{len(table)}: {entry['path'][:60]:<60}", end="", flush=True)
        print(f"\n  {files} files in {dest}")
        marker.write_text(json.dumps({"source": f"{HF}/tree/main/{folder}", "archives": len(table)}))
        if not keep_shards:
            for path in local.values():
                path.unlink()
    print(f"iTHOR rooms: {len(ithor_rooms())}")


# ----------------------------------------------------------------------------------------------
# Building scenes
# ----------------------------------------------------------------------------------------------


def ithor_rooms() -> list[str]:
    if not ITHOR.exists():
        return []
    rooms = [p.name[: -len("_physics.xml")] for p in ITHOR.glob("FloorPlan*_physics.xml")]
    return sorted(rooms, key=lambda r: int(re.sub(r"\D", "", r)))


def names() -> list[str]:
    return ["flat", "park"] + [f"ithor/{r}" for r in ithor_rooms()]


def home_pose() -> tuple[np.ndarray, np.ndarray, list[str], list[str]]:
    """The robot's home keyframe from scene.xml: qpos (21), ctrl (14), joint names, actuator names."""
    m = mujoco.MjModel.from_xml_path(str(FLAT_XML))
    k = m.key("home").id
    joints = [m.joint(i).name for i in range(m.njnt)]
    acts = [m.actuator(i).name for i in range(m.nu)]
    return m.key_qpos[k].copy(), m.key_ctrl[k].copy(), joints, acts


def robot_root(model: mujoco.MjModel) -> tuple[int, int]:
    """qpos and qvel addresses of the robot's free joint, whatever else is in the scene."""
    j = model.joint("root").id
    return int(model.jnt_qposadr[j]), int(model.jnt_dofadr[j])


def _use_robot_physics(spec: mujoco.MjSpec) -> None:
    """Give another spec the robot's solver settings, so attaching it raises no conflicts."""
    robot = mujoco.MjSpec.from_file(str(ROBOT_XML))
    for field in ("timestep", "iterations", "integrator", "cone", "impratio", "noslip_iterations", "jacobian",
                  "solver", "tolerance", "ls_iterations", "ls_tolerance", "ccd_iterations", "ccd_tolerance",
                  "enableflags", "disableflags", "gravity"):
        setattr(spec.option, field, getattr(robot.option, field))


def _base_spec(contype: int = 0, conaffinity: int = 1) -> mujoco.MjSpec:
    """scene.xml without its floor and keyframe: the robot at the origin, facing +x, with its own names."""
    spec = mujoco.MjSpec.from_file(str(FLAT_XML))
    spec.delete(spec.geom("floor"))
    spec.delete(spec.key("home"))
    for g in spec.geoms:
        if g.conaffinity:  # the collision hulls and feet; visual geoms stay 0 / 0
            g.contype, g.conaffinity = contype, conaffinity
    return spec


def _add_home_key(spec: mujoco.MjSpec) -> mujoco.MjModel:
    """Compile, then add a 'home' keyframe: the robot in scene.xml's home pose, everything else as authored."""
    model = spec.compile()
    qpos, ctrl, joints, acts = home_pose()
    full_q = model.qpos0.copy()
    full_c = np.zeros(model.nu)
    flat = mujoco.MjModel.from_xml_path(str(FLAT_XML))
    for name in joints:
        j = flat.joint(name).id
        a, b = flat.jnt_qposadr[j], model.jnt_qposadr[model.joint(name).id]
        n = 7 if flat.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE else 1
        full_q[b : b + n] = qpos[a : a + n]
    for i, name in enumerate(acts):
        full_c[model.actuator(name).id] = ctrl[i]
    spec.add_key(name="home", qpos=full_q.tolist(), ctrl=full_c.tolist())
    return spec.compile()


def flat_spec() -> tuple[mujoco.MjSpec, dict]:
    return mujoco.MjSpec.from_file(str(FLAT_XML)), {}


def park_spec(seed: int = 0) -> tuple[mujoco.MjSpec, dict]:
    """Uneven grass with a hill, a curb, trees, a bench and rocks, sized for a 17 cm robot."""
    rng = np.random.default_rng(seed)
    half, cell = 4.0, 0.02
    n = int(2 * half / cell) + 1
    x = np.linspace(-half, half, n)
    X, Y = np.meshgrid(x, x)  # row = y, column = x, as MuJoCo lays out hfield data
    h = np.zeros_like(X)
    for _ in range(8):  # rolling ground: bumps 2-5 cm high, 0.5-1.5 m across
        cx, cy = rng.uniform(-half, half, 2)
        h += rng.uniform(-0.05, 0.05) * np.exp(-((X - cx) ** 2 + (Y - cy) ** 2) / (2 * rng.uniform(0.5, 1.5) ** 2))
    fine = rng.normal(0, 1, X.shape)  # grass tufts: about 4 mm, a few cm wide
    k = np.exp(-np.arange(-3, 4) ** 2 / 2.0)
    k /= k.sum()
    for axis in (0, 1):
        fine = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), axis, fine)
    h += 0.004 * fine / fine.std()
    hill = np.clip((X - 1.5) / 2.0, 0, 1) * np.clip((2.5 - np.abs(Y - 1.5)) / 0.5, 0, 1)
    h += 0.21 * hill  # a 6 deg slope up to a 21 cm plateau: x 1.5-3.5 m, y -0.5-3.5 m
    h *= np.clip((np.hypot(X, Y) - 0.4) / 0.6, 0, 1)  # level start patch, 0.4 m radius, at height 0
    h *= np.clip((np.abs(Y + 2.0) - 0.45) / 0.5, 0, 1)  # grass level with z = 0 beside the path
    lo, hi = h.min(), h.max()

    spec = _base_spec()
    spec.modelname = "microquack park"
    spec.stat.center, spec.stat.extent = [0, 0, 0.2], 0.6
    spec.visual.headlight.diffuse, spec.visual.headlight.ambient = [0.5, 0.5, 0.5], [0.3, 0.3, 0.3]
    spec.add_texture(name="sky", type=mujoco.mjtTexture.mjTEXTURE_SKYBOX, builtin=mujoco.mjtBuiltin.mjBUILTIN_GRADIENT,
                     rgb1=[0.55, 0.75, 0.95], rgb2=[0.95, 0.97, 1.0], width=512, height=3072)
    spec.add_texture(name="grass", type=mujoco.mjtTexture.mjTEXTURE_2D, builtin=mujoco.mjtBuiltin.mjBUILTIN_FLAT,
                     rgb1=[0.28, 0.5, 0.2], rgb2=[0.2, 0.38, 0.14], mark=mujoco.mjtMark.mjMARK_RANDOM,
                     markrgb=[0.4, 0.62, 0.25], random=0.3, width=512, height=512)
    grass = spec.add_material(name="grass", texrepeat=[24, 24])
    grass.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "grass"
    spec.add_material(name="path", rgba=[0.62, 0.6, 0.56, 1])
    spec.add_material(name="bark", rgba=[0.4, 0.28, 0.18, 1])
    spec.add_material(name="leaves", rgba=[0.2, 0.45, 0.18, 1])
    spec.add_material(name="wood", rgba=[0.55, 0.38, 0.22, 1])
    spec.add_material(name="rock", rgba=[0.5, 0.5, 0.48, 1])
    spec.add_hfield(name="terrain", size=[half, half, hi - lo, 0.05], nrow=n, ncol=n,
                    userdata=((h - lo) / (hi - lo)).ravel().tolist())
    world = spec.worldbody
    world.add_light(pos=[0, 0, 5], dir=[0.3, 0.2, -1], type=mujoco.mjtLightType.mjLIGHT_DIRECTIONAL, diffuse=[0.7, 0.7, 0.7], castshadow=1)

    def ground(px, py):
        i, j = int(round((py + half) / cell)), int(round((px + half) / cell))
        return float(h[i, j])

    world.add_geom(name="terrain", type=mujoco.mjtGeom.mjGEOM_HFIELD, hfieldname="terrain", pos=[0, 0, lo],
                   material="grass", friction=[0.7, 0.02, 0.01], contype=1, conaffinity=1)
    # A paved path along y = -2, its top 2 cm above the grass beside it: a curb to step up.
    world.add_geom(name="path", type=mujoco.mjtGeom.mjGEOM_BOX, size=[half, 0.4, 0.1], pos=[0, -2.0, 0.02 - 0.1],
                   material="path", friction=[1.0, 0.02, 0.01], contype=1, conaffinity=1)
    for i, (px, py) in enumerate([(-2.2, 1.8), (2.6, -0.8), (-1.0, -3.2), (-3.0, -0.5)]):
        z = ground(px, py)
        world.add_geom(name=f"tree{i}", type=mujoco.mjtGeom.mjGEOM_CYLINDER, size=[0.09, 0.8], pos=[px, py, z + 0.75],
                       material="bark", contype=1, conaffinity=1)
        world.add_geom(name=f"tree{i}_leaves", type=mujoco.mjtGeom.mjGEOM_SPHERE, size=[0.7], pos=[px, py, z + 2.0],
                       material="leaves", contype=0, conaffinity=0, group=1)
    bx, by = -1.4, -1.35  # bench beside the path: seat 45 cm up, room to walk underneath
    z = ground(bx, by)
    world.add_geom(name="bench_seat", type=mujoco.mjtGeom.mjGEOM_BOX, size=[0.6, 0.2, 0.02], pos=[bx, by, z + 0.45],
                   material="wood", contype=1, conaffinity=1)
    for sx in (-0.55, 0.55):
        world.add_geom(name=f"bench_leg{'lr'[sx > 0]}", type=mujoco.mjtGeom.mjGEOM_BOX, size=[0.03, 0.18, 0.22],
                       pos=[bx + sx, by, z + 0.22], material="wood", contype=1, conaffinity=1)
    for i in range(10):  # rocks 2-8 cm across, half buried
        r = rng.uniform(0.01, 0.04)
        px, py = rng.uniform(-3.5, 3.5, 2)
        if np.hypot(px, py) < 1.0 or abs(py + 2.0) < 0.5:
            continue
        world.add_geom(name=f"rock{i}", type=mujoco.mjtGeom.mjGEOM_ELLIPSOID, size=[r * 1.3, r, r * 0.6],
                       pos=[px, py, ground(px, py)], euler=[0, 0, rng.uniform(0, np.pi)], material="rock",
                       contype=1, conaffinity=1)
    return spec, {}


PROBE_RADIUS, PROBE_TOP = 0.18, 0.4  # a cylinder a little bigger than the duck, 2-40 cm above the floor


def _room_probe(spec: mujoco.MjSpec):
    """The room alone plus a duck-sized cylinder that finds what the convex hulls really cover.

    The cylinder is a free body: MuJoCo skips contacts between two static bodies, and a mocap body
    counts as static, so a mocap probe would never touch the furniture."""
    spec = spec.copy()
    body = spec.worldbody.add_body(name="spawn_probe", pos=[0, 0, -10])
    body.add_freejoint(name="spawn_probe")
    body.add_geom(name="spawn_probe", type=mujoco.mjtGeom.mjGEOM_CYLINDER, size=[PROBE_RADIUS, PROBE_TOP / 2 - 0.01],
                  pos=[0, 0, PROBE_TOP / 2 + 0.01], contype=ROOM_ROBOT_CONTYPE, conaffinity=ROOM_ROBOT_CONAFFINITY,
                  group=5, rgba=[1, 0, 0, 0.3])
    model = spec.compile()
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    return model, data


def _ray(model, data, start, direction) -> float:
    geomid = np.zeros(1, dtype=np.int32)
    return mujoco.mj_ray(model, data, np.asarray(start, float), np.asarray(direction, float), COLLISION_GROUPS, True, -1, geomid)


def _probe_free(model, data, x: float, y: float, floor: float) -> bool:
    adr = model.jnt_qposadr[model.joint("spawn_probe").id]
    data.qpos[adr : adr + 7] = [x, y, floor, 1, 0, 0, 0]
    mujoco.mj_forward(model, data)
    probe = model.geom("spawn_probe").id
    return not any(probe in (c.geom1, c.geom2) for c in data.contact[: data.ncon])


def find_spawn(model: mujoco.MjModel, data: mujoco.MjData) -> dict:
    """The most open patch of floor inside the walls, with nothing overhead up to 1.2 m."""
    coll = np.isin(model.geom_group, [3, 4])
    lo, hi = data.geom_xpos[coll].min(axis=0), data.geom_xpos[coll].max(axis=0)
    top = 1.2  # MolmoSpaces floors are at z = 0; rays start under the ceiling and above the tables
    xs, ys = np.arange(lo[0], hi[0], 0.1), np.arange(lo[1], hi[1], 0.1)
    hits = []
    for px in xs:
        for py in ys:
            d = _ray(model, data, [px, py, top], [0, 0, -1])
            if d >= 0:
                hits.append((px, py, top - d))
    if not hits:
        raise RuntimeError("no floor found")
    angles = np.linspace(0, 2 * np.pi, 16, endpoint=False)
    dirs = np.stack([np.cos(angles), np.sin(angles), np.zeros_like(angles)], axis=1)

    def inside(px, py, z) -> bool:
        # A wall in at least 13 of 16 directions (doorways and windows leave gaps). The ground is an
        # infinite plane, and some rooms have their own floor above it, so outside must not count.
        return sum(_ray(model, data, [px, py, z + 1.0], v) >= 0 for v in dirs) >= 13

    # The floor is the most common height among points inside the walls, sampled on a 0.3 m grid.
    sample = [h for i, h in enumerate(hits) if (round(h[0] / 0.1) % 3, round(h[1] / 0.1) % 3) == (0, 0)]
    zs = np.round([z for px, py, z in sample if inside(px, py, z)], 2)
    if not len(zs):
        raise RuntimeError("no floor inside the walls")
    values, counts = np.unique(zs, return_counts=True)
    floor = float(values[counts.argmax()])
    candidates = []
    for px, py, z in hits:
        if abs(z - floor) > 0.01 or not inside(px, py, z):
            continue
        clear = 1.0
        for height in (0.02, 0.1, 0.25):
            for v in dirs:
                d = _ray(model, data, [px, py, floor + height], v)
                clear = min(clear, d if d >= 0 else 1.0)
        candidates.append((clear, px, py))
    if not candidates:
        raise RuntimeError("no floor inside the walls")
    centre = np.mean([(px, py) for _, px, py in candidates], axis=0)
    # Most room around the duck first, then nearest the middle of the room; the first spot the
    # probe cylinder finds empty wins (rays miss what a convex hull fills, such as under a table).
    candidates.sort(key=lambda c: (-round(c[0], 1), np.hypot(c[1] - centre[0], c[2] - centre[1])))
    best = next((c for c in candidates if c[0] >= 0.2 and _probe_free(model, data, c[1], c[2], floor)), None)
    if best is None:
        raise RuntimeError("no open floor big enough for the duck")
    clear, px, py = best
    far = [(_ray(model, data, [px, py, floor + 0.1], v), a) for v, a in zip(dirs, angles)]
    yaw = max(far, key=lambda t: t[0])[1]  # a ray that hits nothing left the room: never the pick
    return {"spawn": (float(px), float(py), floor), "yaw": float(yaw), "clearance": float(clear)}


def ithor_spec(room: str) -> tuple[mujoco.MjSpec, dict]:
    """The room moved so its most open patch of floor is under the duck at the origin, facing +x."""
    path = ITHOR / f"{room}_physics.xml"
    if not path.exists():
        raise SystemExit(f"{path} not found. Run: python sim/scenes.py fetch")
    roomspec = mujoco.MjSpec.from_file(str(path))
    _use_robot_physics(roomspec)
    info = find_spawn(*_room_probe(roomspec))
    x, y, z = info["spawn"]
    c, s_ = np.cos(-info["yaw"]), np.sin(-info["yaw"])
    spec = _base_spec(ROOM_ROBOT_CONTYPE, ROOM_ROBOT_CONAFFINITY)
    spec.modelname = f"microquack {room}"
    spec.stat.center, spec.stat.extent = [0, 0, 0.3], 1.5
    spec.njmax, spec.nconmax = roomspec.njmax, roomspec.nconmax  # a room has thousands of contacts
    spec.visual.map.znear = roomspec.visual.map.znear  # near clip for the small duck up close
    frame = spec.worldbody.add_frame(pos=[-(c * x - s_ * y), -(s_ * x + c * y), -z],
                                     quat=[np.cos(-info["yaw"] / 2), 0, 0, np.sin(-info["yaw"] / 2)])
    spec.attach(roomspec, prefix="room/", frame=frame)
    return spec, info


def build(name: str) -> tuple[mujoco.MjModel, dict]:
    """Compile a scene by name. Every scene has the duck at the origin facing +x, in a 'home' keyframe."""
    if name == "flat":
        spec, info = flat_spec()
        return spec.compile(), info
    if name == "park":
        spec, info = park_spec()
    elif name.startswith("ithor/"):
        spec, info = ithor_spec(name.split("/", 1)[1])
    else:
        raise SystemExit(f"unknown scene {name!r}; try: python sim/scenes.py list")
    return _add_home_key(spec), info


def load(name: str = "flat") -> tuple[mujoco.MjModel, mujoco.MjData, dict]:
    model, info = build(name)
    data = mujoco.MjData(model)
    mujoco.mj_resetDataKeyframe(model, data, model.key("home").id)
    mujoco.mj_forward(model, data)
    return model, data, info


def load_self_colliding(spec: mujoco.MjSpec | None = None) -> tuple[mujoco.MjModel, mujoco.MjData]:
    """The flat floor with the robot's legs, trunk and head also colliding with each other.

    The generated model leaves self-collision off, which is fine for walking. Sitting and getting up fold the
    body, so they need it. The body pairs to skip are the ones the training environment skips.
    """
    sys.path.insert(0, str(HERE.parent / "policy" / "microquack_env"))  # motors.py alone needs no Isaac Lab
    import motors

    if spec is None:
        spec, _ = flat_spec()
    model = spec.compile()
    hulls = [g for g in range(model.ngeom) if model.geom_group[g] == 3 and model.geom_bodyid[g] > 0]
    geoms = [g for g in spec.geoms]
    for g in hulls:
        if not geoms[g].name:
            geoms[g].name = f"hull_{model.body(model.geom_bodyid[g]).name}"
    skip = {frozenset(pair) for pair in motors.OVERLAPPING_BODIES}
    for i, a in enumerate(hulls):
        for b in hulls[i + 1 :]:
            ba, bb = model.geom_bodyid[a], model.geom_bodyid[b]
            related = ba == bb or model.body_parentid[ba] == bb or model.body_parentid[bb] == ba
            if related or frozenset((model.body(ba).name, model.body(bb).name)) in skip:
                continue
            pair = spec.add_pair()
            pair.geomname1, pair.geomname2 = geoms[a].name, geoms[b].name
    model = spec.compile()
    data = mujoco.MjData(model)
    mujoco.mj_resetDataKeyframe(model, data, model.key("home").id)
    mujoco.mj_forward(model, data)
    return model, data


# ----------------------------------------------------------------------------------------------
# Checks
# ----------------------------------------------------------------------------------------------


def robot_bodies(model: mujoco.MjModel) -> set[int]:
    root = model.body("trunk").id
    return {b for b in range(model.nbody) if b == root or model.body_rootid[b] == root}


def check_scene(name: str) -> bool:
    """The duck stands 3 s on the spawn; nothing but its feet touches the scene at the start; the room settles."""
    from run import stand  # run.py imports this module, so import here

    t0 = time.perf_counter()
    try:
        model, data, info = load(name)
    except (RuntimeError, ValueError) as e:
        print(f"{name:<22} FAIL: {e}", flush=True)
        return False
    build_s = time.perf_counter() - t0
    duck = robot_bodies(model)
    early = sorted({model.geom(c.geom1 if model.geom_bodyid[c.geom2] in duck else c.geom2).name or "(unnamed)"
                    for c in data.contact[: data.ncon]
                    if (model.geom_bodyid[c.geom1] in duck) != (model.geom_bodyid[c.geom2] in duck)
                    and not ({model.geom(c.geom1).name, model.geom(c.geom2).name} & {"left_foot", "right_foot"})})
    result = stand(model, data)
    # Loose room objects should be at rest after 3 s (they start where MolmoSpaces placed them).
    others = [j for j in range(model.njnt) if model.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE
              and model.jnt_bodyid[j] not in duck]
    moving = max((float(np.linalg.norm(data.qvel[model.jnt_dofadr[j] : model.jnt_dofadr[j] + 3])) for j in others),
                 default=0.0)
    ok = result["ok"] and not early and moving < 0.05
    where = ""
    if info:
        x, y, z = info["spawn"]
        where = (f", start at room ({x:.2f}, {y:.2f}, {z:.3f}) facing {np.degrees(info['yaw']):.0f} deg, "
                 f"{info['clearance']:.2f} m clear")
    print(f"{name:<22} {'PASS' if ok else 'FAIL'}: built {build_s:.1f} s, {model.nbody} bodies{where}"
          + f" | {result['summary']} | non-foot contacts at start: {', '.join(early) or 'none'}"
          + f" | fastest loose object {moving:.3f} m/s", flush=True)
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="download and unpack iTHOR rooms and THOR objects (2.1 GB)")
    f.add_argument("--keep-shards", action="store_true", help="keep the downloaded tar shards after unpacking")
    sub.add_parser("list", help="print every scene name")
    c = sub.add_parser("check", help="stand the duck in each scene and report")
    c.add_argument("scenes", nargs="*", default=["flat", "park"], help="scene names, or 'all'")
    args = parser.parse_args()
    if args.cmd == "fetch":
        fetch(args.keep_shards)
    elif args.cmd == "list":
        print("\n".join(names()))
    else:
        scenes = names() if args.scenes == ["all"] else args.scenes
        failed = [s for s in scenes if not check_scene(s)]
        print(f"{len(scenes) - len(failed)}/{len(scenes)} scenes PASS" + (f"; failed: {' '.join(failed)}" if failed else ""))
        sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
