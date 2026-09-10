import { VtkViewer } from "../viewport/vtk-viewer.js";

export function createAdvancedVizPanel(container, callbacks = {}) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">ParaView Reference</p>
        <h2>Advanced Visualization</h2>
      </div>
      <div class="form-actions">
        <button type="button" class="ghost-button" data-role="load-last">Load Latest</button>
        <button type="button" class="ghost-button" data-role="clear">Clear</button>
      </div>
    </div>
    <div class="analysis-card" style="padding:14px; display:grid; gap:12px;">
      <label class="field">
        <span>Dataset path or URL</span>
        <input data-role="dataset" placeholder="http://localhost:5053/api/simulation/field?path=... or result.vtk" />
      </label>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px;">
        <label class="field">
          <span>Mode</span>
          <select data-role="mode">
            <option value="surface">Surface</option>
            <option value="contour">Contour Bands</option>
            <option value="slice">Slice Plane</option>
            <option value="streamlines">Streamlines</option>
            <option value="volume">Volume</option>
          </select>
        </label>
        <label class="field">
          <span>Dataset type</span>
          <select data-role="type">
            <option value="auto">Auto</option>
            <option value="vtk">VTK</option>
            <option value="vtu">VTU</option>
            <option value="field-json">Kaiju Field JSON</option>
          </select>
        </label>
      </div>
      <div class="badge-row">
        <button type="button" class="primary-button" data-role="open">Open Dataset</button>
        <button type="button" class="ghost-button" data-role="detached">Open Detached</button>
      </div>
    </div>
    <div data-role="viewer" style="margin-top:14px;"></div>
    <div data-role="metrics" class="finding-list" style="margin-top:14px;"></div>
  `;

  const datasetInput = container.querySelector("[data-role='dataset']");
  const modeSelect = container.querySelector("[data-role='mode']");
  const typeSelect = container.querySelector("[data-role='type']");
  const metrics = container.querySelector("[data-role='metrics']");
  const viewer = new VtkViewer(container.querySelector("[data-role='viewer']"));

  function currentPayload(label = "Solver dataset") {
    const path = datasetInput.value.trim();
    return {
      path,
      url: path,
      mode: modeSelect.value,
      type: typeSelect.value === "auto" ? "" : typeSelect.value,
      label,
    };
  }

  function loadDataset(payload = currentPayload()) {
    if (!payload.path && !payload.url) return;
    const loaded = viewer.loadDataset(payload);
    callbacks.onLoad?.(loaded);
  }

  container.querySelector("[data-role='open']").addEventListener("click", () => loadDataset());
  container.querySelector("[data-role='clear']").addEventListener("click", () => {
    viewer.clear();
    callbacks.onClear?.();
  });
  container.querySelector("[data-role='detached']").addEventListener("click", () => {
    const payload = currentPayload();
    if (payload.url && (/^https?:\/\//i.test(payload.url) || payload.url.startsWith("/"))) {
      window.open(payload.url, "_blank", "noopener,noreferrer");
    }
  });
  container.querySelector("[data-role='load-last']").addEventListener("click", () => {
    const payload = callbacks.getLatestDataset?.();
    if (!payload) return;
    datasetInput.value = payload.url || payload.path || "";
    modeSelect.value = payload.mode || "surface";
    if (payload.type) typeSelect.value = payload.type;
    loadDataset(payload);
  });
  modeSelect.addEventListener("change", () => viewer.setMode(modeSelect.value));

  return {
    update(state) {
      const reports = state.reports || {};
      const latest = callbacks.getLatestDataset?.(state);
      metrics.innerHTML = `
        <article class="finding-item">
          <strong>FEA</strong>
          <span>${reports.feaResult?.result?.summary || reports.feaResult?.summary || "No solved FEA field loaded yet."}</span>
        </article>
        <article class="finding-item">
          <strong>CFD</strong>
          <span>${reports.cfdResult?.result?.summary || reports.cfdResult?.summary || "No solved CFD field loaded yet."}</span>
        </article>
        <article class="finding-item">
          <strong>Latest dataset</strong>
          <span>${latest?.path || latest?.url || "Run SU2/CalculiX or paste a .vtk/.vtu URL."}</span>
        </article>
      `;
    },
    destroy() {
      viewer.destroy();
    },
  };
}
