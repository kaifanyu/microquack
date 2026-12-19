/* Readable workbench UI layered over the existing, self-contained Three.js viewer.
 * Engineering evidence comes from local JSON; no fit verdict is inferred from a render.
 */
import { createWiring } from "./wiring.js?v=20261207-mq1";
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const escape = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const sentence = (value) =>
  Array.isArray(value)
    ? value.join(" ")
    : typeof value === "object" && value
      ? Object.values(value)
          .filter((v) => typeof v === "string")
          .join(" ")
      : String(value ?? "");
const stem = (name) =>
  name
    .replace(/^part__/, "")
    .replace(/\.stl$/i, "")
    .replace(/ /g, "_")
    .toLowerCase();
const fmt = (value) =>
  Number(value).toLocaleString(undefined, { maximumFractionDigits: 2 });
const dimensions = (part) =>
  part?.dimensions_mm?.map(fmt).join(" × ") || "Dimensions not listed";
const safePath = (path) =>
  typeof path === "string" && !/^(?:[a-z]+:|\/\/|\/|.*\.\.)/i.test(path)
    ? path
    : null;
const safeSource = (url) =>
  typeof url === "string" && /^https:\/\//i.test(url) ? url : null;
const state = {
  viewer: null,
  v5: null,
  electrical: null,
  placement: null,
  motorRoutes: null,
  selected: null,
  tab: "assembly",
  explodeVectors: [],
  materials: new Map(),
  overlayFrame: 0,
  wiring: null,
  colors: null,
  focusedComponents: null,
  piViewSaved: null,
  assemblyHelp: $(".viewer-help dl").innerHTML,
};

const dataRevision = Date.now().toString();
async function readJSON(path) {
  // Local engineering reports change independently of the HTML and model.
  const response = await fetch(`${path}?revision=${dataRevision}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return response.json();
}

function announce(message) {
  $("[data-announcement]").textContent = message;
}

function setTab(name, focus = false) {
  leavePiFocus(false);
  state.tab = name;
  $$("[data-tab]").forEach((button) => {
    const active = button.dataset.tab === name;
    button.setAttribute("aria-selected", String(active));
    button.tabIndex = active ? 0 : -1;
    $(`#panel-${button.dataset.tab}`).hidden = !active;
    if (active && focus) button.focus();
  });
  $$("[data-scene-mode]").forEach(button => button.setAttribute("aria-pressed", String(button.dataset.sceneMode === name)));
  document.body.dataset.view = name;
  $(".viewport-heading h1").textContent = name === "electrical" ? "Explore the wiring" : "Explore the assembly";
  $(".viewer-help dl").innerHTML = name === "electrical"
    ? "<dt>Drag anywhere</dt><dd>Orbit the robot</dd><dt>Scroll / pinch</dt><dd>Zoom</dd><dt>Select a connection</dt><dd>Use the route list</dd><dt>Play or scrub</dt><dd>Build up the wiring</dd><dt>Expand / Restore</dt><dd>Show or hide the panels</dd>"
    : state.assemblyHelp;
  $("[data-wiring-player]").hidden = name !== "electrical";
  if (name === "electrical" && state.placement?.components?.length) {
    $("[data-show-electronics]").checked = true;
    enableElectronics();
    cameraView("iso");
  } else if (name !== "electrical") {
    $("[data-show-electronics]").checked = false;
    enableElectronics();
  }
}
$$("[data-scene-mode]").forEach(button => button.addEventListener("click", () => setTab(button.dataset.sceneMode)));

$$("[data-tab]").forEach((button, index, buttons) => {
  button.addEventListener("click", () => setTab(button.dataset.tab));
  button.addEventListener("keydown", (event) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    let next = index;
    if (event.key === "ArrowRight") next = (index + 1) % buttons.length;
    else if (event.key === "ArrowLeft")
      next = (index - 1 + buttons.length) % buttons.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = buttons.length - 1;
    else return;
    event.preventDefault();
    setTab(buttons[next].dataset.tab, true);
  });
});
$("[data-open-parts]").addEventListener("click", () => setTab("parts", true));

