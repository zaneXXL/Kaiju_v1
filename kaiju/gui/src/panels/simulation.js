function badgeTone(status) {
  if (!status) return "";
  const l = String(status).toLowerCase();
  if (l.includes("pass") || l.includes("ok")) return "positive";
  if (l.includes("risk") || l.includes("review")) return "warning";
  return "danger";
}

export function createSimulationPanel(container, callbacks) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Reasoning</p>
        <h2>Simulation & Audit</h2>
      </div>
      <div class="form-actions">
        <button type="button" class="ghost-button" data-role="measure">Measure</button>
        <button type="button" class="ghost-button" data-role="critique">Critique</button>
      </div>
    </div>

    <div class="panel-launch-grid">
      <button type="button" class="panel-launch-card" data-role="run-modal">
        <span>Modal</span><strong>Eigenfrequency sweep</strong>
      </button>
      <button type="button" class="panel-launch-card" data-role="run-coupled">
        <span>Coupled</span><strong>Thermal stress</strong>
      </button>
      <button type="button" class="panel-launch-card" data-role="run-topology">
        <span>Topology</span><strong>SIMP density solve</strong>
      </button>
      <button type="button" class="panel-launch-card" data-role="run-transient">
        <span>Transient</span><strong>Dynamic loadcase</strong>
      </button>
    </div>

    <div class="analysis-grid">
      <section class="analysis-card" data-role="plan"></section>
      <section class="analysis-card" data-role="performance"></section>
    </div>

    <div class="sim-section-header">
      <h3>Findings</h3>
      <span class="badge">Live</span>
    </div>
    <div class="finding-list" data-role="findings"></div>

    <div class="sim-section-header" style="margin-top:6px">
      <h3>Timeline</h3>
      <span class="badge">Recent</span>
    </div>
    <div class="timeline-list" data-role="timeline"></div>
  `;

  container.querySelector("[data-role='measure']").addEventListener("click",  () => callbacks.onMeasure?.());
  container.querySelector("[data-role='critique']").addEventListener("click", () => callbacks.onCritique?.());
  container.querySelector("[data-role='run-modal']").addEventListener("click", () => callbacks.onRunModal?.());
  container.querySelector("[data-role='run-coupled']").addEventListener("click", () => callbacks.onRunCoupled?.());
  container.querySelector("[data-role='run-topology']").addEventListener("click", () => callbacks.onRunTopology?.());
  container.querySelector("[data-role='run-transient']").addEventListener("click", () => callbacks.onRunTransient?.());

  const planCard        = container.querySelector("[data-role='plan']");
  const performanceCard = container.querySelector("[data-role='performance']");
  const findings        = container.querySelector("[data-role='findings']");
  const timeline        = container.querySelector("[data-role='timeline']");

  return {
    update(state) {
      const {
        gslPlan: plan,
        performance,
        audit,
        critique,
        transientResult,
        topologyResult,
        modalResult,
        coupledResult,
        autonomousDesignResult,
        feaResult,
        cfdResult,
        referenceCemResult
      } = state.reports;
      const activePerformance = performance || autonomousDesignResult?.performance_report || referenceCemResult?.performance_report;

      planCard.innerHTML = plan ? `
        <h4>GSL Plan</h4>
        <p>${plan.intent?.summary || plan.summary || "Compiled design strategy available."}</p>
        <div class="badge-row" style="margin-top:8px">
          <span class="badge">${plan.execution_profile?.mode || "mixed"}</span>
          <span class="badge">${(plan.steps || plan.operations || []).length || 0} steps</span>
        </div>
      ` : `
        <h4>GSL Plan</h4>
        <p>No reasoning plan yet. Send an AI prompt or run a DIIR workflow to populate execution strategy.</p>
      `;

      performanceCard.innerHTML = activePerformance ? `
        <h4>Performance</h4>
        <p>Status: <span class="badge" data-tone="${badgeTone(activePerformance.status)}">${activePerformance.status || "ok"}</span></p>
        <div class="badge-row" style="margin-top:8px">
          ${activePerformance.mass_g         ? `<span class="badge">${activePerformance.mass_g.toFixed(2)} g</span>` : ""}
          ${activePerformance.stiffness_proxy ? `<span class="badge">${activePerformance.stiffness_proxy.toFixed(2)} stiff.</span>` : ""}
          ${activePerformance.cost_estimate_usd ? `<span class="badge">$${activePerformance.cost_estimate_usd.toFixed(2)}</span>` : ""}
        </div>
      ` : `
        <h4>Performance</h4>
        <p>No performance report yet. Geometry created through the orchestrator streams mass, stiffness, and cost proxies here.</p>
      `;

      const findingsItems = [];
      [
        ["Autonomous CEM", autonomousDesignResult],
        ["CFD field", cfdResult?.result ?? cfdResult],
        ["FEA field", feaResult?.result ?? feaResult],
        ["Reference CEM", referenceCemResult]
      ].forEach(([title, payload]) => {
        const report = payload?.result ?? payload;
        const sim = report?.simulation || report || {};
        if (report?.summary) findingsItems.push({ title, body: report.summary });
        if (sim.cfd?.summary) findingsItems.push({ title: "CFD", body: sim.cfd.summary });
        if (sim.fea?.summary) findingsItems.push({ title: "FEA", body: sim.fea.summary });
        if (sim.thermal?.summary) findingsItems.push({ title: "Thermal", body: sim.thermal.summary });
      });
      [modalResult, coupledResult, topologyResult, transientResult].forEach((report) => {
        const payload = report?.result ?? report;
        if (payload?.summary || payload?.error) {
          findingsItems.push({
            title: report?.type || "Phase 5 simulation",
            body: payload.summary || payload.error
          });
        }
      });
      if (audit?.findings?.length) {
        audit.findings.forEach((item) => findingsItems.push({
          title: item.title || item.kind || "Audit finding",
          body:  item.message || item.summary || JSON.stringify(item)
        }));
      }
      if (critique?.findings?.length) {
        critique.findings.forEach((item) => findingsItems.push({
          title: critique.summary || "Design critique",
          body:  item
        }));
      }

      findings.innerHTML = findingsItems.length
        ? findingsItems.slice(0, 8).map((item) => `
            <article class="finding-item">
              <strong>${item.title}</strong>
              <span>${item.body}</span>
            </article>
          `).join("")
        : `<div class="empty-state">Audit findings, design critique, and simulation deltas will collect here.</div>`;

      timeline.innerHTML = state.timeline.length
        ? state.timeline.slice(-6).reverse().map((item) => `
            <article class="timeline-item">
              <strong>${item.label}</strong>
              <span>${item.message}</span>
              <span class="soft">${item.time}</span>
            </article>
          `).join("")
        : `<div class="empty-state">No events yet. Start from the toolbar or AI panel.</div>`;
    }
  };
}
