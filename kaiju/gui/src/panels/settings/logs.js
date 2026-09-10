import { escapeHtml } from "./shared.js";

function logTone(level) {
  const normalized = String(level || "").toUpperCase();
  if (normalized === "ERROR" || normalized === "CRITICAL") return "is-error";
  if (normalized === "WARNING") return "is-warning";
  if (normalized === "DEBUG") return "is-debug";
  return "is-info";
}

function renderLogEntry(entry) {
  return `
    <article class="dashboard-log-entry ${logTone(entry.level)}">
      <div class="dashboard-log-meta">
        <strong>${escapeHtml(entry.timestamp || "No timestamp")}</strong>
        <span>${escapeHtml(entry.level || "INFO")}</span>
        <span>${escapeHtml(entry.logger || "log")}</span>
      </div>
      <pre>${escapeHtml(entry.message || entry.raw || "")}</pre>
    </article>
  `;
}

export const logsPanel = {
  id: "logs",
  title: "Logs",
  summary: "Filter and tail agent, error, or gateway logs from the browser.",
  sectionKeys: ["agent-logs"],
  render({ logsState = {} }) {
    const filters = logsState.filters ?? {};
    const entries = logsState.entries ?? [];
    const availableLogs = logsState.available_logs ?? { agent: "agent", errors: "errors", gateway: "gateway" };
    const levelCounts = logsState.level_counts ?? {};

    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Phase 9G</p>
        <h2>Log Viewer</h2>
        <p>Replace <code>caspian logs</code> with a browser view that can tail agent, gateway, and error logs with filters.</p>
      </section>

      ${logsState.error ? `
        <article class="provider-error-card">
          <strong>Log viewer issue</strong>
          <p>${escapeHtml(logsState.error)}</p>
        </article>
      ` : ""}

      <section class="settings-overview-grid">
        <article class="settings-overview-card">
          <span>Entries</span>
          <strong>${escapeHtml(String(logsState.count ?? entries.length ?? 0))}</strong>
          <p>${escapeHtml(`File: ${logsState.log_name || "agent"}`)}</p>
        </article>
        <article class="settings-overview-card">
          <span>Level Filter</span>
          <strong>${escapeHtml(filters.level || "ALL")}</strong>
          <p>${escapeHtml(filters.session ? `Session: ${filters.session}` : "Showing all sessions")}</p>
        </article>
        <article class="settings-overview-card">
          <span>File</span>
          <strong>${escapeHtml(logsState.log_file || "~/.caspian/logs/agent.log")}</strong>
          <p>${escapeHtml(Object.keys(availableLogs).length ? `Available: ${Object.keys(availableLogs).join(", ")}` : "No log metadata available")}</p>
        </article>
      </section>

      <section class="dashboard-panel-shell">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Filters</p>
            <h2>Tail Controls</h2>
          </div>
          <p>Change the file or filters, then refresh to fetch the latest matching lines.</p>
        </header>

        <div class="dashboard-log-filter-grid">
          <label class="settings-field">
            <span class="settings-field-label">Log File</span>
            <select data-role="logs-filter" data-filter-key="log">
              ${Object.entries(availableLogs).map(([key, label]) => `
                <option value="${escapeHtml(key)}" ${String(logsState.log_name || "agent") === key ? "selected" : ""}>${escapeHtml(label)}</option>
              `).join("")}
            </select>
          </label>
          <label class="settings-field">
            <span class="settings-field-label">Level</span>
            <select data-role="logs-filter" data-filter-key="level">
              ${["", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"].map((level) => `
                <option value="${escapeHtml(level)}" ${String(filters.level || "") === level ? "selected" : ""}>${escapeHtml(level || "All")}</option>
              `).join("")}
            </select>
          </label>
          <label class="settings-field">
            <span class="settings-field-label">Session</span>
            <input type="text" value="${escapeHtml(filters.session || "")}" placeholder="Session substring" data-role="logs-filter" data-filter-key="session" />
          </label>
          <label class="settings-field">
            <span class="settings-field-label">Component</span>
            <input type="text" value="${escapeHtml(filters.component || "")}" placeholder="gateway, tools, terminal..." data-role="logs-filter" data-filter-key="component" />
          </label>
          <label class="settings-field">
            <span class="settings-field-label">Since</span>
            <input type="text" value="${escapeHtml(filters.since || "")}" placeholder="30m, 1h, 2d" data-role="logs-filter" data-filter-key="since" />
          </label>
          <label class="settings-field">
            <span class="settings-field-label">Limit</span>
            <input type="number" min="1" max="500" value="${escapeHtml(String(filters.limit ?? 50))}" data-role="logs-filter" data-filter-key="limit" />
          </label>
        </div>

        <div class="dashboard-panel-actions">
          <button type="button" class="auth-primary-button" data-role="logs-refresh">Refresh Logs</button>
          <button type="button" class="auth-secondary-button" data-role="logs-reset">Reset Filters</button>
        </div>
      </section>

      <section class="dashboard-subsection">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Counts</p>
            <h2>Level Breakdown</h2>
          </div>
          <p>These counts are computed from the filtered result set.</p>
        </header>
        <section class="settings-overview-grid">
          <article class="settings-overview-card">
            <span>Info</span>
            <strong>${escapeHtml(String(levelCounts.INFO ?? 0))}</strong>
            <p>Informational messages</p>
          </article>
          <article class="settings-overview-card">
            <span>Warnings</span>
            <strong>${escapeHtml(String(levelCounts.WARNING ?? 0))}</strong>
            <p>Needs attention</p>
          </article>
          <article class="settings-overview-card">
            <span>Errors</span>
            <strong>${escapeHtml(String((levelCounts.ERROR ?? 0) + (levelCounts.CRITICAL ?? 0)))}</strong>
            <p>Failures and critical events</p>
          </article>
        </section>
      </section>

      <section class="dashboard-subsection">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Entries</p>
            <h2>Log Stream</h2>
          </div>
          <p>${entries.length ? `${entries.length} matching line(s)` : "No matching log lines found for the current filter set."}</p>
        </header>
        ${entries.length ? `
          <div class="dashboard-log-list">
            ${entries.map(renderLogEntry).join("")}
          </div>
        ` : `
          <article class="hub-empty-card">
            <strong>No log entries</strong>
            <p>Try loosening the filters or switching to another log file.</p>
          </article>
        `}
      </section>
    `;
  },
};
