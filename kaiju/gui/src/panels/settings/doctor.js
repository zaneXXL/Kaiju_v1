import { escapeHtml } from "./shared.js";

function renderFindingCard(finding) {
  const tone = finding.severity === "error" ? "is-error" : "is-warning";
  return `
    <article class="settings-issue-card ${tone}">
      <strong>${escapeHtml((finding.severity || "warning").toUpperCase())}</strong>
      <p>${escapeHtml(finding.text || "")}</p>
    </article>
  `;
}

function renderDoctorSection(section) {
  const lines = section.lines ?? [];
  return `
    <article class="dashboard-doctor-section">
      <div class="dashboard-doctor-section-head">
        <strong>${escapeHtml(section.title || "Section")}</strong>
        <span>${escapeHtml(String(lines.length))} line(s)</span>
      </div>
      <pre>${escapeHtml(lines.join("\n"))}</pre>
    </article>
  `;
}

export const doctorPanel = {
  id: "doctor",
  title: "Doctor",
  summary: "Run diagnostics and inspect the live Caspian health report.",
  sectionKeys: ["agent-doctor"],
  render({ doctorState = {} }) {
    const result = doctorState.result ?? null;
    const summary = result?.summary ?? {};
    const findings = result?.findings ?? [];
    const sections = result?.sections ?? [];

    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Phase 9G</p>
        <h2>Doctor</h2>
        <p>Run the same diagnostics behind <code>caspian doctor</code> and review the live report without leaving the dashboard.</p>
      </section>

      ${doctorState.error ? `
        <article class="provider-error-card">
          <strong>Doctor issue</strong>
          <p>${escapeHtml(doctorState.error)}</p>
        </article>
      ` : ""}

      <section class="settings-overview-grid">
        <article class="settings-overview-card">
          <span>Result</span>
          <strong>${escapeHtml(result ? (result.ok ? "Healthy" : "Needs attention") : "Not run")}</strong>
          <p>${escapeHtml(result ? `Exit code ${result.returncode}` : "Run the doctor to inspect the current runtime.")}</p>
        </article>
        <article class="settings-overview-card">
          <span>Checks</span>
          <strong>${escapeHtml(String(summary.ok ?? 0))} ok</strong>
          <p>${escapeHtml(`${summary.warnings ?? 0} warnings · ${summary.errors ?? 0} errors`)}</p>
        </article>
        <article class="settings-overview-card">
          <span>Report Length</span>
          <strong>${escapeHtml(String(summary.lines ?? 0))} lines</strong>
          <p>Captured directly from the CLI diagnostic pass.</p>
        </article>
      </section>

      <section class="dashboard-panel-actions">
        <button type="button" class="auth-primary-button" data-role="doctor-run" data-doctor-fix="false" ${doctorState.running ? "disabled" : ""}>Run Doctor</button>
        <button type="button" class="auth-secondary-button" data-role="doctor-run" data-doctor-fix="true" ${doctorState.running ? "disabled" : ""}>Run & Fix</button>
      </section>

      ${findings.length ? `
        <section class="dashboard-subsection">
          <header class="settings-group-head">
            <div>
              <p class="panel-eyebrow">Findings</p>
              <h2>Warnings and Errors</h2>
            </div>
            <p>These are extracted from the live doctor report so the dashboard can surface issues at a glance.</p>
          </header>
          <div class="settings-issue-list">
            ${findings.map(renderFindingCard).join("")}
          </div>
        </section>
      ` : ""}

      <section class="dashboard-subsection">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Report</p>
            <h2>Doctor Output</h2>
          </div>
          <p>Matches the CLI output, including every section and the final diagnosis summary.</p>
        </header>
        <article class="dashboard-doctor-output">
          <pre>${escapeHtml(result?.output || "Run the doctor to generate a report.")}</pre>
        </article>
      </section>

      ${sections.length ? `
        <section class="dashboard-subsection">
          <header class="settings-group-head">
            <div>
              <p class="panel-eyebrow">Sections</p>
              <h2>CLI Sections</h2>
            </div>
            <p>Useful when you want to scan a specific area of the diagnostics report without reading the full transcript.</p>
          </header>
          <div class="dashboard-doctor-section-grid">
            ${sections.map(renderDoctorSection).join("")}
          </div>
        </section>
      ` : ""}
    `;
  },
};
