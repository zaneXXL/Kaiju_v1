import { escapeHtml } from "./shared.js";

const PLATFORM_TITLES = {
  telegram: "Telegram",
  discord: "Discord",
  slack: "Slack",
  api_server: "API Server",
  webhook: "Webhook",
};

function runtimeClass(platform) {
  const state = String(platform.runtime_state || "").toLowerCase();
  if (state === "connected" || state === "running" || state === "ready") return "is-enabled";
  if (state === "fatal" || state === "error" || state === "startup_failed") return "is-disabled";
  return "is-inactive";
}

function runtimeLabel(platform) {
  const state = String(platform.runtime_state || "").trim();
  if (!state) return "Stopped";
  return state.replaceAll("_", " ");
}

function configuredLabel(platform) {
  if (platform.connected) return "Connected";
  if (platform.configured) return "Configured";
  return "Disconnected";
}

function renderSecretFields(platform, draft) {
  const states = platform.secret_states ?? {};
  const keys = Object.keys(states);
  if (!keys.length) return "";
  return keys
    .map((envKey) => {
      const state = states[envKey] ?? {};
      return `
        <label class="settings-field">
          <span class="settings-field-label">${escapeHtml(envKey)}</span>
          <p class="settings-field-hint">${state.set ? "Secret already saved. Enter a new value only if you want to replace it." : "Secret not configured yet."}</p>
          <input
            type="password"
            autocomplete="off"
            value="${escapeHtml(draft?.secrets?.[envKey] || "")}"
            placeholder="${state.set ? "Saved value on disk" : "Paste credential"}"
            data-role="gateway-secret"
            data-platform-id="${escapeHtml(platform.id)}"
            data-env-key="${escapeHtml(envKey)}"
          />
        </label>
      `;
    })
    .join("");
}

function renderChatPlatform(platform, draft) {
  const section = draft?.section ?? {};
  const textValues = draft?.textValues ?? {};
  const showReplyMode = platform.id === "telegram" || platform.id === "discord" || platform.id === "slack";

  return `
    <div class="gateway-form-grid">
      ${renderSecretFields(platform, draft)}
      <label class="settings-field">
        <span class="settings-field-label">Home Channel / Chat ID</span>
        <p class="settings-field-hint">Optional default destination for proactive notifications and scheduled outputs.</p>
        <input
          type="text"
          value="${escapeHtml(textValues.home_channel || "")}"
          placeholder="chat or channel id"
          data-role="gateway-text"
          data-platform-id="${escapeHtml(platform.id)}"
          data-text-key="home_channel"
        />
      </label>
      ${showReplyMode ? `
        <label class="settings-field">
          <span class="settings-field-label">Reply Threading</span>
          <select data-role="gateway-platform-prop" data-platform-id="${escapeHtml(platform.id)}" data-prop="reply_to_mode">
            ${["off", "first", "all"].map((option) => `
              <option value="${option}" ${String(draft?.reply_to_mode || "first") === option ? "selected" : ""}>${escapeHtml(option)}</option>
            `).join("")}
          </select>
        </label>
      ` : ""}
      ${platform.id === "telegram" ? `
        <label class="settings-toggle-field">
          <span class="settings-toggle-copy">
            <strong>Reactions</strong>
            <p class="settings-field-hint">Allow status reactions while the gateway is working.</p>
          </span>
          <span class="settings-toggle-control">
            <input type="checkbox" data-role="gateway-section-bool" data-platform-id="telegram" data-section-key="reactions" ${section.reactions ? "checked" : ""} />
            <span>${section.reactions ? "On" : "Off"}</span>
          </span>
        </label>
        <label class="settings-field">
          <span class="settings-field-label">Allowed Chats</span>
          <p class="settings-field-hint">Comma-separated Telegram chat IDs. Leave blank for all authorized chats.</p>
          <input type="text" value="${escapeHtml(section.allowed_chats || "")}" data-role="gateway-section-text" data-platform-id="telegram" data-section-key="allowed_chats" />
        </label>
      ` : ""}
      ${platform.id === "discord" ? `
        <label class="settings-toggle-field">
          <span class="settings-toggle-copy">
            <strong>Require Mention</strong>
            <p class="settings-field-hint">Restrict server replies to explicit bot mentions.</p>
          </span>
          <span class="settings-toggle-control">
            <input type="checkbox" data-role="gateway-section-bool" data-platform-id="discord" data-section-key="require_mention" ${section.require_mention !== false ? "checked" : ""} />
            <span>${section.require_mention !== false ? "On" : "Off"}</span>
          </span>
        </label>
        <label class="settings-toggle-field">
          <span class="settings-toggle-copy">
            <strong>Auto Thread</strong>
            <p class="settings-field-hint">Spin up a thread when the bot is mentioned in a busy channel.</p>
          </span>
          <span class="settings-toggle-control">
            <input type="checkbox" data-role="gateway-section-bool" data-platform-id="discord" data-section-key="auto_thread" ${section.auto_thread !== false ? "checked" : ""} />
            <span>${section.auto_thread !== false ? "On" : "Off"}</span>
          </span>
        </label>
        <label class="settings-toggle-field">
          <span class="settings-toggle-copy">
            <strong>Reactions</strong>
            <p class="settings-field-hint">Use reaction-based progress hints on Discord messages.</p>
          </span>
          <span class="settings-toggle-control">
            <input type="checkbox" data-role="gateway-section-bool" data-platform-id="discord" data-section-key="reactions" ${section.reactions !== false ? "checked" : ""} />
            <span>${section.reactions !== false ? "On" : "Off"}</span>
          </span>
        </label>
        <label class="settings-field">
          <span class="settings-field-label">Allowed Channels</span>
          <p class="settings-field-hint">Optional comma-separated whitelist of Discord channel IDs.</p>
          <input type="text" value="${escapeHtml(section.allowed_channels || "")}" data-role="gateway-section-text" data-platform-id="discord" data-section-key="allowed_channels" />
        </label>
      ` : ""}
      ${platform.id === "slack" ? `
        <label class="settings-toggle-field">
          <span class="settings-toggle-copy">
            <strong>Require Mention</strong>
            <p class="settings-field-hint">Require an @mention before the gateway responds in shared channels.</p>
          </span>
          <span class="settings-toggle-control">
            <input type="checkbox" data-role="gateway-section-bool" data-platform-id="slack" data-section-key="require_mention" ${section.require_mention !== false ? "checked" : ""} />
            <span>${section.require_mention !== false ? "On" : "Off"}</span>
          </span>
        </label>
        <label class="settings-field">
          <span class="settings-field-label">Free Response Channels</span>
          <p class="settings-field-hint">Comma-separated channel IDs where the bot can answer without mention.</p>
          <input type="text" value="${escapeHtml(section.free_response_channels || "")}" data-role="gateway-section-text" data-platform-id="slack" data-section-key="free_response_channels" />
        </label>
        <label class="settings-field">
          <span class="settings-field-label">Allowed Channels</span>
          <p class="settings-field-hint">Optional comma-separated whitelist of Slack channels.</p>
          <input type="text" value="${escapeHtml(section.allowed_channels || "")}" data-role="gateway-section-text" data-platform-id="slack" data-section-key="allowed_channels" />
        </label>
      ` : ""}
      <label class="settings-toggle-field">
        <span class="settings-toggle-copy">
          <strong>Restart Notices</strong>
          <p class="settings-field-hint">Allow the gateway to announce start/restart notices on this platform.</p>
        </span>
        <span class="settings-toggle-control">
          <input type="checkbox" data-role="gateway-platform-prop-bool" data-platform-id="${escapeHtml(platform.id)}" data-prop="gateway_restart_notification" ${draft?.gateway_restart_notification !== false ? "checked" : ""} />
          <span>${draft?.gateway_restart_notification !== false ? "On" : "Off"}</span>
        </span>
      </label>
    </div>
  `;
}

