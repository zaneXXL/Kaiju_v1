import { emptyState, escapeHtml, formatNumber, getReport, jsonPreview, metricGrid, normalizeList } from "./panel-kit.js";

const ANALYSES = [
  { value: "interference", label: "Interference" },
  { value: "mass", label: "Mass" },
  { value: "fits", label: "ISO Fits" },
  { value: "wall_thickness", label: "Wall Thickness" },
  { value: "draft_angle", label: "Draft Angle" },
  { value: "undercut", label: "Undercut" },
  { value: "printability", label: "Printability" },
  { value: "symmetry", label: "Symmetry" },
  { value: "compare", label: "Compare" }
];

function severityClass(value = "ok") {
  const normalized = String(value || "ok").toLowerCase();
  if (normalized.includes("critical") || normalized.includes("fail")) return "severity-critical";
  if (normalized.includes("warn") || normalized.includes("touch")) return "severity-warning";
  return "severity-ok";
}

function reportRows(report) {
  const result = report?.result ?? report ?? {};
  if (Array.isArray(result.results)) return result.results;
  if (Array.isArray(result.components)) return result.components;
  if (Array.isArray(result.fits)) return result.fits;
  if (result.shape_id || result.fit_name) return [result];
  return [];
}

function rowLabel(row = {}) {
  if (row.comp_a || row.comp_b) return `${row.comp_a || ""} ${row.comp_b ? "/ " + row.comp_b : ""}`.trim();
  return row.shape_id || row.fit_name || row.name || "Result";
}

function rowValue(row = {}) {
  if ("min_clearance_mm" in row) return `${formatNumber(row.min_clearance_mm, 4)} mm clearance`;
  if ("volume_mm3" in row) return `${formatNumber(row.volume_mm3, 2)} mm3 overlap`;
  if ("mass_g" in row) return `${formatNumber(row.mass_g, 2)} g`;
  if ("min_wall_mm" in row) return `${formatNumber(row.min_wall_mm, 3)} mm wall`;
  if ("draft_angle_deg" in row) return `${formatNumber(row.draft_angle_deg, 2)} deg draft`;
  if ("symmetry_error_mm" in row) return `${formatNumber(row.symmetry_error_mm, 3)} mm error`;
  if ("slenderness" in row) return `${formatNumber(row.slenderness, 2)} slenderness`;
  if ("delta_volume_cubic_mm" in row) return `${formatNumber(row.delta_volume_cubic_mm / 1000, 3)} cm3 delta`;
  return row.type || row.fit_type || row.standard || "ready";
}

function renderTable(report) {
  const rows = reportRows(report);
  if (!rows.length) {
    return emptyState("Run an interrogation to see collisions, mass tensors, fit checks, wall maps, and printability warnings.");
  }
  return `
    <div class="interrogation-results-table" role="table">
      ${rows.map((row, index) => `
        <button type="button" class="interrogation-result-row ${severityClass(row.severity)}" data-result-row="${index}">
          <span>${escapeHtml(rowLabel(row))}</span>
          <strong>${escapeHtml(rowValue(row))}</strong>
          <em>${escapeHtml(row.severity || row.status || "ok")}</em>
        </button>
      `).join("")}
    </div>
  `;
}

function renderHistory(history = []) {
  const items = normalizeList(history).slice(0, 6);
  if (!items.length) return "";
  return `
    <div class="interrogation-history">
      <h4>Recent Checks</h4>
      ${items.map((item) => `
        <article>
          <span>${escapeHtml(item.analysis || item.result?.analysis || "interrogation")}</span>
          <strong>${escapeHtml(item.summary || item.result?.summary || "complete")}</strong>
        </article>
      `).join("")}
    </div>
  `;
}

