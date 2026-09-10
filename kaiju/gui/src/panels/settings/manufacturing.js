import { renderSectionGroups } from "./shared.js";

export const manufacturingPanel = {
  id: "manufacturing",
  title: "Manufacturing",
  summary: "Printer, CNC, infill, feed, and material cost profiles.",
  sectionKeys: ["manufacturing", "toolpath", "materials", "export"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Manufacturing</p>
        <h2>Toolpath Profile Settings</h2>
        <p>Configure printer and CNC profiles that feed the Phase 5 toolpath panel, including material costs and default infill strategy.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Profiles",
          title: "Manufacturing Runtime",
          description: "Schema-backed printer, CNC, export, and material sections appear here when available.",
          keys: ["manufacturing", "toolpath", "materials", "export"],
        },
      ])}
      <section class="settings-group">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Fallback Profile</p>
            <h2>Default Fabrication Assumptions</h2>
          </div>
          <p>These read-only defaults keep the GUI explicit even before custom machine profiles are added.</p>
        </header>
        <div class="panel-settings-fallback">
          <label><span>Nozzle diameter</span><input value="0.4 mm" readonly /></label>
          <label><span>CNC endmill</span><input value="3.0 mm flat" readonly /></label>
          <label><span>Material cost</span><input value="$24/kg" readonly /></label>
        </div>
      </section>
    `;
  },
};
