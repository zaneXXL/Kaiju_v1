export function createToolbarPanel(container, actions) {
  const cards = [
    {
      title: "Primitives",
      description: "Launch canonical solids on the geometry server.",
      buttons: [
        { label: "Sphere 50", action: "sphere" },
        { label: "Box 80", action: "box" },
        { label: "Cylinder", action: "cylinder" }
      ]
    },
    {
      title: "TPMS Lab",
      description: "Clip selected part with periodic minimal surfaces.",
      buttons: [
        { label: "Shell 3mm", action: "shell" },
        { label: "Gyroid Clip", action: "gyroid" },
        { label: "Schwartz Clip", action: "schwartz" }
      ]
    },
    {
      title: "Lattice Field",
      description: "Volume or surface-following lattices from the live server.",
      buttons: [
        { label: "Voronoi Fill", action: "voronoi" },
        { label: "Conformal", action: "conformal" },
        { label: "BCC Volume", action: "volume_bcc" }
      ]
    },
    {
      title: "Blends",
      description: "Field-driven edits beyond hard booleans.",
      buttons: [
        { label: "Smooth Union", action: "smooth_union" },
        { label: "Var Fillet", action: "variable_fillet" },
        { label: "Volume Mod", action: "modulate" }
      ]
    },
    {
      title: "Composites",
      description: "Boolean assemblies from the most recent solids.",
      buttons: [
        { label: "Union ×2", action: "union" },
        { label: "Subtract ×2", action: "subtract" },
        { label: "Intersect ×2", action: "intersect" }
      ]
    },
    {
      title: "Workspace",
      description: "Viewport and geometry state controls.",
      buttons: [
        { label: "Fit Scene", action: "fit" },
        { label: "Toggle Grid", action: "grid" },
        { label: "Toggle Theme", action: "theme" }
      ]
    }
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
            ${card.buttons.map((btn) =>
              `<button type="button" class="tonal-button" data-action="${btn.action}">${btn.label}</button>`
            ).join("")}
          </div>
        </section>
      `).join("")}
    </div>
  `;

  container.querySelectorAll("[data-action]").forEach((btn) => {
    btn.addEventListener("click", () => actions[btn.dataset.action]?.());
  });

  return { update() {} };
}
