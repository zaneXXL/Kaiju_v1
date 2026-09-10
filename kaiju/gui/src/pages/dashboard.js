import {
  createAgentCronJob,
  deleteAgentCronJob,
  fetchAgentDoctor,
  fetchAgentLogs,
  fetchAgentSessions,
  fetchAgentStatus,
  fetchAgentUsage,
  listAgentCronJobs,
  toggleAgentCronJob,
  triggerAgentCronJob,
} from "../services/agent-client.js";
import { doctorPanel } from "../panels/settings/doctor.js";
import { logsPanel } from "../panels/settings/logs.js";
import { cronPanel } from "../panels/settings/cron.js";
import { escapeHtml } from "../panels/settings/shared.js";

function formatNumber(value) {
  const numeric = Number(value ?? 0);
  return Number.isFinite(numeric) ? numeric.toLocaleString() : "0";
}

function formatCurrency(value) {
  const numeric = Number(value ?? 0);
  if (!Number.isFinite(numeric)) return "n/a";
  return `$${numeric.toFixed(2)}`;
}

function formatTimestamp(value) {
  if (!value) return "—";
  try {
    const numeric = Number(value);
    const date = Number.isFinite(numeric) ? new Date(numeric * 1000) : new Date(value);
    return date.toLocaleString();
  } catch {
    return String(value);
  }
}

function renderSessionRows(sessions) {
  if (!sessions.length) {
    return `
      <article class="hub-empty-card">
        <strong>No sessions yet</strong>
        <p>Once the agent starts working, recent sessions and their metadata will appear here.</p>
      </article>
    `;
  }

  return `
    <div class="gateway-session-table-wrap">
      <table class="gateway-session-table">
        <thead>
          <tr>
            <th>Session</th>
            <th>Source</th>
            <th>Model</th>
            <th>Messages</th>
            <th>Last Active</th>
            <th>Preview</th>
          </tr>
        </thead>
        <tbody>
          ${sessions.map((session) => `
            <tr>
              <td>
                <strong>${escapeHtml(session.title || session.id || session.session_id || "Untitled")}</strong>
                <small>${escapeHtml(session.id || session.session_id || "")}</small>
              </td>
              <td>${escapeHtml(session.source || "unknown")}</td>
              <td>${escapeHtml(session.model || "—")}</td>
              <td>${escapeHtml(String(session.message_count ?? 0))}</td>
              <td>${escapeHtml(formatTimestamp(session.last_active || session.started_at))}</td>
              <td>${escapeHtml(session.preview || "No preview yet.")}</td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;
}

function renderUsageWindows(accountUsage) {
  const windows = accountUsage?.windows ?? [];
  if (!accountUsage?.available || !windows.length) {
    return `
      <article class="hub-empty-card">
        <strong>Account usage unavailable</strong>
        <p>Per-provider quota data is only shown when the active provider exposes it.</p>
      </article>
    `;
  }

  return `
    <div class="dashboard-usage-grid">
      ${windows.map((window) => `
        <article class="settings-overview-card">
          <span>${escapeHtml(window.label || "Window")}</span>
          <strong>${window.used_percent === null || window.used_percent === undefined ? "n/a" : `${escapeHtml(String(Math.round(window.used_percent)))}% used`}</strong>
          <p>${escapeHtml(window.detail || (window.reset_at ? `Resets ${formatTimestamp(window.reset_at)}` : "No reset data"))}</p>
        </article>
      `).join("")}
    </div>
  `;
}

