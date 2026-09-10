import { escapeHtml } from "./shared.js";

function formatSettingValue(value) {
  if (typeof value === "boolean") return value ? "true" : "false";
  if (Array.isArray(value)) return value.join(", ");
  if (value && typeof value === "object") return JSON.stringify(value);
  return String(value ?? "");
}

function renderCurrentSettings(tool) {
  const entries = Object.entries(tool.current_settings ?? {}).filter(([, value]) => value !== "" && value !== null && value !== undefined);
  if (!entries.length) {
    return `
      <article class="tool-detail-note">
        <strong>No runtime overrides saved</strong>
        <p>This tool currently inherits its defaults from the shared Caspian config.</p>
      </article>
    `;
  }

  return `
    <div class="tool-detail-settings">
      ${entries.map(([key, value]) => `
        <article class="tool-setting-chip">
          <span>${escapeHtml(key)}</span>
          <strong>${escapeHtml(formatSettingValue(value))}</strong>
        </article>
      `).join("")}
    </div>
  `;
}

function renderProviderRequirements(toolId, provider, draftValues) {
  const requirements = provider?.env_vars ?? [];
  if (!requirements.length) {
    return `
      <article class="tool-detail-note">
        <strong>No environment variables required</strong>
        <p>This provider can be activated immediately once you save the configuration.</p>
      </article>
    `;
  }

  return `
    <div class="tool-env-grid">
      ${requirements.map((field) => `
        <label class="settings-field">
          <span class="settings-field-label">${escapeHtml(field.prompt || field.key)}</span>
          <input
            type="${field.key?.includes("URL") ? "text" : "password"}"
            value="${escapeHtml(draftValues?.[field.key] || "")}"
            placeholder="${escapeHtml(field.configured ? `${field.key} already configured` : field.default || field.key)}"
            data-role="tool-env-field"
            data-tool-id="${escapeHtml(toolId)}"
            data-env-key="${escapeHtml(field.key)}"
          />
          <small class="settings-field-hint">
            ${field.url ? `Setup: ${escapeHtml(field.url)}` : field.configured ? "Already present in the Caspian env file." : "Required for this provider."}
          </small>
        </label>
      `).join("")}
    </div>
  `;
}

export function renderToolDetail(toolState) {
  const tool = toolState.categoryMap?.[toolState.activeToolId];
  if (!tool) return "";

  const draftProviderId = toolState.providerDrafts?.[tool.id] || tool.active_provider_id || tool.providers?.[0]?.id || "";
  const selectedProvider = (tool.providers ?? []).find((provider) => provider.id === draftProviderId) ?? null;
  const draftValues = toolState.envDrafts?.[tool.id] ?? {};
  const requirements = selectedProvider?.env_vars ?? tool.simple_requirements ?? [];

  return `
    <div class="tool-detail-overlay">
      <button type="button" class="tool-detail-backdrop" aria-label="Close tool detail" data-role="tool-close"></button>
      <aside class="tool-detail-panel" aria-label="${escapeHtml(tool.name)} detail">
        <header class="tool-detail-head">
          <div>
            <p class="panel-eyebrow">Tool Detail</p>
            <h3>${escapeHtml(tool.name)}</h3>
            <p>${escapeHtml(tool.summary)}</p>
          </div>
          <button type="button" class="auth-secondary-button" data-role="tool-close">Close</button>
        </header>

        <div class="tool-detail-summary">
          <span class="tool-detail-state ${tool.enabled ? "is-enabled" : "is-disabled"}">${tool.enabled ? "Enabled" : "Disabled"}</span>
          <span class="tool-detail-state ${tool.configured ? "is-ready" : "is-missing"}">${tool.configured ? "Configured" : "Missing setup"}</span>
          ${tool.active_provider_name ? `<span class="tool-detail-state">${escapeHtml(tool.active_provider_name)}</span>` : ""}
        </div>

        ${renderCurrentSettings(tool)}

        ${(tool.providers ?? []).length ? `
          <section class="tool-detail-section">
            <header class="settings-group-head">
              <div>
                <p class="panel-eyebrow">Providers</p>
                <h2>Choose Provider</h2>
              </div>
              <p>Save the provider first, then add any required keys below.</p>
            </header>

            <div class="tool-provider-grid">
              ${(tool.providers ?? []).map((provider) => `
                <button
                  type="button"
                  class="tool-provider-card ${draftProviderId === provider.id ? "is-selected" : ""}"
                  data-role="tool-select-provider"
                  data-tool-id="${escapeHtml(tool.id)}"
                  data-provider-id="${escapeHtml(provider.id)}"
                >
                  <div class="tool-provider-card-head">
                    <strong>${escapeHtml(provider.name)}</strong>
                    ${provider.badge ? `<span class="tool-provider-badge">${escapeHtml(provider.badge)}</span>` : ""}
                  </div>
                  <p>${escapeHtml(provider.tag || provider.backend || "Provider configuration")}</p>
                  <small>${provider.configured ? "Ready to use" : `${provider.missing_env?.length || 0} missing env var${(provider.missing_env?.length || 0) === 1 ? "" : "s"}`}</small>
                </button>
              `).join("")}
            </div>
          </section>
        ` : ""}

        <section class="tool-detail-section">
          <header class="settings-group-head">
            <div>
              <p class="panel-eyebrow">Setup</p>
              <h2>Environment Requirements</h2>
            </div>
            <p>${requirements.length ? "Save keys only for the values you want to add or replace." : "This tool does not need extra secrets."}</p>
          </header>

          ${selectedProvider ? renderProviderRequirements(tool.id, selectedProvider, draftValues) : renderProviderRequirements(tool.id, { env_vars: tool.simple_requirements ?? [] }, draftValues)}
        </section>

        <footer class="tool-detail-actions">
          <button
            type="button"
            class="auth-primary-button"
            data-role="tool-save-provider"
            data-tool-id="${escapeHtml(tool.id)}"
          >
            Save Tool Config
          </button>
          ${requirements.length ? `
            <button
              type="button"
              class="auth-secondary-button"
              data-role="tool-save-env"
              data-tool-id="${escapeHtml(tool.id)}"
            >
              Save Env Vars
            </button>
          ` : ""}
        </footer>
      </aside>
    </div>
  `;
}