function statusLine(status) {
  return `<span class="status-line" data-status="${escape(status.style)}"><i class="status-dot" aria-hidden="true"></i>${escape(status.label)}</span>`;
}
// Print set (stl/manifest.json): every file to print or cut, linked to the model's part nodes.
function v5Entries(id) {
  return state.v5?.parts?.filter((entry) => entry.nodes?.includes(id)) || [];
}
function v5Status(entry) {
  return entry.status || { style: "review", label: "Cleaned mesh · fit unproven" };
}
function v5Meta(entry) {
  const count = entry.qty > 1 ? `${entry.kind === "steel" ? "cut" : "print"} ${entry.qty}` : "";
  const size = entry.size_mm ? `${dimensions({ dimensions_mm: entry.size_mm })} mm` : "";
  return [entry.material, count, size].filter(Boolean).join(" · ");
}
// Manifest paths are relative to the repository root, and stl/ is mounted at the site root (tools/site.py).
function v5Links(entry) {
  return [["stl", "STL"], ["3mf", "3MF"], ["dxf", "DXF"]]
    .filter(([key]) => safePath(entry.files?.[key]))
    .map(([key, label]) => `<a href="${escape(entry.files[key])}" download aria-label="Download ${escape(entry.name)} ${label}">${label} ↓</a>`);
}

function renderPrintSet(query) {
  const all = state.v5.parts;
  const filtered = all.filter((entry) =>
    `${entry.name} ${entry.id} ${entry.material}`.toLowerCase().includes(query),
  );
  const summary = state.v5.summary || {};
  $("[data-parts-count]").textContent = `${filtered.length} of ${all.length} files`;
  $("[data-audit-status]").textContent =
    `${summary.printed_pieces ?? "–"} printed · ${summary.steel_pieces ?? 0} steel pieces`;
  const selected = state.selected ? stem(state.selected.node.name) : null;
  $("[data-part-list]").innerHTML = filtered.length
    ? filtered
        .map(
          (entry) =>
            `<div class="part-row"><button class="part-select" type="button" data-select-part="${escape(entry.nodes?.[0] || entry.id)}" aria-pressed="${selected && entry.nodes?.includes(selected) ? "true" : "false"}"><span class="part-name">${escape(entry.name)}</span><span class="part-meta">${escape(v5Meta(entry))}</span>${statusLine(v5Status(entry))}</button><span class="part-downloads">${v5Links(entry).join("")}</span></div>`,
        )
        .join("")
    : '<p class="empty-state">No parts match this search. Try a shorter name.</p>';
  bindPartButtons();
}

function renderParts() {
  const query = $("[data-part-search]").value.trim().toLowerCase();
  if (state.v5?.parts) {
    renderPrintSet(query);
    return;
  }
  $("[data-part-list]").innerHTML = state.v5 === false
    ? '<p class="empty-state">The print list could not load. Reload the page, or open the stl folder directly.</p>'
    : '<p class="empty-state">Loading print files…</p>';
}
function bindPartButtons() {
  $$("[data-select-part]").forEach((button) =>
    button.addEventListener("click", () => {
      const part = state.viewer?.parts.find(
        (item) => stem(item.node.name) === button.dataset.selectPart,
      );
      if (part) {
        selectPart(part);
        setTab("assembly");
        $("[data-selection]").scrollIntoView({block:"start", behavior:"auto"});
      } else
        announce(
          "This print file is not represented separately in the assembly.",
        );
    }),
  );
}
$("[data-part-search]").addEventListener("input", renderParts);

function selectPart(part) {
  if (part.node.userData.reference_label) part.label = part.node.userData.reference_label;
  state.selected = part;
  updateAppearance();
  const entries = v5Entries(stem(part.node.name));
  const notes = entries.map((entry) => entry.note).filter(Boolean);
  if (!notes.length && part.node.userData.fit_scope) notes.push(part.node.userData.fit_scope);
  const status = entries.length ? v5Status(entries[0]) : { style: "review", label: "Reference hardware" };
  const size = entries[0]?.size_mm ? { dimensions_mm: entries[0].size_mm } : null;
  const downloads = entries.length
    ? entries.map((entry) => `<p class="small-note"><strong>${escape(entry.name)}</strong> · ${escape(v5Meta(entry))}<br>${v5Links(entry).join(" · ")}</p>`).join("") +
      '<a class="text-link" href="https://github.com/kaifanyu/microquack/blob/main/docs/BUILD.md#print-files">Print notes</a>'
    : '<p class="small-note">Reference hardware · not a printable part.</p>';
  $("[data-selection]").innerHTML =
    `<h3>${escape(part.label)}</h3>${size ? `<p class="part-dimensions">${escape(dimensions(size))}<small>mm</small></p>` : ""}${statusLine(status)}<p class="small-note">${escape(notes.length ? notes.join(" ") : "No dimensional fit is implied by the visual assembly.")}</p>${downloads}<div class="button-row"><button type="button" data-focus-selection>Focus part</button><button type="button" data-clear-selection>Clear selection</button></div>`;
  $("[data-focus-selection]").addEventListener("click", () => focusPart(part));
  $("[data-clear-selection]").addEventListener("click", () => {
    state.selected = null;
    updateAppearance();
    $("[data-selection]").innerHTML =
      '<h3>Inspect a part</h3><p class="small-note">Select another part in the model or parts list to see dimensions and print files.</p>';
    renderParts();
  });
  renderParts();
  announce(`Selected ${part.label}. ${status.label}.`);
}

