import { renderSectionGroups } from "./shared.js";

function card(title, body, meta = "") {
  return `
    <article class="settings-overview-card settings-overview-card--phase4">
      <span>${title}</span>
      <strong>${meta || "Configured"}</strong>
      <p>${body}</p>
    </article>
  `;
}

function fallbackGrid(items) {
  return `
    <div class="phase4-settings-grid">
      ${items.map((item) => card(item.title, item.body, item.meta)).join("")}
    </div>
  `;
}

export const accountProfilePanel = {
  id: "account-profile",
  title: "Account & Profile",
  summary: "Identity, workspace role, linked auth state, and session profile.",
  sectionKeys: ["profile", "account", "auth"],
  render({ schema, config, authStatus }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Profile</p>
        <h2>Account and Workspace Profile</h2>
        <p>Keep the user-facing account controls separate from provider/model configuration so the interface feels less like a debug console.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Identity",
          title: "Account Data",
          description: "Schema-backed account and auth profile fields appear here when available.",
          keys: ["profile", "account", "auth"],
        },
      ])}
      ${fallbackGrid([
        { title: "Active Provider", meta: authStatus?.active_provider_name || authStatus?.active_provider || "Not linked", body: "The current auth link is shown here so provider setup is not buried inside the workspace." },
        { title: "Workspace Role", meta: "LCEM Operator", body: "Future platform account roles and collaboration permissions attach to this section." },
      ])}
    `;
  },
};

export const appearancePanel = {
  id: "appearance",
  title: "Appearance",
  summary: "Theme, accent color, font scale, and viewport render quality.",
  sectionKeys: ["appearance", "display", "theme", "viewport"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Interface</p>
        <h2>Appearance and Viewport Quality</h2>
        <p>Centralized controls for visual density, theme, accent, font sizing, and viewport performance.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Display",
          title: "Theme and Render Quality",
          description: "Any schema-backed appearance or viewport quality controls are surfaced here.",
          keys: ["appearance", "display", "theme", "viewport"],
        },
      ])}
      ${fallbackGrid([
        { title: "Theme", meta: "Midnight CAD", body: "Dark CAD-first interface tuned for long engineering sessions." },
        { title: "Accent", meta: "Electric blue", body: "Neon blue controls remain consistent across buttons, tabs, and viewport modes." },
        { title: "Viewport", meta: "High quality", body: "Renderer quality can be made adaptive as heavier solver overlays are loaded." },
      ])}
    `;
  },
};

export const aiConfigurationPanel = {
  id: "ai-configuration",
  title: "AI Configuration",
  summary: "Caspian model selection, API keys, response style, and Physics Spec Mode.",
  sectionKeys: ["model", "providers", "auxiliary", "physics_spec_mode", "openai", "openrouter", "groq"],
  render({ schema, config, modelState }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Caspian</p>
        <h2>AI Configuration</h2>
        <p>Select the main Caspian model, tune technical response style, and enable deterministic Physics Spec Mode.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Models",
          title: "Provider and Model Defaults",
          description: "Provider-specific schema entries and Physics Spec Mode controls live here.",
          keys: ["model", "providers", "auxiliary", "physics_spec_mode", "openai", "openrouter", "groq"],
        },
      ])}
      ${fallbackGrid([
        { title: "Current Model", meta: modelState?.current?.model || "Auto", body: "The Providers panel still handles detailed provider catalogs; this page summarizes AI behavior for the operator." },
        { title: "Spec Mode", meta: "Auto-detect", body: "Caspian switches into deterministic specification mode when geometry, loads, materials, or solver constraints are detected." },
        { title: "Response Style", meta: "Technical", body: "Design conversations favor engineering assumptions, units, and solver-ready constraints." },
      ])}
    `;
  },
};

export const simulationSettingsPanel = {
  id: "simulation-settings",
  title: "Simulation",
  summary: "FEA, CFD, CHT, solver paths, and iteration defaults.",
  sectionKeys: ["simulation", "fea", "cfd", "calculix", "su2", "gmsh"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Solvers</p>
        <h2>Simulation Defaults</h2>
        <p>Default boundary condition behavior, solver paths, meshing quality, and max iteration settings are collected here.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Solver Runtime",
          title: "FEA, CFD, and Meshing",
          description: "CalculiX, SU2, and Gmsh runtime defaults appear here when present in config.",
          keys: ["simulation", "fea", "cfd", "calculix", "su2", "gmsh"],
        },
      ])}
      ${fallbackGrid([
        { title: "FEA", meta: "CalculiX", body: "Structural solve defaults, materials, fixed-face policy, and load magnitudes." },
        { title: "CFD", meta: "SU2", body: "Flow velocity, farfield size, angle of attack, and convergence defaults." },
        { title: "Meshing", meta: "Gmsh", body: "Element size and quality gates shared by solver launch panels." },
      ])}
    `;
  },
};

