export function createToolbarPanel(container, actions) {
  const cards = [
    {
      title: "Primitives",
      description: "Launch canonical solids on the geometry server.",
      buttons: [
        { label: "Sphere 50", action: "sphere" },
        { label: "Box 80", action: "box" },
        { label: "Cylinder", action: "cylinder" },
      ],
    },
    {
      title: "TPMS Lab",
      description: "Clip selected parts with periodic minimal surfaces.",
      buttons: [
        { label: "Shell 3mm", action: "shell", requires: "selection" },
        { label: "Gyroid Clip", action: "gyroid", requires: "selection" },
        { label: "Schwartz Clip", action: "schwartz", requires: "selection" },
      ],
    },
    {
      title: "Lattice Field",
      description: "Create volume or surface-following lattices.",
      buttons: [
        { label: "Voronoi Fill", action: "voronoi", requires: "selection" },
        { label: "Conformal", action: "conformal", requires: "selection" },
        { label: "BCC Volume", action: "volume_bcc" },
      ],
    },
    {
      title: "Blends",
      description: "Field-driven edits beyond hard booleans.",
      buttons: [
        { label: "Smooth Union", action: "smooth_union", requires: "two" },
        { label: "Var Fillet", action: "variable_fillet", requires: "selection" },
        { label: "Volume Mod", action: "modulate", requires: "selection" },
      ],
    },
    {
      title: "Composites",
      description: "Boolean assemblies from the most recent solids.",
      buttons: [
        { label: "Union x2", action: "union", requires: "two" },
        { label: "Subtract x2", action: "subtract", requires: "two" },
        { label: "Intersect x2", action: "intersect", requires: "two" },
      ],
    },
    {
      title: "Workspace",
      description: "Viewport and geometry state controls.",
      buttons: [
        { label: "Fit Scene", action: "fit" },
        { label: "Toggle Grid", action: "grid" },
        { label: "Toggle Theme", action: "theme" },
      ],
    },
    {
      title: "Manipulators",
      description: "SolidWorks-style on-screen transform, measure, and section controls.",
      buttons: [
        { label: "Translate", action: "manip_translate", requires: "selection", mode: "translate" },
        { label: "Rotate", action: "manip_rotate", requires: "selection", mode: "rotate" },
        { label: "Scale", action: "manip_scale", requires: "selection", mode: "scale" },
        { label: "Measure", action: "manip_measure", requires: "selection", mode: "measure" },
        { label: "Dimension", action: "manip_dimension", requires: "selection", mode: "dimension" },
        { label: "Section", action: "manip_section", requires: "selection", mode: "section" },
        { label: "Extrude", action: "manip_extrude", requires: "selection", mode: "extrude" },
        { label: "Fillet", action: "manip_fillet", requires: "selection", mode: "fillet" },
        { label: "Pattern", action: "manip_pattern", requires: "selection", mode: "pattern" },
      ],
    },
    {
      title: "Selection",
      description: "Switch smart selection target for the next click.",
      buttons: [
        { label: "Body", action: "select_body", mode: "body" },
        { label: "Face", action: "select_face", mode: "face" },
        { label: "Edge", action: "select_edge", mode: "edge" },
        { label: "Vertex", action: "select_vertex", mode: "vertex" },
      ],
    },
    {
      title: "AI Sectors",
      description: "Open memory, voice, web, and checkpoint tools.",
      buttons: [
        { label: "Voice Mode", action: "voice_mode" },
        { label: "Web Search", action: "web_search" },
        { label: "Memory", action: "memory" },
        { label: "Checkpoints", action: "checkpoints" },
      ],
    },
    {
      title: "AI Automation",
      description: "Click-and-command plus scheduled optimization jobs.",
      buttons: [
        { label: "AI Selector", action: "ai_selector" },
        { label: "Schedule Jobs", action: "schedule_jobs", badge: "scheduler" },
      ],
    },
  ];

  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Workbench</p>
        <h2>Direct Control</h2>
      </div>
      <span class="badge">Phase 7</span>
    </div>
    <div class="toolbar-grid">
      ${cards.map((card) => `
        <section class="toolbar-card">
          <h4>${card.title}</h4>
          <p>${card.description}</p>
          <div class="toolbar-actions">
            ${card.buttons.map((btn) => `
              <button
                type="button"
                class="tonal-button"
                data-action="${btn.action}"
                data-requires="${btn.requires || "none"}"
                data-mode="${btn.mode || ""}"
              >${btn.label}${btn.badge ? ` <span class="tool-badge" data-tool-badge="${btn.badge}">0</span>` : ""}</button>
            `).join("")}
          </div>
        </section>
      `).join("")}
    </div>
  `;

  container.querySelectorAll("[data-action]").forEach((button) => {
    button.addEventListener("click", () => {
      if (button.disabled) return;
      actions[button.dataset.action]?.();
    });
  });

  return {
    update(state = {}) {
      const hasSelection = !!(state.selectedId || state.objectOrder?.length);
      const hasTwoShapes = (state.objectOrder?.length ?? 0) >= 2;
      const manipulatorMode = state.manipulator?.mode || "select";
      const selectionMode = state.selectionMode || "object";
      const activeJobs = (state.reports?.schedulerResult?.jobs || []).filter((job) => ["running", "queued", "paused"].includes(job.status)).length;
      container.querySelectorAll("[data-tool-badge='scheduler']").forEach((badge) => {
        badge.textContent = String(activeJobs);
        badge.hidden = activeJobs === 0;
      });
      container.querySelectorAll("[data-action]").forEach((button) => {
        const requires = button.dataset.requires || "none";
        const disabled = (requires === "selection" && !hasSelection) || (requires === "two" && !hasTwoShapes);
        button.disabled = disabled;
        const mode = button.dataset.mode || "";
        button.classList.toggle("active", mode && (mode === manipulatorMode || mode === selectionMode));
        button.title = disabled
          ? requires === "two"
            ? "Create at least two shapes first."
            : "Create or select a shape first."
          : "";
      });
    },
  };
}
