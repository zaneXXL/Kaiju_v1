import { renderSectionGroups } from "./shared.js";

export const generalPanel = {
  id: "general",
  title: "General",
  summary: "Agent budgets, context policy, routing strategy, and runtime defaults.",
  sectionKeys: [
    "fallback_providers",
    "credential_pool_strategies",
    "agent",
    "compression",
    "file_read_max_chars",
    "openrouter",
    "bedrock",
    "human_delay",
    "context",
    "memory",
    "delegation",
    "prefill_messages_file",
    "goals",
    "timezone",
  ],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Runtime</p>
        <h2>General Runtime Controls</h2>
        <p>Set agent limits, fallback strategy, compression, and context behavior that drive every Caspian-backed Kaiju session. Main provider and model switching now live in the dedicated Providers panel.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Routing",
          title: "Fallback and Tool Routing",
          description: "Choose how the runtime falls back across providers and how the agent routes work at a high level before a turn starts.",
          keys: ["fallback_providers", "credential_pool_strategies"],
        },
        {
          eyebrow: "Agent",
          title: "Agent Budget and Orchestration",
          description: "Turn limits, retries, gateway timeouts, delegation, and long-running task behavior live here.",
          keys: ["agent", "delegation", "goals", "prefill_messages_file", "timezone"],
        },
        {
          eyebrow: "Context",
          title: "Compression, Memory, and Context",
          description: "Control how Caspian compresses context, manages memory, and tunes adjacent provider-specific runtime behavior.",
          keys: ["compression", "file_read_max_chars", "openrouter", "bedrock", "human_delay", "context", "memory"],
        },
      ])}
    `;
  },
};
