import { emptyState, escapeHtml, formatNumber, getReport, jsonPreview, metricGrid, normalizeList, progressBar } from "./panel-kit.js";

function readNumeric(form, name, fallback) {
  const value = Number(form.elements[name]?.value ?? fallback);
  return Number.isFinite(value) ? value : fallback;
}

function renderSuggestions(suggestions) {
  const rows = normalizeList(suggestions);
  if (!rows.length) return emptyState("No suggestions yet. Run Predict or Suggest to generate engineering advice.");
  return `
    <div class="advanced-card-list">
      ${rows.map((item) => `
        <article class="advanced-card">
          <span>${escapeHtml(item.priority || "advice")}</span>
          <strong>${escapeHtml(item.action || "improve_design")}</strong>
          <p>${escapeHtml(item.reason || "")}</p>
          ${item.pattern_id ? `<em>Pattern: ${escapeHtml(item.pattern_id)}</em>` : ""}
        </article>
      `).join("")}
    </div>
  `;
}

function renderPatterns(patterns) {
  const rows = normalizeList(patterns);
  if (!rows.length) return emptyState("No matching patterns yet.");
  return `
    <div class="advanced-pattern-grid">
      ${rows.map((pattern) => `
        <article class="advanced-pattern">
          <div>
            <span>${escapeHtml(pattern.category || "general")}</span>
            <strong>${escapeHtml(pattern.name || pattern.id || "Pattern")}</strong>
          </div>
          <p>${escapeHtml(pattern.description || "")}</p>
          <em>${formatNumber((pattern.score ?? pattern.success_score ?? 0) * 100, 0)}% match</em>
        </article>
      `).join("")}
    </div>
  `;
}

function renderPrediction(report) {
  const prediction = report?.prediction || {};
  const values = prediction.predictions || {};
  if (!Object.keys(values).length) return emptyState("Prediction model is waiting for design parameters.");
  return `
    ${metricGrid([
      { label: "Confidence", value: `${formatNumber((prediction.confidence || 0) * 100, 0)}%` },
      { label: "Stress", value: `${formatNumber(values.max_stress_mpa, 1)} MPa` },
      { label: "Displacement", value: `${formatNumber(values.displacement_mm, 3)} mm` },
      { label: "Safety", value: formatNumber(values.safety_factor, 2) },
      { label: "Mass", value: `${formatNumber(values.mass_g, 2)} g` },
      { label: "Samples", value: formatNumber(prediction.sample_count, 0) },
    ])}
    ${progressBar(prediction.confidence || 0, 1, "Prediction confidence")}
    ${normalizeList(prediction.warnings).length ? `<div class="advanced-warning">${normalizeList(prediction.warnings).map(escapeHtml).join("<br>")}</div>` : ""}
  `;
}

export function createSelfImprovementPanel(container, callbacks = {}) {
  container.innerHTML = `
    <section class="self-improvement-panel advanced-panel">
      <div class="panel-header">
        <div>
          <p class="panel-eyebrow">Phase 7 Learning</p>
          <h2>Self-Improvement Loop</h2>
        </div>
        <span class="badge" data-role="sample-count">0 samples</span>
      </div>
      <div class="advanced-grid">
        <form class="advanced-form" data-role="predict-form">
          <label><span>Length mm</span><input name="length_mm" type="number" step="1" value="120"></label>
          <label><span>Width mm</span><input name="width_mm" type="number" step="1" value="72"></label>
          <label><span>Height mm</span><input name="height_mm" type="number" step="1" value="18"></label>
          <label><span>Wall mm</span><input name="wall_thickness_mm" type="number" step="0.1" value="3"></label>
          <label><span>Load N</span><input name="load_n" type="number" step="10" value="2200"></label>
          <label><span>Ribs</span><input name="rib_count" type="number" step="1" min="0" value="2"></label>
          <label><span>Holes</span><input name="hole_count" type="number" step="1" min="0" value="4"></label>
          <label><span>Lattice</span><input name="lattice_density" type="number" step="0.05" min="0" max="1" value="0.2"></label>
          <div class="advanced-actions">
            <button type="submit" class="ghost-button primary">Predict Before FEA</button>
            <button type="button" class="ghost-button" data-role="suggest">Suggest</button>
            <button type="button" class="ghost-button" data-role="patterns">Find Patterns</button>
            <button type="button" class="ghost-button" data-role="retrain">Retrain</button>
          </div>
        </form>
        <div class="advanced-live">
          <article class="analysis-card">
            <h4>Prediction</h4>
            <div data-role="prediction"></div>
          </article>
          <article class="analysis-card">
            <h4>Suggestions</h4>
            <div data-role="suggestions"></div>
          </article>
        </div>
      </div>
      <article class="analysis-card advanced-wide">
        <div class="advanced-card-heading">
          <h4>Pattern Library</h4>
          <button type="button" class="ghost-button" data-role="list-patterns">List All</button>
        </div>
        <div data-role="patterns-view"></div>
      </article>
      <details class="panel-json-details">
        <summary>Learning payload</summary>
        <div data-role="raw"></div>
      </details>
    </section>
  `;

  const form = container.querySelector("[data-role='predict-form']");
  const predictionEl = container.querySelector("[data-role='prediction']");
  const suggestionsEl = container.querySelector("[data-role='suggestions']");
  const patternsEl = container.querySelector("[data-role='patterns-view']");
  const rawEl = container.querySelector("[data-role='raw']");
  const countEl = container.querySelector("[data-role='sample-count']");

  function paramsFromForm() {
    const length = readNumeric(form, "length_mm", 120);
    const width = readNumeric(form, "width_mm", 72);
    const height = readNumeric(form, "height_mm", 18);
    return {
      length_mm: length,
      width_mm: width,
      height_mm: height,
      volume_cubic_mm: length * width * height,
      wall_thickness_mm: readNumeric(form, "wall_thickness_mm", 3),
      load_n: readNumeric(form, "load_n", 2200),
      rib_count: readNumeric(form, "rib_count", 2),
      hole_count: readNumeric(form, "hole_count", 4),
      lattice_density: readNumeric(form, "lattice_density", 0.2),
      allowable_stress_mpa: 320,
    };
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    callbacks.onPredict?.(paramsFromForm());
  });
  container.querySelector("[data-role='suggest']").addEventListener("click", () => callbacks.onSuggest?.(paramsFromForm()));
  container.querySelector("[data-role='patterns']").addEventListener("click", () => callbacks.onPatternFind?.(paramsFromForm()));
  container.querySelector("[data-role='list-patterns']").addEventListener("click", () => callbacks.onPatternList?.(""));
  container.querySelector("[data-role='retrain']").addEventListener("click", () => callbacks.onRetrain?.());

  return {
    update(state) {
      const selfReport = getReport(state, "selfImprovementResult");
      const patternReport = getReport(state, "patternLibraryResult");
      const prediction = selfReport?.prediction ? selfReport : getReport(state, "performance");
      countEl.textContent = `${selfReport?.prediction?.sample_count ?? selfReport?.sample_count ?? 0} samples`;
      predictionEl.innerHTML = renderPrediction(prediction);
      suggestionsEl.innerHTML = renderSuggestions(selfReport?.suggestions || []);
      patternsEl.innerHTML = renderPatterns(patternReport?.patterns || selfReport?.patterns || []);
      rawEl.innerHTML = jsonPreview({ selfReport, patternReport });
    }
  };
}