export function renderMcpServerEditor(toolState) {
  const servers = toolState.mcpDrafts ?? [];

  return `
    <section class="tool-mcp-stage">
      <header class="settings-group-head">
        <div>
          <p class="panel-eyebrow">MCP</p>
          <h2>MCP Server Editor</h2>
        </div>
        <p>Edit the server list Kaiju exposes to Caspian for external MCP tools, transport settings, and include or exclude filters.</p>
      </header>

      <div class="tool-mcp-actions">
        <button type="button" class="auth-secondary-button" data-role="mcp-add-server">Add Server</button>
        <button type="button" class="auth-primary-button" data-role="mcp-save-list">Save MCP List</button>
      </div>

      <div class="tool-mcp-grid">
        ${servers.map((server, index) => `
          <article class="tool-mcp-card">
            <div class="tool-mcp-card-head">
              <strong>${escapeHtml(server.name || `Server ${index + 1}`)}</strong>
              <button type="button" class="auth-secondary-button" data-role="mcp-remove-server" data-index="${index}">Remove</button>
            </div>

            <div class="tool-mcp-fields">
              <label class="settings-field">
                <span class="settings-field-label">Name</span>
                <input type="text" value="${escapeHtml(server.name || "")}" data-role="mcp-field" data-index="${index}" data-field="name" />
              </label>

              <label class="settings-field">
                <span class="settings-field-label">Transport</span>
                <select data-role="mcp-field" data-index="${index}" data-field="transport">
                  <option value="http" ${server.transport === "http" ? "selected" : ""}>HTTP</option>
                  <option value="stdio" ${server.transport === "stdio" ? "selected" : ""}>Stdio</option>
                </select>
              </label>

              <label class="settings-field">
                <span class="settings-field-label">Enabled</span>
                <select data-role="mcp-field" data-index="${index}" data-field="enabled">
                  <option value="true" ${server.enabled ? "selected" : ""}>Enabled</option>
                  <option value="false" ${server.enabled ? "" : "selected"}>Disabled</option>
                </select>
              </label>

              ${server.transport === "http" ? `
                <label class="settings-field">
                  <span class="settings-field-label">URL</span>
                  <input type="text" value="${escapeHtml(server.url || "")}" placeholder="https://example.com/mcp" data-role="mcp-field" data-index="${index}" data-field="url" />
                </label>
              ` : `
                <label class="settings-field">
                  <span class="settings-field-label">Command</span>
                  <input type="text" value="${escapeHtml(server.command || "")}" placeholder="npx @scope/server" data-role="mcp-field" data-index="${index}" data-field="command" />
                </label>
              `}

              <label class="settings-field">
                <span class="settings-field-label">Args</span>
                <input type="text" value="${escapeHtml(server.argsText || "")}" placeholder="Comma-separated args" data-role="mcp-field" data-index="${index}" data-field="argsText" />
              </label>

              <label class="settings-field">
                <span class="settings-field-label">Include Tools</span>
                <input type="text" value="${escapeHtml(server.includeText || "")}" placeholder="tool_a, tool_b" data-role="mcp-field" data-index="${index}" data-field="includeText" />
              </label>

              <label class="settings-field">
                <span class="settings-field-label">Exclude Tools</span>
                <input type="text" value="${escapeHtml(server.excludeText || "")}" placeholder="tool_x, tool_y" data-role="mcp-field" data-index="${index}" data-field="excludeText" />
              </label>
            </div>
          </article>
        `).join("")}

        ${!servers.length ? `
          <article class="provider-empty-card">
            <strong>No MCP servers configured</strong>
            <p>Add a server above to start managing external MCP tool connections from the GUI.</p>
          </article>
        ` : ""}
      </div>
    </section>
  `;
}