export const knowledgeMemoryPanel = {
  id: "knowledge-memory",
  title: "Knowledge & Memory",
  summary: "Context graph, design memory, recall limits, and long-term knowledge.",
  sectionKeys: ["memory", "context", "compression", "knowledge_graph"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Background System</p>
        <h2>Knowledge and Memory</h2>
        <p>Context graph and memory are background intelligence services now, not workspace clutter.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Knowledge",
          title: "Context Graph and Memory",
          description: "Persistent memory, context graph, and compression settings live here.",
          keys: ["memory", "context", "compression", "knowledge_graph"],
        },
      ])}
      ${fallbackGrid([
        { title: "Context Graph", meta: "Background", body: "Automatically learns design relations and feeds Caspian context." },
        { title: "Memory", meta: "Background", body: "Stores reusable design knowledge, material choices, and solver lessons." },
      ])}
    `;
  },
};

export const automationPanel = {
  id: "automation",
  title: "Automation",
  summary: "Scheduler, overnight jobs, and task automation.",
  sectionKeys: ["scheduler", "automation", "overnight"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Background System</p>
        <h2>Automation and Scheduler</h2>
        <p>Long-running scheduled optimization belongs in settings and status surfaces rather than the primary CAD workspace.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Jobs",
          title: "Scheduler Defaults",
          description: "Job queues, overnight exploration, and automation defaults appear here.",
          keys: ["scheduler", "automation", "overnight"],
        },
      ])}
      ${fallbackGrid([
        { title: "Scheduler", meta: "Enabled", body: "Queue solver loops and overnight design exploration from Caspian." },
        { title: "Guardrails", meta: "Operator review", body: "Autonomous runs remain visible but do not crowd the modeling canvas." },
      ])}
    `;
  },
};

export const sessionManagementPanel = {
  id: "session-management",
  title: "Session Management",
  summary: "Checkpoints, restores, logs, and workspace snapshots.",
  sectionKeys: ["checkpoints", "sessions", "logs"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">State</p>
        <h2>Session Management</h2>
        <p>Checkpoints and restoration tools are background safety systems for the whole workspace.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Persistence",
          title: "Checkpoints and Logs",
          description: "Checkpoint and log settings appear here when available.",
          keys: ["checkpoints", "sessions", "logs"],
        },
      ])}
      ${fallbackGrid([
        { title: "Checkpoints", meta: "Background", body: "Save and restore workspace state without using a main CAD panel." },
        { title: "Logs", meta: "Developer-ready", body: "Runtime logs are part of diagnostics and session recovery." },
      ])}
    `;
  },
};

export const aiTrainingPanel = {
  id: "ai-training",
  title: "AI Training",
  summary: "Self-improvement loop, pattern library, and predictor behavior.",
  sectionKeys: ["self_improvement", "training", "patterns", "predictor"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Learning</p>
        <h2>AI Training and Pattern Learning</h2>
        <p>The self-improvement system now lives as a configuration and diagnostics area instead of a front-line CAD panel.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Learning Loop",
          title: "Predictors and Pattern Library",
          description: "Training, pattern matching, and predictor configuration appear here.",
          keys: ["self_improvement", "training", "patterns", "predictor"],
        },
      ])}
      ${fallbackGrid([
        { title: "Pre-solver Predictor", meta: "Assistive", body: "Learns from prior simulations to guide early design choices." },
        { title: "Pattern Library", meta: "Searchable", body: "Stores recurring geometry and solver motifs for reuse." },
      ])}
    `;
  },
};

