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

if (mode) {
  // Links inside a frame open in the full page, not inside the frame.
  for (const link of document.querySelectorAll("a[href]")) link.target = "_top";
}
