function formatBounds(bounds) {
  if (!bounds?.min || !bounds?.max) return "Not measured";
  const x = bounds.max.x - bounds.min.x;
  const y = bounds.max.y - bounds.min.y;
  const z = bounds.max.z - bounds.min.z;
  return `${x.toFixed(1)} × ${y.toFixed(1)} × ${z.toFixed(1)} mm`;
}

export function createPropertiesPanel(container, callbacks) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Inspector</p>
        <h2>Properties</h2>
      </div>
      <button type="button" class="ghost-button" data-role="measure">Measure</button>
    </div>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='measure']").addEventListener("click", () => callbacks.onMeasure?.());
  const body = container.querySelector("[data-role='body']");

  return {
    update(state) {
      const selected = state.selectedId ? state.objects[state.selectedId] : null;
      if (!selected) {
        body.innerHTML = `<div class="empty-state">Select a shape to inspect bounds, volume, and workflow metadata.</div>`;
        return;
      }
      body.innerHTML = `
        <div class="properties-grid">
          <div class="badge-row">
            <span class="badge">${selected.label || selected.objectId}</span>
            <span class="badge">${selected.objectId}</span>
            <span class="badge">${(selected.triangleCount || 0).toLocaleString()} tris</span>
          </div>
          <table class="data-table">
            <tbody>
              <tr><td>Volume</td><td>${(selected.volumeCubicMm / 1000).toFixed(2)} cm³</td></tr>
              <tr><td>Envelope</td><td>${formatBounds(selected.bounds)}</td></tr>
              <tr><td>Bounds Min</td><td class="mono">${selected.bounds
                ? `${selected.bounds.min.x.toFixed(1)}, ${selected.bounds.min.y.toFixed(1)}, ${selected.bounds.min.z.toFixed(1)}`
                : "n/a"}</td></tr>
              <tr><td>Bounds Max</td><td class="mono">${selected.bounds
                ? `${selected.bounds.max.x.toFixed(1)}, ${selected.bounds.max.y.toFixed(1)}, ${selected.bounds.max.z.toFixed(1)}`
                : "n/a"}</td></tr>
              <tr><td>Last Event</td><td>${selected.lastEventLabel || "geometry_ready"}</td></tr>
            </tbody>
          </table>
          <div class="analysis-card">
            <h4>Design Context</h4>
            <p>${selected.contextNote || "Live geometry from the Kaiju server. Run AI reasoning or node-graph workflows to enrich this object with design-plan metadata."}</p>
          </div>
        </div>
      `;
    }
  };
}
