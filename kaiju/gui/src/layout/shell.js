export const MAIN_WORKSPACE_MODULES = [
  { id: "workspace", label: "Workspace", active: true },
  { id: "capabilities", label: "CEM Lab" },
  { id: "ops", label: "Ops" },
  { id: "smart-tools", label: "Smart Tools" },
  { id: "interrogation", label: "Interrogate" },
  { id: "product-builder", label: "Products" },
  { id: "reference-cem", label: "Ref CEM" },
  { id: "workflow", label: "Workflow" },
  { id: "simulation", label: "Simulation" },
  { id: "advanced-viz", label: "Viz" },
  { id: "sectors", label: "Sectors", rtab: "sectors" },
  { id: "properties", label: "Props" },
  { id: "bom", label: "BOM" },
  { id: "export", label: "Export" },
  { id: "templates", label: "Templates" },
  { id: "plugins", label: "Plugins" },
];

export const BACKGROUND_WORKSPACE_MODULES = [
  { id: "scheduler", label: "Automation", settingsPanel: "automation" },
  { id: "self-improvement", label: "AI Training", settingsPanel: "ai-training" },
  { id: "context", label: "Knowledge Graph", settingsPanel: "knowledge-memory" },
];

export const BACKGROUND_PANEL_IDS = [
  "memory-sector-panel",
  "browser-sector-panel",
  "voice-sector-panel",
  "web-search-sector-panel",
  "checkpoint-sector-panel",
  "todo-sector-panel",
];

function escapeHtml(value = "") {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[char]);
}

export function renderModuleNav(modules = MAIN_WORKSPACE_MODULES) {
  return modules.map((module) => `
    <button
      type="button"
      class="mod-btn ${module.active ? "active" : ""}"
      data-module="${escapeHtml(module.id)}"
      ${module.rtab ? `data-rtab="${escapeHtml(module.rtab)}"` : ""}
    >${escapeHtml(module.label)}</button>
  `).join("");
}

export function renderBackgroundPanelRegistry() {
  return `
    <div class="background-panel-registry" hidden aria-hidden="true">
      ${BACKGROUND_PANEL_IDS.map((id) => `<div id="${escapeHtml(id)}"></div>`).join("")}
    </div>
  `;
}
