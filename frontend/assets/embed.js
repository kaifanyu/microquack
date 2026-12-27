// Frame modes for the home page (see the inline script in workbench.html).
// sim: no chrome, the duck walks on the floor. assembly: camera and scene controls only.
const mode = document.documentElement.dataset.embed;

if (mode === "sim") {
  window.addEventListener(
    "microquack:ready",
    () => {
      const viewer = window.__viewer;
      viewer.setWalkMode("grounded");
      viewer.toggleWalk();
    },
    { once: true },
  );
}

if (mode === "assembly") {
  // Take it apart: the explode controls and the part card move from the hidden side panel onto the model.
  const stage = document.querySelector(".stage");
  const tray = document.createElement("div");
  tray.className = "take-apart";
  tray.setAttribute("role", "group");
  tray.setAttribute("aria-label", "Take the duck apart");
  const from = document.querySelector("[data-explode]").closest(".control-section");
  tray.append(...[".section-heading", "label[for=explode]", "[data-explode]", ".range-labels", ".button-row", ".toggle-row"].map((selector) => from.querySelector(selector)));
  stage.append(tray, document.querySelector("[data-selection]"));
}

if (mode) {
  // Links inside a frame open in the full page, not inside the frame.
  document.head.append(Object.assign(document.createElement("base"), { target: "_top" }));
}
