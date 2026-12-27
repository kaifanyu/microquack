"""Run from the repo root with python agent/astra/serve.py. Open the printed loopback URL."""

from __future__ import annotations

import argparse
import base64
import io
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image

from duck import Duck, ROOT, layout, MOTION, LOOK, NUDGES

HERE = Path(__file__).resolve().parent
FILES = {
    "/": ("text/html; charset=utf-8", HERE / "index.html"),
    "/head": ("text/html; charset=utf-8", HERE / "index.html"),
    "/favicon.svg": ("image/svg+xml", ROOT / "frontend/assets/favicon.svg"),
}
VIEWS = {"/frame", "/lens", "/dual", "/eyes"}


def display_model(model, scene="flat"):
    """Cluster nearby vertices for display only. Physics keeps the original 2.3 million faces."""
    spec = layout(scene)
    if scene == "flat":
        spec.add_texture(type=mujoco.mjtTexture.mjTEXTURE_SKYBOX, builtin=mujoco.mjtBuiltin.mjBUILTIN_GRADIENT,
                     rgb1=[.035, .075, .14], rgb2=[.23, .33, .43], width=256, height=1536)
    for mesh in spec.meshes:
        i = model.mesh(mesh.name).id
        va, fa = model.mesh_vertadr[i], model.mesh_faceadr[i]
        points = model.mesh_vert[va:va + model.mesh_vertnum[i]]
        faces = model.mesh_face[fa:fa + model.mesh_facenum[i]]
        cell = .0016 if mesh.name == "head_roll" else .0026
        grid = np.rint((points - points.min(axis=0)) / cell).astype(int)
        keys = np.ravel_multi_index(grid.T, grid.max(axis=0) + 1)
        _, indices, mapping = np.unique(keys, return_index=True, return_inverse=True)
        faces = mapping[faces]
        a, b, c = faces.T
        faces = faces[(a != b) & (a != c) & (b != c)]
        # Undo MuJoCo's mesh centering and rotation before recompilation.
        rotation = np.empty(9)
        mujoco.mju_quat2Mat(rotation, model.mesh_quat[i])
        mesh.file = ""
        mesh.uservert = (points[indices] @ rotation.reshape(3, 3).T + model.mesh_pos[i]).ravel()
        mesh.userface = faces.ravel()
    display = spec.compile()
    display.vis.rgba.haze[:] = [.16, .23, .31, 1] if scene == "flat" else [.85, .92, 1, 1]
    display.vis.global_.offwidth, display.vis.global_.offheight = 960, 600
    display.vis.quality.offsamples = 2
    return display


def render_camera(renderer, data, lens, orbit=(46, -22, 1.02)):
    if lens:
        camera = "lens"
    else:
        # Frame both the duck and the ground in front of it as it turns.
        camera = mujoco.MjvCamera()
        trunk = data.body("trunk")
        x, y = trunk.xmat.reshape(3, 3)[:2, 0]
        camera.lookat[:] = trunk.xpos + [.24*x, .24*y, .02]
        azimuth, camera.elevation, camera.distance = orbit
        camera.azimuth = np.degrees(np.arctan2(y, x)) + azimuth
    renderer.update_scene(data, camera)
    output = io.BytesIO()
    Image.fromarray(renderer.render()).save(output, format="JPEG", quality=87)
    return base64.b64encode(output.getvalue()).decode()


def snapshot(path, state, images):
    if path == "/eyes":
        # Requested offsets are user controls. Never expose measured pose or steering hints.
        state = {k: state[k] for k in ("active", "status", "remaining", "result", "head_goal",
                                          "scene", "frame_id", "sim_time", "action_id", "phase") if k in state}
    frame = dict(state, jpeg=images[path in {"/eyes", "/lens"}])
    if path == "/dual":
        frame["lens"] = images[True]
    return json.dumps(frame).encode()


class Simulation:
    """V1 backend boundary. The HTTP layer serializes calls with the control clock."""
    def __init__(self, walk10d):
        self.worlds = {}
        for name in ("flat", "park"):
            duck = Duck(walk10d, name)
            self.worlds[name] = duck, display_model(duck.model, name)
        self.duck, self.display = self.worlds["flat"]
        self.orbit = (46, -22, 1.02)
        self.action_id = 0
        self.active = self.duck.hz

    def capabilities(self):
        return dict(backend="sim", scenes=list(self.worlds), control_hz=self.duck.hz,
                    independent_head=self.duck.policy.independent_head,
                    actions=[*MOTION, *LOOK, *NUDGES, "坐下", "站起", "停止"])

    def command(self, message):
        if not isinstance(message, dict):
            raise ValueError("请填写动作")
        if message.keys() == {"orbit"}:
            angles = message["orbit"]
            if not (isinstance(angles, list) and len(angles) == 3 and
                    all(type(v) in (float, int) and lo <= v <= hi
                        for v, (lo, hi) in zip(angles, [(-360, 360), (-89, 15), (.35, 7)]))):
                raise ValueError("Invalid camera")
            self.orbit = tuple(angles)
            return dict(orbit=self.orbit)
        if message.keys() == {"scene"} and message["scene"] in ("flat", "park"):
            self.duck, self.display = self.worlds[message["scene"]]
            self.duck.reset()
        elif message.keys() == {"head"}:
            self.duck.set_head(message["head"])
        elif message.keys() == {"text"} and isinstance(message["text"], str):
            self.duck.submit(message["text"])
        elif message.keys() == {"action"} and message["action"] in self.capabilities()["actions"]:
            self.duck.submit(message["action"])
        else:
            raise ValueError("请填写动作")
        self.active = self.duck.hz
        self.action_id += 1
        return dict(action_id=self.action_id, phase="accepted")

    def observe(self, version):
        state = self.duck.state()
        phase = "failed" if self.duck.fallen else "running" if self.active else "finished"
        return dict(state, active=bool(self.active), scene=self.duck.scene, frame_id=version,
                    sim_time=round(self.duck.data.time, 3), action_id=self.action_id, phase=phase)

    def tick(self):
        self.duck.step()
        if not self.duck.remaining:
            self.active -= 1