export const exportDefaultsPanel = {
  id: "export-defaults",
  title: "Export Defaults",
  summary: "STL, VDB, native .kaiju, reports, and build cards.",
  sectionKeys: ["export", "reports", "manufacturing"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Output</p>
        <h2>Export Defaults</h2>
        <p>Keep export behavior consistent across direct toolbar exports, node graph outputs, and Caspian build plans.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Defaults",
          title: "Formats and Reports",
          description: "Schema-backed export and report defaults appear here.",
          keys: ["export", "reports", "manufacturing"],
        },
      ])}
    `;
  },
};

export const materialDatabasePanel = {
  id: "material-database",
  title: "Material Database",
  summary: "Browse, add, and validate engineering material records.",
  sectionKeys: ["materials", "material_database"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Engineering Data</p>
        <h2>Material Database</h2>
        <p>Material data drives FEA yield checks, thermal behavior, cost estimates, and manufacturing profiles.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Materials",
          title: "Material Records",
          description: "Material database configuration appears here when available.",
          keys: ["materials", "material_database"],
        },
      ])}
      ${fallbackGrid([
        { title: "Structural", meta: "Yield and density", body: "Yield strength, density, modulus, fatigue notes, and process compatibility." },
        { title: "Thermal", meta: "Conductivity", body: "Heat transfer and thermal expansion data for CHT and thermal stress." },
      ])}
    `;
  },
};

export const standardsCompliancePanel = {
  id: "standards-compliance",
  title: "Standards & Compliance",
  summary: "ISO, ASTM, material/process rules, and validation references.",
  sectionKeys: ["standards", "compliance", "rules"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Validation</p>
        <h2>Standards and Compliance</h2>
        <p>Central place for standards references and rules used by smart tools and engineering checks.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Standards",
          title: "Compliance Rules",
          description: "ISO/ASTM and internal engineering rules appear here when present.",
          keys: ["standards", "compliance", "rules"],
        },
      ])}
      ${fallbackGrid([
        { title: "ISO/ASTM", meta: "Reference", body: "Standards lookup feeds fasteners, materials, tolerances, and manufacturing checks." },
        { title: "Design Rules", meta: "Active", body: "Rule engine constraints are summarized here for operator review." },
      ])}
    `;
  },
};

export const developerPanel = {
  id: "developer",
  title: "Developer",
  summary: "gRPC endpoints, browser tools, API keys, and diagnostics.",
  sectionKeys: ["developer", "grpc", "browser", "web", "logs"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Diagnostics</p>
        <h2>Developer Tools</h2>
        <p>Browser panel, gRPC endpoint settings, logs, and low-level service switches are developer controls now.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Runtime",
          title: "Services and Diagnostics",
          description: "Developer, browser, web, gRPC, and log settings appear here.",
          keys: ["developer", "grpc", "browser", "web", "logs"],
        },
      ])}
      ${fallbackGrid([
        { title: "Geometry gRPC", meta: "localhost:5050", body: "Geometry server endpoint configuration and diagnostics." },
        { title: "Browser Tools", meta: "Background", body: "Browser automation and web tools are available through Caspian, not a main CAD pane." },
      ])}
    `;
  },
};

export const dangerZonePanel = {
  id: "danger-zone",
  title: "Danger Zone",
  summary: "Reset, destructive actions, and safety-gated maintenance.",
  sectionKeys: ["danger_zone", "reset"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Protected</p>
        <h2>Danger Zone</h2>
        <p>Destructive actions stay isolated behind a dedicated settings section.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Reset",
          title: "Protected Maintenance",
          description: "Danger-zone settings appear here if the schema exposes them.",
          keys: ["danger_zone", "reset"],
        },
      ])}
      <section class="settings-group">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Safety Gate</p>
            <h2>Manual Confirmation Required</h2>
          </div>
          <p>No destructive action is executed from this static card. Runtime reset still uses the explicit Reset Defaults button above.</p>
        </header>
      </section>
    `;
  },
};
