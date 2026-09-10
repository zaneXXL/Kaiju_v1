import { dispatchSelected, formatNumber, getReport, metricGrid, panelHeader, progressBar, readField, resultSummary, sparkBars } from "./panel-kit.js";

export function createCoupledPanel(container, callbacks = {}) {
  let latestState = null;
  container.innerHTML = `
    ${panelHeader("Thermo-Mechanical", "Coupled Solver Sector")}
    <div class="panel-control-row">
      <label>Cold C <input name="coldTemp" type="number" value="20" /></label>
      <label>Hot C <input name="hotTemp" type="number" value="120" /></label>
      <label><input name="showDisplacement" type="checkbox" checked /> Displacement</label>
      <button type="button" class="action-button" data-role="run">Run Coupled</button>
      <button type="button" class="ghost-button" data-role="cht">Run CHT</button>
    </div>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='run']").addEventListener("click", () => {
    dispatchSelected(callbacks.onRunCoupled, latestState, {
      coldTemperatureC: readField(container, "coldTemp", 20),
      hotTemperatureC: readField(container, "hotTemp", 120),
    });
  });
  container.querySelector("[data-role='cht']").addEventListener("click", () => {
    dispatchSelected(callbacks.onRunCht, latestState, {
      inletTemperatureC: readField(container, "coldTemp", 20),
      solidInitialTemperatureC: readField(container, "hotTemp", 120),
    });
  });

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      latestState = state;
      const report = getReport(state, "coupledResult");
      const cht = getReport(state, "chtResult");
      const stress = Number(report.max_von_mises_mpa ?? 0);
      const temp = Number(report.max_temperature_c ?? cht.wall_temperature_c ?? 0);
      const displacement = readField(container, "showDisplacement", true);
      body.innerHTML = `
        <div class="panel-panel-stack">
          <p class="panel-summary">${resultSummary(report, "Coupled stress and temperature results will appear after a solve.")}</p>
          ${metricGrid([
            { label: "Stress", value: `${formatNumber(stress, 1)} MPa` },
            { label: "Temperature", value: `${formatNumber(temp, 1)} C` },
            { label: "Displacement", value: displacement ? `${formatNumber(report.max_displacement_mm, 4)} mm` : "hidden" },
          ])}
          <section class="analysis-card">
            <h4>Stress + Temperature</h4>
            ${sparkBars([stress || 80, temp || 120, Number(report.max_displacement_mm ?? 0) * 1000], { labels: ["stress", "temp", "disp x1000"] })}
          </section>
          <div class="panel-thermal-bar"><span>Cold</span><i></i><span>Hot</span></div>
          ${progressBar(cht.iterations || 0, cht.converged ? cht.iterations || 1 : 20, cht.converged ? "CHT converged" : "CHT iterations")}
        </div>
      `;
    }
  };
}
