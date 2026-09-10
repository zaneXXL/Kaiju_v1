import { renderSectionGroups } from "./shared.js";

export function createAdvancedPanel(coveredKeys) {
  const covered = new Set(coveredKeys);

  return {
    id: "advanced",
    title: "Advanced",
    summary: "Long-tail platform, tooling, security, and maintenance sections not surfaced elsewhere.",
    sectionKeys: [],
    render({ schema, config }) {
      const remainingKeys = (schema?.children ?? [])
        .map((node) => node.key)
        .filter((key) => !covered.has(key));

      return `
        <section class="settings-panel-copy">
          <p class="panel-eyebrow">Coverage</p>
          <h2>Advanced and Long-Tail Sections</h2>
          <p>This panel keeps Phase 9B complete by exposing every remaining top-level DEFAULT_CONFIG section as editable controls or JSON fields.</p>
        </section>
        ${renderSectionGroups(schema, config, [
          {
            eyebrow: "Advanced",
            title: "Remaining Config Sections",
            description: `These groups cover ${remainingKeys.length} top-level sections not already highlighted in the curated tabs.`,
            keys: remainingKeys,
          },
        ])}
      `;
    },
  };
}