function renderInfraPlatform(platform, draft) {
  const textValues = draft?.textValues ?? {};
  const extra = draft?.extra ?? {};
  if (platform.id === "api_server") {
    return `
      <div class="gateway-form-grid">
        ${renderSecretFields(platform, draft)}
        <label class="settings-field">
          <span class="settings-field-label">Host</span>
          <input type="text" value="${escapeHtml(textValues.host_env || extra.host || "127.0.0.1")}" data-role="gateway-text" data-platform-id="api_server" data-text-key="host_env" />
        </label>
        <label class="settings-field">
          <span class="settings-field-label">Port</span>
          <input type="text" value="${escapeHtml(textValues.port_env || String(extra.port || "8642"))}" data-role="gateway-text" data-platform-id="api_server" data-text-key="port_env" />
        </label>
        <label class="settings-field">
          <span class="settings-field-label">CORS Origins</span>
          <input type="text" value="${escapeHtml(textValues.cors_env || "")}" placeholder="https://app.example.com, http://localhost:3000" data-role="gateway-text" data-platform-id="api_server" data-text-key="cors_env" />
        </label>
        <label class="settings-field">
          <span class="settings-field-label">Model Override</span>
          <input type="text" value="${escapeHtml(textValues.model_env || extra.model_name || "")}" placeholder="optional model id" data-role="gateway-text" data-platform-id="api_server" data-text-key="model_env" />
        </label>
      </div>
    `;
  }
  return `
    <div class="gateway-form-grid">
      ${renderSecretFields(platform, draft)}
      <label class="settings-field">
        <span class="settings-field-label">Port</span>
        <input type="text" value="${escapeHtml(textValues.port_env || String(extra.port || "8650"))}" data-role="gateway-text" data-platform-id="webhook" data-text-key="port_env" />
      </label>
    </div>
  `;
}

function renderPlatformBody(platform, draft) {
  if (!platform.editable) {
    return `
      <div class="plugin-note-row">
        <strong>Plugin platform</strong> Configure this adapter through its plugin-defined environment variables and setup flow.
      </div>
    `;
  }
  if (platform.id === "api_server" || platform.id === "webhook") {
    return renderInfraPlatform(platform, draft);
  }
  return renderChatPlatform(platform, draft);
}

