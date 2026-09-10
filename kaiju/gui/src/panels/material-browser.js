import { emptyState, escapeHtml, formatNumber, getReport, normalizeList, panelHeader, readField } from "./panel-kit.js";

export function createMaterialBrowserPanel(container, callbacks = {}) {
  container.innerHTML = `
    ${panelHeader("Material Database", "Knowledge Graph Sector")}
    <div class="panel-control-row">
      <input name="search" placeholder="Search material..." />
      <select name="category"><option value="">All</option><option>metal</option><option>polymer</option><option>ceramic</option><option>composite</option></select>
      <button type="button" class="ghost-button" data-role="list">Search</button>
    </div>
    <div class="panel-control-row">
      <input name="compare" placeholder="compare keys: pla, aluminum_6061" />
      <button type="button" class="action-button" data-role="compare">Compare</button>
    </div>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='list']").addEventListener("click", () => callbacks.onMaterialsList?.({ search: readField(container, "search"), category: readField(container, "category"), limit: 24 }));
  container.querySelector("[data-role='compare']").addEventListener("click", () => callbacks.onMaterialsCompare?.({ materials: readField(container, "compare") }));

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      const report = getReport(state, "materialsResult");
      const materials = normalizeList(report, ["materials", "rows", "comparison"]);
      body.innerHTML = materials.length ? `
        <div class="panel-material-grid">
          ${materials.slice(0, 8).map((material) => `
            <article class="panel-material-card">
              <span>${escapeHtml(material.family || material.category || "material")}</span>
              <strong>${escapeHtml(material.name || material.key || "Material")}</strong>
              <p>${escapeHtml(material.description || material.notes || "")}</p>
              <dl>
                <dt>Density</dt><dd>${formatNumber(material.density_kg_m3 ?? material.density_g_cm3, 2)}</dd>
                <dt>Yield</dt><dd>${formatNumber(material.yield_strength_mpa, 1)} MPa</dd>
                <dt>Conductivity</dt><dd>${formatNumber(material.thermal_conductivity_w_mk, 1)} W/mK</dd>
              </dl>
            </article>
          `).join("")}
        </div>
      ` : emptyState("Search or compare materials to load property cards from the knowledge graph.");
    }
  };
}
