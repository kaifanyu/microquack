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

from duck import Duck, ROOT, layout

HERE = Path(__file__).resolve().parent
FILES = {
    "/": ("text/html; charset=utf-8", HERE / "index.html"),
    "/head": ("text/html; charset=utf-8", HERE / "index.html"),
    "/favicon.svg": ("image/svg+xml", ROOT / "frontend/assets/favicon.svg"),
}
VIEWS = {"/frame", "/lens", "/dual", "/eyes"}


def display_model(model):
    """Cluster nearby vertices for display only. Physics keeps the original 2.3 million faces."""
    spec = layout()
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
    display.vis.rgba.haze[:] = [.16, .23, .31, 1]
    display.vis.global_.offwidth, display.vis.global_.offheight = 960, 600
    display.vis.quality.offsamples = 2
    return display


def render_camera(renderer, data, lens):
    if lens:
        camera = "lens"
    else:
        # Frame both the duck and the ground in front of it as it turns.
        camera = mujoco.MjvCamera()
        trunk = data.body("trunk")
        x, y = trunk.xmat.reshape(3, 3)[:2, 0]
        camera.lookat[:] = trunk.xpos + [.24*x, .24*y, .02]
        camera.distance, camera.elevation = 1.02, -22
        camera.azimuth = np.degrees(np.arctan2(y, x)) + 46
    renderer.update_scene(data, camera)
    output = io.BytesIO()
    Image.fromarray(renderer.render()).save(output, format="JPEG", quality=87)
    return base64.b64encode(output.getvalue()).decode()


def snapshot(path, state, images):
    if path == "/eyes":
        # Requested offsets are user controls. Never expose measured pose or steering hints.
        state = {k: state[k] for k in ("active", "status", "remaining", "result", "head_goal") if k in state}
    frame = dict(state, jpeg=images[path in {"/eyes", "/lens"}])
    if path == "/dual":
        frame["lens"] = images[True]
    return json.dumps(frame).encode()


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
            if not isinstance(message, dict) or not (message.keys() == {"head"} or
                    (message.keys() == {"text"} and isinstance(message["text"], str))):
                raise ValueError("请填写动作")
            with self.server.ready:
                if "head" in message:
                    self.server.duck.set_head(message["head"])
                else:
                    self.server.duck.submit(message["text"])
                self.server.active = self.server.duck.hz
                self.server.version += 1
                self.server.ready.notify_all()
            self.reply(b"{}")
        except ValueError as error:
            self.reply(json.dumps({"error": str(error)}).encode(), status=400)


def advance(server):
    """Run the controller independently of the display. Pause after a second at rest."""
    tick = 1 / server.duck.hz
    deadline = time.monotonic()
    while True:
        with server.ready:
            if not server.active:
                server.ready.wait_for(lambda: server.active)
                deadline = time.monotonic()
            server.duck.step()
            server.version += 1
            if not server.duck.remaining:
                server.active -= 1
        deadline = max(deadline + tick, time.monotonic() - 4 * tick)
        time.sleep(max(0, deadline - time.monotonic()))


def run(port, walk10d=None):
    duck = Duck(walk10d)
    display = display_model(duck.model)
    data = mujoco.MjData(display)
    with ThreadingHTTPServer(("127.0.0.1", port), Panel) as server, \
            mujoco.Renderer(display, height=600, width=960) as renderer:
        renderer.scene.flags[mujoco.mjtRndFlag.mjRND_SHADOW] = 0
        server.duck = duck
        server.ready = threading.Condition()
        server.pending = set()
        server.frames = {}
        server.version = 0
        server.active = duck.hz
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
                    state = duck.state()
                    data.qpos[:] = duck.data.qpos
                    display.geom_rgba[:] = duck.model.geom_rgba
                    state["active"] = bool(server.active)
                # Rendering uses its own data on the main thread, outside the command lock.
                mujoco.mj_forward(display, data)
                images = {}
                if paths.intersection({"/frame", "/dual"}):
                    images[False] = render_camera(renderer, data, False)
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
