/* Readable workbench UI layered over the existing, self-contained Three.js viewer.
 * Engineering evidence comes from local JSON; no fit verdict is inferred from a render.
 */
import { buildWiringRoutes, createWiring, piContact } from "./wiring.js?v=20261225-tests";
import { setupPower } from "./power.js?v=20261224-speaker";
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
  harness: null,
  selected: null,
  solo: null,
  spot: null, // parts picked out by the Screws tab
  jawView: false,
  tab: "assembly",
  explodeVectors: [],
  explodeZoom: 1,
  materials: new Map(),
  socketMaterial: null,
  overlayFrame: 0,
  wiring: null,
  connections: null,
  colors: null,
  focusedComponents: null,
  piViewSaved: null,
  hardware: null,
  hardwareOpener: null,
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

const power = setupPower({
  onView(view) {
    closeHardware();
    leavePiFocus();
    if (view !== "model") state.wiring?.pause();
    $("[data-wiring-player]").hidden = view !== "model";
    $("#panel-electrical").scrollTop = 0;
  },
  onSelect(index) {
    if (state.wiring) {
      if (index < 0) state.wiring.clearSelection();
      else state.wiring.showRoute(index);
    } else {
      // The circuit is usable while the GLB loads, or without WebGL.
      power.highlight(index);
      const route = state.connections[index];
      $("[data-wire-detail]").textContent = route ? route.name + " · " + route.detail : "Select a wire for details.";
    }
  },
});

