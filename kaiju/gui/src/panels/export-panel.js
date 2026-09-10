import { defaultExportPath } from "../services/geometry-client.js";

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export function createExportPanel(container, callbacks) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Manufacturing</p>
        <h2>Export</h2>
      </div>
      <span class="badge">STL - VDB - GCODE</span>
    </div>
    <div class="form-grid">
      <div class="form-grid two-up">
        <div class="form-field">
          <label for="export-format">Format</label>
          <select id="export-format" data-role="format">
            <option value="stl">STL</option>
            <option value="openvdb">OpenVDB</option>
            <option value="gcode">G-Code</option>
          </select>
        </div>
        <div class="form-field">
          <label for="export-shape">Shape</label>
          <select id="export-shape" data-role="shape"></select>
        </div>
      </div>
      <div class="form-field">
        <label for="export-path">Output Path</label>
        <input id="export-path" data-role="path" type="text" placeholder="outputs/exports/kaiju_shape.stl" />
      </div>
      <div class="form-actions">
        <button type="button" class="action-button" data-role="run-export">Export Selected</button>
      </div>
      <div class="analysis-card" data-role="toolpath-preview"></div>
      <div class="export-list" data-role="history"></div>
    </div>
  `;

  const format = container.querySelector("[data-role='format']");
  const shape = container.querySelector("[data-role='shape']");
  const pathInput = container.querySelector("[data-role='path']");
  const history = container.querySelector("[data-role='history']");
  const toolpathPreview = container.querySelector("[data-role='toolpath-preview']");
  const exportButton = container.querySelector("[data-role='run-export']");

  const syncPath = () => {
    if (!shape.value) {
      pathInput.value = "";
      pathInput.placeholder = "Create or select a shape before exporting";
      return;
    }
    const label = shape.selectedOptions[0]?.dataset.label ?? shape.value;
    pathInput.value = defaultExportPath(label, format.value);
  };

  format.addEventListener("change", syncPath);
  shape.addEventListener("change", syncPath);

  exportButton.addEventListener("click", () => {
    if (!shape.value) return;
    callbacks.onExport?.({ shapeId: shape.value, format: format.value, path: pathInput.value.trim() });
  });

  return {
    focus() { pathInput.focus(); },
    update(state) {
      const order = state.objectOrder ?? [];
      shape.innerHTML = order.length === 0
        ? `<option value="">No shapes available</option>`
        : order.map((objectId) => {
        const obj = state.objects[objectId] ?? {};
        const sel = state.selectedId === objectId ? "selected" : "";
        return `<option value="${escapeHtml(objectId)}" data-label="${escapeHtml(obj.label || objectId)}" ${sel}>${escapeHtml(obj.label || objectId)}</option>`;
      }).join("");

      if (!pathInput.value && order.length > 0) syncPath();
      exportButton.disabled = order.length === 0;

      const toolpath = state.reports?.toolpathResult?.result ?? state.reports?.toolpathResult ?? null;
      toolpathPreview.innerHTML = toolpath ? `
        <h4>Toolpath Preview</h4>
        <p>${escapeHtml(toolpath.summary || "G-Code generation result ready.")}</p>
        <div class="badge-row">
          <span class="badge">${escapeHtml(toolpath.mode || "printer")}</span>
          <span class="badge">${escapeHtml(toolpath.infill || "grid")}</span>
          <span class="badge">${escapeHtml(toolpath.estimated_time_min || toolpath.estimated_minutes || "n/a")} min</span>
        </div>
      ` : `
        <h4>Toolpath Preview</h4>
        <p>Choose G-Code export or open the Manufacturing sector to generate a toolpath preview.</p>
      `;

      if (state.exports.length === 0) {
        history.innerHTML = `<div class="empty-state">Recent STL, VDB, and G-Code export paths will appear here.</div>`;
        return;
      }

      history.innerHTML = state.exports.slice(-5).reverse().map((item) => `
        <article class="export-item">
          <strong>${escapeHtml(String(item.format || "").toUpperCase())} - ${escapeHtml(item.shapeId)}</strong>
          <span class="mono">${escapeHtml(item.path)}</span>
        </article>
      `).join("");
    }
  };
}