export function renderDashboardPage(container, options = {}) {
  let disposed = false;
  const state = {
    authStatus: options.authStatus ?? null,
    loading: true,
    error: "",
    status: null,
    sessions: [],
    usage: null,
    doctor: {
      running: false,
      loaded: false,
      result: null,
      error: "",
      fix: false,
    },
    logs: {
      loading: false,
      error: "",
      entries: [],
      level_counts: {},
      available_logs: {},
      log_name: "agent",
      log_file: "",
      count: 0,
      filters: {
        log: "agent",
        level: "",
        session: "",
        since: "",
        component: "",
        limit: 50,
      },
    },
    cron: {
      loading: false,
      error: "",
      jobs: [],
      counts: {},
      draft: {
        schedule: "every 1d",
        name: "",
        prompt: "",
        deliver: "local",
        repeat: "",
        script: "",
        workdir: "",
        no_agent: false,
      },
      showAll: true,
    },
    pollTimer: 0,
    refreshToken: 0,
  };

  function clearTimers() {
    window.clearInterval(state.pollTimer);
    state.pollTimer = 0;
  }

  function syncLogsFilters(payload) {
    state.logs = {
      ...state.logs,
      ...payload,
      filters: {
        ...state.logs.filters,
        log: payload?.log_name || state.logs.filters.log || "agent",
        level: payload?.filters?.level ?? state.logs.filters.level ?? "",
        session: payload?.filters?.session ?? state.logs.filters.session ?? "",
        since: payload?.filters?.since ?? state.logs.filters.since ?? "",
        component: payload?.filters?.component ?? state.logs.filters.component ?? "",
        limit: payload?.filters?.limit ?? state.logs.filters.limit ?? 50,
      },
    };
  }

  function syncCronPayload(payload) {
    state.cron = {
      ...state.cron,
      ...payload,
      jobs: payload?.jobs ?? state.cron.jobs,
      counts: payload?.counts ?? state.cron.counts,
      error: "",
      loading: false,
    };
  }

  async function refreshOverview({ runDoctor = false } = {}) {
    if (disposed) return;
    const token = ++state.refreshToken;
    state.loading = true;
    if (!state.status) {
      render();
    }
    try {
      const [status, usage, sessions, logs, cron] = await Promise.all([
        fetchAgentStatus().catch((error) => ({ ok: false, error: error instanceof Error ? error.message : String(error) })),
        fetchAgentUsage(30).catch((error) => ({ ok: false, error: error instanceof Error ? error.message : String(error) })),
        fetchAgentSessions(12).catch((error) => ({ ok: false, error: error instanceof Error ? error.message : String(error) })),
        fetchAgentLogs(state.logs.filters).catch((error) => ({
          ok: false,
          error: error instanceof Error ? error.message : String(error),
          entries: [],
          level_counts: {},
          available_logs: state.logs.available_logs,
          filters: state.logs.filters,
        })),
        listAgentCronJobs(state.cron.showAll).catch((error) => ({
          ok: false,
          error: error instanceof Error ? error.message : String(error),
          jobs: [],
          counts: {},
        })),
      ]);
      if (disposed || token !== state.refreshToken) return;
      if (status?.ok === false) {
        state.error = status.error || "Unable to load agent status.";
      } else {
        state.status = status;
      }
      state.usage = usage?.ok === false ? state.usage : usage;
      state.sessions = sessions?.sessions ?? state.sessions;
      if (logs?.ok === false) {
        state.logs = {
          ...state.logs,
          error: logs.error || "Unable to load logs.",
          loading: false,
        };
      } else {
        syncLogsFilters(logs);
      }
      if (cron?.ok === false) {
        state.cron = {
          ...state.cron,
          error: cron.error || "Unable to load cron jobs.",
          loading: false,
        };
      } else {
        syncCronPayload(cron);
      }
      if (!state.error) {
        state.error = "";
      }
      state.loading = false;
      render();
      if (runDoctor || !state.doctor.loaded) {
        await runDoctorCheck(false);
      }
    } catch (error) {
      if (disposed || token !== state.refreshToken) return;
      state.error = error instanceof Error ? error.message : String(error);
      state.loading = false;
      render();
    }
  }

  async function runDoctorCheck(fix = false) {
    if (disposed) return;
    state.doctor = { ...state.doctor, running: true, error: "", fix: !!fix };
    render();
    try {
      const payload = await fetchAgentDoctor(fix);
      if (disposed) return;
      state.doctor = {
        running: false,
        loaded: true,
        result: payload,
        error: "",
        fix: !!fix,
      };
      render();
    } catch (error) {
      if (disposed) return;
      state.doctor = {
        ...state.doctor,
        running: false,
        loaded: true,
        error: error instanceof Error ? error.message : String(error),
      };
      render();
    }
  }

  async function refreshLogs() {
    if (disposed) return;
    state.logs = { ...state.logs, loading: true, error: "" };
    render();
    try {
      const payload = await fetchAgentLogs(state.logs.filters);
      if (disposed) return;
      syncLogsFilters(payload);
      state.logs.loading = false;
      render();
    } catch (error) {
      if (disposed) return;
      state.logs = {
        ...state.logs,
        loading: false,
        error: error instanceof Error ? error.message : String(error),
      };
      render();
    }
  }

  async function refreshCron() {
    if (disposed) return;
    state.cron = { ...state.cron, loading: true, error: "" };
    render();
    try {
      const payload = await listAgentCronJobs(state.cron.showAll);
      if (disposed) return;
      syncCronPayload(payload);
      render();
    } catch (error) {
      if (disposed) return;
      state.cron = {
        ...state.cron,
        loading: false,
        error: error instanceof Error ? error.message : String(error),
      };
      render();
    }
  }

  function updateLogFilter(key, value) {
    state.logs.filters = {
      ...state.logs.filters,
      [key]: value,
    };
  }

  function updateCronDraft(key, value) {
    state.cron.draft = {
      ...state.cron.draft,
      [key]: value,
    };
  }

  async function createCronJob() {
    if (disposed) return;
    const draft = state.cron.draft ?? {};
    const repeatText = String(draft.repeat ?? "").trim();
    const repeat = repeatText ? Number.parseInt(repeatText, 10) : undefined;
    const payload = {
      schedule: String(draft.schedule || "").trim(),
      name: String(draft.name || "").trim(),
      prompt: String(draft.prompt || "").trim(),
      deliver: String(draft.deliver || "local").trim(),
      repeat: Number.isFinite(repeat) ? repeat : undefined,
      script: String(draft.script || "").trim(),
      workdir: String(draft.workdir || "").trim(),
      no_agent: !!draft.no_agent,
    };
    state.cron = { ...state.cron, loading: true, error: "" };
    render();
    try {
      const payloadResponse = await createAgentCronJob(payload);
      if (disposed) return;
      syncCronPayload(payloadResponse);
      state.cron.draft = {
        ...state.cron.draft,
        name: "",
        prompt: "",
        script: "",
        repeat: "",
        no_agent: false,
      };
      render();
    } catch (error) {
      if (disposed) return;
      state.cron = {
        ...state.cron,
        loading: false,
        error: error instanceof Error ? error.message : String(error),
      };
      render();
    }
  }

  async function actOnCronJob(action, jobId) {
    if (disposed) return;
    state.cron = { ...state.cron, loading: true, error: "" };
    render();
    try {
      let payload;
      if (action === "trigger") {
        payload = await triggerAgentCronJob(jobId);
      } else if (action === "delete") {
        payload = await deleteAgentCronJob(jobId);
      } else {
        payload = await toggleAgentCronJob(jobId, action === "resume");
      }
      if (disposed) return;
      syncCronPayload(payload);
      render();
    } catch (error) {
      if (disposed) return;
      state.cron = {
        ...state.cron,
        loading: false,
        error: error instanceof Error ? error.message : String(error),
      };
      render();
    }
  }

  function render() {
    if (disposed) return;
    const authStatus = options.authStatus ?? state.authStatus ?? { authenticated: false };
    const providerName = state.status?.auth?.active_provider_name || state.status?.model?.provider_name || authStatus.active_provider_name || authStatus.active_provider || "No provider";
    const agentState = state.status?.agent_state || (state.status?.running ? "running" : "stopped");
    const sessions = state.sessions ?? [];
    const usageTotals = state.usage?.totals ?? {};
    const accountUsage = state.usage?.account_usage ?? state.status?.usage?.account_usage ?? null;

    if (state.loading && !state.status) {
      container.innerHTML = `
        <div class="dashboard-route-shell">
          <section class="dashboard-route-hero">
            <div>
              <p class="panel-eyebrow">Production</p>
              <h1>Agent Dashboard</h1>
              <p>Loading agent status, usage, logs, and scheduled jobs...</p>
            </div>
          </section>
        </div>
      `;
      return;
    }

    if (state.error && !state.status) {
      container.innerHTML = `
        <div class="route-placeholder-shell">
          <div class="route-placeholder-card">
            <p class="panel-eyebrow">Production</p>
            <h1>Dashboard Unavailable</h1>
            <p>${escapeHtml(state.error)}</p>
            <div class="route-placeholder-actions">
              <button type="button" class="auth-secondary-button" data-role="dashboard-refresh">Retry</button>
              <button type="button" class="auth-secondary-button" data-role="dashboard-go-auth">Auth</button>
            </div>
          </div>
        </div>
      `;
      container.querySelector("[data-role='dashboard-refresh']")?.addEventListener("click", () => refreshOverview({ runDoctor: true }));
      container.querySelector("[data-role='dashboard-go-auth']")?.addEventListener("click", () => options.onAuth?.());
      return;
    }

    const accountWindows = accountUsage?.windows ?? [];

    container.innerHTML = `
      <div class="dashboard-route-shell">
        <header class="dashboard-route-hero">
          <div>
            <p class="panel-eyebrow">Production</p>
            <h1>Agent Dashboard</h1>
            <p>Monitor runtime health, review usage, inspect logs, and manage cron jobs without falling back to CLI commands.</p>
          </div>
          <div class="dashboard-hero-actions">
            <button type="button" class="auth-primary-button" data-role="dashboard-refresh">Refresh</button>
            <button type="button" class="auth-secondary-button" data-role="dashboard-go-workspace" ${authStatus?.authenticated ? "" : "disabled"}>Workspace</button>
            <button type="button" class="auth-secondary-button" data-role="dashboard-go-settings">Settings</button>
            <button type="button" class="auth-secondary-button" data-role="dashboard-go-gateway">Gateway</button>
            <button type="button" class="auth-secondary-button" data-role="dashboard-go-auth">Auth</button>
          </div>
        </header>

        ${state.error ? `
          <article class="provider-error-card">
            <strong>Dashboard issue</strong>
            <p>${escapeHtml(state.error)}</p>
          </article>
        ` : ""}

        <section class="settings-overview-grid">
          <article class="settings-overview-card">
            <span>Agent State</span>
            <strong>${escapeHtml(String(agentState || "stopped"))}</strong>
            <p>${state.status?.running ? `PID ${escapeHtml(String(state.status.pid || ""))}` : "Runtime is currently stopped."}</p>
          </article>
          <article class="settings-overview-card">
            <span>Model</span>
            <strong>${escapeHtml(state.status?.model?.default || "Not set")}</strong>
            <p>${escapeHtml(`${state.status?.model?.provider_name || providerName}${state.status?.model?.provider ? ` · ${state.status.model.provider}` : ""}`)}</p>
          </article>
          <article class="settings-overview-card">
            <span>Sessions</span>
            <strong>${escapeHtml(String(state.status?.sessions?.total ?? sessions.length ?? 0))}</strong>
            <p>${escapeHtml(`${state.status?.sessions?.active ?? 0} active · ${sessions.length} recent`)}</p>
          </article>
          <article class="settings-overview-card">
            <span>Usage</span>
            <strong>${escapeHtml(formatCurrency(usageTotals.total_estimated_cost ?? 0))}</strong>
            <p>${escapeHtml(`${formatNumber(usageTotals.total_input ?? 0)} input · ${formatNumber(usageTotals.total_output ?? 0)} output tokens`)}</p>
          </article>
        </section>

        <section class="settings-overview-grid panel-dashboard-grid">
          <article class="settings-overview-card">
            <span>Memory</span>
            <strong>${escapeHtml(state.status?.memory?.available ? "Online" : "Workspace linked")}</strong>
            <p>Memory store, recall, and list commands report live from the workspace sectors tab.</p>
          </article>
          <article class="settings-overview-card">
            <span>Checkpoints</span>
            <strong>Versioned</strong>
            <p>Design checkpoint save, list, and restore controls are wired to the orchestrator bridge.</p>
          </article>
          <article class="settings-overview-card">
            <span>Tasks</span>
            <strong>${escapeHtml(state.status?.tasks?.available ? "Online" : "Workspace linked")}</strong>
            <p>The task tracker syncs add, list, and complete actions over the WebSocket loop.</p>
          </article>
          <article class="settings-overview-card">
            <span>Voice</span>
            <strong>${escapeHtml(state.status?.voice?.available ? "Online" : "Workspace linked")}</strong>
            <p>Transcription and TTS controls are available from the voice panel.</p>
          </article>
        </section>

        ${accountWindows.length ? `
          <section class="dashboard-subsection">
            <header class="settings-group-head">
              <div>
                <p class="panel-eyebrow">Account Usage</p>
                <h2>Provider Quotas</h2>
              </div>
              <p>${escapeHtml(accountUsage?.provider ? `${accountUsage.provider} · ${accountUsage.source || "usage_api"}` : "Provider quota snapshot")}</p>
            </header>
            ${renderUsageWindows(accountUsage)}
          </section>
        ` : ""}

        <section class="dashboard-subsection">
          <header class="settings-group-head">
            <div>
              <p class="panel-eyebrow">Sessions</p>
              <h2>Recent Sessions</h2>
            </div>
            <p>These are the most recent sessions pulled from the Caspian state database.</p>
          </header>
          ${renderSessionRows(sessions)}
        </section>

        <section class="settings-overview-grid">
          <article class="settings-overview-card">
            <span>Total Estimate</span>
            <strong>${escapeHtml(formatCurrency(usageTotals.total_estimated_cost ?? 0))}</strong>
            <p>Estimated cost across the selected window.</p>
          </article>
          <article class="settings-overview-card">
            <span>Actual Cost</span>
            <strong>${escapeHtml(formatCurrency(usageTotals.total_actual_cost ?? 0))}</strong>
            <p>Observed cost when the provider exposes it.</p>
          </article>
          <article class="settings-overview-card">
            <span>API Calls</span>
            <strong>${escapeHtml(formatNumber(usageTotals.total_api_calls ?? 0))}</strong>
            <p>Aggregate agent requests in the current window.</p>
          </article>
        </section>

        <section class="dashboard-subsection">
          ${doctorPanel.render({ doctorState: state.doctor })}
        </section>

        <section class="dashboard-subsection">
          ${logsPanel.render({ logsState: state.logs })}
        </section>

        <section class="dashboard-subsection">
          ${cronPanel.render({ cronState: state.cron })}
        </section>
      </div>
    `;

    container.querySelector("[data-role='dashboard-refresh']")?.addEventListener("click", () => refreshOverview());
    container.querySelector("[data-role='dashboard-go-workspace']")?.addEventListener("click", () => options.onWorkspace?.());
    container.querySelector("[data-role='dashboard-go-settings']")?.addEventListener("click", () => options.onSettings?.());
    container.querySelector("[data-role='dashboard-go-gateway']")?.addEventListener("click", () => options.onGateway?.());
    container.querySelector("[data-role='dashboard-go-auth']")?.addEventListener("click", () => options.onAuth?.());

    container.querySelectorAll("[data-role='doctor-run']").forEach((button) => {
      button.addEventListener("click", () => {
        runDoctorCheck(button.dataset.doctorFix === "true");
      });
    });

    container.querySelectorAll("[data-role='logs-filter']").forEach((field) => {
      field.addEventListener("change", (event) => {
        const key = event.currentTarget.dataset.filterKey;
        updateLogFilter(key, event.currentTarget.type === "checkbox" ? !!event.currentTarget.checked : event.currentTarget.value);
      });
      field.addEventListener("input", (event) => {
        const key = event.currentTarget.dataset.filterKey;
        if (event.currentTarget.type === "checkbox") return;
        updateLogFilter(key, event.currentTarget.value);
      });
    });
    container.querySelector("[data-role='logs-refresh']")?.addEventListener("click", () => refreshLogs());
    container.querySelector("[data-role='logs-reset']")?.addEventListener("click", () => {
      state.logs.filters = {
        log: "agent",
        level: "",
        session: "",
        since: "",
        component: "",
        limit: 50,
      };
      refreshLogs();
    });

    container.querySelectorAll("[data-role='cron-draft']").forEach((field) => {
      const key = field.dataset.draftKey;
      const value = field.type === "checkbox" ? !!field.checked : field.value;
      field.addEventListener("change", (event) => {
        updateCronDraft(key, event.currentTarget.type === "checkbox" ? !!event.currentTarget.checked : event.currentTarget.value);
      });
      field.addEventListener("input", (event) => {
        if (event.currentTarget.type === "checkbox") return;
        updateCronDraft(key, event.currentTarget.value);
      });
      if (field.type === "checkbox") {
        field.addEventListener("change", (event) => {
          updateCronDraft(key, !!event.currentTarget.checked);
        });
      }
    });
    container.querySelector("[data-role='cron-create']")?.addEventListener("click", () => createCronJob());
    container.querySelector("[data-role='cron-refresh']")?.addEventListener("click", () => refreshCron());
    container.querySelectorAll("[data-role='cron-job-action']").forEach((button) => {
      button.addEventListener("click", () => {
        const action = button.dataset.action;
        const jobId = button.dataset.jobId;
        if (!action || !jobId) return;
        actOnCronJob(action, jobId);
      });
    });
  }

  refreshOverview({ runDoctor: true });
  state.pollTimer = window.setInterval(() => {
    refreshOverview({ runDoctor: false });
  }, 8000);

  return {
    destroy() {
      disposed = true;
      clearTimers();
    },
  };
}
