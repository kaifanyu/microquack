import {createView, parseSTL} from "./stl-view.js?v=20261222";

const $ = id => document.getElementById(id);
const detail = document.querySelector(".detail");
const storageKey = "microquack.stl.checked.v1";
const checked = new Set();
function storageError() {
  $("storage").textContent = "Browser storage unavailable. Checks will last until reload.";
}
try {
  for (const id of JSON.parse(localStorage.getItem(storageKey) || "[]")) checked.add(id);
} catch { storageError(); }

let parts, current, visible, view, request;
const rows = new Map();

function updateTable() {
  const query = $("search").value.trim().toLowerCase();
  visible = parts.filter(part => {
    const done = checked.has(part.id);
    const row = rows.get(part);
    row.classList.toggle("done", done);
    row.classList.toggle("active", part === current);
    row.cells[0].textContent = done ? "✓" : part.number;
    row.querySelector("a").setAttribute("aria-current", String(part === current));
    const match = [part.name, part.files.stl, part.material].some(s => s.toLowerCase().includes(query));
    row.hidden = !match || ($("pending").checked && done);
    return !row.hidden;
  });
  $("count").textContent = parts.filter(p => checked.has(p.id)).length + " / " + parts.length + " checked";
  $("empty").hidden = visible.length > 0;
  $("empty").textContent = "No matching parts. Clear the search or filter.";
  $("prev").disabled = visible.indexOf(current) <= 0;
  $("next").disabled = visible.indexOf(current) === visible.length - 1;
}

async function select(part, scroll = false) {
  request?.abort();
  current = part;
  detail.hidden = !part;
  updateTable();
  view?.set(null);
  if (!part) return;
  history.replaceState(null, "", "#" + part.id);
  const row = rows.get(part);
  const list = row.closest(".list");
  const offset = row.getBoundingClientRect().top - list.getBoundingClientRect().top;
  if (offset < 36 || offset + row.offsetHeight > list.clientHeight) list.scrollTop += offset - list.clientHeight/2;
  if (scroll && matchMedia("(max-width:850px)").matches) detail.scrollIntoView();
  $("name").textContent = part.name;
  $("file").textContent = part.files.stl.split("/").pop() + " · " + part.material + " · Qty " + part.qty;
  $("download").href = part.files.stl;
  $("checked").checked = checked.has(part.id);
  $("note").textContent = part.note || "";
  $("faces").textContent = $("size").textContent = "";
  $("message").textContent = "Loading STL…";
  const {signal} = request = new AbortController();
  try {
    const response = await fetch(part.files.stl, {signal, cache:"no-cache"});
    if (!response.ok) throw Error("HTTP " + response.status);
    const buffer = await response.arrayBuffer();
    if (signal.aborted) return;
    const mesh = parseSTL(buffer);
    $("size").textContent = "X × Y × Z   " + mesh.size.map(v => v.toFixed(2)).join(" × ") + " mm";
    $("faces").textContent = mesh.count.toLocaleString() + " triangles";
    view ??= createView(document.querySelector("canvas"));
    view.set(mesh.vertices);
    $("message").textContent = "";
  } catch (error) {
    if (!signal.aborted) $("message").textContent = "Preview unavailable. " + error.message;
  }
}

function filter() {
  updateTable();
  if (!visible.includes(current)) select(visible[0]);
}
function step(delta) {
  const part = visible[visible.indexOf(current) + delta];
  if (part) select(part);
}

async function init() {
  const response = await fetch("stl/manifest.json", {cache:"no-cache"});
  if (!response.ok) throw Error("HTTP " + response.status);
  parts = (await response.json()).parts.filter(p => p.kind === "print" && p.files?.stl);
  parts.forEach((part, i) => {
    part.number = String(i+1).padStart(2,"0");
    const row = $("rows").insertRow();
    row.insertCell();
    const link = document.createElement("a");
    link.href = "#" + part.id;
    link.textContent = part.name;
    row.insertCell().append(link);
    row.insertCell().textContent = part.material;
    row.insertCell().textContent = part.qty;
    rows.set(part, row);
    row.onclick = event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault();
      select(part, true);
    };
  });
  $("search").oninput = filter;
  $("pending").onchange = filter;
  $("checked").onchange = () => {
    if ($("checked").checked) checked.add(current.id);
    else checked.delete(current.id);
    try { localStorage.setItem(storageKey, JSON.stringify([...checked])); }
    catch { storageError(); }
    const i = visible.indexOf(current);
    updateTable();
    if (!visible.includes(current)) select(visible[i] || visible.at(-1));
  };
  $("prev").onclick = () => step(-1);
  $("next").onclick = () => step(1);
  document.addEventListener("keydown", e => {
    if (e.target === $("search") || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      step(e.key === "ArrowLeft" ? -1 : 1);
    }
  });
  for (const button of document.querySelectorAll("[data-view]")) {
    button.onclick = () => view?.reset(button.dataset.view);
  }
  $("wire").onclick = () => { if (view) $("wire").setAttribute("aria-pressed", view.toggleWire()); };
  $("plus").onclick = () => view?.zoom(1.3);
  $("minus").onclick = () => view?.zoom(1/1.3);
  updateTable();
  await select(visible.find(p => p.id === location.hash.slice(1)) || visible[0]);
}

init().catch(error => {
  $("empty").hidden = false;
  $("empty").textContent = "Could not open the parts list. " + error.message;
});
