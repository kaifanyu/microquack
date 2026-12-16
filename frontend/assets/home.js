// Home page: click-to-interact 3D frames, the "On this page" rail, and the bill of materials.

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const el = (tag, attrs = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) if (child !== undefined && child !== null) node.append(child);
  return node;
};

/* 3D frames: the page scrolls over them until the visitor clicks in. */
for (const frame of $$("[data-frame]")) {
  const cover = $("[data-frame-cover]", frame);
  const iframe = $("iframe", frame);
  const release = () => {
    frame.classList.remove("is-live");
    iframe.tabIndex = -1;
  };
  cover.addEventListener("click", () => {
    frame.classList.add("is-live");
    iframe.tabIndex = 0;
    iframe.focus();
  });
  frame.addEventListener("pointerleave", (event) => {
    if (event.pointerType === "mouse") release();
  });
  new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) release();
  }).observe(frame);
}

/* Rail: mark the section in view. */
const railLinks = $$("[data-rail]");
const sections = railLinks.map((link) => document.getElementById(link.hash.slice(1)));
const markRail = () => {
  const line = window.innerHeight * 0.3;
  let current = sections[0];
  for (const section of sections) if (section.getBoundingClientRect().top <= line) current = section;
  for (const link of railLinks) {
    if (link.hash === `#${current.id}`) link.setAttribute("aria-current", "true");
    else link.removeAttribute("aria-current");
  }
};
window.addEventListener("scroll", markRail, { passive: true });
markRail();

/* Bill of materials: hand-kept items from data/bom.json, printed and steel parts counted from the manifest. */
const isExternal = (url) => /^https?:/.test(url);

function manifestRows(group, manifest) {
  const byMaterial = new Map();
  for (const part of manifest.parts.filter((p) => p.kind === group.manifestKind)) {
    const row = byMaterial.get(part.material) ?? { qty: 0, names: [] };
    row.qty += part.qty;
    row.names.push(part.name);
    byMaterial.set(part.material, row);
  }
  return [...byMaterial].map(([material, row]) => ({
    name: group.manifestKind === "print" ? `Printed parts, ${material}` : `${material}`,
    qty: String(row.qty),
    where:
      group.manifestKind === "print"
        ? `${row.names.length} files`
        : row.names.join(", "),
    url: group.url,
    linkLabel: group.linkLabel,
  }));
}

function linkCell(item) {
  if (!item.url) return el("td", { class: "bom__link" });
  const external = isExternal(item.url);
  return el(
    "td",
    { class: "bom__link" },
    el(
      "a",
      {
        href: item.url,
        target: external ? "_blank" : undefined,
        rel: external ? "noopener" : undefined,
        download: !external && item.url.endsWith(".3mf") ? true : undefined,
        "aria-label": `${item.linkLabel ?? "Link"}: ${item.name}`,
      },
      item.linkLabel ?? "Link",
      el("span", { "aria-hidden": "true", text: external ? " ↗" : " ↓" }),
    ),
  );
}

function renderBom(groups) {
  const table = $("[data-bom]");
  const bodies = groups.map((group) =>
    el(
      "tbody",
      { "data-group": group.id },
      el(
        "tr",
        { class: "bom__group" },
        el("th", { scope: "rowgroup", colspan: "4" }, group.name, el("span", { text: String(group.items.length) })),
      ),
      group.items.map((item) =>
        el(
          "tr",
          {},
          el(
            "th",
            { scope: "row" },
            el("span", { class: "bom__name", text: item.name }),
            el("span", { class: "bom__where-inline", text: item.where }),
          ),
          el("td", { class: "bom__qty", text: item.qty }),
          el("td", { class: "bom__where", text: item.where }),
          linkCell(item),
        ),
      ),
    ),
  );
  table.querySelector("tbody").replaceWith(...bodies);

  const total = groups.reduce((sum, g) => sum + g.items.length, 0);
  const filters = $("[data-bom-filters]");
  const options = [{ id: "all", short: "All", count: total }, ...groups.map((g) => ({ ...g, count: g.items.length }))];
  const show = (id) => {
    for (const body of bodies) body.hidden = id !== "all" && body.dataset.group !== id;
    for (const button of $$("button", filters)) button.setAttribute("aria-pressed", String(button.dataset.filter === id));
  };
  filters.replaceChildren(
    ...options.map((option) => {
      const button = el(
        "button",
        { type: "button", "data-filter": option.id, "aria-pressed": "false" },
        option.short,
        el("span", { text: String(option.count) }),
      );
      button.addEventListener("click", () => show(option.id));
      return button;
    }),
  );
  show("all");
}

Promise.all(
  ["./data/bom.json", "./stl/manifest.json"].map((url) =>
    fetch(url, { cache: "no-cache" }).then((response) => {
      if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
      return response.json();
    }),
  ),
)
  .then(([bom, manifest]) => {
    renderBom(bom.groups.map((group) => ({ ...group, items: group.manifestKind ? manifestRows(group, manifest) : group.items })));
  })
  .catch(() => {
    $("[data-bom] tbody").replaceChildren(
      el("tr", {}, el("td", { colspan: "4", class: "bom__loading", role: "alert", text: "The parts list could not load. Reload the page to try again." })),
    );
  });
