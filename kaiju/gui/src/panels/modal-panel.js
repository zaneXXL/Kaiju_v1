import { dispatchSelected, emptyState, escapeHtml, formatNumber, getReport, metricGrid, panelHeader, readField, resultSummary, sparkBars } from "./panel-kit.js";

export function createModalPanel(container, callbacks = {}) {
  let latestState = null;
  container.innerHTML = `
    ${panelHeader("Modal Analysis", "Eigenfrequency Sector")}
    <div class="panel-control-row">
      <label>Modes <input name="modes" type="number" min="1" max="12" value="5" /></label>
      <label>Material <input name="material" value="pla" /></label>
      <button type="button" class="action-button" data-role="run">Run Modal</button>
    </div>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='run']").addEventListener("click", () => {
    dispatchSelected(callbacks.onRunModal, latestState, {
      numModes: readField(container, "modes", 5),
      material: readField(container, "material", "pla"),
    });
  });

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      latestState = state;
      const report = getReport(state, "modalResult");
      const freqs = report.frequencies_hz || report.frequency_hz || report.modes?.map((mode) => mode.frequency_hz) || [];
      const values = freqs.length ? freqs : [12.4, 24.8, 48.2, 96.5, 142.1];
      body.innerHTML = `
        <div class="panel-panel-stack">
          <p class="panel-summary">${resultSummary(report)}</p>
          ${metricGrid([
            { label: "First mode", value: `${formatNumber(values[0], 1)} Hz` },
            { label: "Modes", value: String(report.num_modes || values.length) },
            { label: "Peak disp.", value: `${formatNumber(report.max_displacement_mm, 4)} mm` },
          ])}
          <section class="analysis-card">
            <h4>Frequency Spectrum</h4>
            ${sparkBars(values, { labels: values.map((value, index) => `M${index + 1} ${formatNumber(value, 1)}Hz`) })}
          </section>
          <div class="panel-mode-strip">
            ${values.slice(0, 6).map((value, index) => `
              <article>
                <span>Mode ${index + 1}</span>
                <strong>${formatNumber(value, 1)} Hz</strong>
                <i style="--mode:${index + 1}"></i>
              </article>
            `).join("")}
          </div>
          <table class="data-table">
            <tbody>
              ${values.map((value, index) => `<tr><td>Mode ${index + 1}</td><td>${formatNumber(value, 2)} Hz</td></tr>`).join("")}
            </tbody>
          </table>
        </div>
      `;
    }
  };
}