export function createInterrogationPanel(container, callbacks = {}) {
  let activeAnalysis = "interference";

  container.innerHTML = `
    <section class="interrogation-panel">
      <div class="panel-header interrogation-header">
        <div>
          <p class="panel-eyebrow">Design Interrogation</p>
          <h2>Ask The Geometry</h2>
        </div>
        <span class="badge" data-role="status">Phase 5</span>
      </div>
      <div class="interrogation-controls">
        <label>
          <span>Analysis</span>
          <select name="analysis" data-analysis-type>
            ${ANALYSES.map((item) => `<option value="${item.value}">${escapeHtml(item.label)}</option>`).join("")}
          </select>
        </label>
        <label>
          <span>Threshold mm</span>
          <input name="threshold_mm" type="number" min="0" step="0.05" value="1.5">
        </label>
        <label>
          <span>Diameter mm</span>
          <input name="nominal_diameter_mm" type="number" min="0.1" step="0.1" value="25">
        </label>
        <label>
          <span>Fit</span>
          <select name="fit_name">
            <option>H7/g6</option>
            <option>H7/h6</option>
            <option>H7/k6</option>
            <option>H7/p6</option>
          </select>
        </label>
        <label>
          <span>Process</span>
          <select name="process">
            <option value="fdm">FDM</option>
            <option value="resin">Resin</option>
            <option value="machined">Machined</option>
          </select>
        </label>
        <label>
          <span>Plane / Axis</span>
          <select name="plane">
            <option value="xy">XY</option>
            <option value="xz">XZ</option>
            <option value="yz">YZ</option>
            <option value="z">Pull Z</option>
            <option value="y">Pull Y</option>
            <option value="x">Pull X</option>
          </select>
        </label>
      </div>
      <div class="interrogation-actions">
        <button type="button" class="ghost-button primary" data-interrogation-run>Run Check</button>
        <button type="button" class="ghost-button" data-role="highlight">Highlight</button>
        <button type="button" class="ghost-button" data-export-report>Export JSON</button>
      </div>
      <div data-role="summary"></div>
      <div data-role="results"></div>
      <div data-role="history"></div>
    </section>
  `;

  const analysisSelect = container.querySelector("[data-analysis-type]");
  const summaryEl = container.querySelector("[data-role='summary']");
  const resultsEl = container.querySelector("[data-role='results']");
  const historyEl = container.querySelector("[data-role='history']");
  const statusEl = container.querySelector("[data-role='status']");
  let lastReport = null;

  function readPayload() {
    return {
      threshold_mm: Number(container.querySelector("[name='threshold_mm']")?.value || 1.5),
      min_draft_deg: Number(container.querySelector("[name='threshold_mm']")?.value || 2),
      nominal_diameter_mm: Number(container.querySelector("[name='nominal_diameter_mm']")?.value || 25),
      fit_name: String(container.querySelector("[name='fit_name']")?.value || "H7/g6"),
      process: String(container.querySelector("[name='process']")?.value || "fdm"),
      plane: String(container.querySelector("[name='plane']")?.value || "xy"),
      pull_axis: String(container.querySelector("[name='plane']")?.value || "z").slice(-1),
    };
  }

  analysisSelect.addEventListener("change", () => {
    activeAnalysis = analysisSelect.value;
  });

  container.querySelector("[data-interrogation-run]").addEventListener("click", () => {
    callbacks.onRun?.({ analysis: activeAnalysis, payload: readPayload() });
  });

  container.querySelector("[data-role='highlight']").addEventListener("click", () => {
    callbacks.onHighlight?.(lastReport?.overlays || lastReport?.result?.overlays || []);
  });

  container.querySelector("[data-export-report]").addEventListener("click", () => {
    callbacks.onExport?.(lastReport || {});
  });

  resultsEl.addEventListener("click", (event) => {
    const row = event.target.closest("[data-result-row]");
    if (!row) return;
    callbacks.onHighlight?.(lastReport?.overlays || lastReport?.result?.overlays || []);
  });

  return {
    update(state) {
      lastReport = getReport(state, "interrogationResult");
      const mass = getReport(state, "massPropertiesResult");
      const fits = getReport(state, "fitAnalysisResult");
      if (activeAnalysis === "mass" && (mass?.shape_id || mass?.summary)) lastReport = mass;
      if (activeAnalysis === "fits" && (fits?.fit_name || fits?.summary)) lastReport = fits;

      const history = state?.reports?.interrogationHistory || [];
      const status = lastReport?.status || lastReport?.severity || lastReport?.result?.status || "ready";
      statusEl.textContent = status;
      statusEl.className = `badge ${severityClass(status)}`;
      summaryEl.innerHTML = metricGrid([
        { label: "Selected", value: state?.selectedId || "assembly" },
        { label: "Objects", value: String(state?.objectOrder?.length ?? 0) },
        { label: "Analysis", value: activeAnalysis },
        { label: "Status", value: status }
      ]);
      resultsEl.innerHTML = `
        <article class="analysis-card">
          <h4>${escapeHtml(lastReport?.summary || lastReport?.result?.summary || "Interrogation ready")}</h4>
          ${renderTable(lastReport)}
        </article>
        <details class="panel-json-details">
          <summary>Raw payload</summary>
          ${jsonPreview(lastReport || {})}
        </details>
      `;
      historyEl.innerHTML = renderHistory(history);
    }
  };
}