function partCenter(part) {
  const Vector3 = state.viewer.camera.position.constructor;
  part.node.geometry.computeBoundingBox();
  return part.node.geometry.boundingBox
    .getCenter(new Vector3())
    .applyMatrix4(part.node.matrixWorld);
}
function focusPart(part) {
  const viewer = state.viewer;
  viewer.model.updateMatrixWorld(true);
  const center = partCenter(part);
  const direction = viewer.camera.position
    .clone()
    .sub(viewer.controls.target)
    .normalize();
  viewer.controls.target.copy(center);
  viewer.camera.position
    .copy(center)
    .addScaledVector(direction, viewer.modelRadius * 1.35);
  viewer.controls.update();
}

function cameraView(view) {
  const viewer = state.viewer;
  if (!viewer) return;
  const directions = {
    iso: [0.85, 0.5, 1.1],
    front: [1, 0.06, 0],
    side: [0, 0.06, 1],
    top: [0.001, 1, 0],
  };
  const Vector3 = viewer.camera.position.constructor;
  const direction = new Vector3(...directions[view]).normalize();
  const target = viewer.assemblyCenter.clone();
  // Increase distance on a narrow viewport to avoid cropping the full robot.
  const distance =
    viewer.modelRadius * Math.max(state.tab === "electrical" ? (viewer.camera.aspect < .8 ? 5.1 : 4.1) : 3.5, 2.4 / viewer.camera.aspect);
  target.y -= state.tab === "electrical" ? 0.024 : 0.012;
  viewer.controls.target.copy(target);
  viewer.camera.position.copy(target).addScaledVector(direction, distance);
  viewer.controls.update();
  $$("[data-camera]").forEach((button) =>
    button.setAttribute("aria-pressed", String(button.dataset.camera === view)),
  );
}
$$("[data-camera]").forEach((button) =>
  button.addEventListener("click", () => cameraView(button.dataset.camera)),
);
$("[data-expand-view]").addEventListener("click", () => {
  const expanded = document.body.dataset.expanded !== "true";
  document.body.dataset.expanded = String(expanded);
  $("[data-expand-view]").setAttribute("aria-expanded", String(expanded));
  $("[data-expand-view]").setAttribute("aria-label", expanded ? "Restore workbench panels" : "Expand model view");
  $("[data-expand-view]").textContent = expanded ? "Restore" : "Expand";
  requestAnimationFrame(() => cameraView("iso"));
});
window.addEventListener("keydown", event => {
  if (event.key === "Escape" && document.body.dataset.expanded === "true") $("[data-expand-view]").click();
});

function isCover(part) {
  return /(?:top head shell|bottom head shell|left shell|right shell|face part|jaw soft|soft mouth top)/i.test(
    part.label,
  );
}
function isServo(part) {
  // three.js turns the spaces in GLB node names into underscores ("STS3215_servo_·_hip_l").
  return /^(?:STS3215|SG92R)[ _]servo/.test(part.node.name);
}
function isFramePart(part) {
  // Everything structural except the shells: printed frame, legs, feet, battery casing, head internals, screws,
  // bearings and reference hardware. Electronics and the camera lens never fall in this group.
  return !isCover(part) && (/^(?:part|reference)__/.test(part.node.name) || /screw|^bearing/i.test(part.node.name));
}
function isOldElectronics(part) {
  // V5 boards modeled in the GLB stay visible; the overlay draws boxes only for parts without a model.
  if (state.placement?.components?.some((component) => component.mesh_node === part.node.name)) return false;
  return (
    part.node.name.startsWith("electronics__") ||
    state.placement?.removed_nodes?.includes(part.node.name) ||
    /compute board|BNO085|battery.*NP.F970/i.test(part.label)
  );
}
function updateAppearance() {
  if (!state.viewer) return;
  const overlay = $("[data-show-electronics]").checked;
  const highlightBearings = $("[data-highlight-bearings]")?.checked;
  // The Wiring tab's "Show in 3D" checkboxes apply only while the wiring overlay is on.
  const hide = overlay
    ? { servos: !$("[data-show-servos]").checked, shells: !$("[data-show-shells]").checked, frame: !$("[data-show-frame]").checked }
    : {};
  for (const part of state.viewer.parts) {
    part.node.visible = !(
      (!$("[data-show-covers]").checked && isCover(part)) ||
      (overlay && isOldElectronics(part)) ||
      (hide.servos && isServo(part)) ||
      (hide.shells && isCover(part)) ||
      (hide.frame && isFramePart(part))
    );
    const materials = Array.isArray(part.node.material)
      ? part.node.material
      : [part.node.material];
    for (const material of materials) {
      const saved = state.materials.get(material);
      const isBearing = part.node.userData?.reference_label?.startsWith("bearing ");
      const transparent = (overlay && $("[data-xray]").checked && part.node.name.startsWith("part__")) || (highlightBearings && !isBearing);
      material.transparent = transparent || saved.transparent;
      material.opacity = transparent ? 0.12 : saved.opacity;
      material.depthWrite = transparent ? false : saved.depthWrite;
      if (material.emissive) {
        material.emissive.copy(saved.emissive);
        material.emissiveIntensity = saved.emissiveIntensity;
        if (part === state.selected) {
          material.emissive.set("#b7552b");
          material.emissiveIntensity = 0.25;
        }
      }
    }
  }
}
$("[data-show-covers]").addEventListener("change", updateAppearance);
$("[data-xray]").addEventListener("change", updateAppearance);
["[data-show-servos]", "[data-show-shells]", "[data-show-frame]"].forEach((selector) =>
  $(selector).addEventListener("change", updateAppearance),
);

