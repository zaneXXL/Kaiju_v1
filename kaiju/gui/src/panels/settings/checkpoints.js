import { renderSectionGroups } from "./shared.js";

export const checkpointsPanel = {
  id: "checkpoints",
  title: "Checkpoints",
  summary: "Snapshots, session retention, and logging maintenance.",
  sectionKeys: ["checkpoints", "sessions", "logging"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Recovery</p>
        <h2>Checkpoints, Sessions, and Logs</h2>
        <p>Set how aggressively Caspian snapshots files, prunes old sessions, and persists logs for troubleshooting.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Snapshots",
          title: "Checkpoint Retention",
          description: "Filesystem rollback policy and checkpoint storage limits.",
          keys: ["checkpoints"],
        },
        {
          eyebrow: "History",
          title: "Sessions and Logging",
          description: "SQLite maintenance, session pruning, and log file behavior.",
          keys: ["sessions", "logging"],
        },
      ])}
    `;
  },
};