function renderPlatformCards(gatewayState) {
  const platforms = gatewayState.platforms ?? [];
  const drafts = gatewayState.drafts ?? {};
  if (!platforms.length) {
    return `
      <article class="hub-empty-card">
        <strong>No platform metadata loaded</strong>
        <p>The gateway configuration service did not return any platform cards.</p>
      </article>
    `;
  }

  return `
    <div class="gateway-platform-grid">
      ${platforms.map((platform) => {
        const draft = drafts[platform.id] ?? {};
        return `
          <article class="gateway-platform-card ${runtimeClass(platform)}">
            <div class="gateway-platform-head">
              <div>
                <strong>${escapeHtml(platform.label || PLATFORM_TITLES[platform.id] || platform.id)}</strong>
                <p>${escapeHtml(platform.description || "Gateway platform")}</p>
              </div>
              <div class="gateway-platform-badges">
                <span class="hub-pill ${platform.connected ? "is-enabled" : "is-inactive"}">${escapeHtml(configuredLabel(platform))}</span>
                <span class="hub-pill ${runtimeClass(platform)}">${escapeHtml(runtimeLabel(platform))}</span>
              </div>
            </div>

            <div class="gateway-platform-meta">
              <span>${escapeHtml(platform.id)}</span>
              <span>${escapeHtml(platform.editable === false ? "plugin" : "builtin")}</span>
              <span>${platform.runtime_error ? escapeHtml("runtime issue") : escapeHtml("runtime clean")}</span>
            </div>

            ${platform.runtime_error ? `
              <article class="provider-error-card">
                <strong>Runtime note</strong>
                <p>${escapeHtml(platform.runtime_error)}</p>
              </article>
            ` : ""}

            <label class="settings-toggle-field">
              <span class="settings-toggle-copy">
                <strong>Enable Platform</strong>
                <p class="settings-field-hint">Control whether the gateway should include this adapter on the next run.</p>
              </span>
              <span class="settings-toggle-control">
                <input type="checkbox" data-role="gateway-platform-enabled" data-platform-id="${escapeHtml(platform.id)}" ${draft.enabled ? "checked" : ""} ${platform.editable === false ? "disabled" : ""} />
                <span>${draft.enabled ? "On" : "Off"}</span>
              </span>
            </label>

            ${renderPlatformBody(platform, draft)}

            <div class="gateway-platform-actions">
              ${platform.editable === false ? "" : `
                <button type="button" class="auth-primary-button" data-role="gateway-platform-save" data-platform-id="${escapeHtml(platform.id)}">Save Platform</button>
              `}
              <button type="button" class="auth-secondary-button" data-role="open-gateway-dashboard">Open Gateway Dashboard</button>
            </div>
          </article>
        `;
      }).join("")}
    </div>
  `;
}

export const platformsPanel = {
  id: "platforms",
  title: "Platforms",
  summary: "Gateway credentials, messaging platform behavior, and local endpoint configuration.",
  sectionKeys: ["platforms", "telegram", "discord", "slack"],
  render({ gatewayState }) {
    const counts = gatewayState.counts ?? {};
    const status = gatewayState.status ?? {};
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Phase 9F</p>
        <h2>Gateway Platform Configuration</h2>
        <p>Replace <code>caspian setup gateway</code> with browser-based forms for the messaging and integration platforms that feed the Caspian gateway runtime.</p>
      </section>

      ${gatewayState.error ? `
        <article class="provider-error-card">
          <strong>Gateway settings issue</strong>
          <p>${escapeHtml(gatewayState.error)}</p>
        </article>
      ` : ""}

      <section class="settings-overview-grid">
        <article class="settings-overview-card">
          <span>Gateway State</span>
          <strong>${escapeHtml(status.gateway_state || "stopped")}</strong>
          <p>${status.running ? `PID ${escapeHtml(String(status.pid || ""))}` : "Use the dashboard to start or stop the runtime."}</p>
        </article>
        <article class="settings-overview-card">
          <span>Configured Platforms</span>
          <strong>${escapeHtml(String(counts.configured ?? 0))}</strong>
          <p>${escapeHtml(String(counts.connected ?? 0))} enabled and credentialed for the next gateway boot.</p>
        </article>
        <article class="settings-overview-card">
          <span>Secrets File</span>
          <strong>${escapeHtml(gatewayState.envPath || "~/.caspian/.env")}</strong>
          <p>Gateway credentials land in the same profile-scoped env file Caspian already uses.</p>
        </article>
      </section>

      <section class="hub-results-stage">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Platform Cards</p>
            <h2>Messaging and Integration Targets</h2>
          </div>
          <p>Save one platform at a time, then use the Gateway dashboard to start the runtime and inspect live session traffic.</p>
        </header>
        ${renderPlatformCards(gatewayState)}
      </section>
    `;
  },
};