function enableElectronics() {
  const enabled = $("[data-show-electronics]").checked;
  if (enabled && state.viewer) {
    state.viewer.reset();
    $("[data-explode]").value = 0;
    $("[data-explode-output]").value = "0%";
    announce(
      state.placement?.viewer_announcement || "Electronics shown in the assembled rest pose. Allowance boxes and cable routes are schematic.",
    );
  }
  $("[data-overlay-legend]").hidden = !enabled;
  $("[data-scene-caption]").textContent = enabled
    ? state.placement?.viewer_caption || "Pi Zero 2 W electronics."
    : "Drag a part to inspect its place in the robot.";
  $(".viewport-footnote").textContent = enabled ? "Proposed routes · dimensions in mm" : "Dimensions in mm · visual gait only";
  updateAppearance();
  state.wiring?.setVisible(enabled);
  renderOverlay();
}
$("[data-show-electronics]").addEventListener("change", enableElectronics);
$("[data-highlight-bearings]")?.addEventListener("change", updateAppearance);
$("[data-show-wiring]").addEventListener("change", renderOverlay);
$("[data-show-motors]").addEventListener("change", () => {
  $("[data-motor-route-note]").hidden = !$("[data-show-motors]").checked;
  renderOverlay();
});

function renderElectronics() {
  const data = state.electrical;
  if (!data) {
    $("[data-electrical-summary]").textContent =
      "The electrical dataset could not load. Serve this folder over HTTP and reload, or open the full wiring guide below.";
    $("[data-component-list]").innerHTML =
      '<p class="small-note">No component data available.</p>';
    return;
  }
  $("[data-electrical-summary]").textContent =
    sentence(data.summary) ||
    "Pi Zero 2 W needs regulated 5 V power and a Feetech-compatible bus adapter. Read the build notes before using a walking policy.";
  $("[data-component-list]").innerHTML = (data.components || [])
    .map(
      (part) =>
        `<article class="component"><div class="component-title"><span>${escape(part.name || part.label || part.id)}${part.optional ? " · optional" : ""}</span><span class="qty">${escape(part.qty ?? part.quantity ?? 1)} ×</span></div><p>${escape(sentence(part.role))}</p>${part.notes ? `<p>${escape(sentence(part.notes))}</p>` : ""}${safeSource(part.source_url) ? `<a href="${escape(part.source_url)}" target="_blank" rel="noopener noreferrer">Manufacturer reference ↗</a>` : ""}</article>`,
    )
    .join("");
  const names = new Map(
    (data.components || []).map((part) => [
      part.id,
      part.name || part.label || part.id,
    ]),
  );
  $("[data-connection-list]").innerHTML = (data.connections || [])
    .map(
      (connection) =>
        `<div class="connection"><strong>${escape(names.get(connection.from) || connection.from)} → ${escape(names.get(connection.to) || connection.to)}</strong><p>${escape(sentence(connection.signal || connection.label || connection.kind))}</p><p>${escape(sentence(connection.notes || connection.detail))}</p></div>`,
    )
    .join("");
  $("[data-electrical-warnings]").innerHTML = (data.warnings || [])
    .map((warning) => `<li>${escape(sentence(warning))}</li>`)
    .join("");
}

