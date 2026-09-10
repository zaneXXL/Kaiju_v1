import { escapeHtml } from "../panels/settings/shared.js";

function pluginStatusClass(plugin) {
  if (plugin.runtime_status === "enabled") return "is-enabled";
  if (plugin.runtime_status === "disabled") return "is-disabled";
  return "is-inactive";
}

function pluginStatusLabel(plugin) {
  if (plugin.runtime_status === "enabled") return "Enabled";
  if (plugin.runtime_status === "disabled") return "Disabled";
  return "Inactive";
}

function renderPluginCards(pluginsState) {
  const plugins = pluginsState.plugins ?? [];
  if (!plugins.length) {
    return `
      <article class="hub-empty-card">
        <strong>No plugins discovered</strong>
        <p>The Caspian plugin manager did not find any bundled or user plugins in this profile.</p>
      </article>
    `;
  }

  return `
    <div class="plugin-card-grid">
      ${plugins.map((plugin) => `
        <article class="plugin-card ${pluginStatusClass(plugin)}">
          <div class="plugin-card-head">
            <div>
              <strong>${escapeHtml(plugin.name)}</strong>
              <p>${escapeHtml(plugin.description || "Plugin package")}</p>
            </div>
            <span class="hub-pill ${pluginStatusClass(plugin)}">${escapeHtml(pluginStatusLabel(plugin))}</span>
          </div>

          <div class="plugin-card-meta">
            <span>${escapeHtml(plugin.version || "v?")}</span>
            <span>${escapeHtml(plugin.source || "plugin")}</span>
            <span>${escapeHtml(plugin.kind || "standalone")}</span>
          </div>

          ${plugin.requires_env?.length ? `
            <div class="plugin-requirements">
              ${plugin.requires_env.map((envVar) => `
                <span class="hub-tag ${plugin.missing_env?.includes(envVar.name) ? "is-alert" : ""}">
                  ${escapeHtml(envVar.name)}
                </span>
              `).join("")}
            </div>
          ` : ""}

          ${plugin.provides_tools?.length ? `
            <div class="plugin-note-row">
              <strong>Tools:</strong> ${escapeHtml(plugin.provides_tools.join(", "))}
            </div>
          ` : ""}

          ${plugin.provides_hooks?.length ? `
            <div class="plugin-note-row">
              <strong>Hooks:</strong> ${escapeHtml(plugin.provides_hooks.join(", "))}
            </div>
          ` : ""}

          <div class="plugin-card-actions">
            <button
              type="button"
              class="${plugin.runtime_status === "enabled" ? "auth-secondary-button" : "auth-primary-button"}"
              data-role="plugin-toggle"
              data-plugin-name="${escapeHtml(plugin.name)}"
              data-plugin-enable="${plugin.runtime_status === "enabled" ? "false" : "true"}"
            >
              ${plugin.runtime_status === "enabled" ? "Disable" : "Enable"}
            </button>

            ${plugin.can_update_git ? `
              <button
                type="button"
                class="auth-secondary-button"
                data-role="plugin-update"
                data-plugin-name="${escapeHtml(plugin.name)}"
              >
                Update
              </button>
            ` : ""}

            ${plugin.can_remove ? `
              <button
                type="button"
                class="auth-secondary-button"
                data-role="plugin-remove"
                data-plugin-name="${escapeHtml(plugin.name)}"
              >
                Remove
              </button>
            ` : ""}
          </div>
        </article>
      `).join("")}
    </div>
  `;
}

export const pluginsPanel = {
  id: "plugins",
  title: "Plugins",
  summary: "Inspect bundled and user plugins, toggle them on or off, and manage user-installed plugin checkouts.",
  sectionKeys: ["plugins", "dashboard"],
  render({ pluginsState }) {
    const counts = pluginsState.counts ?? {};
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Phase 9E</p>
        <h2>Plugin Manager</h2>
        <p>Replace <code>caspian plugins</code> with a visual manager for bundled and user plugins, including runtime toggles and user-checkout maintenance.</p>
      </section>

      ${pluginsState.error ? `
        <article class="provider-error-card">
          <strong>Plugin manager issue</strong>
          <p>${escapeHtml(pluginsState.error)}</p>
        </article>
      ` : ""}

      <section class="settings-overview-grid">
        <article class="settings-overview-card">
          <span>Total Plugins</span>
          <strong>${escapeHtml(String(counts.total ?? 0))}</strong>
          <p>${escapeHtml(String(counts.enabled ?? 0))} enabled · ${escapeHtml(String(counts.disabled ?? 0))} disabled</p>
        </article>
        <article class="settings-overview-card">
          <span>User Plugins</span>
          <strong>${escapeHtml(String(counts.user ?? 0))}</strong>
          <p>Managed from <code>${escapeHtml(pluginsState.pluginsDir || "~/.caspian/plugins")}</code></p>
        </article>
        <article class="settings-overview-card">
          <span>Bundled Plugins</span>
          <strong>${escapeHtml(String(counts.bundled ?? 0))}</strong>
          <p>Inactive plugins remain discoverable until you explicitly enable them.</p>
        </article>
      </section>

      <section class="hub-search-stage">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Install</p>
            <h2>Install a Plugin</h2>
          </div>
          <p>Install a Git plugin using a GitHub shorthand like <code>owner/repo</code> or a full Git URL.</p>
        </header>

        <div class="hub-search-bar">
          <label class="settings-field">
            <span class="settings-field-label">Plugin Repository</span>
            <input type="text" value="${escapeHtml(pluginsState.installIdentifier || "")}" data-role="plugin-install-identifier" placeholder="owner/repo or https://..." />
          </label>

          <label class="settings-toggle-field plugin-inline-toggle">
            <span class="settings-toggle-copy">
              <strong>Enable after install</strong>
              <p class="settings-field-hint">Write to <code>plugins.enabled</code> immediately after cloning.</p>
            </span>
            <span class="settings-toggle-control">
              <input type="checkbox" data-role="plugin-install-enable" ${pluginsState.installEnable === false ? "" : "checked"} />
              <span>${pluginsState.installEnable === false ? "Off" : "On"}</span>
            </span>
          </label>

          <div class="hub-search-actions">
            <button type="button" class="auth-primary-button" data-role="plugin-install-submit">Install Plugin</button>
            <button type="button" class="auth-secondary-button" data-role="plugins-refresh">Refresh Plugins</button>
          </div>
        </div>
      </section>

      <section class="hub-results-stage">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Discovered</p>
            <h2>Plugin Inventory</h2>
          </div>
          <p>Toggle plugins with immediate config effect, and update or remove user Git checkouts when they are available.</p>
        </header>
        ${renderPluginCards(pluginsState)}
      </section>
    `;
  },
};
