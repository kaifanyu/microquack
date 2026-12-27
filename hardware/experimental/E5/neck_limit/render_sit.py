"""Render the Sit policy on the E5 parts, without and with a cap on the neck's lean-back target.

    python render_sit.py --cap 40        # needs mujoco onnxruntime trimesh imageio[ffmpeg] pillow

The dynamics are the repo's simulation (V5 collision shapes, no UBEC in it); the E5 parts are drawn on top.
Neither the policy files nor the simulation files are changed: the cap is set on the loaded policy only.
"""
import argparse, sys
from pathlib import Path
import imageio.v2 as imageio, mujoco, numpy as np, trimesh
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT / "hardware"), str(ROOT / "sim")]
from glb import Model
import play_posture as pp

TOUCH = 44.0          # neck angle at which servo 30 first meets the UBEC tray, from the E5 meshes
PLAN = [(0.8, pp.STAND), (4.0, pp.SIT), (4.0, pp.STAND)]


def parts():
    """name -> (body, vertices in the trunk frame at zero joint angles [m], faces)"""
    M = Model(ROOT / "frontend/models/microquack-e5.glb"); N = M.doc["nodes"]; up = {c: i for i, n in enumerate(N) for c in n.get("children", [])}
    kind = {5125: "<u4", 5123: "<u2", 5126: "<f4"}; out, done = {}, {}
    def read(i, k):
        a = M.doc["accessors"][i]
        return np.frombuffer(M.chunks[a["bufferView"]], kind[a["componentType"]], a["count"] * k, a.get("byteOffset", 0)).reshape(-1, k)
    for i, n in enumerate(N):
        if "mesh" not in n: continue
        j, body = i, "trunk"
        while j is not None:
            e = N[j].get("extras") or {}
            if "microduck_joint" in e: body = e["microduck_joint"]; break
            j = up.get(j)
        if n["mesh"] not in done:                        # each servo mesh is used many times: thin it once
            ms = [trimesh.Trimesh(read(p["attributes"]["POSITION"], 3), read(p["indices"], 1).reshape(-1, 3), process=False)
                  for p in M.doc["meshes"][n["mesh"]]["primitives"] if p.get("mode", 4) == 4]
            m = trimesh.util.concatenate(ms) if ms else None
            if m is not None and len(m.faces) > 12000:
                m.merge_vertices(); m = m.simplify_quadric_decimation(face_count=12000)
            done[n["mesh"]] = m
        if done[n["mesh"]] is None: continue
        m = done[n["mesh"]].copy(); m.apply_transform(M.world(n["name"]))
        v = m.vertices; out[n["name"]] = (body, np.c_[v[:, 0], -v[:, 2], v[:, 1] - 120] / 1000, m.faces)
    return out


def colour(n):
    if "neck_lower" in n: return [.95, .5, .1, 1]
    if n == "electronics__ubec": return [.1, .65, .35, 1]
    if n == "part__ubec_tray": return [.45, .8, .55, 1]
    if "shell" in n and "head" not in n: return [.93, .8, .35, .28]
    if n.startswith("STS3215") or n.startswith("SG92R"): return [.2, .21, .23, 1]
    if "sole" in n or "jaw" in n or "mouth" in n or "foot" in n or "ankle" in n: return [.95, .6, .2, 1]
    return [.93, .84, .5, 1] if n.startswith("part__") else [.55, .57, .6, 1]


def stage(P):
    """The simulation model with the E5 parts drawn on its bodies."""
    s = pp.scenes.flat_spec()[0]; m0 = s.compile(); d0 = mujoco.MjData(m0); mujoco.mj_resetData(m0, d0); d0.qpos[7:] = 0; mujoco.mj_forward(m0, d0)
    T = d0.body("trunk"); Rt, pt = T.xmat.reshape(3, 3), T.xpos
    for g in s.geoms:
        if g.type == mujoco.mjtGeom.mjGEOM_MESH: g.group = 4
    for i, (n, (body, v, f)) in enumerate(P.items()):
        b = d0.body(body); w = v @ Rt.T + pt; l = (w - b.xpos) @ b.xmat.reshape(3, 3)
        tri = l[f].reshape(-1, 3); nn = np.cross(tri[1::3] - tri[::3], tri[2::3] - tri[::3]); nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-12)
        if len(f) < 4: continue
        e = s.add_mesh(); e.name = f"e5_{i}"; e.uservert = tri.ravel(); e.userface = np.arange(len(tri)); e.usernormal = np.repeat(nn, 3, 0).ravel(); e.userfacenormal = np.arange(len(tri)); e.inertia = mujoco.mjtMeshInertia.mjMESH_INERTIA_SHELL
        g = s.body(body).add_geom(); g.name = f"e5_{i}"; g.type = mujoco.mjtGeom.mjGEOM_MESH; g.meshname = f"e5_{i}"; g.rgba = colour(n); g.contype = g.conaffinity = 0; g.mass = 0; g.group = 1
        if body in ("trunk", "head_yaw", "head_roll") or "hip" in body or "knee" in body or "ankle" in body:
            g.group = 1 if "ubec" in n and n.startswith(("part", "elec")) else 3        # group 3 is left out of the close-up
        if n == "part__trunk_base":                      # see-through deck, close-up only
            g = s.body(body).add_geom(); g.name = "deck"; g.type = mujoco.mjtGeom.mjGEOM_MESH; g.meshname = f"e5_{i}"; g.rgba = [.75, .75, .7, .45]; g.contype = g.conaffinity = 0; g.mass = 0; g.group = 2
    s.visual.global_.offwidth, s.visual.global_.offheight = 960, 640; s.visual.map.znear = .002
    return s.compile()


