import { escapeHtml } from "../panels/settings/shared.js";

const HUB_SOURCES = [
  { value: "all", label: "All Sources" },
  { value: "official", label: "Official" },
  { value: "caspian-index", label: "Index" },
  { value: "github", label: "GitHub" },
  { value: "skills-sh", label: "skills.sh" },
  { value: "clawhub", label: "ClawHub" },
  { value: "claude-marketplace", label: "Claude Marketplace" },
  { value: "lobehub", label: "LobeHub" },
];

function installedSourceLabel(skill) {
  if (skill.source_type === "hub") return skill.source_display || "hub";
  if (skill.source_type === "builtin") return "bundled";
  return skill.source_display || skill.source_type || "local";
}

function installedStateLabel(skill) {
  return skill.enabled ? "Enabled" : "Disabled";
}

function installedStateTone(skill) {
  return skill.enabled ? "is-enabled" : "is-disabled";
}

function hubTrustLabel(skill) {
  if (skill.source === "official") return "Official";
  if (skill.trust_level === "trusted") return "Trusted";
  if (skill.trust_level === "builtin") return "Bundled";
  return "Community";
}

function renderInstalledSkills(skillsState) {
  const installed = skillsState.installed ?? [];
  if (!installed.length) {
    return `
      <article class="hub-empty-card">
        <strong>No installed skills yet</strong>
        <p>Search the Skills Hub below and install a skill to bring it into <code>~/.caspian/skills</code>.</p>
      </article>
    `;
  }

  return `
    <div class="hub-card-grid">
      ${installed.map((skill) => `
        <article class="hub-card hub-card--installed ${installedStateTone(skill)}">
          <div class="hub-card-head">
            <div>
              <strong>${escapeHtml(skill.name)}</strong>
              <p>${escapeHtml(skill.description || "Installed skill")}</p>
            </div>
            <span class="hub-pill ${installedStateTone(skill)}">${escapeHtml(installedStateLabel(skill))}</span>
          </div>

          <div class="hub-card-meta">
            <span>${escapeHtml(skill.version || "v?" )}</span>
            <span>${escapeHtml(installedSourceLabel(skill))}</span>
            <span>${escapeHtml(skill.category || "uncategorized")}</span>
          </div>

          ${skill.tags?.length ? `
            <div class="hub-tag-row">
              ${skill.tags.map((tag) => `<span class="hub-tag">${escapeHtml(tag)}</span>`).join("")}
            </div>
          ` : ""}

          <div class="hub-card-path">${escapeHtml(skill.install_path || skill.path || "")}</div>

          <div class="hub-card-actions">
            <button
              type="button"
              class="${skill.enabled ? "auth-secondary-button" : "auth-primary-button"}"
              data-role="skill-toggle"
              data-skill-name="${escapeHtml(skill.name)}"
              data-skill-enable="${skill.enabled ? "false" : "true"}"
            >
              ${skill.enabled ? "Disable" : "Enable"}
            </button>
            ${skill.can_uninstall ? `
              <button
                type="button"
                class="auth-secondary-button"
                data-role="skill-uninstall"
                data-skill-name="${escapeHtml(skill.name)}"
              >
                Uninstall
              </button>
            ` : ""}
          </div>
        </article>
      `).join("")}
    </div>
  `;
}

function renderHubResults(skillsState) {
  if (skillsState.loadingHub) {
    return `
      <article class="hub-empty-card">
        <strong>Loading Skills Hub</strong>
        <p>Fetching browse results and source metadata from the Caspian hub adapters...</p>
      </article>
    `;
  }

  if (skillsState.hubError) {
    return `
      <article class="provider-error-card">
        <strong>Skills Hub issue</strong>
        <p>${escapeHtml(skillsState.hubError)}</p>
      </article>
    `;
  }

  const items = skillsState.hubItems ?? [];
  if (!items.length) {
    return `
      <article class="hub-empty-card">
        <strong>No hub results</strong>
        <p>Try a broader query or switch back to <code>All Sources</code>.</p>
      </article>
    `;
  }

  return `
    <div class="hub-card-grid">
      ${items.map((skill) => `
        <article class="hub-card">
          <div class="hub-card-head">
            <div>
              <strong>${escapeHtml(skill.name)}</strong>
              <p>${escapeHtml(skill.description || "Hub skill")}</p>
            </div>
            <span class="hub-pill ${skill.source === "official" ? "is-official" : "is-community"}">${escapeHtml(hubTrustLabel(skill))}</span>
          </div>

          <div class="hub-card-meta">
            <span>${escapeHtml(skill.source || "hub")}</span>
            <span>${escapeHtml(skill.identifier || "")}</span>
          </div>

          ${skill.tags?.length ? `
            <div class="hub-tag-row">
              ${skill.tags.map((tag) => `<span class="hub-tag">${escapeHtml(tag)}</span>`).join("")}
            </div>
          ` : ""}

          <div class="hub-card-actions">
            <button
              type="button"
              class="${skill.installed ? "auth-secondary-button" : "auth-primary-button"}"
              data-role="skill-install"
              data-skill-identifier="${escapeHtml(skill.identifier)}"
              data-skill-force="${skill.installed ? "true" : "false"}"
            >
              ${skill.installed ? "Reinstall" : "Install"}
            </button>
          </div>
        </article>
      `).join("")}
    </div>
  `;
}

