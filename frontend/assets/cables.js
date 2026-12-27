import * as T from "./cable-three.js?v=20261223-access";
// E5 review snapshot. Mesh positions and frame-major cable samples use 1/80 mm.
// Each group has a row-major 4x4 transform per frame, including rest at 0.
async function loadMotion() {
  try {
    const response = await fetch("./models/e5-cables.bin?v=20261225-tests");
    if (!response.ok) throw new Error(response.statusText);
    return await new Response(
      response.body.pipeThrough(new DecompressionStream("gzip")),
    ).json();
  } catch (error) {
    document.getElementById("stage").textContent =
      "Motion could not load. Reload this page to retry.";
    throw error;
  }
}

const [meshes, trans, paths] = await loadMotion(),
  $ = (id) => document.getElementById(id),
  el = $("box"),
  scene = new T.Scene(),
  cam = new T.OrthographicCamera(-1, 1, 1, -1, 1, 2000),
  renderer = new T.WebGLRenderer({ antialias: true }),
  V = (a) => new T.Vector3(...a),
  objs = [],
  wires = [],
  opts = {};
renderer.setClearColor(0xeef3f7);
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.6));
el.append(renderer.domElement);
scene.add(new T.HemisphereLight(0xffffff, 0x9aaec5, 1.7));
let light = new T.DirectionalLight(0xffffff, 2.15);
scene.add(light);
function bin(s, t) {
  let b = atob(s),
    a = new Uint8Array(b.length);
  for (let i = 0; i < b.length; i++) a[i] = b.charCodeAt(i);
  return new t(a.buffer);
}
function add(g, c) {
  let a = new T.Mesh(
    g,
    new T.MeshStandardMaterial({ color: c, side: T.DoubleSide }),
  );
  scene.add(a);
  return a;
}
for (let g in trans) trans[g] = bin(trans[g], Float32Array);
for (let [n, t, i, v, f, g] of meshes) {
  let geo = new T.BufferGeometry();
  geo.setAttribute(
    "position",
    new T.BufferAttribute(
      Float32Array.from(bin(v, Int16Array), (x) => x / 80),
      3,
    ),
  );
  geo.setIndex(new T.BufferAttribute(bin(f, Uint16Array), 1));
  geo.computeVertexNormals();
  let m = add(
    geo,
    {
      motor: 0x415673,
      cover: 0xd6a13d,
      trial: 0xfabb30,
      board: 0x50938a,
      plug: 0xfff8dd,
    }[t] || 0xacbac9,
  );
  m.matrixAutoUpdate = false;
  objs.push({ n, t, g, m });
}
let colors = [0x7355ab, 0x008bce, 0x008b65, 0xef6216],
  frame = 0,
  play = false,
  span = 212,
  yaw = Math.PI,
  pitch = 0,
  focus = V([-23, 51, -66]),
  mode = "Left";
for (let k in paths) {
  let [s, n, r] = paths[k];
  let i = +k.split("-")[0],
    c = i == 30 || i == 0 ? 0xb1389a : colors[i % 10];
  wires.push({
    k,
    i,
    n,
    r,
    c,
    p: bin(s, Int16Array),
    m: add(new T.BufferGeometry(), c),
  });
}
function btn(id, s, fn) {
  let a = document.createElement("button");
  a.textContent = s;
  a.onclick = fn;
  $(id).append(a);
  return a;
}
for (let [key, title, on] of [
  ["body", "Shells", 1],
  ["full", "Surroundings", 1],
  ["wire", "Cables", 1],
  ["see", "X-ray", 0],
]) {
  let a = document.createElement("label");
  a.innerHTML = "<input type=checkbox " + (on ? "checked" : "") + ">" + title;
  $("options").append(a);
  opts[key] = a.firstChild;
  opts[key].onchange = update;
}
const views = {
  Left: [[-22, 52, -69], 220, Math.PI, 0],
  Right: [[-22, 52, 69], 220, 0, 0],
  "Left angle": [[-20, 57, -67], 220, 3.91, 0.21],
  Base: [[-6, 159, 0], 123, 1.57, 1.46],
  Neck: [[15, 170, 12], 130, 0.36, 0.2],
  All: [[0, 149, 0], 505, 2.44, 0.24],
};
for (let k in views) btn("views", k, () => view(k));
function view(k) {
  mode = k;
  let [p, s, y, t] = views[k];
  focus = V(p);
  span = s;
  yaw = y;
  pitch = t;
  opts.body.checked = k != "Base";
  for (let a of $("views").children)
    a.classList.toggle("on", a.textContent == k);
  update();
}
let run = btn("actions", "Play", () => {
  play = !play;
  if (frame == 725) frame = 0;
  run.textContent = play ? "Pause" : "Play";
  if (play) {
    last = performance.now();
    requestAnimationFrame(tick);
  }
});
function go(n) {
  play = false;
  run.textContent = "Play";
  frame = +n;
  update();
}
for (let [s, n] of [
  ["Rest", 0],
  ["Walk", 123],
  ["Turn left", 225],
  ["Turn right", 330],
  ["Sit", 534],
  ["Rise", 647],
])
  btn("actions", s, () => go(n));
