import { renderSectionGroups } from "./shared.js";

export const memoryPanel = {
  id: "memory",
  title: "Memory",
  summary: "Long-term memory retention, exports, and auto-save behavior.",
  sectionKeys: ["memory", "context", "compression"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Memory</p>
        <h2>AI Memory Settings</h2>
        <p>Tune the persistent memory browser, context recall limits, and automatic design-session save behavior used by the Phase 5 memory panel.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Retention",
          title: "Memory and Context Policy",
          description: "Shared runtime settings for memory retrieval, compression, and context budgets.",
          keys: ["memory", "context", "compression"],
        },
      ])}
      <section class="settings-group">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Import Export</p>
            <h2>Memory Portability</h2>
          </div>
          <p>Phase 5 exposes the UI shell now; file export/import hooks can attach to the same memory service later.</p>
        </header>
        <div class="panel-settings-fallback">
          <label><span>Max visible entries</span><input value="200" readonly /></label>
          <label><span>Auto-save design notes</span><input type="checkbox" checked disabled /></label>
          <label><span>Export format</span><input value="JSONL" readonly /></label>
        </div>
      </section>
    `;
  },
};