function renderPlacements() {
  const data = state.placement;
  const available = !!data?.components?.length;
  $("[data-show-electronics]").disabled = !available;
  $("[data-show-wiring]").disabled = !available;
  $("[data-inspect-pi]").disabled = !state.viewer || !data?.components?.some(component => component.id === "pi_zero2w");
  $("[data-placement-note]").textContent = available
    ? sentence(data.note || data.notes || data.summary) ||
      "Proposed envelopes in the assembled rest pose. Read the mounting report for internal fit and external power attachment; cable routes are schematic."
    : "Placement data is unavailable. No claim of an internal fit is made.";
  $("[data-placement-list]").innerHTML = (data?.components || [])
    .map(
      (component) =>
        `<div class="placement-item"><i style="background:${/^#[0-9a-f]{3,8}$/i.test(component.color) ? component.color : "#477560"}"></i><div><strong>${escape(component.label || component.id)}</strong><span>${escape(sentence(component.note || component.status))}</span></div></div>`,
    )
    .join("");
}

function leavePiFocus(resetCamera = true) {
  if (!state.focusedComponents) return;
  state.focusedComponents = null;
  for (const [selector, checked] of Object.entries(state.piViewSaved || {})) $(selector).checked = checked;
  state.piViewSaved = null;
  $("[data-reset-pi]").hidden = true;
  state.wiring?.setComponentFilter(null);
  updateAppearance();
  if (resetCamera) cameraView("iso");
  renderOverlay();
}
$("[data-reset-pi]").addEventListener("click", () => leavePiFocus());
document.addEventListener("click", event => {
  if (state.focusedComponents && event.target.closest("[data-wire], [data-circuit], [data-wire-play], [data-wire-reset]")) leavePiFocus();
});
$("[data-show-wiring]").addEventListener("change", () => {
  if (state.focusedComponents && $("[data-show-wiring]").checked) leavePiFocus();
});
$("[data-inspect-pi]").addEventListener("click", () => {
  const pi = state.placement?.components?.find(component => component.id === "pi_zero2w");
  const viewer = state.viewer;
  if (!pi || !viewer) return;
  setTab("electrical");
  state.piViewSaved = Object.fromEntries(["[data-xray]", "[data-show-labels]", "[data-show-boards]", "[data-show-motors]", "[data-show-wiring]"].map(selector => [selector, $(selector).checked]));
  state.focusedComponents = new Set(["pi_zero2w", "camera", "servo_adapter"]);
  $("[data-reset-pi]").hidden = false;
  $("[data-xray]").checked = true;
  $("[data-show-labels]").checked = true;
  $("[data-show-boards]").checked = true;
  $("[data-show-motors]").checked = false;
  $("[data-show-wiring]").checked = false;
  state.wiring?.setComponentFilter([...state.focusedComponents]);
  state.wiring?.setVisible(true);
  updateAppearance();
  const Vector3 = viewer.camera.position.constructor;
  const center = new Vector3(...pi.center_mm).multiplyScalar(.001);
  const direction = new Vector3(-1, .35, 1).normalize();
  viewer.controls.target.copy(center);
  viewer.camera.position.copy(center).addScaledVector(direction, Math.max(.32, .30 / viewer.camera.aspect));
  viewer.controls.update();
  $$("[data-camera]").forEach(button => button.setAttribute("aria-pressed", "false"));
  renderOverlay();
  announce(pi.note || "Pi mounting location shown with transparent structure.");
});