$("time").oninput = (e) => go(e.target.value);
$("legend").innerHTML =
  '<b style="color:#008bce">Hip lead</b>  <b style="color:#008b65">Thigh link</b><br><b style="color:#c25315">Ankle lead</b>  <b style="color:#943c96">Neck / hip feed</b>';
function update() {
  let side = mode.includes("Left")
      ? "left"
      : mode.includes("Right")
        ? "right"
        : "";
  for (let { m, n, g, t } of objs) {
    m.visible = !(
      (t == "plug" && !opts.wire.checked) ||
      (!opts.body.checked &&
        ["part__left_shell", "part__right_shell"].includes(n)) ||
      (side && g.startsWith(side == "left" ? "right" : "left")) ||
      (!opts.full.checked && !["trial", "plug"].includes(t)) ||
      (mode == "Base" && g != "base")
    );
    m.matrix.fromArray(trans[g], 16 * frame).transpose();
    m.matrixWorldNeedsUpdate = true;
  }
  let risk = [];
  for (let { k, i, n, r, c, p, m } of wires) {
    if (r[frame]) risk.push(k.replace("0-20", "P2-20").replace("-", "→"));
    m.visible =
      opts.wire.checked &&
      (!side || Math.floor(i / 10) == (side == "left" ? 2 : 1));
    if (!m.visible) continue;
    let a = [];
    for (let j = 0; j < n; j += 2) {
      let h = (frame * n + j) * 3;
      a.push(V([p[h] / 80, p[h + 1] / 80, p[h + 2] / 80]));
    }
    if (n % 2 == 0) {
      let h = ((frame + 1) * n - 1) * 3;
      a.push(V([p[h] / 80, p[h + 1] / 80, p[h + 2] / 80]));
    }
    m.geometry.dispose();
    m.geometry = new T.TubeGeometry(
      new T.CatmullRomCurve3(a),
      n,
      1.5,
      8,
      false,
    );
    m.material.color.set(r[frame] ? 0xe92518 : c);
    m.renderOrder = opts.see.checked ? 2 : 0;
    m.material.depthTest = !opts.see.checked;
  }
  $("stage").textContent =
    (frame == 0
      ? "Rest pose"
      : frame <= 175
        ? "Walk"
        : frame <= 300
          ? "Turn left"
          : frame <= 425
            ? "Turn right"
            : frame <= 575
              ? "Sit"
              : "Rise") +
    "  " +
    frame +
    " / 725";
  $("time").value = frame;
  $("risk").style.color = risk.length ? "var(--accent)" : "var(--muted)";
  $("risk").textContent = risk.length
    ? "Possible contact  " + risk.join(" · ")
    : "No contact detected in this frame";
  render();
}
let last = 0;
document.addEventListener("visibilitychange", () => {
  if (document.hidden) go(frame);
});
function tick(t) {
  if (!play) return;
  if (t - last >= 20) {
    frame = Math.min(725, frame + 1);
    last = t;
    update();
  }
  if (frame >= 725) go(725);
  else requestAnimationFrame(tick);
}
function render() {
  let w = el.clientWidth,
    h = el.clientHeight,
    r = w / h,
    s = span * 0.54 * Math.max(1, 0.92 / r);
  cam.left = -s * r;
  cam.right = s * r;
  cam.top = s;
  cam.bottom = -s;
  cam.position
    .copy(focus)
    .addScaledVector(
      V([
        Math.sin(yaw) * Math.cos(pitch),
        Math.sin(pitch),
        Math.cos(yaw) * Math.cos(pitch),
      ]),
      850,
    );
  cam.lookAt(focus);
  cam.updateProjectionMatrix();
  light.position.copy(cam.position).add(V([-200, 420, 0]));
  renderer.render(scene, cam);
}
let canvas = renderer.domElement;
canvas.oncontextmenu = (e) => e.preventDefault();
canvas.onpointerdown = (e) => canvas.setPointerCapture(e.pointerId);
canvas.onpointermove = (e) => {
  if (!canvas.hasPointerCapture(e.pointerId)) return;
  if (e.buttons == 2) {
    focus
      .addScaledVector(
        V([1, 0, 0]).applyQuaternion(cam.quaternion),
        (-e.movementX * span) / el.clientHeight,
      )
      .addScaledVector(
        V([0, 1, 0]).applyQuaternion(cam.quaternion),
        (e.movementY * span) / el.clientHeight,
      );
  } else {
    yaw -= e.movementX * 0.008;
    pitch = Math.min(1.55, Math.max(-1.55, pitch + e.movementY * 0.008));
  }
  render();
};
canvas.onwheel = (e) => {
  e.preventDefault();
  span = Math.max(24, Math.min(800, span * Math.exp(e.deltaY * 0.001)));
  render();
};
window.onresize = () => {
  renderer.setSize(el.clientWidth, el.clientHeight, false);
  render();
};
window.onresize();
view("Left");
