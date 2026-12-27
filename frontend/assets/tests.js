// Test prints page: hardware/stl/test/manifest.json, written by hardware/experimental/E5/make_test_prints.py.
import {createView, parseSTL} from "./stl-view.js?v=20261222";

const $ = id => document.getElementById(id);
const storageKey = "microquack.tests.v1";
let results = {}, tests, pieces, plateOf, current, view, request;
try { results = JSON.parse(localStorage.getItem(storageKey) || "{}"); } catch { /* starts empty */ }
function save() {
  try { localStorage.setItem(storageKey, JSON.stringify(results)); }
  catch { $("storage").textContent = "Browser storage unavailable. Results will last until reload."; }
  update();
}
const word = {fits:"Fits", problem:"Problem"};
const time = minutes => `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")}`;

function update() {
  for (const test of tests) {
    const result = results[test.id]?.verdict;
    test.row.classList.toggle("active", test === current);
    test.row.classList.toggle("done", result === "fits");
    test.row.cells[3].textContent = word[result] || "–";
    test.row.querySelector("a").setAttribute("aria-current", String(test === current));
  }
  $("count").textContent = tests.filter(t => results[t.id]?.verdict).length + " / " + tests.length + " tested";
  for (const button of document.querySelectorAll("[data-verdict]"))
    button.setAttribute("aria-pressed", String(results[current?.id]?.verdict === button.dataset.verdict));
}

async function showPiece(piece) {
  request?.abort();
  view?.set(null);
  for (const button of $("pieces").children) button.setAttribute("aria-pressed", String(button.dataset.piece === piece.id));
  $("download").href = piece.file;
  $("faces").textContent = "";
  $("message").textContent = "Loading STL…";
  const {signal} = request = new AbortController();
  try {
    const response = await fetch(piece.file, {signal, cache:"no-cache"});
    if (!response.ok) throw Error("HTTP " + response.status);
    const buffer = await response.arrayBuffer();
    if (signal.aborted) return;
    const mesh = parseSTL(buffer);
    view ??= createView(document.querySelector("canvas"));
    view.set(mesh.vertices);
    $("message").textContent = "";
    $("faces").textContent = (piece.coupon ? piece.name : "Real part, keep it if it passes") + " · " + mesh.size.map(v => v.toFixed(1)).join(" × ") + " mm";
  } catch (error) {
    if (!signal.aborted) $("message").textContent = "Preview unavailable. " + error.message;
  }
}

function select(test, scroll = false) {
  current = test;
  document.querySelector(".detail").hidden = false;
  history.replaceState(null, "", "#" + test.id);
  if (scroll && matchMedia("(max-width:850px)").matches) document.querySelector(".detail").scrollIntoView();
  $("name").textContent = test.id + " · " + test.name;
  for (const key of ["needs", "do", "pass", "fail"]) $(key).textContent = test[key];
  $("remark").value = results[test.id]?.remark || "";
  const own = test.pieces.map(id => pieces.get(id));
  $("pieces").replaceChildren(...own.map(piece => {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.piece = piece.id;
    button.textContent = piece.coupon ? piece.label : piece.name;
    button.onclick = () => showPiece(piece);
    return button;
  }));
  $("next").disabled = test === tests.at(-1);
  update();
  showPiece(own[0]);
}

function record(change) {
  results[current.id] = {...results[current.id], ...change};
  save();
}

async function init() {
  const response = await fetch("stl/test/manifest.json", {cache:"no-cache"});
  if (!response.ok) throw Error("HTTP " + response.status);
  const data = await response.json();
  tests = data.tests;
  pieces = new Map(data.pieces.map(p => [p.id, p]));
  plateOf = id => data.plates.findIndex(p => p.pieces.includes(id)) + 1;
  for (const plate of data.plates) {
    const row = $("plates").insertRow();
    for (const text of [plate.name, plate.pieces.length + " pieces", time(plate.minutes), plate.grams + " g"]) row.insertCell().textContent = text;
  }
  for (const test of tests) {
    const row = test.row = $("rows").insertRow();
    const link = document.createElement("a");
    link.href = "#" + test.id;
    link.textContent = test.name;
    row.insertCell().textContent = test.id;
    row.insertCell().append(link);
    row.insertCell().textContent = [...new Set(test.pieces.map(plateOf))].join(", ");
    row.insertCell();
    row.onclick = event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault();
      select(test, true);
    };
  }
  for (const button of document.querySelectorAll("[data-verdict]"))
    button.onclick = () => record({verdict: results[current.id]?.verdict === button.dataset.verdict ? undefined : button.dataset.verdict});
  $("remark").oninput = () => record({remark: $("remark").value});
  $("next").onclick = () => select(tests[tests.indexOf(current) + 1]);
  $("plus").onclick = () => view?.zoom(1.3);
  $("minus").onclick = () => view?.zoom(1 / 1.3);
  $("copy").onclick = async () => {
    const lines = tests.filter(t => results[t.id]?.verdict || results[t.id]?.remark)
      .map(t => `${t.id} ${t.name}: ${word[results[t.id].verdict] || "not judged"}${results[t.id].remark ? " – " + results[t.id].remark : ""}`);
    try {
      await navigator.clipboard.writeText(lines.join("\n") || "No results yet.");
      $("copy").textContent = "Copied";
    } catch { $("copy").textContent = "Copying is blocked"; }
    setTimeout(() => { $("copy").textContent = "Copy results"; }, 1600);
  };
  $("empty").hidden = true;
  const linked = () => tests.find(t => String(t.id) === location.hash.slice(1)) || tests[0];
  addEventListener("hashchange", () => select(linked()));
  select(linked());
}

init().catch(error => {
  $("empty").hidden = false;
  $("empty").textContent = "Could not open the test list. " + error.message;
});
