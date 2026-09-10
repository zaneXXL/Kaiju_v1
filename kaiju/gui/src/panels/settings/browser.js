import { renderSectionGroups } from "./shared.js";

export const browserPanel = {
  id: "browser",
  title: "Browser",
  summary: "Browser engine, safety controls, and web backend selection.",
  sectionKeys: ["browser", "web"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Web</p>
        <h2>Browser and Web Helpers</h2>
        <p>Choose the browser engine, timeouts, and shared web backends that power browsing and extraction tools.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Browser",
          title: "Browser Runtime",
          description: "Engine, CDP, recording, and dialog behavior for local and cloud browser usage.",
          keys: ["browser"],
        },
        {
          eyebrow: "Web",
          title: "Search and Extract Backends",
          description: "Fallback web backends used by web search and content extraction helpers.",
          keys: ["web"],
        },
      ])}
    `;
  },
};
