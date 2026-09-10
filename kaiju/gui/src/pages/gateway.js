import {
  fetchGatewayPlatforms,
  fetchGatewaySessions,
  fetchGatewayStatus,
  startGateway,
  stopGateway,
} from "../services/gateway-client.js";

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function platformTone(platform) {
  const state = String(platform.runtime_state || "").toLowerCase();
  if (state === "connected" || state === "running" || state === "ready") return "is-enabled";
  if (state === "fatal" || state === "error" || state === "startup_failed") return "is-disabled";
  return "is-inactive";
}

function formatDate(value) {
  if (!value) return "—";
  try {
    const numeric = Number(value);
    const date = Number.isFinite(numeric) ? new Date(numeric * 1000) : new Date(value);
    return date.toLocaleString();
  } catch {
    return "—";
  }
}

function openPlatformsSettings() {
  const query = new URLSearchParams(window.location.search);
  query.set("settingsPanel", "platforms");
  const nextSearch = query.toString();
  const nextUrl = `${window.location.pathname}${nextSearch ? `?${nextSearch}` : ""}#/settings`;
  window.history.pushState(null, "", nextUrl);
  window.dispatchEvent(new HashChangeEvent("hashchange"));
}

export function renderGatewayPage(container, options = {}) {
  let disposed = false;
  const state = {
    status: null,
    platforms: [],
    sessions: [],
    counts: {},
    loading: true,
    busy: false,
    error: "",
    pollTimer: 0,
  };

  function clearTimers() {
    window.clearInterval(state.pollTimer);
    state.pollTimer = 0;
  }

  async function refresh() {
    if (disposed) return;
    state.loading = true;
    render();
    try {
      const [status, platforms, sessions] = await Promise.all([
        fetchGatewayStatus(),
        fetchGatewayPlatforms(),
        fetchGatewaySessions(25),
      ]);
      if (disposed) return;
      state.status = status;
      state.platforms = platforms.platforms ?? [];
      state.counts = platforms.counts ?? {};
      state.sessions = sessions.sessions ?? [];
      state.error = "";
      state.loading = false;
      render();
    } catch (error) {
      if (disposed) return;
      state.error = error instanceof Error ? error.message : String(error);
      state.loading = false;
      render();
    }
  }

  async function performAction(action) {
    if (disposed) return;
    state.busy = true;
    state.error = "";
    render();
    try {
      if (action === "start") {
        await startGateway();
      } else {
        await stopGateway();
      }
      await refresh();
    } catch (error) {
      if (disposed) return;
      state.busy = false;
      state.error = error instanceof Error ? error.message : String(error);
      render();
      return;
    }
    if (disposed) return;
    state.busy = false;
    render();
  }

  function render() {
    if (disposed) return;
    const status = state.status ?? {};
    const running = !!status.running;
    const gatewayState = String(status.gateway_state || "stopped");

    if (state.loading) {
      container.innerHTML = `
        <div class="gateway-route-shell">
          <section class="gateway-route-hero">
            <p class="panel-eyebrow">Phase 9F</p>
            <h1>Gateway Dashboard</h1>
            <p>Loading gateway runtime, configured platforms, and session activity...</p>
          </section>
        </div>
      `;
      return;
    }

    container.innerHTML = `
      <div class="gateway-route-shell">
        <header class="gateway-route-hero">
          <div>
            <p class="panel-eyebrow">Phase 9F</p>
            <h1>Gateway Dashboard</h1>
            <p>Control the Caspian gateway runtime, inspect live platform readiness, and review active messaging sessions without dropping back to CLI commands.</p>
          </div>
          <div class="gateway-hero-actions">
            <button type="button" class="${running ? "auth-secondary-button" : "auth-primary-button"}" data-role="gateway-start" ${running || state.busy ? "disabled" : ""}>Start Gateway</button>
            <button type="button" class="auth-secondary-button" data-role="gateway-stop" ${!running || state.busy ? "disabled" : ""}>Stop Gateway</button>
            <button type="button" class="auth-secondary-button" data-role="gateway-refresh">Refresh</button>
            <button type="button" class="auth-secondary-button" data-role="gateway-settings">Platform Settings</button>
            <button type="button" class="auth-secondary-button" data-role="gateway-auth">Auth</button>
            <button type="button" class="auth-secondary-button" data-role="gateway-dashboard">Dashboard</button>
            <button type="button" class="auth-primary-button" data-role="gateway-workspace" ${options.authStatus?.authenticated ? "" : "disabled"}>Workspace</button>
          </div>
        </header>

        ${state.error ? `
          <article class="provider-error-card">
            <strong>Gateway control issue</strong>
            <p>${escapeHtml(state.error)}</p>
          </article>
        ` : ""}

        <section class="settings-overview-grid">
          <article class="settings-overview-card">
            <span>Runtime State</span>
            <strong>${escapeHtml(gatewayState)}</strong>
            <p>${running ? `PID ${escapeHtml(String(status.pid || ""))}` : "Gateway is currently stopped."}</p>
          </article>
          <article class="settings-overview-card">
            <span>Connected Platforms</span>
            <strong>${escapeHtml(String(state.counts.connected ?? 0))}</strong>
            <p>${escapeHtml(String(state.counts.configured ?? 0))} configured, ${escapeHtml(String(state.counts.running ?? 0))} reporting live runtime activity.</p>
          </article>
          <article class="settings-overview-card">
            <span>Active Sessions</span>
            <strong>${escapeHtml(String(status.active_sessions ?? state.sessions.length))}</strong>
            <p>${escapeHtml(String(status.active_agents ?? 0))} active agent turn(s). Last status update: ${escapeHtml(formatDate(status.updated_at))}</p>
          </article>
        </section>

        <section class="hub-results-stage">
          <header class="settings-group-head">
            <div>
              <p class="panel-eyebrow">Platform Runtime</p>
              <h2>Platform Cards</h2>
            </div>
            <p>Cards show saved configuration readiness and live runtime health side by side.</p>
          </header>
          <div class="gateway-platform-grid">
            ${state.platforms.map((platform) => `
              <article class="gateway-platform-card ${platformTone(platform)}">
                <div class="gateway-platform-head">
                  <div>
                    <strong>${escapeHtml(platform.label || platform.id)}</strong>
                    <p>${escapeHtml(platform.description || "Gateway platform")}</p>
                  </div>
                  <div class="gateway-platform-badges">
                    <span class="hub-pill ${platform.connected ? "is-enabled" : "is-inactive"}">${escapeHtml(platform.connected ? "Connected" : platform.configured ? "Configured" : "Disconnected")}</span>
                    <span class="hub-pill ${platformTone(platform)}">${escapeHtml(String(platform.runtime_state || "stopped").replaceAll("_", " "))}</span>
                  </div>
                </div>
                <div class="gateway-platform-meta">
                  <span>${escapeHtml(platform.id)}</span>
                  <span>${platform.editable === false ? "plugin" : "builtin"}</span>
                  <span>${platform.secret_states ? `${Object.values(platform.secret_states).filter((item) => item?.set).length} secret(s) saved` : "no env info"}</span>
                </div>
                ${platform.runtime_error ? `<article class="provider-error-card"><strong>Runtime note</strong><p>${escapeHtml(platform.runtime_error)}</p></article>` : ""}
                <div class="gateway-platform-actions">
                  <button type="button" class="auth-secondary-button" data-role="gateway-settings">Edit Platform</button>
                </div>
              </article>
            `).join("")}
          </div>
        </section>

        <section class="hub-results-stage">
          <header class="settings-group-head">
            <div>
              <p class="panel-eyebrow">Sessions</p>
              <h2>Active Gateway Sessions</h2>
            </div>
            <p>Live session rows come from the same Caspian session store used by the CLI and ACP runtime.</p>
          </header>
          ${state.sessions.length ? `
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
                  ${state.sessions.map((session) => `
                    <tr>
                      <td><strong>${escapeHtml(session.title || session.session_id || "Untitled")}</strong><small>${escapeHtml(session.session_id || "")}</small></td>
                      <td>${escapeHtml(session.source || "gateway")}</td>
                      <td>${escapeHtml(session.model || "—")}</td>
                      <td>${escapeHtml(String(session.message_count ?? 0))}</td>
                      <td>${escapeHtml(formatDate(session.last_active))}</td>
                      <td>${escapeHtml(session.preview || "No user preview yet.")}</td>
                    </tr>
                  `).join("")}
                </tbody>
              </table>
            </div>
          ` : `
            <article class="hub-empty-card">
              <strong>No active sessions</strong>
              <p>Once the gateway receives inbound work, current sessions and their metadata will show up here.</p>
            </article>
          `}
        </section>
      </div>
    `;

    container.querySelector("[data-role='gateway-start']")?.addEventListener("click", () => performAction("start"));
    container.querySelector("[data-role='gateway-stop']")?.addEventListener("click", () => performAction("stop"));
    container.querySelector("[data-role='gateway-refresh']")?.addEventListener("click", () => refresh());
    container.querySelectorAll("[data-role='gateway-settings']").forEach((button) => {
      button.addEventListener("click", () => openPlatformsSettings());
    });
    container.querySelector("[data-role='gateway-auth']")?.addEventListener("click", () => options.onAuth?.());
    container.querySelector("[data-role='gateway-dashboard']")?.addEventListener("click", () => options.onDashboard?.());
    container.querySelector("[data-role='gateway-workspace']")?.addEventListener("click", () => options.onWorkspace?.());
  }

  refresh();
  state.pollTimer = window.setInterval(() => {
    refresh();
  }, 5000);

  return {
    destroy() {
      disposed = true;
      clearTimers();
    },
  };
}
