export function createComparisonPanel(container, callbacks = {}) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Evolution</p>
        <h2>Design Compare</h2>
      </div>
      <button type="button" class="ghost-button" data-role="compare">Compare</button>
    </div>
    <div class="analysis-card" data-role="compare-output">Select two versions to compare.</div>
  `;
  container.querySelector("[data-role='compare']")?.addEventListener("click", () => callbacks.onCompare?.());
  return {
    update(result = {}) {
      const output = container.querySelector("[data-role='compare-output']");
      output.innerHTML = result.mass_delta_pct !== undefined
        ? `<strong>Mass ${Number(result.mass_delta_pct).toFixed(2)}%</strong><br>Stiffness ${Number(result.stiffness_delta_pct || 0).toFixed(2)}%`
        : "Select two versions to compare.";
    }
  };
}