const SVG_NS = "http://www.w3.org/2000/svg";
const BOX_EDGES = [
  [0, 1],
  [0, 2],
  [0, 4],
  [1, 3],
  [1, 5],
  [2, 3],
  [2, 6],
  [3, 7],
  [4, 5],
  [4, 6],
  [5, 7],
  [6, 7],
];
const SHORT_LABELS = {
  pi_zero2w: "Pi Zero 2 W",
  battery: "2S battery · rear",
  motor_regulator: "Regulated 6 V motors",
  servo_adapter: "Servo interface",
  power_distribution: "Motor distribution",
  pi_regulator: "Pi 5 V supply",
  fan: "Cooling fan",
  imu_bno085: "BNO085 · trunk",
  imu: "IMU · casing front",
  ubec: "UBEC 5 V",
  main_switch_fuse: "Fuse / disconnect",
  rear_module: "New rear housing",
};
function svgElement(name, attrs, content) {
  const element = document.createElementNS(SVG_NS, name);
  for (const [key, value] of Object.entries(attrs))
    element.setAttribute(key, value);
  if (content) element.textContent = content;
  return element;
}
function renderOverlay() {
  const svg = $("[data-electronics-overlay]");
  svg.replaceChildren();
  const viewer = state.viewer;
  if (
    !viewer ||
    !$("[data-show-electronics]").checked ||
    !state.placement?.components
  )
    return;
  const width = viewer.container.clientWidth,
    height = viewer.container.clientHeight;
  // OrbitControls fires before the next renderer pass updates the view matrix.
  // Project labels using the same current camera pose as the component meshes.
  viewer.camera.updateMatrixWorld();
  const Vector3 = viewer.camera.position.constructor;
  const project = (point) => {
    const vector = new Vector3(...point)
      .multiplyScalar(0.001)
      .project(viewer.camera);
    return {
      x: ((vector.x + 1) * width) / 2,
      y: ((1 - vector.y) * height) / 2,
      z: vector.z,
    };
  };
  const byId = new Map(
    state.placement.components.map((component) => [component.id, component]),
  );
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  const labels = [];
  if ($("[data-show-motors]").checked)
    for (const motor of state.motorRoutes?.motors || []) {
      const target = project(motor.case_center_world_mm);
      if (target.z < -1 || target.z > 1) continue;
      svg.append(svgElement("text", {x:target.x + 9, y:target.y + 4}, String(motor.motor_id)));
    }
  for (const component of state.placement.components) {
    if (state.focusedComponents && !state.focusedComponents.has(component.id)) continue;
    if (component.show_label === false) continue;
    if (component.center_mm?.length !== 3 || component.size_mm?.length !== 3)
      continue;
    const center = project(component.center_mm);
    if (center.z < -1 || center.z > 1) continue;
    const color = /^#[0-9a-f]{3,8}$/i.test(component.color)
      ? component.color
      : "#477560";
    const corners = Array.from({ length: 8 }, (_, index) =>
      project(
        component.center_mm.map(
          (value, axis) =>
            value +
            (((index >> axis) & 1 ? 1 : -1) * component.size_mm[axis]) / 2,
        ),
      ),
    );
    if ($("[data-show-labels]").checked && component.kind !== "structure")
      svg.append(
        svgElement("polygon", {
          points: [0, 1, 3, 2]
            .map((index) => `${corners[index].x},${corners[index].y}`)
            .join(" "),
          fill: color,
          opacity: 0.13,
        }),
      );
    if ($("[data-show-labels]").checked) for (const [a, b] of BOX_EDGES)
      svg.append(
        svgElement("line", {
          x1: corners[a].x,
          y1: corners[a].y,
          x2: corners[b].x,
          y2: corners[b].y,
          stroke: color,
          "stroke-width": component.kind === "structure" ? 1 : 1.3,
          "stroke-dasharray": component.kind === "structure" ? "3 5" : "none",
          opacity: component.kind === "structure" ? 0.5 : 0.85,
        }),
      );
    if ($("[data-show-labels]").checked) labels.push({
      x: center.x,
      y: Math.min(...corners.map((point) => point.y)) - 7,
      label:
        component.short_label ||
        SHORT_LABELS[component.id] ||
        component.label ||
        component.id,
      color,
    });
  }
  // Keep labels readable when the small boards share a projected height.
  labels.sort((a, b) => a.y - b.y);
  for (let i = 0; i < labels.length; i++) {
    const label = labels[i];
    label.y = Math.max(125, Math.min(height - 100, label.y));
    for (let j = 0; j < i; j++)
      if (
        Math.abs(label.x - labels[j].x) < 160 &&
        Math.abs(label.y - labels[j].y) < 17
      )
        label.y = labels[j].y + 17;
    const labelHalfWidth = Math.min(width / 2 - 12, label.label.length * 3.6);
    svg.append(
      svgElement(
        "text",
        {
          x: Math.max(
            labelHalfWidth + 8,
            Math.min(width - labelHalfWidth - 8, label.x),
          ),
          y: Math.min(height - 65, label.y),
          "text-anchor": "middle",
          fill: label.color,
        },
        label.label,
      ),
    );
  }
}