def rollout(cap):
    duck = pp.Duck(); p = pp.NoisyPolicy(ROOT / "policy/trained/Sit.onnx", duck.model); k = p.spec["joint_names"].index("neck_pitch")
    if cap: p.hi[k] = np.radians(cap)
    duck.home(); q, a = [], []
    for sec, cmd in PLAN:
        for _ in range(round(sec * p.spec["control_hz"])):
            pp.tick(duck, p, cmd); q.append(duck.data.qpos.copy()); a.append(np.degrees(duck.data.qpos[p.qadr[k]]))
    return np.array(q), np.array(a), duck.seated(), duck.standing()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--cap", type=float, default=40); ap.add_argument("--still", action="store_true"); ap.add_argument("--part", default="0/1", help="k/n: render only this share of the video"); o = ap.parse_args()
    runs = [rollout(None), rollout(o.cap)]
    for n, r in zip(("no cap", f"cap {o.cap:g}"), runs): print(n, "neck max", r[1].max().round(1), "deg; frames past touch", int((r[1] > TOUCH).sum()), "of", len(r[1]), "; standing at the end", r[3])
    m = stage(parts()); d = mujoco.MjData(m); W, H = 960, 640; R = mujoco.Renderer(m, H, W)
    ids = {n: i for i, n in ((i, mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, i)) for i in range(m.ngeom)) if n}
    font = lambda k: ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", k); tr = m.body("trunk").id
    wide, close = mujoco.MjvOption(), mujoco.MjvOption(); mujoco.mjv_defaultOption(wide); mujoco.mjv_defaultOption(close)
    wide.geomgroup[:] = [1, 1, 0, 1, 0, 0]; close.geomgroup[:] = [0, 1, 1, 0, 0, 0]; wide.sitegroup[:] = close.sitegroup[:] = 0

    def shot(q, near):
        d.qpos[:] = q; mujoco.mj_forward(m, d); c = mujoco.MjvCamera(); X = d.xmat[tr].reshape(3, 3)
        c.lookat[:] = d.xpos[tr] + X @ ([.008, 0, .062] if near else [-.005, 0, .05]); c.distance = .17 if near else .62; c.azimuth, c.elevation = (90, 0) if near else (125, -10)
        R.update_scene(d, c, close if near else wide); return Image.fromarray(R.render())

    def frame(i):
        G = Image.new("RGB", (W * 2, H * 2 + 90), "white"); D = ImageDraw.Draw(G)
        for k, (q, a, *_) in enumerate(runs):
            hit = a[i] > TOUCH; t = ("不限制" if k == 0 else f"限制 {o.cap:g}°") + f"：脖子后仰 {a[i]:.0f}°" + ("，碰到 UBEC" if hit else "")
            D.text((k * W + 24, 18), t, font=font(44), fill=(200, 20, 30) if hit else (30, 110, 60))
            G.paste(shot(q[i], False), (k * W, 90)); G.paste(shot(q[i], True), (k * W, 90 + H))
        return G

    peak = int(runs[0][1].argmax()); frame(peak).save(HERE / "neck_limit_peak.png")
    if not o.still:
        k, n = map(int, o.part.split("/"))
        with imageio.get_writer(HERE / ("neck_limit.mp4" if n == 1 else f"part{k}.mp4"), fps=25, quality=7, macro_block_size=2) as w:
            for i in np.array_split(range(0, len(runs[0][0]), 2), n)[k]: w.append_data(np.asarray(frame(i)))
