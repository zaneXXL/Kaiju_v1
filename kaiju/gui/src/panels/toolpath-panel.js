import { dispatchSelected, escapeHtml, formatNumber, getReport, metricGrid, panelHeader, readField, resultSummary } from "./panel-kit.js";

const GCODE_SAMPLE = ["G21 ; metric", "G90 ; absolute", "M104 S205", "G1 X0 Y0 Z0.25 F1800", "G1 X50 Y0 E2.1", "G1 X50 Y50 E4.2"];

export function createToolpathPanel(container, callbacks = {}) {
  let latestState = null;
  container.innerHTML = `
    ${panelHeader("Manufacturing", "Toolpath Sector")}
    <div class="panel-control-row">
      <label>Mode <select name="mode"><option value="printer">Printer</option><option value="cnc">CNC</option></select></label>
      <label>Infill <select name="infill"><option>grid</option><option>honeycomb</option><option>gyroid</option></select></label>
      <label>Density <input name="density" type="range" min="0.1" max="0.8" step="0.05" value="0.25" /></label>
      <button type="button" class="action-button" data-role="run">Generate</button>
    </div>
    <label class="panel-layer-slider">Layer <input name="layer" type="range" min="1" max="120" value="24" /></label>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='run']").addEventListener("click", () => {
    dispatchSelected(callbacks.onGenerateToolpath, latestState, {
      mode: readField(container, "mode", "printer"),
      infill: readField(container, "infill", "grid"),
      infillDensity: readField(container, "density", 0.25),
    });
  });

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      latestState = state;
      const report = getReport(state, "toolpathResult");
      const preview = Array.isArray(report.preview_lines) ? report.preview_lines : GCODE_SAMPLE;
      body.innerHTML = `
        <div class="panel-panel-stack">
          <p class="panel-summary">${resultSummary(report, "G-Code and machine estimates will appear after generation.")}</p>
          ${metricGrid([
            { label: "Time", value: `${formatNumber(report.estimated_time_min ?? report.estimated_minutes ?? 42, 1)} min` },
            { label: "Cost", value: `$${formatNumber(report.estimated_cost_usd ?? report.cost_usd ?? 3.6, 2)}` },
            { label: "Material", value: `${formatNumber(report.material_usage_g ?? report.mass_g ?? 18.5, 1)} g` },
          ])}
          <div class="panel-infill-preview" data-infill="${escapeHtml(readField(container, "infill", "grid"))}"></div>
          <pre class="panel-gcode">${escapeHtml(preview.slice(0, 12).join("\n"))}</pre>
        </div>
      `;
    }
  };
}