function renderHubPagination(skillsState) {
  if (!skillsState.hubLoaded || (skillsState.totalPages ?? 1) <= 1) return "";
  const currentPage = skillsState.page ?? 1;
  const totalPages = skillsState.totalPages ?? 1;
  return `
    <div class="hub-pagination">
      <button type="button" class="auth-secondary-button" data-role="skills-page" data-page="${Math.max(1, currentPage - 1)}" ${currentPage <= 1 ? "disabled" : ""}>Previous</button>
      <span>Page ${currentPage} of ${totalPages}</span>
      <button type="button" class="auth-secondary-button" data-role="skills-page" data-page="${Math.min(totalPages, currentPage + 1)}" ${currentPage >= totalPages ? "disabled" : ""}>Next</button>
    </div>
  `;
}

export const skillsPanel = {
  id: "skills",
  title: "Skills Hub",
  summary: "Browse, install, disable, and uninstall Skills Hub packages using the same runtime directories as Caspian.",
  sectionKeys: ["skills", "curator"],
  render({ skillsState }) {
    const counts = skillsState.counts ?? {};
    const sourceCounts = skillsState.sourceCounts ?? {};
    const sourceSummary = Object.keys(sourceCounts).length
      ? Object.entries(sourceCounts).map(([source, count]) => `${source}: ${count}`).join(" · ")
      : "Browse all indexed hub sources from one panel.";

    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Phase 9E</p>
        <h2>Skills Hub</h2>
        <p>Replace <code>caspian skills</code> and the CLI Skills Hub with a browser for installed skills, hub search, and one-click install or uninstall.</p>
      </section>

      <section class="settings-overview-grid">
        <article class="settings-overview-card">
          <span>Installed Skills</span>
          <strong>${escapeHtml(String(counts.total ?? 0))}</strong>
          <p>${escapeHtml(String(counts.enabled ?? 0))} enabled · ${escapeHtml(String(counts.disabled ?? 0))} disabled</p>
        </article>
        <article class="settings-overview-card">
          <span>Hub Provenance</span>
          <strong>${escapeHtml(String(counts.hub ?? 0))} hub-installed</strong>
          <p>${escapeHtml(String(counts.builtin ?? 0))} bundled · ${escapeHtml(String(counts.local ?? 0))} local</p>
        </article>
        <article class="settings-overview-card">
          <span>Hub Browse</span>
          <strong>${escapeHtml(String(skillsState.total ?? 0))} matches</strong>
          <p>${escapeHtml(sourceSummary)}</p>
        </article>
      </section>

      <section class="hub-search-stage">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Browse</p>
            <h2>Skills Hub Browser</h2>
          </div>
          <p>Search official optional skills, index mirrors, and community registries from one control surface.</p>
        </header>

        <div class="hub-search-bar">
          <label class="settings-field">
            <span class="settings-field-label">Search Query</span>
            <input type="text" value="${escapeHtml(skillsState.query || "")}" data-role="skills-query" placeholder="Search skills, tags, or domains" />
          </label>

          <label class="settings-field">
            <span class="settings-field-label">Source</span>
            <select data-role="skills-source">
              ${HUB_SOURCES.map((source) => `
                <option value="${escapeHtml(source.value)}" ${source.value === (skillsState.sourceFilter || "all") ? "selected" : ""}>${escapeHtml(source.label)}</option>
              `).join("")}
            </select>
          </label>

          <div class="hub-search-actions">
            <button type="button" class="auth-primary-button" data-role="skills-search">Search Hub</button>
            <button type="button" class="auth-secondary-button" data-role="skills-browse">Browse All</button>
            <button type="button" class="auth-secondary-button" data-role="skills-refresh-installed">Refresh Installed</button>
          </div>
        </div>

        ${(skillsState.timedOut ?? []).length ? `
          <p class="hub-inline-note">Slow sources skipped: ${escapeHtml(skillsState.timedOut.join(", "))}</p>
        ` : ""}
      </section>

      <section class="hub-installed-stage">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Installed</p>
            <h2>Installed Skills</h2>
          </div>
          <p>Installed skills come directly from <code>${escapeHtml(skillsState.skillsDir || "~/.caspian/skills")}</code> and reflect enabled or disabled status immediately.</p>
        </header>
        ${renderInstalledSkills(skillsState)}
      </section>

      <section class="hub-results-stage">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Hub Results</p>
            <h2>Search Results</h2>
          </div>
          <p>Install from official or community sources, with the live hub identifier shown for provenance.</p>
        </header>
        ${renderHubResults(skillsState)}
        ${renderHubPagination(skillsState)}
      </section>
    `;
  },
};