// Color schemes from data/colors.json. Only the printed parts listed there change;
// servos, screws and boards keep the colors in the model.
const COLOR_KEY = "microquack-color";
function savedColor() {
  try {
    return localStorage.getItem(COLOR_KEY);
  } catch {
    return null;
  }
}
function applyColors(id) {
  const schemes = state.colors?.schemes;
  if (!schemes) return;
  const scheme =
    schemes.find((entry) => entry.id === id) ||
    schemes.find((entry) => entry.id === state.colors.default);
  $$("[data-color-scheme]").forEach((button) =>
    button.setAttribute("aria-pressed", String(button.dataset.colorScheme === scheme.id)),
  );
  if (!state.viewer) return;
  const hexes = new Map(
    (scheme.filaments || []).flatMap((filament) =>
      filament.nodes.map((node) => [`part__${node}`, filament.hex]),
    ),
  );
  for (const part of state.viewer.parts) {
    const hex = hexes.get(part.node.name);
    for (const material of [part.node.material].flat()) {
      const saved = state.materials.get(material);
      if (!saved?.color) continue;
      if (hex) material.color.set(hex);
      else material.color.copy(saved.color);
      material.roughness = hex ? 0.55 : saved.roughness;
      material.metalness = hex ? 0 : saved.metalness;
    }
  }
}
function renderColors(data) {
  state.colors = data;
  const picker = $("[data-color-picker]");
  picker.innerHTML = data.schemes
    .map((scheme) => {
      const dots = scheme.swatches.map((hex) => `<i style="background:${escape(hex)}"></i>`).join("");
      return `<button type="button" data-color-scheme="${escape(scheme.id)}"><span class="color-dots" aria-hidden="true">${dots}</span>${escape(scheme.name)}</button>`;
    })
    .join("");
  picker.hidden = false;
  picker.addEventListener("click", (event) => {
    const button = event.target.closest("[data-color-scheme]");
    if (!button) return;
    const id = button.dataset.colorScheme;
    try {
      localStorage.setItem(COLOR_KEY, id);
    } catch {
      // Storage is blocked: the choice still applies to this page.
    }
    applyColors(id);
    announce(`${button.textContent} colors.`);
  });
  // The home page shows two viewers in frames; a choice in one recolors the other.
  window.addEventListener("storage", (event) => {
    if (event.key === COLOR_KEY) applyColors(event.newValue);
  });
  applyColors(savedColor());
}

function initializeViewer(viewer) {
  if (state.viewer) return;
  state.viewer = viewer;
  const Vector3 = viewer.camera.position.constructor;
  const Quaternion = viewer.camera.quaternion.constructor;
  viewer.model.updateMatrixWorld(true);
  for (const part of viewer.parts) {
    // Materials are cloned per part so a selected shell cannot recolor its neighbor.
    const clone = (material) => {
      const cloned = material.clone();
      state.materials.set(cloned, {
        transparent: cloned.transparent,
        opacity: cloned.opacity,
        depthWrite: cloned.depthWrite,
        emissive: cloned.emissive?.clone(),
        emissiveIntensity: cloned.emissiveIntensity,
        color: cloned.color?.clone(),
        roughness: cloned.roughness,
        metalness: cloned.metalness,
      });
      return cloned;
    };
    part.node.material = Array.isArray(part.node.material)
      ? part.node.material.map(clone)
      : clone(part.node.material);
    const worldDirection = partCenter(part).sub(viewer.assemblyCenter);
    if (worldDirection.lengthSq() < 1e-8) worldDirection.set(0.03, 0.02, 0);
    worldDirection.normalize().multiplyScalar(viewer.modelRadius * 0.9);
    const position = new Vector3(),
      rotation = new Quaternion(),
      scale = new Vector3();
    part.node.parent.matrixWorld.decompose(position, rotation, scale);
    state.explodeVectors.push(
      worldDirection.applyQuaternion(rotation.invert()).divide(scale),
    );
  }
  viewer._pick = (event) => {
    if (state.tab === "electrical") return null;
    const { ray } = viewer._raycaster(event);
    const hits = ray.intersectObjects(
      viewer.parts.filter((part) => part.node.visible).map((part) => part.node),
      false,
    );
    return hits.length ? viewer.byMesh.get(hits[0].object) : null;
  };
  const oldRefresh = viewer.refreshChrome;
  viewer.refreshChrome = () => {
    oldRefresh();
    $("[data-undo]").disabled = !viewer.undoStack.length;
  };
  const oldWalkState = viewer.onWalkState;
  viewer.onWalkState = (walk) => {
    oldWalkState?.(walk);
    if (walk.playing && $("[data-show-electronics]").checked) {
      $("[data-show-electronics]").checked = false;
      enableElectronics();
    }
  };
  const canvas = viewer.renderer.domElement;
  canvas.setAttribute(
    "aria-label",
    "Three-dimensional robot assembly. Use the Assembly, Parts and Wiring controls for keyboard access.",
  );
  let pointerStart = null;
  canvas.addEventListener("pointerdown", (event) => {
    pointerStart = { x: event.clientX, y: event.clientY };
  });
  canvas.addEventListener("pointerup", (event) => {
    if (
      pointerStart &&
      Math.hypot(
        event.clientX - pointerStart.x,
        event.clientY - pointerStart.y,
      ) < 4
    ) {
      const part = viewer._pick(event);
      if (part) selectPart(part);
    }
    pointerStart = null;
  });
  $("[data-undo]").addEventListener("click", () => viewer.undo());
  $("[data-reset]").addEventListener("click", () => {
    $("[data-explode]").value = 0;
    $("[data-explode-output]").value = "0%";
    cameraView("iso");
  });
  let beforeExplode = null;
  $("[data-explode]").addEventListener("input", (event) => {
    if (!beforeExplode) beforeExplode = viewer.offsets();
    viewer.stopWalk();
    if ($("[data-show-electronics]").checked) {
      $("[data-show-electronics]").checked = false;
      enableElectronics();
    }
    const amount = Number(event.target.value) / 100;
    viewer.parts.forEach((part, index) =>
      part.offset.copy(state.explodeVectors[index]).multiplyScalar(amount),
    );
    viewer.applyLayout();
    $("[data-explode-output]").value = `${event.target.value}%`;
  });
  $("[data-explode]").addEventListener("change", () => {
    viewer._commit(beforeExplode);
    beforeExplode = null;
  });
  // The control event covers orbit, pan, zoom, and damping without another animation loop.
  viewer.controls.addEventListener("change", renderOverlay);
  let narrowCanvas = viewer.container.clientWidth / viewer.container.clientHeight < .8;
  new ResizeObserver(() => {
    renderOverlay();
    const nextNarrow = viewer.container.clientWidth / viewer.container.clientHeight < .8;
    if (nextNarrow !== narrowCanvas) {
      narrowCanvas = nextNarrow;
      // Reframe once when crossing the phone aspect ratio, after the renderer resizes.
      requestAnimationFrame(() => cameraView($('[data-camera][aria-pressed="true"]')?.dataset.camera || "iso"));
    }
  }).observe(viewer.container);
  cameraView("iso");
  renderParts();
  renderPlacements();
  updateAppearance();
  applyColors(savedColor());
  renderOverlay();
  initializeWiring();
  announce(
    "Assembly loaded. Inspect parts or open the electrical installation plan.",
  );
}