class Panel(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, mime="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        try:
            self.wfile.write(body)
        except ConnectionError:
            pass

    def do_GET(self):
        if self.path in FILES:
            mime, path = FILES[self.path]
            return self.reply(path.read_bytes(), mime)
        if self.path == "/capabilities":
            with self.server.ready:
                result = self.server.backend.capabilities()
            return self.reply(json.dumps(result).encode())
        if self.path not in VIEWS:
            return self.send_error(404)
        server = self.server
        with server.ready:
            frame, version = server.frames.get(self.path, (None, -1))
            if version != server.version:
                server.pending.add(self.path)
                server.ready.notify_all()
                if server.ready.wait_for(lambda: self.path not in server.pending, timeout=4):
                    frame, _ = server.frames[self.path]
                else:
                    frame = None
        if not frame:
            return self.send_error(503)
        self.reply(frame)

    def do_POST(self):
        if self.path != "/command":
            return self.send_error(404)
        host = self.headers.get("Host", "")
        if (host not in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
                or self.headers.get("Origin", f"http://{host}") != f"http://{host}"
                or self.headers.get_content_type() != "application/json"):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 512:
                raise ValueError("指令过长或为空")
            message = json.loads(self.rfile.read(size))
            with self.server.ready:
                result = self.server.backend.command(message)
                self.server.version += 1
                self.server.ready.notify_all()
            self.reply(json.dumps(result).encode())
        except ValueError as error:
            self.reply(json.dumps({"error": str(error)}).encode(), status=400)


def advance(server):
    """Run the controller independently of the display. Pause after a second at rest."""
    backend = server.backend
    tick = 1 / backend.duck.hz
    deadline = time.monotonic()
    while True:
        with server.ready:
            if not backend.active:
                server.ready.wait_for(lambda: backend.active)
                deadline = time.monotonic()
            backend.tick()
            server.version += 1
        deadline = max(deadline + tick, time.monotonic() - 4 * tick)
        time.sleep(max(0, deadline - time.monotonic()))


def run(port, walk10d=None):
    backend = Simulation(walk10d)
    duck = backend.duck
    with ThreadingHTTPServer(("127.0.0.1", port), Panel) as server:
        server.backend = backend
        renderer = display = None
        server.ready = threading.Condition()
        server.pending = set()
        server.frames = {}
        server.version = 0
        threading.Thread(target=server.serve_forever, daemon=True).start()
        threading.Thread(target=advance, args=(server,), daemon=True).start()
        print(f"{duck.policy.spec['task']}   http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            while True:
                with server.ready:
                    server.ready.wait_for(lambda: server.pending, timeout=.5)
                    if not server.pending:
                        continue
                    paths = server.pending.copy()
                    version = server.version
                    state = backend.observe(version)
                    target, orbit = backend.display, backend.orbit
                    qpos = backend.duck.data.qpos.copy()
                    target.geom_rgba[:] = backend.duck.model.geom_rgba
                if display is not target:
                    if renderer is not None:
                        renderer.close()
                    display = target
                    renderer = mujoco.Renderer(display, height=600, width=960)
                    data = mujoco.MjData(display)
                data.qpos[:] = qpos
                # Rendering uses its own data on the main thread, outside the command lock.
                mujoco.mj_forward(display, data)
                images = {}
                if paths.intersection({"/frame", "/dual"}):
                    images[False] = render_camera(renderer, data, False, orbit)
                if paths != {"/frame"}:
                    images[True] = render_camera(renderer, data, True)
                for path in paths:
                    frame = snapshot(path, state, images)
                    with server.ready:
                        server.frames[path] = frame, version
                        server.pending.discard(path)
                        server.ready.notify_all()
        finally:
            server.shutdown()
            if renderer is not None:
                renderer.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18743)
    parser.add_argument("--walk10d", type=Path, metavar="MODEL.onnx",
                        help="Use a trained ten-leg actor with its matching *_spec.json. Default: bundled Walk 14D.")
    args = parser.parse_args()
    if args.walk10d and (not args.walk10d.is_file() or args.walk10d.suffix != ".onnx" or
                         not args.walk10d.with_name(args.walk10d.stem + "_spec.json").is_file()):
        parser.error("--walk10d needs a .onnx file and a matching *_spec.json next to it")
    try:
        run(args.port, args.walk10d)
    except KeyboardInterrupt:
        pass
