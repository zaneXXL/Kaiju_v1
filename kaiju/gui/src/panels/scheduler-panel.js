import { emptyState, escapeHtml, formatNumber, getReport, jsonPreview, metricGrid, normalizeList } from "./panel-kit.js";

function jobList(report) {
  if (Array.isArray(report?.jobs)) return report.jobs;
  if (report?.job?.job_id) return [report.job];
  return [];
}

function latestJob(report) {
  return report?.job?.job_id ? report.job : jobList(report)[0] || null;
}

function convergence(job) {
  return normalizeList(job?.convergence);
}

function renderBars(job) {
  const rows = convergence(job);
  if (!rows.length) return emptyState("No convergence data yet.");
  const values = rows.map((row) => Number(row.objective_value || row.score || 0)).filter(Number.isFinite);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = Math.max(max - min, 1);
  return `
    <div class="scheduler-convergence" aria-label="Convergence graph">
      ${rows.map((row) => {
        const value = Number(row.objective_value || row.score || 0);
        const height = 100 - ((value - min) / span * 82);
        return `
          <span style="--h:${Math.max(10, height).toFixed(1)}%" title="Iteration ${row.iteration}: ${formatNumber(value, 3)}">
            <i>${escapeHtml(row.iteration)}</i>
          </span>
        `;
      }).join("")}
    </div>
  `;
}

function renderHeatmap(job) {
  const rows = normalizeList(job?.results || job?.convergence).slice(0, 48);
  if (!rows.length) return "";
  return `
    <div class="scheduler-heatmap" aria-label="Parameter exploration heatmap">
      ${rows.map((row) => {
        const ok = row.constraints_passed ?? row.constraint_margin >= 0;
        const intensity = Math.max(0.15, Math.min(1, Number(row.score || row.objective_value || 1) / 500));
        return `<span data-ok="${ok ? "yes" : "no"}" style="--a:${intensity.toFixed(2)}" title="${escapeHtml(row.design_id || `iter ${row.iteration}`)}"></span>`;
      }).join("")}
    </div>
  `;
}

function renderJobs(jobs) {
  if (!jobs.length) return emptyState("No scheduled jobs yet. Create an optimization job or start overnight exploration.");
  return `
    <div class="scheduler-job-list">
      ${jobs.map((job) => `
        <article class="scheduler-job-card" data-job-id="${escapeHtml(job.job_id || "")}">
          <div>
            <span>${escapeHtml(job.status || "ready")}</span>
            <strong>${escapeHtml(job.prompt || job.base_design_id || job.job_id || "Scheduled job")}</strong>
          </div>
          <em>${Math.round(Number(job.progress || 0) * 100)}%</em>
          <progress value="${Number(job.progress || 0)}" max="1"></progress>
          <div class="scheduler-job-actions">
            <button type="button" class="ghost-button" data-action="status" data-job-id="${escapeHtml(job.job_id || "")}">Status</button>
            <button type="button" class="ghost-button" data-action="pause" data-job-id="${escapeHtml(job.job_id || "")}">Pause</button>
            <button type="button" class="ghost-button" data-action="resume" data-job-id="${escapeHtml(job.job_id || "")}">Resume</button>
            <button type="button" class="ghost-button" data-action="cancel" data-job-id="${escapeHtml(job.job_id || "")}">Cancel</button>
          </div>
        </article>
      `).join("")}
    </div>
  `;
}