window.addEventListener("microquack:ready", () =>
  initializeViewer(window.__viewer),
);
if (window.__viewer?.assemblyCenter) initializeViewer(window.__viewer);

function renderMotorIds(data) {
  state.motorRoutes = data;
  const motors = data.motors || [];
  $("[data-show-motors]").disabled = !motors.length;
  $("[data-motor-ids]").hidden = !motors.length;
  $("[data-motor-id-rows]").innerHTML = motors
    .map(
      (motor) =>
        `<tr><td>${escape(motor.joint.replace(/_/g, " "))}</td><td>${escape(motor.motor_id)}</td><td>${escape(motor.reference_motor_id ?? "—")}</td></tr>`,
    )
    .join("");
  renderOverlay();
}

function initializeWiring() {
  if (state.wiring || !state.viewer || !state.placement || !state.motorRoutes) return;
  try {
    state.wiring = createWiring(state.viewer, state.placement, state.motorRoutes);
    state.wiring.setVisible($("[data-show-electronics]").checked);
  } catch (error) {
    console.error(error);
    $("[data-wire-progress-label]").textContent = "Unavailable";
    $("[data-wire-detail]").textContent = "The wiring view could not start. Reload the page; the connection map and full guide remain available below.";
  }
}
$('[data-show-labels]').addEventListener('change', renderOverlay);
await Promise.allSettled([
  readJSON("data/electronics.json")
    .then((data) => {
      state.electrical = data;
      renderElectronics();
    })
    .catch(() => renderElectronics()),
  readJSON("data/placement.json")
    .then((data) => {
      state.placement = data;
      renderPlacements();
      if (state.tab === "electrical") setTab("electrical");
    })
    .catch(() => renderPlacements()),
  readJSON("stl/manifest.json")
    .then((data) => {
      state.v5 = data;
      renderParts();
    })
    .catch(() => {
      state.v5 = false;
      renderParts();
    }),
  readJSON("data/colors.json")
    .then(renderColors)
    .catch(() => {}),
  readJSON("data/motor_routes.json")
    .then(renderMotorIds)
    .catch(() => {}),
]);

initializeWiring();

if (!window.__viewer) {
  $("[data-viewer-loading]").innerHTML =
    '<p class="stage__fallback">The 3D renderer could not start. Use a browser with WebGL enabled, then reload. Part downloads and electrical build notes are still available in the workbench.</p>';
  $$("[data-camera], [data-reset], [data-explode]").forEach((control) => {
    control.disabled = true;
  });
}