function setTab(name, focus = false) {
  closeHardware();
  showJawPivot(false);
  spotlight(null);
  showAlone(null);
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
  $(".viewport-heading h1").textContent = name === "electrical" ? "The whole duck, parts and wires" : "Explore the assembly";
  $(".viewer-help dl").innerHTML = name === "electrical"
    ? "<dt>Click a board or servo</dt><dd>See what it is, its size and its wires</dd><dt>Drag anywhere</dt><dd>Orbit the robot</dd><dt>Scroll / pinch</dt><dd>Zoom</dd><dt>Select a connection</dt><dd>Use the route list</dd><dt>Play or scrub</dt><dd>Build up the wiring</dd><dt>Expand / Restore</dt><dd>Show or hide the panels</dd>"
    : state.assemblyHelp;
  $(".wiring-tabs").hidden = name !== "electrical";
  if (name === "electrical") power.show(power.view);
  else {
    $(".schematic").hidden = true;
    $("[data-wiring-player]").hidden = true;
    delete document.body.dataset.sheet;
  }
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
// Manifest paths are relative to hardware/ on disk and to the site root on the web (tools/site.py).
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
        servoToggle.checked = false;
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
  if (state.jawView) return;
  if (!part.sockets && part.node.userData.reference_label) part.label = part.node.userData.reference_label;
  state.selected = part;
  if (state.solo !== part) state.solo = null;
  updateAppearance();
  const entries = v5Entries(stem(part.node.name));
  const notes = entries.map((entry) => entry.note).filter(Boolean);
  if (!notes.length && part.node.userData.fit_scope) notes.push(part.node.userData.fit_scope);
  const status = entries.length ? v5Status(entries[0]) : { style: "review", label: "Reference hardware" };
  const size = entries[0]?.size_mm ? { dimensions_mm: entries[0].size_mm } : null;
  const downloads = entries.length
    ? entries.map((entry) => `<p class="small-note"><strong>${escape(entry.name)}</strong> · ${escape(v5Meta(entry))}<br>${v5Links(entry).join(" · ")}</p>`).join("") +
      '<a class="text-link" href="https://github.com/kaifanyu/microquack/blob/main/hardware/BUILD.md#print-files">Print notes</a>'
    : '<p class="small-note">Reference hardware · not a printable part.</p>';
  // The home page shows this panel as a card over the model while a part is selected.
  $("[data-selection]").dataset.active = "";
  $("[data-selection]").innerHTML =
    `<h3>${escape(entries[0]?.name || part.label)}</h3>${size ? `<p class="part-dimensions">${escape(dimensions(size))}<small>mm</small></p>` : ""}${statusLine(status)}<p class="small-note">${escape(notes.length ? notes.join(" ") : "No dimensional fit is implied by the visual assembly.")}</p>${downloads}<div class="button-row"><button type="button" data-solo aria-pressed="false">Show alone</button><button type="button" data-focus-selection>Focus part</button><button type="button" data-clear-selection>Clear selection</button></div>`;
  $("[data-focus-selection]").addEventListener("click", () => focusPart(part));
  $("[data-solo]").addEventListener("click", () => showAlone(state.solo === part ? null : part));
  $("[data-clear-selection]").addEventListener("click", () => {
    showAlone(null);
    state.selected = null;
    delete $("[data-selection]").dataset.active;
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
// Hide everything except one part and fill the view with it; null brings the duck back.
function showAlone(part) {
  if (state.solo === part) return;
  state.solo = part;
  updateAppearance();
  if (part) focusPart(part, 0);
  else cameraView("iso");
  const button = $("[data-solo]");
  if (button) {
    button.setAttribute("aria-pressed", String(!!part));
    button.textContent = part ? "Show all" : "Show alone";
  }
}
/* Screws tab: the jaw pivot pulled apart along its axis, and the list from data/bom.json. */
const JAW_STACK = { // node (the loader writes _ for spaces): how far it is pulled out, mm toward the duck's right
  "M3×12_screw_·_jaw_pivot": 44, "part__jaw": 20, "part__motor_support": 0,
  "bearing_4": -22, "M3_washer_·_jaw_pivot": -34, "M3_nut_·_jaw_pivot": -46,
};
function spreadJaw(amount) {
  const viewer = state.viewer;
  const Vector3 = viewer.camera.position.constructor, Quaternion = viewer.camera.quaternion.constructor;
  const position = new Vector3(), rotation = new Quaternion(), scale = new Vector3();
  for (const part of viewer.parts) {
    if (!(part.node.name in JAW_STACK)) continue;
    part.node.parent.matrixWorld.decompose(position, rotation, scale);
    part.offset.set(0, 0, JAW_STACK[part.node.name] * amount / 1000).applyQuaternion(rotation.invert()).divide(scale);
  }
  viewer.applyLayout();
}
function showJawPivot(on) {
  const viewer = state.viewer;
  if (!viewer || state.jawView === on) return;
  if (on) { spotlight(null); showAlone(null); }
  viewer.reset();
  zoomForExplode(0);
  $("[data-explode]").value = 0;
  $("[data-explode-output]").value = "0%";
  state.jawView = on;
  const slider = $("[data-jaw-spread]"), button = $("[data-jaw-view]");
  slider.hidden = !on;
  slider.value = 100;
  button.textContent = on ? "Show the whole duck" : "Show in 3D";
  button.setAttribute("aria-pressed", String(on));
  updateAppearance();
  if (!on) return cameraView("iso");
  const bearing = viewer.parts.find((part) => part.node.name === "bearing_4");
  viewer.model.updateMatrixWorld(true);
  const target = partCenter(bearing), Vector3 = viewer.camera.position.constructor;
  // Replaces the reset animation above, which would pull the pieces back in.
  viewer.parts.forEach((part) => part.offset.set(0, 0, 0));
  viewer.animateTo((_, t) => spreadJaw(t));
  viewer.controls.target.copy(target);
  viewer.camera.position.copy(target).addScaledVector(new Vector3(-0.85, 0.32, 0.35).normalize(), 0.22 * Math.max(1, 1.2 / viewer.camera.aspect));
  viewer.controls.update();
}
$("[data-jaw-view]").addEventListener("click", () => showJawPivot(!state.jawView));
$("[data-jaw-spread]").addEventListener("input", (event) => spreadJaw(Number(event.target.value) / 100));

function spotlight(parts) {
  if (!parts && !state.spot) return;
  if (parts) { showJawPivot(false); showAlone(null); }
  state.spot = parts && new Set(parts);
  if (!parts) $$("[data-spot]").forEach((button) => button.setAttribute("aria-pressed", "false"));
  updateAppearance();
}
const compact = (text) => text.toLowerCase().replace(/[\s.]+/g, "").match(/^(?:bearing(?:25|10)|(?:m|pa|ka)\d+×\d+)/)?.[0];
// Which drawn pieces a line of the list means: bearings by their place, screws by the size in their name.
function drawnPieces(item) {
  const parts = state.viewer?.parts || [], size = compact(item.name);
  if (/^Bearing/.test(item.name)) return parts.filter((part) => (size === "bearing25" ? /^bearing hip yaw/ : /^bearing (?:ankle|head side)/).test(part.node.userData.reference_label || ""));
  const place = /jaw's right pivot/i.test(item.where) ? /jaw_pivot/ : /battery foot/i.test(item.where) ? /foot/ : /motor support|head shell|sg92r|printed parts onto the servo cases/i.test(item.where) ? null : /./;
  return place ? parts.filter((part) => compact(part.node.userData.reference_label || part.label) === size && place.test(part.node.name)) : [];
}
function renderHardware(bom) {
  const items = bom.groups.flatMap((group) => group.items || []).filter((item) => /^Bearing|screw|bolt/i.test(item.name) && !/servo,/.test(item.name));
  const groups = [["Bearings", /^Bearing/], ["M3", /^(?:M3|PA3)/], ["M2.5 and M2.6", /^M2\.[56]/], ["M2 and smaller", /./]].map(([title, test]) => [title, test, []]);
  for (const item of items) groups.find(([, test]) => test.test(item.name))[2].push(item);
  const screws = items.filter((item) => !/^Bearing/.test(item.name)).reduce((sum, item) => sum + Number(item.qty), 0);
  $("[data-hardware-list]").innerHTML = groups.map(([title, , rows]) => `<div class="control-section"><h3>${escape(title)}</h3><table class="hardware-table"><thead><tr><th>Qty</th><th>Size and place</th><th><span class="visually-hidden">Show</span></th></tr></thead><tbody>${rows.map((item) => {
    const count = drawnPieces(item).length;
    return `<tr><td>${escape(item.qty)}</td><td><strong>${escape(item.name)}</strong>${escape(item.where)}${item.fit ? `<span>Hole: ${escape(item.fit)}</span>` : ""}</td><td>${count ? `<button type="button" data-spot="${items.indexOf(item)}" aria-pressed="false" aria-label="Show ${escape(item.name)} in 3D">${count < item.qty ? `Show ${count}` : "Show"}</button>` : ""}</td></tr>`;
  }).join("")}</tbody></table></div>`).join("") + `<p class="small-note">${screws} screws in all. The model doesn't draw every one: lines without a Show button aren't in it, and "Show 8" means 8 of them are.</p>`;
  $$("[data-spot]").forEach((button) => button.addEventListener("click", () => {
    const on = button.getAttribute("aria-pressed") !== "true";
    spotlight(null);
    if (!on) return;
    spotlight(drawnPieces(items[button.dataset.spot]));
    button.setAttribute("aria-pressed", "true");
  }));
}
function hardwareReady() {
  if (!state.viewer || !state.bom) return;
  renderHardware(state.bom);
  $("[data-jaw-view]").disabled = !state.viewer.parts.some((part) => part.node.name === "M3_nut_·_jaw_pivot");
}
function focusPart(part, closest = 1.35) {
  const viewer = state.viewer;
  viewer.model.updateMatrixWorld(true);
  const center = partCenter(part);
  const { geometry } = part.node;
  geometry.computeBoundingSphere();
  const Vector3 = viewer.camera.position.constructor;
  const radius = geometry.boundingSphere.radius * part.node.getWorldScale(new Vector3()).x;
  const distance = Math.max(viewer.modelRadius * closest, (radius * 3.4) / Math.min(1, viewer.camera.aspect));
  const direction = viewer.camera.position
    .clone()
    .sub(viewer.controls.target)
    .normalize();
  viewer.controls.target.copy(center);
  viewer.camera.position
    .copy(center)
    .addScaledVector(direction, distance);
  viewer.controls.update();
}

function cameraView(view) {
  const viewer = state.viewer;
  if (!viewer) return;
  if (state.focusedComponents) leavePiFocus(false);
  const directions = {
    iso: [0.85, 0.5, 1.1],
    front: [1, 0.06, 0],
    side: [0, 0.06, 1],
    top: [0.001, 1, 0],
  };
  const Vector3 = viewer.camera.position.constructor;
  const direction = new Vector3(...directions[view]).normalize();
  const target = viewer.assemblyCenter.clone();
  // On a phone, the home page puts the take-apart bar under the duck: step back and lift the duck above it.
  const phone = document.documentElement.dataset.embed === "assembly" && innerWidth <= 560;
  // Increase distance on a narrow viewport to avoid cropping the full robot.
  const distance =
    viewer.modelRadius * Math.max(state.tab === "electrical" ? (viewer.camera.aspect < .8 ? 5.1 : 4.1) : 3.5, 2.4 / viewer.camera.aspect) * state.explodeZoom * (phone ? 1.15 : 1);
  if (phone) target.y -= viewer.modelRadius * 0.22;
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
$("[data-expand-diagram]").addEventListener("click", () => $("[data-expand-view]").click());
$("[data-expand-view]").addEventListener("click", () => {
  const expanded = document.body.dataset.expanded !== "true";
  document.body.dataset.expanded = String(expanded);
  $("[data-expand-diagram]").textContent = expanded ? "Restore" : "Expand";
  $("[data-expand-diagram]").setAttribute("aria-expanded", String(expanded));
  $("[data-expand-view]").setAttribute("aria-expanded", String(expanded));
  $("[data-expand-view]").setAttribute("aria-label", expanded ? "Restore workbench panels" : "Expand model view");
  $("[data-expand-view]").textContent = expanded ? "Restore" : "Expand";
  requestAnimationFrame(() => cameraView("iso"));
});
window.addEventListener("keydown", event => {
  if (event.key !== "Escape") return;
  if (state.hardware) closeHardware(true);
  else if (state.focusedComponents) leavePiFocus();
  else if (document.body.dataset.expanded === "true") $("[data-expand-view]").click();
});

// Step back as the parts spread out, keeping the current angle.
function zoomForExplode(amount) {
  const { camera, controls } = state.viewer;
  const zoom = 1 + 1.1 * amount;
  camera.position.sub(controls.target).multiplyScalar(zoom / state.explodeZoom).add(controls.target);
  state.explodeZoom = zoom;
  controls.update();
}

function isCover(part) {
  return /(?:top head shell|bottom head shell|left shell|right shell|face part|jaw soft|soft mouth top)/i.test(
    part.label,
  );
}
function isSTS(part) {
  return /^STS3215[ _]servo/.test(part.node.name);
}
function isServo(part) {
  // three.js turns the spaces in GLB node names into underscores ("STS3215_servo_·_hip_l").
  return isSTS(part) || /^SG92R[ _]servo/.test(part.node.name);
}

// The shared STS3215 case has a single 19 × 4.6 mm recess and no connector detail.
// Mark its two 3-pin sockets in case-local mm. These stay inside the recess so they
// don't change the case dimensions or imply clearance for a plug or its wires.
function markServoSockets() {
  if (!state.viewer || !state.motorRoutes || state.socketMaterial || document.documentElement.dataset.embed === "sim") return;
  const T = window.__microquackThree;
  const vertices = [];
  function face(left, bottom, right, top) {
    vertices.push(
      left, bottom, 0, right, bottom, 0, right, top, 0,
      left, bottom, 0, right, top, 0, left, top, 0,
    );
  }
  for (const x of [-4.75, 4.75]) {
    // White surrounds, separated by a dark divider, with three contact markers.
    face(x - 4.55, -2.2, x + 4.55, -1.15);
    face(x - 4.55, 1.15, x + 4.55, 2.2);
    face(x - 4.55, -1.15, x - 3.55, 1.15);
    face(x + 3.55, -1.15, x + 4.55, 1.15);
    for (const pin of [x - 2.54, x, x + 2.54]) {
      face(pin - 0.37, -0.37, pin + 0.37, 0.37);
    }
  }
  const geometry = new T.BufferGeometry();
  geometry.setAttribute("position", new T.BufferAttribute(new Float32Array(vertices), 3));
  geometry.computeVertexNormals();
  state.socketMaterial = new T.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffffff, emissiveIntensity: 0.35 });
  // Match the actual case nodes. The auxiliary neck horns also start with "STS3215 servo".
  const motors = new Map(state.motorRoutes.motors.map(motor => [nodeName(motor.node_name), motor]));
  for (const part of state.viewer.parts) {
    const motor = motors.get(part.node.name);
    if (!motor) continue;
    part.label = motorLabel(motor);
    part.sockets = new T.Mesh(geometry, state.socketMaterial);
    part.sockets.name = "STS3215 sockets";
    part.sockets.position.set(35.125, 177.7, 16.71);
    part.node.add(part.sockets);
  }
}
// Tick boxes in the Wiring tab. A part's group comes from its node name; legs and head are told apart by height.
const PART_GROUPS = {
  bodyshells: "Body shells", headshells: "Head shells", head: "Head and neck", torso: "Torso", legs: "Legs and feet",
  servos: "Servos", electronics: "Electronics", speaker: "Speaker and amp", fasteners: "Screws and bearings",
};
const hiddenGroups = new Set();
const isPrinted = (part) => part.node.name.startsWith("part__");
function partGroup(part) {
  const name = part.node.name;
  if (isServo(part) || /^STS3215/.test(name)) return "servos";
  if (/speaker|__amp$/.test(name)) return "speaker";
  if (/^electronics__/.test(name)) return "electronics";
  if (!isPrinted(part)) return "fasteners";
  if (/(?:left|right)_shell$/.test(name)) return "bodyshells";
  if (/head_shell$/.test(name)) return "headshells";
  if (/trunk|battery|bms|ubec|hip_yaw_bearing_keeper/.test(name)) return "torso";
  part.height ??= partCenter(part).y * 1000; // read once, in the rest pose
  return part.height > 185 ? "head" : "legs";
}
function isOldElectronics(part) {
  // V5 boards modeled in the GLB stay visible; the overlay draws boxes only for parts without a model.
  if (state.placement?.components?.some((component) => [component.mesh_node, ...(component.more_nodes || [])].includes(part.node.name))) return false;
  return (
    part.node.name.startsWith("electronics__") ||
    state.placement?.removed_nodes?.includes(part.node.name) ||
    /compute board|BNO085|battery.*NP.F970/i.test(part.label)
  );
}
function updateAppearance() {
  if (!state.viewer) return;
  const overlay = $("[data-show-electronics]").checked;
  const highlightBearings = state.tab === "assembly" && bearingToggle.checked;
  const servosOnly = state.tab === "assembly" && servoToggle.checked;
  if (state.socketMaterial) state.socketMaterial.visible = !highlightBearings;
  for (const part of state.viewer.parts) {
    part.node.visible = state.jawView ? part.node.name in JAW_STACK : state.solo ? part === state.solo : !(
      (servosOnly && !isSTS(part)) ||
      (!$("[data-show-covers]").checked && isCover(part)) ||
      (overlay && isOldElectronics(part)) ||
      (state.focusedComponents && !state.focusedComponents.has(hardwareAt(part))) ||
      // The Wiring tab's "Show in 3D" checkboxes apply only while the wiring overlay is on.
      (overlay && hiddenGroups.has(partGroup(part)))
    );
    const materials = Array.isArray(part.node.material)
      ? part.node.material
      : [part.node.material];
    for (const material of materials) {
      const saved = state.materials.get(material);
      const isBearing = part.node.userData?.reference_label?.startsWith("bearing ");
      const transparent = (overlay && isPrinted(part) && $(partGroup(part).endsWith("shells") ? "[data-xray]" : "[data-xray-frame]").checked) || (highlightBearings && !isBearing) || (state.spot && !state.spot.has(part)) || (state.jawView && part.node.name === "part__motor_support");
      const wasTransparent = material.transparent;
      material.transparent = transparent || saved.transparent;
      if (material.transparent !== wasTransparent) material.needsUpdate = true; // three.js compiles opacity out of opaque materials
      material.opacity = transparent ? (state.spot ? 0.05 : 0.12) : saved.opacity;
      material.depthWrite = transparent ? false : saved.depthWrite;
      if (material.emissive) {
        material.emissive.copy(saved.emissive);
        material.emissiveIntensity = saved.emissiveIntensity;
        if ((part === state.selected && !state.solo && !state.jawView) || state.spot?.has(part) || (state.hardware && hardwareAt(part) === state.hardware)) {
          material.emissive.set("#b7552b");
          material.emissiveIntensity = 0.25;
        }
      }
    }
  }
}
$("[data-show-covers]").addEventListener("change", updateAppearance);
$("[data-xray]").addEventListener("change", updateAppearance);
$("[data-xray-frame]").addEventListener("change", updateAppearance);
// The home page's frame has no panel to hide parts, so its Wiring view looks through the frame as well.
$("[data-xray-frame]").checked = !!document.documentElement.dataset.embed;
$("[data-part-groups]").innerHTML = Object.entries(PART_GROUPS)
  .map(([key, label]) => `<label><input type="checkbox" data-part-group="${key}" checked />${label}</label>`)
  .join("");
function togglePartGroup(key, on) {
  hiddenGroups[on ? "delete" : "add"](key);
  $(`[data-part-group="${key}"]`).checked = on;
  updateAppearance();
}
$$("[data-part-group]").forEach((box) => box.addEventListener("change", () => togglePartGroup(box.dataset.partGroup, box.checked)));
$$("[data-all-parts]").forEach((button) =>
  button.addEventListener("click", () => Object.keys(PART_GROUPS).forEach((key) => togglePartGroup(key, button.dataset.allParts === "on"))),
);

function enableElectronics() {
  const enabled = $("[data-show-electronics]").checked;
  if (!enabled) { closeHardware(); leavePiFocus(); }
  if (enabled && state.viewer) {
    state.viewer.reset();
    zoomForExplode(0);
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
  $(".viewport-footnote").textContent = enabled ? "Wires in the rest pose · dimensions in mm" : "Dimensions in mm · visual gait only";
  updateAppearance();
  state.wiring?.setVisible(enabled);
  renderOverlay();
}
$("[data-show-electronics]").addEventListener("change", enableElectronics);
const bearingToggle = $("[data-highlight-bearings]");
const servoToggle = $("[data-sts-only]");
for (const [toggle, other] of [[bearingToggle, servoToggle], [servoToggle, bearingToggle]]) {
  toggle.addEventListener("change", () => {
    if (toggle.checked) {
      other.checked = false;
      showAlone(null);
    }
    updateAppearance();
  });
}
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
        `<article class="component"><div class="component-title"><span>${escape(part.name || part.label || part.id)}</span><span class="qty">${escape(part.qty ?? part.quantity ?? 1)} ×</span></div>${part.what ? `<p>${escape(part.what)}</p>` : ""}<p>${escape(sentence(part.role))}</p>${part.notes ? `<p>${escape(sentence(part.notes))}</p>` : ""}${safeSource(part.source_url) ? `<a href="${escape(part.source_url)}" target="_blank" rel="noopener noreferrer">Manufacturer reference ↗</a>` : ""}${part.id === "servos" ? "" : `<button type="button" data-show-hardware="${escape(part.id)}">Show in 3D</button>`}</article>`,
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
  $("[data-inspect-pi]").disabled = !state.wiring || !data?.components?.some(component => component.id === "pi_zero2w");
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

// Wiring view: click a board, allowance box or servo to see what it is, its size and its wires.
// Hardware ids are placement.json component ids, or "motor:<ID>" for bus servos.
const nodeName = (name) => name.replace(/\s/g, "_"); // three.js renames GLB nodes this way
const motorLabel = motor => `STS3215 servo · ID ${motor.motor_id} · ${motor.joint.replace(/_/g, " ")}`;
const placed = (id) => state.placement?.components?.find((component) => component.id === id);
function hardwareAt(part, point) {
  const name = part.node.name;
  const servo = name.replace(/_·_output_horn$/, "");
  const motor = state.motorRoutes?.motors?.find((item) => nodeName(item.node_name) === servo);
  if (motor) return `motor:${motor.motor_id}`;
  // If components share one mesh, take the smallest envelope around the clicked point.
  const volume = (component) => component.size_mm.reduce((product, side) => product * side, 1);
  const candidates = (state.placement?.components || [])
    .filter((component) => [component.mesh_node, ...(component.more_nodes || [])].some((node) => node && nodeName(node) === name))
    .sort((a, b) => volume(a) - volume(b));
  const around = (component) =>
    point?.toArray().every((value, axis) => Math.abs(value * 1000 - component.center_mm[axis]) <= component.size_mm[axis] / 2 + 0.5);
  return (candidates.find(around) || candidates.at(-1))?.id || null;
}
function pickHardware(event) {
  const viewer = state.viewer;
  if (!viewer || !state.wiring) return null;
  // Transparent shells let the click through; opaque printed parts block what is behind them.
  const opaque = (part) => isPrinted(part) && [part.node.material].flat().some((material) => material.opacity > 0.5);
  const targets = viewer.parts.filter((part) => part.node.visible && (opaque(part) || hardwareAt(part))).map((part) => part.node);
  const boards = state.wiring.boards.filter((mesh) => mesh.visible);
  const [hit] = viewer._raycaster(event).ray.intersectObjects([...boards, ...targets], false);
  if (!hit) return null;
  return hit.object.userData.componentId || hardwareAt(viewer.byMesh.get(hit.object), hit.point);
}
function modelSize(id) {
  const part = state.viewer.parts.find((item) => !item.node.name.endsWith("_output_horn") && hardwareAt(item) === id);
  if (!part) return null;
  const Vector3 = state.viewer.camera.position.constructor;
  part.node.geometry.computeBoundingBox();
  const size = part.node.geometry.boundingBox.getSize(new Vector3()).multiply(part.node.getWorldScale(new Vector3()));
  return size.toArray().map((value) => Math.round(value * 10000) / 10);
}
function hardwareInfo(id) {
  const parts = state.electrical?.components || [];
  if (id.startsWith("motor:")) {
    const motor = state.motorRoutes.motors.find((item) => `motor:${item.motor_id}` === id);
    const servo = parts.find((part) => part.id === "servos");
    return { ...servo, name: motorLabel(motor), role: null, size: modelSize(id), basis: "Servo case in the 3D model" };
  }
  const component = placed(id);
  const part = parts.find((item) => item.id === id);
  return {
    name: part?.name || component.label,
    what: part?.what,
    role: part?.role || component.installation,
    notes: part?.notes || component.note,
    source_url: part?.source_url,
    size: component.size_mm,
    basis: component.kind === "allowance"
      ? "Space reserved in the model, not the part’s measured size"
      : component.size_placeholder
        ? "Placeholder until the part is measured"
        : "Envelope in the 3D model",
  };
}
function openHardware(id, pointer) {
  const card = $("[data-hardware-card]");
  const info = hardwareInfo(id);
  state.hardware = id;
  state.wiring.setHardware(id);
  updateAppearance();
  const wires = state.wiring.routes.map((route, index) => ({ route, index })).filter(({ route }) => route.ends.includes(id));
  const size = info.size && [...info.size].sort((a, b) => b - a).map(fmt).join(" × ");
  card.innerHTML = `<div class="hardware-card__head"><h2 id="hardware-title">${escape(info.name)}</h2><button type="button" data-hardware-close aria-label="Close">×</button></div>
    ${info.what ? `<p>${escape(info.what)}</p>` : ""}
    <dl>${size ? `<dt>Size</dt><dd><strong>${escape(size)} mm</strong><span>${escape(info.basis)}</span></dd>` : ""}${info.role ? `<dt>Where</dt><dd>${escape(sentence(info.role))}</dd>` : ""}</dl>
    <h3>Wires <span>${wires.length}</span></h3>
    ${wires.length ? `<ul>${wires.map(({ route, index }) => `<li><button type="button" data-hardware-wire="${index}" aria-expanded="false"><i style="background:${route.color}"></i><span>${escape(route.name)}</span></button><p hidden>${escape(route.detail)}</p></li>`).join("")}</ul>` : '<p class="small-note">No wires are planned for this part.</p>'}
    ${info.notes ? `<details><summary>Installation notes</summary><p>${escape(sentence(info.notes))}</p></details>` : ""}
    ${safeSource(info.source_url) ? `<a href="${escape(info.source_url)}" target="_blank" rel="noopener noreferrer">Manufacturer reference ↗</a>` : ""}`;
  card.hidden = false;
  card.scrollTop = 0;
  // The card sits at the right of the stage, clear of the duck; switch sides if it would cover the click.
  const box = card.getBoundingClientRect();
  card.dataset.side = pointer && pointer.clientX > $(".stage").getBoundingClientRect().right - box.width - 40 ? "left" : "right";
  card.focus({ preventScroll: true });
}
function closeHardware(returnFocus = false) {
  if (!state.hardware) return;
  state.hardware = null;
  $("[data-hardware-card]").hidden = true;
  state.wiring?.setHardware(null);
  updateAppearance();
  if (returnFocus) state.hardwareOpener?.focus({ preventScroll: true });
  state.hardwareOpener = null;
}
$("[data-hardware-card]").addEventListener("click", (event) => {
  if (event.target.closest("[data-hardware-close]")) return closeHardware(true);
  const button = event.target.closest("[data-hardware-wire]");
  if (!button) return;
  const open = button.getAttribute("aria-expanded") !== "true";
  $$("[data-hardware-wire]").forEach((item) => {
    const active = open && item === button;
    item.setAttribute("aria-expanded", String(active));
    item.parentElement.querySelector("p").hidden = !active;
  });
  if (open) state.wiring.showRoute(Number(button.dataset.hardwareWire));
  else state.wiring.clearSelection();
});
$("[data-component-list]").addEventListener("click", (event) => {
  const button = event.target.closest("[data-show-hardware]");
  if (!button || !state.wiring || !placed(button.dataset.showHardware)) return;
  if (!$("[data-show-electronics]").checked) setTab("electrical");
  closeHardware();
  power.show("model");
  state.hardwareOpener = button;
  openHardware(button.dataset.showHardware);
  $(".stage").scrollIntoView({ block: "nearest" });
});
// The panel's own wire controls take over the highlight.
document.addEventListener("click", (event) => {
  if (event.target.closest("[data-wire], [data-power-wire], [data-wire-group], [data-all-wires], [data-wire-play], [data-wire-reset]")) closeHardware();
  if (event.target.closest("[data-wire], [data-power-wire], [data-hardware-wire]")) {
    leavePiFocus();
    if (!$("[data-show-electronics]").checked) $("[data-show-electronics]").click();
    if (!$("[data-show-wiring]").checked) $("[data-show-wiring]").click();
  }
}, true);
$("[data-wire-progress]").addEventListener("input", () => closeHardware());

function leavePiFocus(resetCamera = true) {
  if (!state.focusedComponents) return;
  state.focusedComponents = null;
  delete document.body.dataset.piFocus;
  $("[data-sheet-hint]").textContent = "Select a board or servo to highlight its connections.";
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
  if (state.focusedComponents && event.target.closest("[data-wire], [data-hardware-wire], [data-wire-group], [data-all-wires], [data-wire-play], [data-wire-reset]")) leavePiFocus();
});
$("[data-inspect-pi]").addEventListener("click", () => {
  const pi = state.placement?.components?.find(component => component.id === "pi_zero2w");
  const viewer = state.viewer;
  if (!pi || !viewer || !state.wiring) return;
  power.show("model");
  if (!$("[data-show-electronics]").checked) $("[data-show-electronics]").click();
  state.piViewSaved = Object.fromEntries(["[data-xray]", "[data-show-labels]", "[data-show-boards]", "[data-show-motors]", "[data-show-wiring]"].map(selector => [selector, $(selector).checked]));
  state.focusedComponents = new Set(["pi_zero2w", "camera", "servo_adapter"]);
  document.body.dataset.piFocus = "true";
  $("[data-sheet-hint]").textContent = "Select a colored pin to isolate its wire. Square pad 1 is at the top left.";
  $("[data-reset-pi]").hidden = false;
  $("[data-xray]").checked = true;
  $("[data-show-labels]").checked = true;
  $("[data-show-boards]").checked = true;
  $("[data-show-motors]").checked = false;
  $("[data-show-wiring]").checked = true;
  state.wiring?.setComponentFilter([...state.focusedComponents]);
  state.wiring?.setVisible(true);
  updateAppearance();
  const Vector3 = viewer.camera.position.constructor;
  const center = new Vector3(...pi.center_mm).multiplyScalar(.001);
  // Looking from +Y above the board gives odd pins on the left, pin 1 at the top.
  const direction = new Vector3(0, 1, .08).normalize();
  center.x -= .012;
  const span = Math.max(.12, .13 / viewer.camera.aspect);
  viewer.controls.target.copy(center);
  viewer.camera.position.copy(center).addScaledVector(direction, span / (2 * Math.tan(viewer.camera.fov * Math.PI / 360)));
  viewer.controls.update();
  $$("[data-camera]").forEach(button => button.setAttribute("aria-pressed", "false"));
  renderOverlay();
  $(".stage").scrollIntoView({ block: "nearest" });
  announce("Pi GPIO header from above. Select a colored contact for the connected wire.");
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
  battery: "18650 holder · rear",
  servo_adapter: "Servo interface",
  imu: "IMU · casing front",
  ubec: "UBEC 5 V",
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
  if (state.focusedComponents && state.connections) {
    const anchor = state.connections.find(r=>r.id==="W15").points.at(-1);
    const a = project(anchor), b = project(piContact(anchor,4));
    const radius = Math.min(12, Math.hypot(b.x-a.x,b.y-a.y)*.45);
    let marker;
    for (let pin=1;pin<=40;pin++) {
      const {x,y,z} = project(piContact(anchor,pin));
      if (z < -1 || z > 1) continue;
      const i = state.connections.findIndex(r=>r.pin===pin);
      const route = state.connections[i];
      const cell = svgElement("g", {transform:`translate(${x} ${y})`});
      const color = route ? (pin===1 ? "#15715b" : route.color) : "#e2e6df";
      const shape = pin===1 ? svgElement("rect",{x:-radius,y:-radius,width:2*radius,height:2*radius}) : svgElement("circle",{r:radius});
      shape.setAttribute("fill",color);
      shape.setAttribute("stroke",i>=0 && power.selected===i ? "#202420" : "white");
      shape.setAttribute("stroke-width",i>=0 && power.selected===i ? 3 : 1);
      cell.append(shape);
      if (radius >= 6) {
        const label=svgElement("text",{"text-anchor":"middle",y:radius*.36},String(pin));
        label.style.cssText=`font-size:${radius*1.03}px;stroke:none;fill:${route ? 'white' : '#202420'}`;
        cell.append(label);
      }
      if (route) {
        if (power.selected===i) {
          // Identify the exact contact even when its lead passes behind the adjacent pin.
          const endX = x+110 < width ? x+77 : x-77;
          marker = svgElement("g", {});
          marker.append(svgElement("line",{x1:x+radius,y1:y,x2:endX,y2:y,stroke:"#202420","stroke-width":1.5}));
          marker.append(svgElement("rect",{x:endX-31,y:y-13,width:62,height:26,rx:6,fill:"#202420"}));
          const pinLabel = svgElement("text",{x:endX,y:y+4,"text-anchor":"middle"},"Pin "+pin);
          pinLabel.style.cssText="stroke:none;fill:white";
          marker.append(pinLabel);
        }
        cell.style.cssText="pointer-events:all;cursor:pointer";
        cell.append(svgElement("title",{},route.name));
        cell.addEventListener("click",()=>{
          closeHardware();
          if (power.selected===i) state.wiring.clearSelection();
          else state.wiring.showRoute(i);
        });
      }
      svg.append(cell);
    }
    if (marker) svg.append(marker);
    return;
  }
  const labels = [];
  if ($("[data-show-motors]").checked && !hiddenGroups.has("servos"))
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

// The duck's colors from data/colors.json. Only the printed parts listed there change;
// servos, screws and boards keep the colors in the model.
function applyColors() {
  if (!state.viewer || !state.colors) return;
  const hexes = new Map(
    state.colors.filaments.flatMap((filament) =>
      filament.nodes.map((node) => [`part__${node}`, filament.hex]),
    ),
  );
  for (const part of state.viewer.parts) {
    const hex = hexes.get(part.node.name);
    if (!hex) continue;
    for (const material of [part.node.material].flat()) {
      material.color.set(hex);
      material.roughness = 0.55;
      material.metalness = 0;
    }
  }
}

function initializeViewer(viewer) {
  if (state.viewer) return;
  state.viewer = viewer;
  markServoSockets();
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
      });
      return cloned;
    };
    part.node.material = Array.isArray(part.node.material)
      ? part.node.material.map(clone)
      : clone(part.node.material);
    const worldDirection = partCenter(part).sub(viewer.assemblyCenter);
    if (worldDirection.lengthSq() < 1e-8) worldDirection.set(0.03, 0.02, 0);
    worldDirection.normalize().multiplyScalar(viewer.modelRadius * 0.9);
    // E5 parts that sit inside each other carry their own pull-out vector, in assembly mm.
    if (part.node.userData.explode_mm) worldDirection.set(...part.node.userData.explode_mm).multiplyScalar(0.001);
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
      if (state.tab === "electrical") {
        const id = pickHardware(event);
        if (id) openHardware(id, event);
        else closeHardware();
      } else {
        const part = viewer._pick(event);
        if (part) selectPart(part);
      }
    }
    pointerStart = null;
  });
  // A pointer over clickable hardware, checked at most once per frame.
  let hoverFrame = 0;
  canvas.addEventListener("pointermove", (event) => {
    if (state.tab !== "electrical" || event.buttons || hoverFrame) return;
    hoverFrame = requestAnimationFrame(() => {
      hoverFrame = 0;
      canvas.style.cursor = state.tab === "electrical" && pickHardware(event) ? "pointer" : "";
    });
  });
  $("[data-undo]").addEventListener("click", () => viewer.undo());
  $("[data-reset]").addEventListener("click", () => {
    showJawPivot(false);
    showAlone(null);
    zoomForExplode(0);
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
    zoomForExplode(amount);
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
  applyColors();
  renderOverlay();
  initializeWiring();
  hardwareReady();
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
  markServoSockets();
  updateAppearance();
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
  if (state.wiring || !state.connections || !state.viewer) return;
  try {
    state.wiring = createWiring(state.viewer, state.placement, state.connections, index => {
      power.highlight(index);
      if (state.focusedComponents) renderOverlay();
    });
    state.wiring.setVisible($("[data-show-electronics]").checked);
    $("[data-inspect-pi]").disabled = !placed("pi_zero2w");
    if (power.selected >= 0) state.wiring.showRoute(power.selected);
  } catch (error) {
    console.error(error);
    $("[data-wire-progress-label]").textContent = "Unavailable";
    $("[data-wire-detail]").textContent = "The wiring view could not start. Reload the page; the connection map and full guide remain available below.";
  }
}
$('[data-show-labels]').addEventListener('change', renderOverlay);
const initialView = new URLSearchParams(location.search).get("view");
if (initialView === "screws" && !document.documentElement.dataset.embed) {
  setTab("hardware");
} else if (initialView === "servos" && !document.documentElement.dataset.embed) {
  servoToggle.checked = true;
  updateAppearance();
} else if (initialView !== "assembly" && !document.documentElement.dataset.embed) {
  // The page opens on the whole duck with its parts and wires.
  setTab("electrical");
  power.show(initialView || "model");
}
await Promise.allSettled([
  readJSON("data/bom.json")
    .then((data) => { state.bom = data; hardwareReady(); })
    .catch(() => { $("[data-hardware-list]").innerHTML = '<p class="empty-state">The list could not load. Reload the page.</p>'; }),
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
    .then((data) => {
      state.colors = data;
      applyColors();
    })
    .catch(() => {}),
  readJSON("data/harness.json")
    .then((data) => {
      state.harness = data;
    })
    .catch(() => {}),
  readJSON("data/motor_routes.json")
    .then(renderMotorIds)
    .catch(() => {}),
]);

try {
  state.connections = buildWiringRoutes(state.placement, state.motorRoutes, state.harness);
  power.attach(state.connections);
  initializeWiring();
} catch (error) {
  console.error(error);
  $("[data-drawing]").textContent = "E5 data unavailable. Open All diagrams in the Wiring panel.";
}

if (!window.__viewer) {
  $("[data-viewer-loading]").innerHTML =
    '<p class="stage__fallback">The 3D renderer could not start. Use a browser with WebGL enabled, then reload. Part downloads and electrical build notes are still available in the workbench.</p>';
  $$("[data-camera], [data-reset], [data-explode]").forEach((control) => {
    control.disabled = true;
  });
}
