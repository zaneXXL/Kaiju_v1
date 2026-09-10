import { renderSectionGroups } from "./shared.js";

export const terminalPanel = {
  id: "terminal",
  title: "Terminal",
  summary: "Backends, images, resource caps, and execute-code runtime settings.",
  sectionKeys: ["terminal", "code_execution"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Execution</p>
        <h2>Terminal and Sandbox Backends</h2>
        <p>Switch between local, Docker, SSH, Modal, Vercel, and other runtimes while keeping resource limits and execution safety in one place.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Backend",
          title: "Terminal Backend",
          description: "This mirrors the old setup wizard backend selection and its runtime image/resource controls.",
          keys: ["terminal"],
        },
        {
          eyebrow: "Execution",
          title: "Execute Code Runtime",
          description: "Tune the secondary code-execution environment used by execution tools and sandboxed runs.",
          keys: ["code_execution"],
        },
      ])}
    `;
  },
};
