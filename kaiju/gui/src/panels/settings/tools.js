import { renderMcpServerEditor, renderToolDetail } from "./tool-detail.js";
import { escapeHtml } from "./shared.js";

function toolStateLabel(tool) {
  if (tool.enabled && tool.configured) return "Enabled";
  if (tool.enabled && !tool.configured) return "Missing Setup";
  if (tool.configured) return "Ready";
  return "Disabled";
}

export const toolsPanel = {
  id: "tools",
  title: "Tools",
  summary: "Toolset availability, provider setup, environment secrets, and MCP server editing.",
  sectionKeys: ["toolsets", "platform_toolsets", "web", "browser", "tts", "image_gen", "voice", "stt", "mcp_servers"],
  render({ toolState }) {
    const toolRows = (toolState.toolsets ?? []).filter((tool) => tool.id !== "mcp_servers");
    const toolError = toolState.error
      ? `<article class="provider-error-card"><strong>Tool service issue</strong><p>${escapeHtml(toolState.error)}</p></article>`
      : "";

    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Phase 9D</p>
        <h2>Tool Configuration</h2>
        <p>Replace <code>caspian tools</code>, <code>caspian setup tools</code>, and the tool-specific setup wizards with a visual matrix for availability, provider routing, and MCP management.</p>
      </section>

      ${toolError}

      <section class="tool-grid-stage">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Availability</p>
            <h2>Tool Availability Matrix</h2>
          </div>
          <p>Each card mirrors the CLI tool status: enabled, ready, or missing setup.</p>
        </header>

        <div class="tool-grid">
          ${toolRows.map((tool) => `
            <article class="tool-card ${tool.tone ? `is-${escapeHtml(tool.tone)}` : ""}">
              <div class="tool-card-head">
                <div>
                  <strong>${escapeHtml(tool.name)}</strong>
                  <p>${escapeHtml(tool.summary)}</p>
                </div>
                <span class="tool-card-state ${tool.tone ? `is-${escapeHtml(tool.tone)}` : ""}">${escapeHtml(tool.mark)} ${escapeHtml(toolStateLabel(tool))}</span>
              </div>

              <div class="tool-card-meta">
                <span>${escapeHtml(`${tool.tool_count || 0} runtime tools`)}</span>
                <span>${escapeHtml(tool.active_provider_name || "No provider selected")}</span>
                <span>${escapeHtml(tool.missing_env?.length ? `${tool.missing_env.length} missing env` : "No missing env vars")}</span>
              </div>

              <div class="tool-card-actions">
                <button type="button" class="auth-secondary-button" data-role="open-tool-detail" data-tool-id="${escapeHtml(tool.id)}">Configure</button>
                <button
                  type="button"
                  class="${tool.enabled ? "auth-secondary-button" : "auth-primary-button"}"
                  data-role="toggle-tool"
                  data-tool-id="${escapeHtml(tool.id)}"
                  data-tool-enable="${tool.enabled ? "false" : "true"}"
                >
                  ${tool.enabled ? "Disable" : "Enable"}
                </button>
              </div>
            </article>
          `).join("")}
        </div>
      </section>

      ${renderMcpServerEditor(toolState)}
      ${renderToolDetail(toolState)}
    `;
  },
};
