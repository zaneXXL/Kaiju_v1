import { escapeHtml } from "./shared.js";

function cronTone(job) {
  const state = String(job.state || "").toLowerCase();
  if (state === "paused") return "is-warning";
  if (state === "completed") return "is-info";
  if (job.enabled === false) return "is-disabled";
  return "is-enabled";
}

function cronStateLabel(job) {
  const state = String(job.state || "").toLowerCase();
  if (state === "paused") return "Paused";
  if (state === "completed") return "Completed";
  if (job.enabled === false) return "Disabled";
  return "Active";
}

function renderJobRow(job) {
  const isPaused = String(job.state || "").toLowerCase() === "paused";
  return `
    <tr class="${cronTone(job)}">
      <td>
        <strong>${escapeHtml(job.name || job.id || "Untitled job")}</strong>
        <small>${escapeHtml(job.id || "")}</small>
      </td>
      <td>${escapeHtml(job.schedule_display || job.schedule?.display || job.schedule?.expr || job.schedule?.run_at || "")}</td>
      <td>${escapeHtml(job.next_run_at || "—")}</td>
      <td>${escapeHtml(cronStateLabel(job))}</td>
      <td>${escapeHtml(job.deliver || "local")}</td>
      <td>
        <div class="dashboard-cron-actions">
          <button type="button" class="auth-secondary-button" data-role="cron-job-action" data-action="trigger" data-job-id="${escapeHtml(job.id)}">Trigger</button>
          <button type="button" class="auth-secondary-button" data-role="cron-job-action" data-action="${isPaused ? "resume" : "pause"}" data-job-id="${escapeHtml(job.id)}">${isPaused ? "Resume" : "Pause"}</button>
          <button type="button" class="auth-secondary-button" data-role="cron-job-action" data-action="delete" data-job-id="${escapeHtml(job.id)}">Delete</button>
        </div>
      </td>
    </tr>
  `;
}

export const cronPanel = {
  id: "cron",
  title: "Cron",
  summary: "Create and manage scheduled jobs directly from the dashboard.",
  sectionKeys: ["agent-cron"],
  render({ cronState = {} }) {
    const jobs = cronState.jobs ?? [];
    const counts = cronState.counts ?? {};
    const draft = cronState.draft ?? {};
    const activeJobs = Math.max(0, Number(counts.total ?? jobs.length ?? 0) - Number(counts.disabled ?? 0));

    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Phase 9G</p>
        <h2>Cron Manager</h2>
        <p>Replace <code>caspian cron</code> with a browser UI for listing, creating, triggering, pausing, resuming, and deleting scheduled jobs.</p>
      </section>

      ${cronState.error ? `
        <article class="provider-error-card">
          <strong>Cron issue</strong>
          <p>${escapeHtml(cronState.error)}</p>
        </article>
      ` : ""}

      <section class="settings-overview-grid">
        <article class="settings-overview-card">
          <span>Total Jobs</span>
          <strong>${escapeHtml(String(counts.total ?? jobs.length ?? 0))}</strong>
          <p>${escapeHtml(`${counts.active ?? 0} active · ${counts.paused ?? 0} paused`)}</p>
        </article>
        <article class="settings-overview-card">
          <span>Enabled</span>
          <strong>${escapeHtml(counts.disabled ? `${activeJobs} active` : "All on")}</strong>
          <p>Jobs are pulled from ~/.caspian/cron/jobs.json</p>
        </article>
        <article class="settings-overview-card">
          <span>Due Jobs</span>
          <strong>${escapeHtml(String(counts.due ?? 0))}</strong>
          <p>${escapeHtml(jobs.length ? "Use Trigger to run a job immediately." : "No cron jobs have been created yet.")}</p>
        </article>
      </section>

      <section class="dashboard-panel-shell">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Create</p>
            <h2>New Cron Job</h2>
          </div>
          <p>Set a schedule, prompt, and optional script details before saving the job to Caspian.</p>
        </header>

        <div class="dashboard-cron-form-grid">
          <label class="settings-field">
            <span class="settings-field-label">Schedule</span>
            <input type="text" value="${escapeHtml(draft.schedule || "every 1d")}" data-role="cron-draft" data-draft-key="schedule" placeholder="every 1d / 30m / 0 9 * * *" />
          </label>
          <label class="settings-field">
            <span class="settings-field-label">Name</span>
            <input type="text" value="${escapeHtml(draft.name || "")}" data-role="cron-draft" data-draft-key="name" placeholder="Friendly name" />
          </label>
          <label class="settings-field settings-field--span-2">
            <span class="settings-field-label">Prompt</span>
            <textarea rows="3" data-role="cron-draft" data-draft-key="prompt" placeholder="What should the cron job do?">${escapeHtml(draft.prompt || "")}</textarea>
          </label>
          <label class="settings-field">
            <span class="settings-field-label">Deliver</span>
            <select data-role="cron-draft" data-draft-key="deliver">
              ${["local", "origin", "telegram", "discord"].map((value) => `
                <option value="${escapeHtml(value)}" ${String(draft.deliver || "local") === value ? "selected" : ""}>${escapeHtml(value)}</option>
              `).join("")}
            </select>
          </label>
          <label class="settings-field">
            <span class="settings-field-label">Repeat</span>
            <input type="number" min="1" step="1" value="${escapeHtml(String(draft.repeat || ""))}" data-role="cron-draft" data-draft-key="repeat" placeholder="Optional count" />
          </label>
          <label class="settings-field">
            <span class="settings-field-label">Script</span>
            <input type="text" value="${escapeHtml(draft.script || "")}" data-role="cron-draft" data-draft-key="script" placeholder="Optional script path" />
          </label>
          <label class="settings-field">
            <span class="settings-field-label">Workdir</span>
            <input type="text" value="${escapeHtml(draft.workdir || "")}" data-role="cron-draft" data-draft-key="workdir" placeholder="Absolute directory path" />
          </label>
          <label class="settings-toggle-field">
            <span class="settings-toggle-copy">
              <strong>No agent</strong>
              <p class="settings-field-hint">Run the script directly and deliver stdout without agent mediation.</p>
            </span>
            <span class="settings-toggle-control">
              <input type="checkbox" data-role="cron-draft" data-draft-key="no_agent" ${draft.no_agent ? "checked" : ""} />
              <span>${draft.no_agent ? "On" : "Off"}</span>
            </span>
          </label>
        </div>

        <div class="dashboard-panel-actions">
          <button type="button" class="auth-primary-button" data-role="cron-create">Create Cron Job</button>
          <button type="button" class="auth-secondary-button" data-role="cron-refresh">Refresh Jobs</button>
        </div>
      </section>

      <section class="dashboard-subsection">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Jobs</p>
            <h2>Scheduled Jobs</h2>
          </div>
          <p>${jobs.length ? `${jobs.length} job(s) in the schedule store.` : "No scheduled jobs yet."}</p>
        </header>
        ${jobs.length ? `
          <div class="dashboard-cron-table-wrap">
            <table class="dashboard-cron-table">
              <thead>
                <tr>
                  <th>Job</th>
                  <th>Schedule</th>
                  <th>Next Run</th>
                  <th>Status</th>
                  <th>Deliver</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                ${jobs.map(renderJobRow).join("")}
              </tbody>
            </table>
          </div>
        ` : `
          <article class="hub-empty-card">
            <strong>No cron jobs yet</strong>
            <p>Create your first scheduled job above to start automating agent work.</p>
          </article>
        `}
      </section>
    `;
  },
};
