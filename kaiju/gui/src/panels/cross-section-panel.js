export function createCrossSectionPanel(container, callbacks = {}) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Section Cut</p>
        <h2>Cross-Section</h2>
      </div>
      <button type="button" class="ghost-button" data-role="run-section">Analyze</button>
    </div>
    <div class="analysis-card" data-role="section-output">Choose a plane and run section analysis.</div>
  `;
  container.querySelector("[data-role='run-section']")?.addEventListener("click", () => callbacks.onAnalyze?.({ plane: "XY", offset_mm: 0 }));
  return {
    update(result = {}) {
      const output = container.querySelector("[data-role='section-output']");
      const section = result.section || result;
      output.innerHTML = section.area_mm2
        ? `<strong>${Number(section.area_mm2).toFixed(2)} mm2</strong><br>Ixx ${Number(section.ixx_mm4 || 0).toFixed(2)} mm4<br>Iyy ${Number(section.iyy_mm4 || 0).toFixed(2)} mm4`
        : "Choose a plane and run section analysis.";
    }
  };
}
