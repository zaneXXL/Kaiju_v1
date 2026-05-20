import { defaultExportPath } from "../services/geometry-client.js";

export function createExportPanel(container, callbacks) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Manufacturing</p>
        <h2>Export</h2>
      </div>
      <span class="badge">STL · VDB</span>
    </div>
    <div class="form-grid">
      <div class="form-grid two-up">
        <div class="form-field">
          <label for="export-format">Format</label>
          <select id="export-format" data-role="format">
            <option value="stl">STL</option>
            <option value="openvdb">OpenVDB</option>
          </select>
        </div>
        <div class="form-field">
          <label for="export-shape">Shape</label>
          <select id="export-shape" data-role="shape"></select>
        </div>
      </div>
      <div class="form-field">
        <label for="export-path">Output Path</label>
        <input id="export-path" data-role="path" type="text" placeholder="exports/kaiju_shape.stl" />
      </div>
      <div class="form-actions">
        <button type="button" class="action-button" data-role="run-export">Export Selected</button>
      </div>
      <div class="export-list" data-role="history"></div>
    </div>
  `;

  const format    = container.querySelector("[data-role='format']");
  const shape     = container.querySelector("[data-role='shape']");
  const pathInput = container.querySelector("[data-role='path']");
  const history   = container.querySelector("[data-role='history']");

  const syncPath = () => {
    const label = shape.selectedOptions[0]?.dataset.label ?? shape.value;
    pathInput.value = defaultExportPath(label, format.value);
  };

  format.addEventListener("change", syncPath);
  shape.addEventListener("change", syncPath);

  container.querySelector("[data-role='run-export']").addEventListener("click", () => {
    callbacks.onExport?.({ shapeId: shape.value, format: format.value, path: pathInput.value.trim() });
  });

  return {
    focus() { pathInput.focus(); },
    update(state) {
      const order = state.objectOrder ?? [];
      shape.innerHTML = order.map((objectId) => {
        const obj = state.objects[objectId];
        const sel = state.selectedId === objectId ? "selected" : "";
        return `<option value="${objectId}" data-label="${obj.label}" ${sel}>${obj.label || objectId}</option>`;
      }).join("");

      if (!pathInput.value && order.length > 0) syncPath();

      if (state.exports.length === 0) {
        history.innerHTML = `<div class="empty-state">Recent STL and VDB export paths will appear here.</div>`;
        return;
      }
      history.innerHTML = state.exports.slice(-5).reverse().map((item) => `
        <article class="export-item">
          <strong>${item.format.toUpperCase()} · ${item.shapeId}</strong>
          <span class="mono">${item.path}</span>
        </article>
      `).join("");
    }
  };
}
