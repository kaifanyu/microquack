// Renders the roadmap page from data/roadmap.json. Progress is counted from step statuses.

const STATUS_LABEL = { done: "Done", doing: "In progress", todo: "To do" };

const el = (tag, attrs = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child !== undefined && child !== null) node.append(child);
  }
  return node;
};

const SVG_NS = "http://www.w3.org/2000/svg";
function marker(status) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 18 18");
  svg.setAttribute("class", `rm-marker rm-marker--${status}`);
  svg.setAttribute("aria-hidden", "true");
  const shape = (name, attrs) => {
    const node = document.createElementNS(SVG_NS, name);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    svg.append(node);
  };
  shape("circle", { cx: 9, cy: 9, r: 7.25 });
  if (status === "done") shape("path", { d: "M5.6 9.3l2.3 2.3 4.6-4.9" });
  if (status === "doing") shape("path", { d: "M9 1.75a7.25 7.25 0 0 1 0 14.5z", class: "rm-marker__half" });
  return svg;
}

const count = (steps, status) => steps.filter((s) => s.status === status).length;

function stageState(stage) {
  const done = count(stage.steps, "done");
  if (done === stage.steps.length) return "done";
  if (done > 0 || count(stage.steps, "doing") > 0) return "doing";
  return "todo";
}

const formatDate = (iso) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });

function tagList(ids, stagesById, className = "rm-tags") {
  return el(
    "ul",
    { class: className },
    ids.map((id) => {
      const stage = stagesById.get(id);
      if (!stage) return null;
      return el("li", {}, el("a", { href: `#stage-${id}`, text: stage.short }));
    }),
  );
}

function renderPipeline(stages) {
  return stages.map((stage) => {
    const state = stageState(stage);
    const done = count(stage.steps, "done");
    return el(
      "li",
      { class: `rm-node rm-node--${state}` },
      el(
        "a",
        {
          href: `#stage-${stage.id}`,
          "aria-label": `Stage ${stage.number}, ${stage.title}: ${done} of ${stage.steps.length} steps done`,
        },
        el("span", { class: "rm-node__head" }, el("span", { class: "rm-node__num", text: stage.number }), marker(state)),
        el("span", { class: "rm-node__name", text: stage.short }),
        el(
          "span",
          { class: "rm-ticks", "aria-hidden": "true" },
          stage.steps.map((step, i) => el("i", { class: `rm-tick rm-tick--${step.status}`, style: `--i:${i}` })),
        ),
      ),
    );
  });
}

function renderStage(stage) {
  const done = count(stage.steps, "done");
  const state = stageState(stage);
  return el(
    "section",
    { class: `rm-stage rm-stage--${state}`, id: `stage-${stage.id}`, "aria-labelledby": `stage-${stage.id}-title` },
    el(
      "div",
      { class: "rm-stage__about" },
      el(
        "p",
        { class: "rm-stage__meta" },
        el("span", { class: "rm-stage__num", text: stage.number }),
        el("span", { class: "rm-stage__count", text: `${done} / ${stage.steps.length}` }),
      ),
      el("h2", { id: `stage-${stage.id}-title`, text: stage.title }),
      el("p", { class: "rm-stage__summary", text: stage.summary }),
      el(
        "dl",
        { class: "rm-done-when" },
        el("dt", { text: "Done when" }),
        el("dd", { text: stage.doneWhen }),
      ),
      stage.tools?.length
        ? el(
            "ul",
            { class: "rm-tools", "aria-label": "Tools and references" },
            stage.tools.map((tool) => {
              const external = /^https?:/.test(tool.url);
              return el(
                "li",
                {},
                el(
                  "a",
                  { href: tool.url, target: external ? "_blank" : undefined, rel: external ? "noopener" : undefined },
                  tool.name,
                  external ? el("span", { "aria-hidden": "true", text: " ↗" }) : null,
                ),
              );
            }),
          )
        : null,
    ),
    el(
      "ol",
      { class: "rm-steps" },
      stage.steps.map((step) =>
        el(
          "li",
          { class: `rm-step rm-step--${step.status}` },
          marker(step.status),
          el(
            "div",
            { class: "rm-step__body" },
            el("span", { class: "rm-step__title", text: step.title }),
            el("span", { class: "visually-hidden", text: `, ${STATUS_LABEL[step.status] ?? step.status}` }),
            step.note ? el("span", { class: "rm-step__note", text: step.note }) : null,
          ),
        ),
      ),
    ),
  );
}

function renderGoals(goals, stagesById) {
  return goals.map((tier) =>
    el(
      "section",
      { class: "rm-tier", "aria-label": tier.tier },
      el("h3", { text: tier.tier }),
      el(
        "ul",
        {},
        tier.items.map((goal) =>
          el(
            "li",
            {},
            el("span", { class: "rm-goal__title", text: goal.title }),
            goal.stages.length ? tagList(goal.stages, stagesById) : null,
          ),
        ),
      ),
    ),
  );
}

function render(data) {
  const stages = data.stages.map((stage, i) => ({ ...stage, number: String(i) }));
  const stagesById = new Map(stages.map((s) => [s.id, s]));
  const allSteps = stages.flatMap((s) => s.steps);
  const done = count(allSteps, "done");

  document.querySelector("[data-rm-title]").textContent = data.title;
  document.querySelector("[data-rm-summary]").textContent = data.summary;

  document.querySelector("[data-rm-done]").textContent = done;
  document.querySelector("[data-rm-total]").textContent = allSteps.length;
  const bar = document.querySelector("[data-rm-bar]");
  bar.style.setProperty("--progress", `${(done / allSteps.length) * 100}%`);
  bar.setAttribute("aria-valuemin", "0");
  bar.setAttribute("aria-valuemax", String(allSteps.length));
  bar.setAttribute("aria-valuenow", String(done));
  const updated = document.querySelector("[data-rm-updated]");
  updated.dateTime = data.updated;
  updated.textContent = formatDate(data.updated);
  document.querySelector("[data-rm-overall]").hidden = false;

  document.querySelector("[data-rm-pipeline]").replaceChildren(...renderPipeline(stages));

  if (data.milestone) {
    document.querySelector("[data-rm-milestone-title]").textContent = data.milestone.title;
    document.querySelector("[data-rm-milestone-text]").textContent = data.milestone.text;
    document.querySelector("[data-rm-milestone-stages]").replaceWith(tagList(data.milestone.stages, stagesById));
    document.querySelector("[data-rm-milestone]").hidden = false;
  }

  document.querySelector("[data-rm-stages]").replaceChildren(...stages.map(renderStage));
  document.querySelector("[data-rm-goals]").replaceChildren(...renderGoals(data.goals, stagesById));
  document.querySelector("[data-rm-questions]").replaceChildren(
    ...data.questions.map((q) =>
      el("li", {}, el("span", { class: "rm-goal__title", text: q.title }), tagList(q.stages, stagesById)),
    ),
  );
  document.querySelector("[data-rm-metrics]").replaceChildren(
    ...data.metrics.flatMap((m) => [el("dt", { text: m.name }), el("dd", { text: m.text })]),
  );

  requestAnimationFrame(() => document.body.classList.add("rm-ready"));
}

fetch("./data/roadmap.json", { cache: "no-cache" })
  .then((response) => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  })
  .then(render)
  .catch(() => {
    document.querySelector("[data-rm-stages]").replaceChildren(
      el(
        "p",
        { class: "rm-loading", role: "alert" },
        "The roadmap could not load. Serve the repo root with ",
        el("code", { text: "python -m http.server" }),
        " and open /frontend/roadmap.html.",
      ),
    );
  });