export function createSchedulerPanel(container, callbacks = {}) {
  container.innerHTML = `
    <section class="scheduler-panel">
      <div class="panel-header">
        <div>
          <p class="panel-eyebrow">AI Scheduling</p>
          <h2>Design Jobs</h2>
        </div>
        <span class="badge" data-role="job-count">0 jobs</span>
      </div>
      <div class="scheduler-grid">
        <form class="scheduler-form" data-role="schedule-form">
          <label>
            <span>Goal</span>
            <textarea name="prompt" rows="3">Build a lightweight bracket that survives 500 pounds of pressure</textarea>
          </label>
          <div class="scheduler-form-row">
            <label><span>Deadline hours</span><input name="deadline_hours" type="number" step="0.5" min="0.1" value="6"></label>
            <label><span>Iterations</span><input name="iterations" type="number" min="1" max="120" value="18"></label>
          </div>
          <div class="scheduler-form-row">
            <label>
              <span>Target</span>
              <select name="target_metric">
                <option value="minimize_mass">Minimize mass</option>
                <option value="maximize_stiffness">Maximize stiffness</option>
              </select>
            </label>
            <label><span>Max stress MPa</span><input name="max_stress_mpa" type="number" min="1" value="345"></label>
          </div>
          <div class="scheduler-actions">
            <button type="submit" class="ghost-button primary" data-schedule-new>Schedule New</button>
            <button type="button" class="ghost-button" data-role="overnight">Overnight Explore</button>
            <button type="button" class="ghost-button" data-role="refresh">Refresh</button>
          </div>
        </form>
        <div class="scheduler-live">
          <div data-role="summary"></div>
          <article class="analysis-card">
            <h4>Convergence</h4>
            <div data-role="convergence"></div>
          </article>
          <article class="analysis-card">
            <h4>Parameter Heatmap</h4>
            <div data-role="heatmap"></div>
          </article>
        </div>
      </div>
      <div data-role="jobs"></div>
      <details class="panel-json-details">
        <summary>Scheduler payload</summary>
        <div data-role="raw"></div>
      </details>
    </section>
  `;

  const form = container.querySelector("[data-role='schedule-form']");
  const jobsEl = container.querySelector("[data-role='jobs']");
  const summaryEl = container.querySelector("[data-role='summary']");
  const convergenceEl = container.querySelector("[data-role='convergence']");
  const heatmapEl = container.querySelector("[data-role='heatmap']");
  const rawEl = container.querySelector("[data-role='raw']");
  const countEl = container.querySelector("[data-role='job-count']");

  function payloadFromForm() {
    return {
      prompt: String(form.prompt.value || "").trim(),
      deadline_hours: Number(form.deadline_hours.value || 6),
      iterations: Number(form.iterations.value || 18),
      target_metric: String(form.target_metric.value || "minimize_mass"),
      constraints: {
        max_stress_mpa: Number(form.max_stress_mpa.value || 345),
        load_lbf: 500,
      },
    };
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    callbacks.onSchedule?.(payloadFromForm());
  });

  container.querySelector("[data-role='overnight']").addEventListener("click", () => {
    const payload = payloadFromForm();
    callbacks.onOvernight?.({
      base_design_id: "active_design",
      objective: payload.target_metric,
      constraints: payload.constraints,
      strategy: "bayesian",
      max_hours: payload.deadline_hours,
      max_iterations: Math.max(10, payload.iterations),
      parameter_ranges: {
        wall_thickness: [0.8, 4.5],
        lattice_type: ["gyroid", "diamond", "octet"],
        rib_count: [2, 4, 6, 8],
      },
    });
  });

  container.querySelector("[data-role='refresh']").addEventListener("click", () => callbacks.onRefresh?.());

  jobsEl.addEventListener("click", (event) => {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    const jobId = button.dataset.jobId;
    const action = button.dataset.action;
    if (action === "status") callbacks.onStatus?.(jobId);
    if (action === "pause") callbacks.onPause?.(jobId);
    if (action === "resume") callbacks.onResume?.(jobId);
    if (action === "cancel") callbacks.onCancel?.(jobId);
  });

  return {
    update(state) {
      const scheduleReport = getReport(state, "schedulerResult");
      const overnightReport = getReport(state, "overnightResult");
      const jobs = jobList(scheduleReport);
      const active = latestJob(scheduleReport) || overnightReport?.job || overnightReport || null;
      countEl.textContent = `${jobs.length} job${jobs.length === 1 ? "" : "s"}`;
      summaryEl.innerHTML = metricGrid([
        { label: "Active", value: active?.job_id || "none" },
        { label: "Status", value: active?.status || scheduleReport?.status?.status || "ready" },
        { label: "Best", value: active?.best_design_id || scheduleReport?.status?.best_design_id || "n/a" },
        { label: "Remaining", value: `${formatNumber(active?.time_remaining_hours ?? scheduleReport?.status?.time_remaining_hours, 2)} h` },
      ]);
      convergenceEl.innerHTML = renderBars(active || scheduleReport?.status);
      heatmapEl.innerHTML = renderHeatmap(active || overnightReport?.job || overnightReport);
      jobsEl.innerHTML = renderJobs(jobs);
      rawEl.innerHTML = jsonPreview({ scheduleReport, overnightReport });
    }
  };
}
