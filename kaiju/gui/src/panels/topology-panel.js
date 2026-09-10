import { dispatchSelected, formatNumber, getReport, metricGrid, panelHeader, progressBar, readField, resultSummary, sparkBars } from "./panel-kit.js";

export function createTopologyPanel(container, callbacks = {}) {
  let latestState = null;
  container.innerHTML = `
    ${panelHeader("Topology Optimization", "SIMP Density Sector")}
    <div class="panel-control-row">
      <label>Volume <input name="volumeFraction" type="range" min="0.15" max="0.75" step="0.05" value="0.35" /></label>
      <label>Iterations <input name="iterations" type="number" min="5" max="80" value="30" /></label>
      <button type="button" class="action-button" data-role="run">Optimize</button>
    </div>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='run']").addEventListener("click", () => {
    dispatchSelected(callbacks.onRunTopology, latestState, {
      volumeFraction: readField(container, "volumeFraction", 0.35),
      iterations: readField(container, "iterations", 30),
    });
  });

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      latestState = state;
      const report = getReport(state, "topologyResult");
      const iterations = Array.isArray(report.iterations) ? report.iterations : [];
      const series = iterations.map((item, index) => Number(item.objective ?? item.compliance ?? iterations.length - index));
      const finalVolume = Number(report.final_volume_fraction ?? readField(container, "volumeFraction", 0.35));
      body.innerHTML = `
        <div class="panel-panel-stack">
          <p class="panel-summary">${resultSummary(report, "Topology runs will stream density and convergence data here.")}</p>
          ${metricGrid([
            { label: "Final volume", value: `${formatNumber(finalVolume * 100, 0)}%` },
            { label: "Iterations", value: String(iterations.length || readField(container, "iterations", 30)) },
            { label: "Samples", value: String(report.retained_sample_count ?? "n/a") },
          ])}
          ${progressBar(finalVolume, 1, "Volume fraction")}
          <div class="panel-density-preview">
            ${Array.from({ length: 64 }, (_, index) => {
              const hot = ((index * 17) % 100) / 100;
              const opacity = Math.max(0.12, Math.min(1, hot + finalVolume * 0.45));
              return `<span style="opacity:${opacity.toFixed(2)}"></span>`;
            }).join("")}
          </div>
          <section class="analysis-card">
            <h4>Convergence</h4>
            ${sparkBars(series.length ? series : [1, .78, .62, .52, .48, .43], { labels: (series.length ? series : [1, .78, .62, .52, .48, .43]).map((_, index) => `i${index + 1}`) })}
          </section>
        </div>
      `;
    }
  };
}
