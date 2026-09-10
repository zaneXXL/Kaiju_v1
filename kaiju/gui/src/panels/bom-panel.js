function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function formatNumber(value, digits = 2) {
  const number = Number(value);
  return Number.isFinite(number) ? number.toLocaleString(undefined, { maximumFractionDigits: digits }) : "-";
}

function rowsFromState(state) {
  const bom = state.assembly?.bom || state.reports?.bomResult?.result || state.reports?.bomResult || {};
  return Array.isArray(bom.rows) ? bom.rows : [];
}

function summaryFromState(state) {
  const bom = state.assembly?.bom || state.reports?.bomResult?.result || state.reports?.bomResult || {};
  return bom.summary || {};
}

function downloadCsv(rows) {
  const header = ["component_id", "name", "geometry_id", "quantity", "material", "mass_g", "cost_usd", "loaded", "lod_level"];
  const body = rows.map((row) => header.map((key) => `"${String(row[key] ?? "").replaceAll('"', '""')}"`).join(","));
  const blob = new Blob([[header.join(","), ...body].join("\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `kaiju_bom_${Date.now()}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function createBomPanel(container, callbacks = {}) {
  container.innerHTML = `
    <div class="bom-panel">
      <header class="bom-header">
        <div>
          <p class="panel-eyebrow">Assembly</p>
          <h2>Bill of Materials</h2>
          <span data-role="assembly-name">No active assembly</span>
        </div>
        <div class="bom-actions">
          <button type="button" class="ghost-button" data-role="create">New Assembly</button>
          <button type="button" class="ghost-button" data-role="refresh">Refresh BOM</button>
          <button type="button" class="action-button" data-role="export">Export CSV</button>
        </div>
      </header>

      <section class="bom-control-card">
        <label>
          <span>Memory budget</span>
          <input type="number" min="16" step="16" value="2048" data-role="memory-budget">
        </label>
        <button type="button" class="ghost-button" data-role="apply-budget">Apply Budget</button>
        <label class="bom-range">
          <span>Exploded view</span>
          <input type="range" min="0" max="4" step="0.1" value="0" data-role="explode">
        </label>
      </section>

      <section class="bom-summary" data-role="summary"></section>
      <section class="bom-table-wrap" data-role="table"></section>
    </div>
  `;

  const assemblyName = container.querySelector("[data-role='assembly-name']");
  const summary = container.querySelector("[data-role='summary']");
  const table = container.querySelector("[data-role='table']");
  const budgetInput = container.querySelector("[data-role='memory-budget']");
  const explodeInput = container.querySelector("[data-role='explode']");

  container.querySelector("[data-role='create']")?.addEventListener("click", () => {
    callbacks.onCreateAssembly?.({ name: `Kaiju Assembly ${new Date().toLocaleTimeString()}` });
  });
  container.querySelector("[data-role='refresh']")?.addEventListener("click", () => callbacks.onRefresh?.());
  container.querySelector("[data-role='export']")?.addEventListener("click", () => downloadCsv(rowsFromState(callbacks.getState?.() || {})));
  container.querySelector("[data-role='apply-budget']")?.addEventListener("click", () => callbacks.onMemoryBudget?.(Number(budgetInput.value || 2048)));
  explodeInput?.addEventListener("input", () => callbacks.onExplode?.(Number(explodeInput.value || 0)));

  function bindTableActions() {
    table.querySelectorAll("[data-component-action]").forEach((button) => {
      button.addEventListener("click", () => {
        const componentId = button.dataset.componentId || "";
        const action = button.dataset.componentAction;
        if (action === "load") callbacks.onLoad?.(componentId);
        else if (action === "unload") callbacks.onUnload?.(componentId);
        else if (action === "isolate") callbacks.onIsolate?.(componentId);
        else if (action === "lod") callbacks.onSetLod?.(componentId, Number(button.dataset.lod || 2));
      });
    });
  }

  return {
    update(state) {
      const assembly = state.assembly?.active;
      const rows = rowsFromState(state);
      const bomSummary = summaryFromState(state);
      const report = state.assembly?.loadingReport || {};
      assemblyName.textContent = assembly?.name
        ? `${assembly.name} - ${Object.keys(assembly.components || {}).length} component(s)`
        : "No active assembly";
      if (report.memory_budget_mb && document.activeElement !== budgetInput) {
        budgetInput.value = String(report.memory_budget_mb);
      }
      if (typeof state.assembly?.explodeFactor === "number" && document.activeElement !== explodeInput) {
        explodeInput.value = String(state.assembly.explodeFactor);
      }

      summary.innerHTML = `
        <article><strong>${formatNumber(bomSummary.component_count ?? rows.length, 0)}</strong><span>Components</span></article>
        <article><strong>${formatNumber(bomSummary.total_quantity ?? rows.length, 0)}</strong><span>Total qty</span></article>
        <article><strong>${formatNumber(bomSummary.total_mass_g, 1)} g</strong><span>Mass</span></article>
        <article><strong>${formatNumber(bomSummary.loaded_memory_mb ?? assembly?.loaded_memory_mb, 2)} MB</strong><span>Loaded memory</span></article>
        <article><strong>$${formatNumber(bomSummary.total_cost_usd, 2)}</strong><span>Material cost</span></article>
      `;

      if (!rows.length) {
        table.innerHTML = `
          <div class="empty-state">
            <strong>No BOM rows yet</strong>
            <span>Create geometry or refresh the assembly BOM. Components are auto-added when geometry is generated.</span>
          </div>
        `;
        return;
      }

      table.innerHTML = `
        <table class="bom-table">
          <thead>
            <tr>
              <th>Component</th>
              <th>Material</th>
              <th>Qty</th>
              <th>Mass</th>
              <th>Cost</th>
              <th>LOD</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map((row) => `
              <tr>
                <td><strong>${escapeHtml(row.name || row.component_id)}</strong><span>${escapeHtml(row.component_id)} / ${escapeHtml(row.geometry_id)}</span></td>
                <td>${escapeHtml(row.material || "-")}</td>
                <td>${formatNumber(row.quantity, 0)}</td>
                <td>${formatNumber(row.mass_g, 1)} g</td>
                <td>$${formatNumber(row.cost_usd, 2)}</td>
                <td><span class="lod-pill" data-lod="${Number(row.lod_level || 0)}">LOD ${Number(row.lod_level || 0)}</span></td>
                <td>${row.loaded ? "Loaded" : "BBox"}</td>
                <td class="bom-row-actions">
                  <button type="button" class="mini-button" data-component-action="${row.loaded ? "unload" : "load"}" data-component-id="${escapeHtml(row.component_id)}">${row.loaded ? "Off" : "On"}</button>
                  <button type="button" class="mini-button" data-component-action="lod" data-lod="3" data-component-id="${escapeHtml(row.component_id)}">L3</button>
                  <button type="button" class="mini-button" data-component-action="lod" data-lod="1" data-component-id="${escapeHtml(row.component_id)}">L1</button>
                  <button type="button" class="mini-button" data-component-action="isolate" data-component-id="${escapeHtml(row.component_id)}">Iso</button>
                </td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      `;
      bindTableActions();
    }
  };
}
