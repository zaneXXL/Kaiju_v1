import { createAiBarPanel, detectSpecMode } from "./panels/ai-bar.js";
import { createExportPanel } from "./panels/export-panel.js";
import { createModelTreePanel } from "./panels/model-tree.js";
import { createNodeGraphPanel } from "./panels/node-graph.js";
import { createPropertiesPanel } from "./panels/properties.js";
import { createSimulationPanel } from "./panels/simulation.js";
import { createToolbarPanel } from "./panels/toolbar.js";
import { createShortcutsPanel } from "./panels/shortcuts-panel.js";
import { createTemplatesPanel } from "./panels/templates-panel.js";
import { createPluginsPanel } from "./panels/plugins-panel.js";
import { createModalPanel } from "./panels/modal-panel.js";
import { createCoupledPanel } from "./panels/coupled-panel.js";
import { createTopologyPanel } from "./panels/topology-panel.js";
import { createToolpathPanel } from "./panels/toolpath-panel.js";
import { createMemoryPanel } from "./panels/memory-panel.js";
import { createBrowserPanel } from "./panels/browser-panel.js";
import { createVoicePanel } from "./panels/voice-panel.js";
import { createWebSearchPanel } from "./panels/web-search-panel.js";
import { createCheckpointPanel } from "./panels/checkpoint-panel.js";
import { createTodoPanel } from "./panels/todo-panel.js";
import { createAssemblyPanel } from "./panels/assembly-panel.js";
import { createMaterialBrowserPanel } from "./panels/material-browser.js";
import { createSmartToolsPanel } from "./panels/smart-tools-panel.js";
import { createInterrogationPanel } from "./panels/interrogation-panel.js";
import { createMassPropertiesPanel } from "./panels/mass-properties.js";
import { createSchedulerPanel } from "./panels/scheduler-panel.js";
import { createSelfImprovementPanel } from "./panels/self-improvement-panel.js";
import { createProductBuilderPanel } from "./panels/product-builder-panel.js";
import { createReferenceCemPanel } from "./panels/cem-reference-panel.js";
import { createContextGraphPanel } from "./panels/context-graph-panel.js";
import { createBomPanel } from "./panels/bom-panel.js";
import { createImageGenPanel } from "./panels/image-gen-panel.js";
import { createFeaPanel } from "./panels/fea-panel.js";
import { createCfdPanel } from "./panels/cfd-panel.js";
import { createAdvancedVizPanel } from "./panels/advanced-viz-panel.js";
import { createGenerativeUiPanel } from "./panels/generative-ui.js";
import { createCapabilitiesPanel } from "./panels/capabilities-panel.js";
import { MAIN_WORKSPACE_MODULES, renderBackgroundPanelRegistry, renderModuleNav } from "./layout/shell.js";
import { fetchMeshPreview, pingGeometryServer } from "./services/geometry-client.js";
import { MeshStreamService } from "./services/mesh-stream.js";
import { WsClient } from "./services/ws-client.js";
import { sendBrowserNavigate, sendBrowserScrape, sendBrowserScreenshot, sendWebRead, sendWebSearch } from "./services/browser-client.js";
import { sendAssemblyBillOfMaterials, sendAssemblyCameraUpdate, sendAssemblyConstrain, sendAssemblyCreate, sendAssemblyExplode, sendAssemblyIsolate, sendAssemblyLoad, sendAssemblySetLod, sendAssemblySetMemoryBudget, sendAssemblySetVisibility, sendAssemblyUnload } from "./services/assembly-client.js";
import { sendCheckpointList, sendCheckpointRestore, sendCheckpointSave } from "./services/checkpoint-client.js";
import { sendContextGraphAddNode, sendContextGraphAutoLearn, sendContextGraphQuery, sendContextGraphSuggest, sendContextGraphVisualize } from "./services/context-graph-client.js";
import { sendPatternFind, sendPatternList, sendSelfImprovePredict, sendSelfImproveRetrain, sendSelfImproveSuggest } from "./services/self-improvement-client.js";
import { sendProductBuild, sendProductIterate, sendProductPlan, sendProductValidate } from "./services/product-builder-client.js";
import { sendMemoryList, sendMemoryRecall, sendMemoryStore } from "./services/memory-client.js";
import { sendToolpathRequest } from "./services/manufacturing-client.js";
import { fetchSimulationField } from "./services/simulation-client.js";
import { sendVoiceSynthesize, sendVoiceTranscribe } from "./services/voice-client.js";
import { applyTheme, toggleTheme } from "./utils/theme.js";
import { bindKeybindings } from "./utils/keybindings.js";
import { installProductionGuards, normalizeFrontendError, showProductionToast } from "./runtime/production-guard.js";
import { KaijuScene } from "./viewport/scene.js";
import { AISelector } from "./viewport/ai-selector.js";

const appRoot = document.getElementById("app");
const initialTheme = applyTheme("dark");
installProductionGuards({
  onReport: (payload) => {
    try {
      console.warn("[Kaiju Production Guard]", payload);
    } catch {
      /* console unavailable */
    }
  }
});

function nowLabel() {
  return new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date());
}

function escapeHtml(value = "") {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  })[char]);
}

function createStore(initialState) {
  let state = structuredClone(initialState);
  const listeners = new Set();
  return {
    get() { return state; },
    set(updater) {
      state = typeof updater === "function" ? updater(state) : updater;
      listeners.forEach((l) => l(state));
    },
    subscribe(listener) {
      listeners.add(listener);
      listener(state);
      return () => listeners.delete(listener);
    }
  };
}

const store = createStore({
  theme: initialTheme,
  connection: { ai: "connecting", geometry: "connecting", mesh: "offline" },
  objects: {}, objectOrder: [], selectedId: null, spatialSelection: null,
  simulationOverlay: null,
  feed: [], exports: [], timeline: [],
  assembly: { active: null, bom: null, loadingReport: null, explodeFactor: 0 },
  manipulator: { mode: "select", snap: true, gridSpacing: 5, angleSnapDeg: 15 },
  selectionMode: "object",
  measurements: [],
  reports: {
    gslPlan: null, audit: null, performance: null, critique: null, cadSearchResults: [], partSearchResults: [],
    modalResult: null, coupledResult: null, transientResult: null, topologyResult: null, chtResult: null,
    toolpathResult: null, kinematicsResult: null, materialsResult: null, feaResult: null, cfdResult: null,
    browserResult: null, memoryResult: null, voiceResult: null, webResult: null, imageResult: null,
    checkpointResult: null, todoResult: null, optionalSkillsResult: null, caspianSubsystemResult: null,
    simProgress: null,
    contextGraphResult: null, contextGraphVisualization: null, contextGraphSuggestions: null, contextGraphIndex: null,
    assemblyResult: null, bomResult: null,
    smartToolResult: null, standardsResult: null, smartToolsCatalog: null,
    interrogationResult: null, interrogationHistory: [], massPropertiesResult: null, fitAnalysisResult: null,
    schedulerResult: null, overnightResult: null, taskAutomationResult: null, aiClickCommandResult: null,
    selfImprovementResult: null, patternLibraryResult: null, productBuilderResult: null,
    referenceCemCatalog: null, referenceCemResult: null, autonomousDesignResult: null, cemRoute: null
  },
  workflow: { nodes: [], running: false }
});

/* ── SVG icon helpers — modern stroked icon set (lucide-flavoured) ── */
const svg = (path, vb = "0 0 24 24") =>
  `<svg viewBox="${vb}" xmlns="http://www.w3.org/2000/svg" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${path}</svg>`;

const ICONS = {
  /* navigation */
  sel:    svg('<path d="M5 3l6 14 2.5-6L20 9z"/>'),
  move:   svg('<path d="M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>'),
  orbit:  svg('<circle cx="12" cy="12" r="3"/><path d="M3.5 12a8.5 8.5 0 0 0 17 0 8.5 8.5 0 0 0-17 0"/><path d="M12 3.5c4 0 7 3.8 7 8.5s-3 8.5-7 8.5"/>'),

  /* primitives */
  sphere: svg('<circle cx="12" cy="12" r="8"/><ellipse cx="12" cy="12" rx="8" ry="3"/><ellipse cx="12" cy="12" rx="3" ry="8"/>'),
  box:    svg('<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M12 12l8-4.5M12 12v9M12 12L4 7.5"/>'),
  cyl:    svg('<ellipse cx="12" cy="6" rx="7" ry="2.5"/><path d="M5 6v12"/><path d="M19 6v12"/><ellipse cx="12" cy="18" rx="7" ry="2.5"/>'),

  /* operations */
  shell:  svg('<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4.5"/>'),
  gyroid: svg('<path d="M3 9c3-5 6-5 9 0s6 5 9 0"/><path d="M3 15c3-5 6-5 9 0s6 5 9 0"/>'),
  bool:   svg('<circle cx="9" cy="12" r="6"/><circle cx="15" cy="12" r="6"/>'),

  /* viewport actions */
  fit:    svg('<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/><circle cx="12" cy="12" r="2"/>'),
  grid:   svg('<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>'),
  theme:  svg('<path d="M12 3a9 9 0 1 0 9 9 7 7 0 0 1-9-9z"/>'),
  settings: svg('<circle cx="12" cy="12" r="3.2"/><path d="M19.4 15a1.8 1.8 0 0 0 .36 1.98l.04.04a2 2 0 1 1-2.82 2.82l-.04-.04a1.8 1.8 0 0 0-1.98-.36 1.8 1.8 0 0 0-1.1 1.66V21a2 2 0 1 1-4 0v-.06a1.8 1.8 0 0 0-1.1-1.66 1.8 1.8 0 0 0-1.98.36l-.04.04a2 2 0 1 1-2.82-2.82l.04-.04A1.8 1.8 0 0 0 4.6 15a1.8 1.8 0 0 0-1.66-1.1H2.9a2 2 0 1 1 0-4h.04A1.8 1.8 0 0 0 4.6 8a1.8 1.8 0 0 0-.36-1.98L4.2 6a2 2 0 1 1 2.82-2.82l.04.04A1.8 1.8 0 0 0 9.04 3.6a1.8 1.8 0 0 0 1.1-1.66V1.9a2 2 0 1 1 4 0v.04a1.8 1.8 0 0 0 1.1 1.66 1.8 1.8 0 0 0 1.98-.36l.04-.04A2 2 0 1 1 20.08 6l-.04.04A1.8 1.8 0 0 0 19.4 8c.18.75.9 1.1 1.66 1.1h.04a2 2 0 1 1 0 4h-.04A1.8 1.8 0 0 0 19.4 15z"/>'),
  refresh:svg('<path d="M21 12a9 9 0 1 1-3-6.7"/><path d="M21 4v5h-5"/>'),
  search: svg('<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>'),
  plus:   svg('<path d="M12 5v14M5 12h14"/>'),
  save:   svg('<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><path d="M17 21v-8H7v8M7 3v5h8"/>'),
  load:   svg('<path d="M3 7l2-2h5l2 2h9v12a2 2 0 0 1-2 2H3z"/>'),
  help:   svg('<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 0 1 5 0c0 2-2.5 2-2.5 4"/><path d="M12 17.5v.1"/>'),
  tree:   svg('<path d="M5 3v18M5 7h7a3 3 0 0 1 3 3v0M5 14h7a3 3 0 0 1 3 3v0"/><circle cx="5" cy="3" r="1.5"/><circle cx="15" cy="10" r="1.5"/><circle cx="15" cy="17" r="1.5"/>'),
  power:  svg('<path d="M12 3v10"/><path d="M5.6 7.6a8 8 0 1 0 12.8 0"/>'),

  /* mini */
  focus:  svg('<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="9"/>'),
  reload: svg('<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/>'),
  copy:   svg('<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>'),
  trash:  svg('<path d="M4 7h16"/><path d="M10 11v6M14 11v6"/><path d="M5 7l1 13a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-13"/><path d="M9 7V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v3"/>'),
};

/* ── Shell HTML ───────────────────────────────────────── */
appRoot.innerHTML = `
<div class="kaiju-shell">

  <!-- TOP BAR -->
  <header class="topbar">
    <div class="kaiju-logo-standalone" aria-label="Kaiju">
      <img src="/assets/brand/kaiju-logo.png" alt="Kaiju logo">
    </div>
    <details class="workspace-menu" data-workspace-menu>
      <summary class="workspace-menu-trigger" aria-label="Open workspace layout menu">
        <span class="menu-button-icon" aria-hidden="true"><span></span><span></span><span></span></span>
        <span class="workspace-menu-copy">
          <strong>Menu</strong>
        <p>LCEM · WORKSPACE</p>
        </span>
      </summary>
      <div class="workspace-menu-panel">
        <div class="workspace-tool-menu" data-role="workspace-tool-menu"></div>
      </div>
    </details>

    <nav class="module-nav" aria-label="Modules">
      ${renderModuleNav(MAIN_WORKSPACE_MODULES)}
    </nav>

    <div class="topbar-meta">
      <button type="button" class="tb-btn tb-toggle" data-viewport-action="tree" aria-pressed="true" title="Toggle model tree">${ICONS.tree}<span>Tree</span></button>
      <button type="button" class="tb-btn" data-viewport-action="help" title="Open help">${ICONS.help}<span>Help</span></button>
      <button type="button" class="tb-btn" data-viewport-action="fit">${ICONS.fit}<span>Fit</span></button>
      <button type="button" class="tb-btn tb-toggle" data-viewport-action="grid" aria-pressed="true" title="Hide grid (G)">${ICONS.grid}<span>Grid</span></button>
      <button type="button" class="tb-btn" data-viewport-action="theme">${ICONS.theme}<span>Theme</span></button>
      <button type="button" class="tb-btn tb-settings" data-viewport-action="settings" title="Open settings">${ICONS.settings}<span>Settings</span></button>
    </div>
  </header>

  <!-- WORKSPACE -->
  <div class="workspace-grid">

    <!-- ICON STRIP -->
    <aside class="icon-strip" id="icon-strip-panel"></aside>

    <!-- LEFT PANEL — model tree -->
    <aside class="left-panel">
      <section class="panel" id="model-tree-panel"></section>
    </aside>

    <!-- CENTER — viewport + node graph -->
    <main class="workspace-main">

      <!-- VIEWPORT -->
      <section class="viewport-shell" id="viewport-panel">
        <div class="viewport-stage">
          <div class="viewport-canvas" id="viewport-canvas"></div>

          <div class="viewport-overlay">
            <div class="vp-view-row">
              <div class="vp-mode-group" data-vp-group="projection">
                <button type="button" class="vp-mode-btn active" data-vp-mode="persp">PERSP</button>
                <button type="button" class="vp-mode-btn" data-vp-mode="top">TOP</button>
                <button type="button" class="vp-mode-btn" data-vp-mode="front">FRONT</button>
                <button type="button" class="vp-mode-btn" data-vp-mode="side">SIDE</button>
              </div>
              <div class="vp-mode-group" data-vp-group="shading">
                <button type="button" class="vp-mode-btn active" data-vp-mode="solid">SOLID</button>
                <button type="button" class="vp-mode-btn" data-vp-mode="wire">WIRE</button>
                <button type="button" class="vp-mode-btn" data-vp-mode="ghost">GHOST</button>
                <button type="button" class="vp-mode-btn" data-vp-mode="xray">XRAY</button>
              </div>
            </div>

            <div class="viewport-actions">
              <button type="button" class="icon-button" data-viewport-action="fit" title="Fit scene (F)">${ICONS.fit}</button>
              <button type="button" class="icon-button" data-viewport-action="grid" title="Toggle grid (G)">${ICONS.grid}</button>
              <button type="button" class="icon-button" data-viewport-action="settings" title="Open settings">${ICONS.settings}</button>
              <button type="button" class="icon-button" data-viewport-action="theme" title="Toggle theme">${ICONS.theme}</button>
            </div>
          </div>

          <div class="viewport-bottom-bar">
            <div class="viewport-card" id="viewport-selection" style="min-width:140px" hidden></div>
          </div>
          <div class="viewport-corner-panel viewport-corner-metrics" aria-label="Viewport mesh metrics">
            <span><b>VOXEL</b><strong>0.5mm</strong></span>
            <span><b>TRIS</b><strong data-role="corner-tris">0</strong></span>
            <span><b>VOL</b><strong data-role="corner-vol">-</strong></span>
          </div>
          <div class="viewport-corner-panel viewport-corner-xyz" aria-label="Viewport coordinates">
            <span><b>X</b><strong data-coordinate="x">0.0</strong></span>
            <span><b>Y</b><strong data-coordinate="y">0.0</strong></span>
            <span><b>Z</b><strong data-coordinate="z">0.0</strong></span>
          </div>
          <div class="viewport-sim-hud" id="viewport-sim-hud" hidden></div>
        </div>
      </section>

      <!-- NODE GRAPH -->
      <section id="node-graph-panel"></section>

      <!-- TOP-NAV WORKSPACE PAGES -->
      <section class="workspace-page-layer" id="workspace-page-layer" aria-live="polite">
        <div class="workspace-page-pane" id="ops-panel" data-page="ops" data-page-title="Operations"></div>
        <div class="workspace-page-pane" id="smart-tools-panel" data-page="smart-tools" data-page-title="Smart Tools"></div>
        <div class="workspace-page-pane" id="interrogation-page" data-page="interrogation" data-page-title="Design Interrogation">
          <div class="interrogation-page-grid">
            <div id="interrogation-panel"></div>
            <div id="mass-properties-panel"></div>
          </div>
        </div>
        <div class="workspace-page-pane" id="scheduler-panel" data-page="scheduler" data-page-title="AI Scheduling"></div>
        <div class="workspace-page-pane" id="self-improvement-panel" data-page="self-improvement" data-page-title="Self-Improvement"></div>
        <div class="workspace-page-pane" id="capabilities-panel" data-page="capabilities" data-page-title="CEM Lab"></div>
        <div class="workspace-page-pane" id="product-builder-panel" data-page="product-builder" data-page-title="Product Builder"></div>
        <div class="workspace-page-pane" id="reference-cem-panel" data-page="reference-cem" data-page-title="Reference CEM"></div>
        <div class="workspace-page-pane" id="properties-panel" data-page="properties" data-page-title="Properties"></div>
        <div class="workspace-page-pane" id="bom-panel" data-page="bom" data-page-title="Assembly BOM"></div>
        <div class="workspace-page-pane" id="simulation-panel" data-page="simulation" data-page-title="Simulation"></div>
        <div class="workspace-page-pane" id="advanced-viz-panel" data-page="advanced-viz" data-page-title="Advanced Visualization"></div>
        <div class="workspace-page-pane" id="sectors-panel" data-page="sectors" data-page-title="AI Sectors">
          <div class="panel-sector-board">
            <div id="modal-sector-panel"></div>
            <div id="coupled-sector-panel"></div>
            <div id="topology-sector-panel"></div>
            <div id="toolpath-sector-panel"></div>
            <div id="assembly-sector-panel"></div>
            <div id="material-sector-panel"></div>
            <div id="image-sector-panel"></div>
            <div id="fea-sector-panel"></div>
            <div id="cfd-sector-panel"></div>
            <div id="generative-sector-panel"></div>
          </div>
        </div>
        <div class="workspace-page-pane" id="export-panel" data-page="export" data-page-title="Export"></div>
        <div class="workspace-page-pane" id="templates-panel" data-page="templates" data-page-title="Templates"></div>
        <div class="workspace-page-pane" id="plugins-panel" data-page="plugins" data-page-title="Plugins"></div>
        <div class="workspace-page-pane" id="context-graph-panel" data-page="context" data-page-title="Context Graph"></div>
      </section>
      ${renderBackgroundPanelRegistry()}
    </main>

    <!-- RIGHT PANEL — tabbed -->
    <aside class="right-panel-container">
      <button type="button" class="right-collapse-toggle" data-layout-toggle="right" aria-label="Toggle right panel" aria-expanded="true">
        <span>AI</span>
      </button>
      <div class="right-content">
        <div class="rtab-pane active ai-only-pane" id="ai-panel"></div>
      </div>
    </aside>

  </div><!-- /workspace-grid -->

  <!-- STATUS BAR -->
  <footer class="kaiju-statusbar-legacy" hidden>
    <span class="sb-item sb-conn">● KAIJU · AI WORKSPACE</span>
    <span class="sb-item sb-bright" data-role="sb-mode">SEL</span>
    <span class="sb-item" data-role="sb-error"></span>
    <span class="sb-spacer"></span>
    <span class="sb-item sb-accent">PicoGK · ShapeKernel · OCCT · FreeCAD</span>
    <span class="sb-item" data-role="sb-fps">FPS —</span>
    <span class="sb-item" data-role="sb-verts">0 verts</span>
  </footer>
  <footer class="kaiju-statusbar-legacy" hidden>
    <span class="sb-item sb-conn">● KAIJU · AI WORKSPACE</span>
    <span class="sb-item sb-bright" data-role="sb-mode">SEL</span>
    <span class="sb-item" data-role="sb-error"></span>
    <span class="sb-spacer"></span>
    <span class="sb-item sb-accent">PicoGK · ShapeKernel · OCCT · FreeCAD</span>
    <span class="sb-item" data-role="sb-fps">FPS --</span>
    <span class="sb-item" data-role="sb-verts">0 verts</span>
  </footer>
  <footer class="kaiju-statusbar">
    <span class="sb-item sb-conn">Connected</span>
    <span class="sb-item sb-brand">KAIJU - AI WORKSPACE</span>
    <span class="sb-item sb-systems">
      <span class="status-chip" data-status-chip="ai"><span class="status-dot"></span><span>AI</span></span>
      <span class="status-chip" data-status-chip="geometry"><span class="status-dot"></span><span>GEO</span></span>
      <span class="status-chip" data-status-chip="mesh"><span class="status-dot"></span><span>MESH</span></span>
      <span class="chip" data-role="scene-stats">0 obj</span>
    </span>
    <span class="sb-item sb-context" data-role="sb-context">idle.workspace</span>
    <span class="sb-item sb-bright" data-role="sb-mode">SEL</span>
    <span class="sb-item" data-role="sb-error"></span>
    <span class="sb-spacer"></span>
    <span class="sb-item sb-accent">PicoGK - ShapeKernel</span>
    <span class="sb-item" data-role="sb-fps">FPS --</span>
    <span class="sb-item" data-role="sb-verts">0 verts</span>
  </footer>

</div>
`;

/* ── DOM references ───────────────────────────────────── */
document.querySelector(".workspace-menu-trigger > p")?.remove();

const viewportCanvas    = document.getElementById("viewport-canvas");
const viewportStage     = document.querySelector(".viewport-stage");
const viewportSummary   = document.getElementById("viewport-summary");
const viewportSelection = document.getElementById("viewport-selection");
const viewportSimHud    = document.getElementById("viewport-sim-hud");
const sceneStatsChip    = document.querySelector("[data-role='scene-stats']");
const cornerTris        = document.querySelector("[data-role='corner-tris']");
const cornerVol         = document.querySelector("[data-role='corner-vol']");
const gridToggleButtons = document.querySelectorAll("[data-viewport-action='grid']");
const treeToggleButtons = document.querySelectorAll("[data-viewport-action='tree']");
const activeStatusbar   = document.querySelector(".kaiju-statusbar:not(.kaiju-statusbar-legacy)");
const sbVerts           = activeStatusbar?.querySelector("[data-role='sb-verts']");
const sbFps             = activeStatusbar?.querySelector("[data-role='sb-fps']");
const sbError           = activeStatusbar?.querySelector("[data-role='sb-error']");
const sbContext         = activeStatusbar?.querySelector("[data-role='sb-context']");
const sbMode            = activeStatusbar?.querySelector("[data-role='sb-mode']");
const statusChips = {
  ai:       document.querySelector("[data-status-chip='ai']"),
  geometry: document.querySelector("[data-status-chip='geometry']"),
  mesh:     document.querySelector("[data-status-chip='mesh']"),
};

/* ── Viewport mode buttons (decorative, no scene binding needed) ── */
document.querySelectorAll("[data-vp-group]").forEach((group) => {
  group.querySelectorAll(".vp-mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      group.querySelectorAll(".vp-mode-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const mode = btn.dataset.vpMode;
      if (group.dataset.vpGroup === "projection") {
        scene.setViewMode(mode);
      } else if (group.dataset.vpGroup === "shading") {
        scene.setShadingMode(mode);
      }
    });
  });
});

/* ── Right-panel tab switching ────────────────────────── */
const rtabs  = document.querySelectorAll(".rtab");
const pagePanes = document.querySelectorAll(".workspace-page-pane");
const moduleButtons = document.querySelectorAll(".mod-btn");

function activateWorkspacePage(pageName = "workspace") {
  const normalized = pageName === "ai" ? "workspace" : pageName;
  const isPage = normalized && normalized !== "workspace";
  document.body.dataset.workspacePage = normalized || "workspace";
  document.body.classList.toggle("workspace-page-open", !!isPage);
  pagePanes.forEach((pane) => pane.classList.toggle("active", pane.dataset.page === normalized));
  if (isPage) document.body.classList.remove("workflow-open");
  emitCaspianEvent("panel.changed", { page: normalized || "workspace", panel: document.querySelector(".mod-btn.active")?.dataset.module || "workspace" });
  scheduleCaspianContextSync("page_changed");
}

function activateRightTab(tabName) {
  document.body.dataset.rightTab = "ai";
  if (tabName === "ai") return;
  if (tabName) activateModule(tabName);
  activateWorkspacePage(tabName || "workspace");
}

function activateModule(moduleName) {
  moduleButtons.forEach((btn) => btn.classList.toggle("active", btn.dataset.module === moduleName));
  emitCaspianEvent("panel.changed", { page: document.body.dataset.workspacePage || "workspace", panel: moduleName || "workspace" });
  scheduleCaspianContextSync("panel_changed");
}

const workspaceMenu = document.querySelector("[data-workspace-menu]");
const layoutToggles = document.querySelectorAll("[data-layout-toggle]");

document.body.dataset.rightTab = "ai";

function setWorkflowOpen(open, syncModule = true) {
  document.body.classList.toggle("workflow-open", open);
  if (open) activateWorkspacePage("workspace");
  if (syncModule) activateModule(open ? "workflow" : "workspace");
  layoutToggles.forEach((button) => {
    if (button.dataset.layoutToggle === "workflow") button.setAttribute("aria-pressed", String(open));
  });
  emitCaspianEvent("panel.changed", { page: "workspace", panel: open ? "workflow" : "workspace", workflow_open: open });
  scheduleCaspianContextSync("workflow_toggle");
}

function updateLayoutToggles() {
  const states = {
    left: !document.body.classList.contains("left-panel-collapsed"),
    strip: !document.body.classList.contains("tool-strip-collapsed"),
    right: !document.body.classList.contains("right-panel-collapsed"),
    workflow: document.body.classList.contains("workflow-open"),
  };

  layoutToggles.forEach((button) => {
    const key = button.dataset.layoutToggle;
    if (!key || !(key in states)) return;
    button.setAttribute("aria-pressed", String(states[key]));
    if (key === "right") button.setAttribute("aria-expanded", String(states[key]));
  });
  treeToggleButtons.forEach((button) => {
    button.setAttribute("aria-pressed", String(states.left));
    button.title = states.left ? "Hide model tree" : "Show model tree";
  });
}

function resizeWorkspaceAfterLayoutChange() {
  requestAnimationFrame(() => scene.resize?.());
  window.setTimeout(() => scene.resize?.(), 260);
}

function toggleLayoutPanel(target) {
  if (target === "workflow") {
    setWorkflowOpen(!document.body.classList.contains("workflow-open"));
  } else if (target === "left") {
    document.body.classList.toggle("left-panel-collapsed");
  } else if (target === "strip") {
    document.body.classList.toggle("tool-strip-collapsed");
  } else if (target === "right") {
    document.body.classList.toggle("right-panel-collapsed");
  }

  updateLayoutToggles();
  workspaceMenu?.removeAttribute("open");
  resizeWorkspaceAfterLayoutChange();
}

layoutToggles.forEach((button) => {
  button.addEventListener("click", () => toggleLayoutPanel(button.dataset.layoutToggle));
});
updateLayoutToggles();

rtabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    setWorkflowOpen(false, false);
    activateRightTab(tab.dataset.rtab);
    if (tab.dataset.rtab === "simulation") activateModule("simulation");
    else if (tab.dataset.rtab === "sectors") activateModule("sectors");
    else if (tab.dataset.rtab === "export") activateModule("export");
    else activateModule("workspace");
  });
});

/* ── Services ─────────────────────────────────────────── */
const aiSocket   = new WsClient(import.meta.env.VITE_AI_WS_URL ?? "ws://127.0.0.1:5051/ai", { name: "AI orchestrator" });
let aiHandshakeReady = false;
let aiHandshakeTimer = 0;
const meshStream = new MeshStreamService();
meshStream.addEventListener("mesh", (e) => {
  const streamed = e.detail;
  upsertObject({
    objectId: streamed.shapeId,
    label: streamed.label || `Shape ${streamed.shapeId.substring(0, 6)}`,
    mesh: {
      vertices: streamed.vertices || [],
      faces: streamed.faces || []
    },
    volumeCubicMm: store.get().objects[streamed.shapeId]?.volumeCubicMm ?? 0,
    bounds: store.get().objects[streamed.shapeId]?.bounds ?? null
  }, `mesh_stream_${streamed.lod || "fine"}`, { history: false });
  pushTimeline("Mesh Stream", `Rendered progressive ${streamed.lod || "fine"} mesh detail for ${streamed.shapeId}.`);
});
const scene      = new KaijuScene(viewportCanvas, { theme: initialTheme, onSelect: (sel) => selectObject(sel) });
const shortcutsPanel = createShortcutsPanel(document.body, {
  onOpen: () => pushTimeline("Help", "Shortcuts overlay opened."),
});
const aiSelector = new AISelector(viewportStage, {
  screenToWorld: (point) => ({
    x: (Number(point.x) - 0.5) * 220,
    y: 0,
    z: (0.5 - Number(point.y)) * 220,
  })
});
let lastAssemblyCameraUpdateMs = 0;

aiSelector.addEventListener("select", (event) => {
  const selection = event.detail || {};
  store.set((s) => ({ ...s, spatialSelection: selection }));
  emitCaspianEvent("shape.selected", {
    shape_id: selection.objectId || "",
    selection,
    scene: buildCaspianContextSnapshot(),
  });
  pushTimeline("AI Selector", `Selected viewport target for ${selection.objectId || "new geometry"}.`);
});

aiSelector.addEventListener("command", (event) => {
  const detail = event.detail || {};
  aiSocket.send({ type: "ai_click_command", instruction: detail.instruction, selection: detail.selection, execute: true });
  pushFeed("user", "AI Click Command", detail);
  pushTimeline("AI Selector", detail.instruction || "Click command submitted.");
});

scene.addEventListener("frame-stats", (event) => {
  const fps = Number(event.detail?.fps ?? 0);
  if (sbFps && Number.isFinite(fps)) sbFps.textContent = `FPS ${fps}`;
  if (event.detail?.camera) updateViewportCoordinates(event.detail.camera);
  const state = store.get();
  const hasAssembly = Object.keys(state.assembly?.active?.components || {}).length > 0;
  const now = performance.now();
  if (hasAssembly && event.detail?.camera && now - lastAssemblyCameraUpdateMs > 10000) {
    lastAssemblyCameraUpdateMs = now;
    sendAssemblyCameraUpdate(aiSocket, { camera: event.detail.camera, focusIds: [state.selectedId].filter(Boolean) });
  }
});

let lastViewportHoverEmit = 0;
viewportStage?.addEventListener("pointermove", (event) => {
  const now = performance.now();
  if (now - lastViewportHoverEmit < 650) return;
  lastViewportHoverEmit = now;
  emitCaspianEvent("viewport.hover", {
    shape_id: selectedShapeId(),
    screen: { x: event.clientX, y: event.clientY },
    page: document.body.dataset.workspacePage || "workspace",
  });
});

scene.addEventListener("manipulator-mode", (event) => {
  const mode = event.detail?.mode || "select";
  store.set((s) => ({ ...s, manipulator: { ...s.manipulator, mode } }));
  if (sbMode) sbMode.textContent = mode.slice(0, 4).toUpperCase();
});

scene.addEventListener("manipulator-transform", (event) => {
  if (sbMode && event.detail?.label) sbMode.textContent = event.detail.label;
});

scene.addEventListener("measurement", (event) => {
  store.set((s) => ({ ...s, measurements: [...s.measurements.slice(-19), event.detail] }));
  pushFeed("system", "Measurement", event.detail.summary || event.detail.label || event.detail);
});

scene.addEventListener("manipulator-command", (event) => {
  const command = event.detail || {};
  if (!command.objectId && !command.object_id) return;
  pushTimeline("Manipulator", `${command.type || "manipulator"} on ${command.objectId || command.object_id}.`);
  if (["manipulator_transform", "manipulator_extrude", "manipulator_fillet", "manipulator_dimension"].includes(command.type)) {
    aiSocket.send(command);
  }
});

function syncGridControls(visible = scene.gridVisible) {
  document.body.classList.toggle("grid-hidden", !visible);
  viewportStage?.classList.toggle("grid-hidden", !visible);
  gridToggleButtons.forEach((button) => {
    button.setAttribute("aria-pressed", String(visible));
    button.dataset.state = visible ? "on" : "off";
    button.title = visible ? "Hide grid (G)" : "Show grid (G)";
  });
}

function toggleGridVisibility() {
  const visible = scene.toggleGrid();
  syncGridControls(visible);
  pushTimeline("Viewport", visible ? "Grid shown." : "Grid hidden.");
}

syncGridControls(scene.gridVisible);

const viewportHistory = {
  undo: [],
  redo: [],
  limit: 16,
  restoring: false
};

function snapshotViewportState(source = store.get()) {
  return {
    objects: structuredClone(source.objects ?? {}),
    objectOrder: [...(source.objectOrder ?? [])],
    selectedId: source.selectedId ?? null,
    spatialSelection: structuredClone(source.spatialSelection ?? null)
  };
}

function pushViewportHistory(label = "Viewport") {
  if (viewportHistory.restoring) return;
  viewportHistory.undo.push({ label, snapshot: snapshotViewportState() });
  if (viewportHistory.undo.length > viewportHistory.limit) viewportHistory.undo.shift();
  viewportHistory.redo = [];
}

function restoreViewportSnapshot(snapshot, label = "Viewport") {
  if (!snapshot) return;
  viewportHistory.restoring = true;
  try {
    const objects = structuredClone(snapshot.objects ?? {});
    const objectOrder = [...(snapshot.objectOrder ?? [])];
    const objectIds = new Set(Object.keys(objects));

    store.set((state) => ({
      ...state,
      objects,
      objectOrder,
      selectedId: snapshot.selectedId ?? null,
      spatialSelection: structuredClone(snapshot.spatialSelection ?? null)
    }));

    Array.from(scene.objectMap.keys()).forEach((objectId) => {
      if (!objectIds.has(objectId)) scene.removeShape(objectId);
    });

    objectOrder.forEach((objectId) => {
      const object = objects[objectId];
      if (!object?.mesh) return;
      scene.addOrUpdateShape(object);
      scene.setShapeVisibility(objectId, !object.hidden);
    });

    scene.selectShape(snapshot.selectedId ?? null);
    syncSceneStats();
    pushTimeline(label, `${label} restored viewport geometry.`);
  } finally {
    viewportHistory.restoring = false;
  }
}

function undoViewport() {
  const entry = viewportHistory.undo.pop();
  if (!entry) {
    pushFeed("system", "Viewport Undo", "Nothing to undo.");
    return;
  }
  viewportHistory.redo.push({ label: entry.label, snapshot: snapshotViewportState() });
  restoreViewportSnapshot(entry.snapshot, "Undo");
}

function redoViewport() {
  const entry = viewportHistory.redo.pop();
  if (!entry) {
    pushFeed("system", "Viewport Redo", "Nothing to redo.");
    return;
  }
  viewportHistory.undo.push({ label: entry.label, snapshot: snapshotViewportState() });
  restoreViewportSnapshot(entry.snapshot, "Redo");
}

/* ── Store helpers ────────────────────────────────────── */
function cleanDisplayText(value) {
  return String(value ?? "")
    .replaceAll("Ã¢â‚¬â€", "-")
    .replaceAll("â€”", "-")
    .replaceAll("Ã¢â‚¬Â¦", "...")
    .replaceAll("â€¦", "...")
    .replaceAll("â€œ", '"')
    .replaceAll("â€", '"')
    .replaceAll("â€˜", "'")
    .replaceAll("â€™", "'");
}

function cleanFeedPayload(payload) {
  if (typeof payload === "string") return cleanDisplayText(payload);
  if (Array.isArray(payload)) return payload.map((item) => cleanFeedPayload(item));
  if (payload && typeof payload === "object") {
    return Object.fromEntries(Object.entries(payload).map(([key, value]) => [key, cleanFeedPayload(value)]));
  }
  return payload;
}

function pushFeed(kind, label, payload) {
  const cleanLabel = cleanDisplayText(label);
  const cleanPayload = cleanFeedPayload(payload);
  store.set((s) => ({ ...s, feed: [...s.feed, { kind, label: cleanLabel, payload: cleanPayload, time: nowLabel() }] }));
  if (kind === "error") {
    showProductionToast({ kind: "error", title: cleanLabel || "Kaiju Error", message: normalizeFrontendError(cleanPayload) });
  }
}
function pushTimeline(label, message) {
  store.set((s) => ({ ...s, timeline: [...s.timeline, { label, message, time: nowLabel() }] }));
}
function patchConnections(key, status) {
  store.set((s) => ({ ...s, connection: { ...s.connection, [key]: status } }));
}
function patchReport(key, value) {
  store.set((s) => ({ ...s, reports: { ...s.reports, [key]: value } }));
}
function patchObjectResult(shapeId, field, result) {
  if (!shapeId) return;
  store.set((s) => {
    const current = s.objects[shapeId];
    if (!current) return s;
    return { ...s, objects: { ...s.objects, [shapeId]: { ...current, [field]: result, lastEventLabel: field } } };
  });
}

function formatHudMetric(value, unit = "", digits = 2) {
  const number = Number(value);
  if (!Number.isFinite(number)) return null;
  const formatted = Math.abs(number) >= 100000 ? number.toExponential(2) : number.toFixed(digits);
  return `${formatted}${unit}`;
}

function addHudMetric(metrics, label, value, unit = "", digits = 2) {
  const formatted = formatHudMetric(value, unit, digits);
  if (formatted) metrics.push({ label, value: formatted });
}

function buildSimulationOverlayData(payload, shapeId) {
  const sim = payload?.simulation || payload || {};
  const visualization = payload?.visualization || sim.visualization || payload?.cem_report?.simulation?.visualization || {};
  const cfd = sim.cfd || (payload?.drag_coefficient || payload?.lift_coefficient ? payload : null);
  const fea = sim.fea || (payload?.max_von_mises_mpa || payload?.max_displacement_mm ? payload : null);
  const thermal = sim.thermal || (payload?.max_temperature_c || payload?.temperature_rise_c ? payload : null);
  const em = sim.electromagnetics || payload?.electromagnetics || payload?.electromagnetic_analysis || null;
  const metrics = [];

  addHudMetric(metrics, "CL", cfd?.lift_coefficient, "", 2);
  addHudMetric(metrics, "CD", cfd?.drag_coefficient, "", 3);
  addHudMetric(metrics, "Lift", cfd?.lift_force_n, " N", 1);
  addHudMetric(metrics, "Drag", cfd?.drag_force_n, " N", 1);
  addHudMetric(metrics, "Stress", fea?.max_von_mises_mpa, " MPa", 1);
  addHudMetric(metrics, "Safety", fea?.safety_factor, "x", 2);
  addHudMetric(metrics, "Defl.", fea?.max_displacement_mm, " mm", 2);
  addHudMetric(metrics, "Temp", thermal?.max_temperature_c, " C", 1);
  addHudMetric(metrics, "Loss", thermal?.total_losses_w, " W", 1);
  addHudMetric(metrics, "Eff.", em?.efficiency ? em.efficiency * 100 : null, "%", 1);
  addHudMetric(metrics, "Flux", em?.flux_density_t, " T", 2);

  const fields = (Array.isArray(visualization.fields) ? visualization.fields : [])
    .map((field) => field.label || field.name || field.profile)
    .filter(Boolean);
  if (!metrics.length && !fields.length) return null;
  return {
    shapeId,
    title: visualization.kind || payload?.route || payload?.type || "simulation",
    status: payload?.status || payload?.result?.status || "live",
    metrics: metrics.slice(0, 8),
    fields: fields.slice(0, 3),
    updated: nowLabel()
  };
}

async function hydrateSimulationFieldPayload(payload) {
  const clone = structuredClone(payload || {});
  const visualization = clone.visualization || clone.simulation?.visualization || clone.cem_report?.simulation?.visualization;
  const fields = Array.isArray(visualization?.fields) ? visualization.fields : [];
  await Promise.all(fields.map(async (field) => {
    const path = field.field_path || field.path || field.source_path;
    if (!path || field.samples) return;
    const fieldPayload = await fetchSimulationField(path);
    if (!fieldPayload) return;
    field.samples = Array.isArray(fieldPayload.samples) ? fieldPayload.samples : [];
    field.min_value = fieldPayload.min_value ?? field.min_value;
    field.max_value = fieldPayload.max_value ?? field.max_value;
    field.unit = fieldPayload.unit ?? field.unit;
    field.field_type = fieldPayload.field_type ?? field.field_type;
    field.loaded_from = fieldPayload.path || path;
  }));
  return clone;
}

function applySimulationVisuals(message, field = "simulationResult") {
  const payload = message?.result || message || {};
  const visualization = payload.visualization || payload.simulation?.visualization || payload.cem_report?.simulation?.visualization || {};
  const shapeId = visualization.primary_shape_id
    || payload.shape_id
    || payload.shapeId
    || payload.final_shape_id
    || payload.finalShapeId
    || selectedShapeId();
  if (shapeId) patchObjectResult(shapeId, field, payload);
  const overlay = buildSimulationOverlayData(payload, shapeId);
  if (overlay) store.set((s) => ({ ...s, simulationOverlay: overlay }));
  hydrateSimulationFieldPayload({ ...payload, shape_id: shapeId || payload.shape_id })
    .then((hydrated) => {
      window.requestAnimationFrame(() => {
        scene.applySimulationResult?.(hydrated);
      });
    })
    .catch((error) => {
      pushFeed("error", "Simulation Field", error.message || String(error));
      window.requestAnimationFrame(() => {
        scene.applySimulationResult?.({ ...payload, shape_id: shapeId || payload.shape_id });
      });
    });
}

function applySimulationOverlayRequest(request = {}) {
  const overlay = String(request.overlay || "").toLowerCase();
  const shapeId = request.shapeId || selectedShapeId();
  if (overlay === "clear") {
    scene.clearSimulationOverlays?.();
    pushTimeline("Simulation Overlay", "Cleared solver overlays from viewport.");
    return;
  }

  const payload = structuredClone(request.result || {});
  payload.shape_id = shapeId || payload.shape_id || payload.shapeId;
  const visualization = payload.visualization || {};
  const fields = Array.isArray(visualization.fields) ? visualization.fields : [];
  const preferred = fields.find((field) => {
    const haystack = `${field.name || ""} ${field.label || ""} ${field.profile || ""}`.toLowerCase();
    if (overlay.includes("stress") || overlay.includes("safety") || overlay.includes("deformed")) return haystack.includes("stress") || haystack.includes("mises");
    if (overlay.includes("disp")) return haystack.includes("disp");
    if (overlay.includes("pressure")) return haystack.includes("pressure");
    if (overlay.includes("velocity")) return haystack.includes("velocity") || haystack.includes("flow");
    return false;
  });
  if (preferred) {
    visualization.fields = [preferred, ...fields.filter((field) => field !== preferred)];
  }
  if (overlay.includes("stream") || overlay.includes("particle")) {
    visualization.streamlines = { ...(visualization.streamlines || {}), enabled: true, count: 96 };
  }
  payload.visualization = visualization;
  applySimulationVisuals(payload, request.solver === "cfd" ? "cfdResult" : "feaResult");
  pushTimeline("Simulation Overlay", `${overlay || "field"} overlay applied.`);
}
function selectedShapeId() {
  const state = store.get();
  return state.selectedId || state.objectOrder.at(-1) || "";
}

function latestSimulationDataset(state = store.get()) {
  const candidates = [
    state.reports?.cfdResult?.result || state.reports?.cfdResult,
    state.reports?.feaResult?.result || state.reports?.feaResult,
    state.reports?.chtResult?.result || state.reports?.chtResult,
    state.reports?.coupledResult?.result || state.reports?.coupledResult,
  ].filter(Boolean);
  for (const payload of candidates) {
    const visualization = payload.visualization || payload.simulation?.visualization || {};
    const field = (Array.isArray(visualization.fields) ? visualization.fields : [])
      .find((item) => item.field_path || item.path || item.source_path);
    const path = field?.field_path || field?.path || field?.source_path;
    if (path) {
      const base = import.meta.env.VITE_AUTH_HTTP_URL ?? "http://127.0.0.1:5053";
      return {
        path,
        url: `${base}/api/simulation/field?path=${encodeURIComponent(path)}&limit=24000`,
        type: path.toLowerCase().endsWith(".vtk") ? "vtk" : "field-json",
        mode: field.name?.includes("pressure") ? "contour" : "surface",
        label: field.label || field.name || "Solver field",
      };
    }
    const directPath = payload.vtk_path || payload.vtu_path || payload.surface_path || payload.frd_path;
    if (directPath) {
      return {
        path: directPath,
        url: directPath,
        type: directPath.toLowerCase().endsWith(".vtu") ? "vtu" : "vtk",
        mode: "surface",
        label: payload.summary || "Solver dataset",
      };
    }
  }
  return null;
}
function sendPhase5Command(type, payload = {}, label = "Phase 5") {
  aiSocket.send({ type, ...payload });
  pushFeed("user", label, payload);
  pushTimeline(label, `${type} requested.`);
}
function requireSelectedShape(label) {
  const shapeId = selectedShapeId();
  if (!shapeId) {
    pushFeed("error", label, "Select or create a shape first.");
    return "";
  }
  return shapeId;
}

function sceneSnapshotForInterrogation() {
  const state = store.get();
  return {
    selectedId: state.selectedId || state.objectOrder.at(-1) || "",
    objects: state.objectOrder.map((id) => {
      const object = state.objects[id] || {};
      return {
        id,
        objectId: id,
        shape_id: id,
        label: object.label || id,
        name: object.label || id,
        bounds: object.bounds || null,
        bbox: object.bounds || null,
        volume_cubic_mm: object.volumeCubicMm ?? object.volume_cubic_mm ?? 0,
        volumeCubicMm: object.volumeCubicMm ?? object.volume_cubic_mm ?? 0,
        material: object.materialKey || object.material || "aluminum_6061",
        visible: object.hidden !== true,
        triangle_count: object.triangleCount ?? Math.floor((object.mesh?.faces?.length || 0) / 3),
      };
    }).filter((item) => item.visible)
  };
}

let caspianContextTimer = 0;
let lastCaspianContextHash = "";

function buildCaspianContextSnapshot(source = store.get()) {
  const currentPage = document.body.dataset.workspacePage || "workspace";
  const activeModule = document.querySelector(".mod-btn.active")?.dataset.module || "workspace";
  const objects = source.objectOrder.map((id) => {
    const object = source.objects[id] || {};
    return {
      id,
      objectId: id,
      shape_id: id,
      label: object.label || id,
      dimensions: object.bounds || null,
      bounds: object.bounds || null,
      material: object.materialKey || object.material || "unknown",
      volume_cubic_mm: object.volumeCubicMm ?? object.volume_cubic_mm ?? 0,
      triangle_count: object.triangleCount ?? Math.floor((object.mesh?.faces?.length || 0) / 3),
      visible: object.hidden !== true,
      last_event: object.lastEventLabel || "",
    };
  });
  return {
    selectedId: source.selectedId || source.objectOrder.at(-1) || "",
    hoveredShapeId: source.spatialSelection?.objectId || source.selectedId || "",
    objects,
    workflow: { nodes: source.workflow?.nodes || [], running: !!source.workflow?.running },
    node_graph: { nodes: source.workflow?.nodes || [], selectedNodeId: source.workflow?.selectedNodeId || "" },
    reports: {
      feaResult: source.reports?.feaResult || null,
      cfdResult: source.reports?.cfdResult || null,
      simProgress: source.reports?.simProgress || null,
    },
    exports: source.exports || [],
    currentPage,
    currentPanel: activeModule,
    connection: source.connection,
  };
}

function emitCaspianEvent(eventType, payload = {}) {
  if (!eventType) return;
  aiSocket.send({
    type: "kaiju_event",
    event: {
      type: eventType,
      source: "gui",
      timestamp_utc: new Date().toISOString(),
      payload,
    }
  });
}

function emitCaspianContextSnapshot(reason = "state") {
  const snapshot = buildCaspianContextSnapshot();
  aiSocket.send({ type: "kaiju_context_snapshot", reason, snapshot });
  return snapshot;
}

function scheduleCaspianContextSync(reason = "state") {
  clearTimeout(caspianContextTimer);
  caspianContextTimer = window.setTimeout(() => {
    const snapshot = buildCaspianContextSnapshot();
    const hash = JSON.stringify({
      selectedId: snapshot.selectedId,
      objectCount: snapshot.objects.length,
      workflowCount: snapshot.workflow.nodes.length,
      currentPage: snapshot.currentPage,
      currentPanel: snapshot.currentPanel,
      lastFeaShape: snapshot.reports.feaResult?.shape_id || snapshot.reports.feaResult?.shapeId || "",
      lastCfdShape: snapshot.reports.cfdResult?.shape_id || snapshot.reports.cfdResult?.shapeId || "",
    });
    if (hash === lastCaspianContextHash) return;
    lastCaspianContextHash = hash;
    aiSocket.send({ type: "kaiju_context_snapshot", reason, snapshot });
  }, 140);
}

function downloadJsonReport(name, report) {
  const blob = new Blob([JSON.stringify(report || {}, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${name || "kaiju_interrogation"}_${Date.now()}.json`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

function openHelpPanel() {
  shortcutsPanel.open();
  pushFeed(
    "system",
    "KAIJU Help",
    [
      "Tree toggles the model tree on the left.",
      "Grid shows or hides the viewport grid.",
      "Fit frames every visible object in the scene.",
      "Settings opens provider, model, auth, tools, and dashboard configuration.",
      "Use the AI tab to generate geometry, run workflows, search CAD, or inspect selected shapes."
    ].join("\n")
  );
}

/* ── Scene stats → DOM ────────────────────────────────── */
function syncSceneStats() {
  const stats = scene.getSceneStats();
  const count = stats.objectCount;
  const tris  = Math.round(stats.triangleCount).toLocaleString();
  const verts = Math.round(stats.vertexCount ?? 0).toLocaleString();
  sceneStatsChip.textContent = `${count} obj · ${tris}t`;
  if (sbVerts) sbVerts.textContent = `${verts} verts`;
  if (cornerTris) cornerTris.textContent = tris;
}

function updateViewportCoordinates(point = {}) {
  ["x", "y", "z"].forEach((axis) => {
    const value = Number(point[axis] ?? 0);
    document.querySelectorAll(`[data-coordinate="${axis}"]`).forEach((node) => {
      node.textContent = Number.isFinite(value) ? value.toFixed(1) : "0.0";
    });
  });
}

/* ── Selection summary ────────────────────────────────── */
function summarizeSelection(state) {
  const selected = state.selectedId ? state.objects[state.selectedId] : null;
  if (!selected) {
    viewportSelection.hidden = true;
    viewportSelection.dataset.state = "empty";
    viewportSelection.textContent = "";
    if (cornerVol) cornerVol.textContent = "-";
    if (sbContext) sbContext.textContent = state.objectOrder.length ? "scene.ready" : "idle.workspace";
    return;
  }
  const pt = state.spatialSelection?.point;
  if (sbContext) sbContext.textContent = selected.label || selected.objectId;
  if (cornerVol) cornerVol.textContent = `${(selected.volumeCubicMm / 1000).toFixed(1)}cm³`;
  if (pt) updateViewportCoordinates(pt);
  viewportSelection.hidden = false;
  viewportSelection.dataset.state = "selected";
  viewportSelection.innerHTML = `
    <strong>${selected.label || selected.objectId}</strong>
    <p>${selected.objectId} · ${(selected.volumeCubicMm / 1000).toFixed(2)} cm³ · ${selected.triangleCount.toLocaleString()} tris${pt ? ` · ${pt.x.toFixed(1)}, ${pt.y.toFixed(1)}, ${pt.z.toFixed(1)}` : ""}</p>`;
}

function summarizeViewport(state) {
  if (!viewportSummary) return;
  const count = state.objectOrder.length;
  if (count === 0) {
    viewportSummary.innerHTML = `<strong>Viewport idle</strong><p>Create geometry from the toolbar or AI to begin streaming meshes.</p>`;
    return;
  }
  const latest = state.objects[state.objectOrder[state.objectOrder.length - 1]];
  viewportSummary.innerHTML = `
    <strong>${latest.label || latest.objectId}</strong>
    <p>${(latest.volumeCubicMm / 1000).toFixed(2)} cm³ · ${latest.triangleCount.toLocaleString()} tris</p>`;
}

/* ── Object management ────────────────────────────────── */
function summarizeSimulationHud(state) {
  if (!viewportSimHud) return;
  const overlay = state.simulationOverlay;
  const shapeMissing = overlay?.shapeId && !state.objects[overlay.shapeId];
  if (!overlay || shapeMissing) {
    viewportSimHud.hidden = true;
    viewportSimHud.innerHTML = "";
    return;
  }
  viewportSimHud.hidden = false;
  viewportSimHud.innerHTML = `
    <div class="sim-hud-head">
      <span>${escapeHtml(overlay.title).replaceAll("_", " ")}</span>
      <b>${escapeHtml(overlay.status || "live")}</b>
    </div>
    <div class="sim-hud-metrics">
      ${overlay.metrics.map((metric) => `
        <span><em>${escapeHtml(metric.label)}</em><strong>${escapeHtml(metric.value)}</strong></span>
      `).join("")}
    </div>
    ${overlay.fields.length ? `<p>Fields: ${overlay.fields.map(escapeHtml).join(" / ")}</p>` : ""}
  `;
}

function reorderObjects(fromId, toId) {
  store.set((state) => {
    const order = [...state.objectOrder];
    const fi = order.indexOf(fromId), ti = order.indexOf(toId);
    if (fi === -1 || ti === -1) return state;
    pushViewportHistory("Reorder");
    order.splice(ti, 0, order.splice(fi, 1)[0]);
    return { ...state, objectOrder: order };
  });
}

function selectObject(selection) {
  const state = store.get();
  const detail = typeof selection === "string" ? { objectId: selection } : selection || {};
  const nextId = detail.objectId || null;
  scene.selectShape(nextId);
  store.set({ ...state, selectedId: nextId, spatialSelection: nextId ? { objectId: nextId, point: detail.point ?? null, normal: detail.normal ?? null } : null });
  emitCaspianEvent("shape.selected", {
    shape_id: nextId || "",
    selection: detail,
    scene: buildCaspianContextSnapshot(),
  });
  scheduleCaspianContextSync("shape_selected");
  if (nextId && detail.point) aiSocket.send({ type: "spatial_select", selection: { objectId: nextId, point: detail.point, normal: detail.normal ?? null } });
}

function toggleObjectVisibility(objectId, visible) {
  if (!objectId) return;
  const currentObject = store.get().objects[objectId];
  if (!currentObject || currentObject.hidden === !visible) return;
  pushViewportHistory("Visibility");
  scene.setShapeVisibility(objectId, visible);
  store.set((state) => {
    const current = state.objects[objectId];
    if (!current) return state;
    return {
      ...state,
      objects: {
        ...state.objects,
        [objectId]: { ...current, hidden: !visible }
      }
    };
  });
}

function deleteShape(objectId) {
  const state = store.get();
  if (!objectId || !state.objects[objectId]) return;

  pushViewportHistory("Delete");
  const removed = state.objects[objectId];
  scene.removeShape(objectId);

  let nextSelectedId = null;
  store.set((current) => {
    const objects = { ...current.objects };
    delete objects[objectId];
    const objectOrder = current.objectOrder.filter((id) => id !== objectId);
    const selectedWasDeleted = current.selectedId === objectId;
    nextSelectedId = selectedWasDeleted ? objectOrder.at(-1) ?? null : current.selectedId;
    return {
      ...current,
      objects,
      objectOrder,
      selectedId: nextSelectedId,
      spatialSelection: selectedWasDeleted
        ? nextSelectedId ? { objectId: nextSelectedId, point: null, normal: null } : null
        : current.spatialSelection
    };
  });

  scene.selectShape(nextSelectedId);
  syncSceneStats();
  pushTimeline("Delete", `Removed ${removed.label || objectId}.`);
  scheduleCaspianContextSync("shape_deleted");
}

function deleteSelectedShape() {
  deleteShape(store.get().selectedId);
}

function upsertObject(payload, eventLabel = "geometry_ready", options = {}) {
  if (payload?.objectId && options.history !== false) pushViewportHistory(eventLabel);
  const triangleCount = Math.floor((payload.mesh?.faces?.length ?? 0) / 3);
  store.set((state) => {
    const current = state.objects[payload.objectId] ?? {};
    const objectOrder = state.objectOrder.includes(payload.objectId) ? state.objectOrder : [...state.objectOrder, payload.objectId];
    return {
      ...state,
      objects: { ...state.objects, [payload.objectId]: { ...current, objectId: payload.objectId, label: payload.label || current.label || payload.objectId, mesh: payload.mesh, volumeCubicMm: payload.volumeCubicMm ?? current.volumeCubicMm ?? 0, bounds: payload.bounds ?? current.bounds ?? null, triangleCount, hidden: !!current.hidden, lastEventLabel: eventLabel } },
      objectOrder,
      selectedId: state.selectedId ?? payload.objectId
    };
  });
  scene.addOrUpdateShape(payload);
  scene.setShapeVisibility(payload.objectId, !store.get().objects[payload.objectId]?.hidden);
  scene.selectShape(store.get().selectedId);
  syncSceneStats();
  emitCaspianEvent("shape.created", {
    shape_id: payload.objectId,
    objectId: payload.objectId,
    label: payload.label || payload.objectId,
    volume_cubic_mm: payload.data?.volume_cubic_mm ?? payload.volumeCubicMm ?? 0,
    bounds: payload.bounds ?? payload.data?.bounds ?? null,
    triangle_count: triangleCount,
    eventLabel,
    scene: buildCaspianContextSnapshot(),
  });
  scheduleCaspianContextSync("shape_created");
}

async function refreshShapeMesh(shapeId) {
  if (!shapeId) return;
  patchConnections("mesh", "connecting");
  try {
    await meshStream.refresh(shapeId);
    patchConnections("mesh", "online");
  } catch (err) {
    patchConnections("mesh", "error");
    const fetched = await fetchMeshPreview(shapeId);
    upsertObject({ objectId: fetched.shapeId, label: fetched.label, mesh: fetched.mesh, volumeCubicMm: fetched.volumeCubicMm, bounds: store.get().objects[shapeId]?.bounds ?? null }, "mesh_rest", { history: false });
  }
}

/* ── Command system ───────────────────────────────────── */
function readFileAsBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener("load", () => {
      const result = String(reader.result || "");
      resolve(result.includes(",") ? result.split(",", 2)[1] : result);
    });
    reader.addEventListener("error", () => reject(reader.error || new Error("Could not read selected file.")));
    reader.readAsDataURL(file);
  });
}

async function uploadAssetFile(file) {
  if (!file) throw new Error("No file selected.");
  const uploadId = `asset_${Date.now()}_${Math.random().toString(36).slice(2)}`;
  const dataBase64 = await readFileAsBase64(file);
  const wait = aiSocket.waitFor((message) =>
    (message.type === "asset_uploaded" || message.type === "error") && message.upload_id === uploadId,
    { timeoutMs: 120000 }
  );
  aiSocket.send({
    type: "upload_asset",
    upload_id: uploadId,
    name: file.name || "asset.bin",
    size: file.size || 0,
    mime_type: file.type || "application/octet-stream",
    data_base64: dataBase64
  });
  const message = await wait;
  if (message.type === "error") {
    throw new Error(message.payload || message.message || "Upload failed.");
  }
  pushFeed("system", "Asset Uploaded", `${message.name || file.name} saved for Caspian.`);
  pushTimeline("Asset Upload", message.path || file.name);
  return {
    path: message.path || "",
    name: message.name || file.name,
    size: message.size || file.size,
    mimeType: message.mime_type || file.type || "application/octet-stream"
  };
}

async function issueCommand(type, params, expect = "shape", timeoutMs = 90000) {
  if (!aiHandshakeReady || !aiSocket.isOpen()) {
    aiSocket.connect();
    throw new Error("Caspian is still connecting. Restart with .\\start-kaiju.ps1 if this does not clear in a few seconds.");
  }
  const matcher = (msg) => {
    if (msg.type === "error" || msg.type === "ai_error") return true;
    if (expect === "shape") return msg.type === "geometry_ready";
    if (expect === "measurement") return msg.type === "measurement";
    if (expect === "export") return msg.type === "export_ready";
    if (expect === "kinematics") return msg.type === "kinematics_result";
    return false;
  };
  const wait = aiSocket.waitFor(matcher, { timeoutMs });
  const directTypes = ["solve_kinematics", "solve_modal", "solve_coupled", "solve_transient", "solve_topology", "solve_cht", "generate_toolpath"];
  aiSocket.send(directTypes.includes(type) ? { type, ...params } : { type, params });
  const message = await wait;
  if (message.type === "error" || message.type === "ai_error") throw new Error(message.payload || message.message || "Command failed.");
  return message;
}

function extractLabel(text, fallback) {
  const match = text.match(/(?:named|called)\s+["']?([a-z0-9 _-]{2,48})["']?/i);
  return match?.[1]?.trim() || fallback;
}
function extractNumeric(text, hints = []) {
  for (const hint of hints) {
    const m = text.match(new RegExp(`${hint}\\s*(?:of\\s*)?(\\d+(?:\\.\\d+)?)`, "i"));
    if (m) return Number(m[1]);
  }
  const g = text.match(/(\d+(?:\.\d+)?)\s*mm/i);
  return g ? Number(g[1]) : null;
}

function isPrimitiveOnlyPrompt(text, state) {
  const n = String(text || "").toLowerCase();
  if (!n.trim()) return false;
  if (detectSpecMode(text, state)) return false;
  if (/\b(nozzle|airplane|aircraft|airfoil|wing|motor|rotor|stator|heat exchanger|coolant|bracket|mount|fixture|pressure|lattice|infill|gyroid|tpms|voronoi|optimi[sz]e|simulate|simulation|fea|cfd|thermal|flow|stress|load|torque|rpm|thrust|drag|lift|material|manufactur)\b/i.test(n)) {
    return false;
  }
  return /\b(sphere|ball|box|cube|cylinder|shell|union|subtract|intersect)\b/i.test(n);
}

function buildQuickWorkflow(text, state) {
  const n = text.toLowerCase();
  if (n.includes("search") || n.includes("import") || n.includes("cad")) return null;
  if (!isPrimitiveOnlyPrompt(text, state)) return null;
  const selectedId = state.selectedId || state.objectOrder.at(-1);
  if (n.includes("sphere")) {
    const raw = extractNumeric(text, ["radius", "sphere", "ball"]);
    const radius = (n.includes("diameter") ? raw : null) ? raw / 2 : raw || 35;
    const label = extractLabel(text, "AI Bar Sphere");
    const commands = [{ type: "shape.sphere", expect: "shape", params: { label, radius_mm: radius, center: { x: 0, y: 0, z: 0 } } }];
    if (n.includes("shell")) commands.push({ type: "mesh.shell", expect: "shape", params: { object_id: "__LAST_RESULT__", thickness_mm: extractNumeric(text, ["shell", "thickness"]) || 3, label: `${label} Shell` } });
    return commands;
  }
  if (n.includes("box")) {
    const vals = Array.from(text.matchAll(/(\d+(?:\.\d+)?)\s*mm/gi)).map((m) => Number(m[1]));
    const [length = 80, width = 60, depth = 40] = vals;
    return [{ type: "shape.box", expect: "shape", params: { label: extractLabel(text, "AI Bar Box"), center: { x: 0, y: 0, z: 0 }, length_mm: length, width_mm: width, depth_mm: depth } }];
  }
  if (n.includes("cylinder")) return [{ type: "shape.cylinder", expect: "shape", params: { label: extractLabel(text, "AI Bar Cylinder"), center: { x: 0, y: 0, z: 0 }, radius_mm: extractNumeric(text, ["radius", "cylinder"]) || 24, length_mm: extractNumeric(text, ["length", "height"]) || 80 } }];
  if (n.includes("shell") && selectedId) return [{ type: "mesh.shell", expect: "shape", params: { object_id: selectedId, thickness_mm: extractNumeric(text, ["shell", "thickness"]) || 3, label: `${state.objects[selectedId]?.label || selectedId} Shell` } }];
  if ((n.includes("union") || n.includes("subtract") || n.includes("intersect")) && state.objectOrder.length >= 2) {
    const lastTwo = state.objectOrder.slice(-2);
    const kind = n.includes("subtract") ? "subtract" : n.includes("intersect") ? "intersect" : "union";
    return [{ type: `bool.${kind}`, expect: "shape", params: { shape_a_id: lastTwo[0], shape_b_id: lastTwo[1], label: `AI Bar ${kind}` } }];
  }
  return null;
}

async function runQuickWorkflow(prompt, commands) {
  let lastResultId = "";
  for (const command of commands) {
    const params = structuredClone(command.params);
    Object.keys(params).forEach((k) => { if (params[k] === "__LAST_RESULT__") params[k] = lastResultId; });
    const result = await issueCommand(command.type, params, command.expect);
    if (result.type === "geometry_ready") lastResultId = result.objectId;
  }
  pushTimeline("AI Quick Route", prompt);
}

async function createPrimitive(type) {
  if (type === "sphere") await issueCommand("shape.sphere", { label: "Viewport Sphere", radius_mm: 50, center: { x: 0, y: 0, z: 0 } });
  else if (type === "box") await issueCommand("shape.box", { label: "Viewport Box", center: { x: 0, y: 0, z: 0 }, length_mm: 90, width_mm: 65, depth_mm: 48 });
  else if (type === "cylinder") await issueCommand("shape.cylinder", { label: "Viewport Cylinder", center: { x: 0, y: 0, z: 0 }, radius_mm: 24, length_mm: 90 });
}

async function runToolbarAction(action) {
  try {
    if (["sphere", "box", "cylinder"].includes(action)) { await createPrimitive(action); pushTimeline("Toolbar", `Created ${action}.`); return; }
    const state = store.get();
    const selectedId = state.selectedId || state.objectOrder.at(-1);
    const lastTwo = state.objectOrder.slice(-2);
    if (action === "shell" && selectedId) {
      await issueCommand("mesh.shell", { object_id: selectedId, thickness_mm: 3, label: `${state.objects[selectedId].label} Shell` });
      pushTimeline("Toolbar", `Shelled ${selectedId}.`);
    } else if (action === "gyroid" && selectedId) {
      await issueCommand("ai.lattice.gyroid", { reference_shape_id: selectedId, label: `${state.objects[selectedId].label} Gyroid`, cell_size_mm: 12, wall_thickness_mm: 2.2 });
      pushTimeline("Toolbar", `Generated gyroid from ${selectedId}.`);
    } else if (action === "schwartz" && selectedId) {
      await issueCommand("ai.lattice.schwartz", { reference_shape_id: selectedId, label: `${state.objects[selectedId].label} Schwartz`, cell_size_mm: 14, wall_thickness_mm: 1.8 });
      pushTimeline("Toolbar", `Generated Schwartz TPMS from ${selectedId}.`);
    } else if (action === "voronoi" && selectedId) {
      await issueCommand("ai.lattice.voronoi", { reference_shape_id: selectedId, label: `${state.objects[selectedId].label} Voronoi`, beam_radius_mm: 1.1, node_count: 36, wall_thickness_mm: 2.0 });
      pushTimeline("Toolbar", `Generated Voronoi fill from ${selectedId}.`);
    } else if (action === "conformal" && selectedId) {
      await issueCommand("lattice.conformal", { object_id: selectedId, label: `${state.objects[selectedId].label} Conformal`, lattice_type: "octet", cell_size_mm: 12, beam_radius_mm: 0.95, layers: 1, surface_offset_mm: 0.8 });
      pushTimeline("Toolbar", `Applied conformal lattice to ${selectedId}.`);
    } else if (action === "volume_bcc") {
      await issueCommand("lattice.volume", { label: "Toolbar BCC Volume", lattice_type: "bcc", volume_type: "box", size_mm: 56, cell_size_mm: 14, beam_radius_mm: 1.2 });
      pushTimeline("Toolbar", "Created BCC volume lattice.");
    } else if (action === "smooth_union" && lastTwo.length === 2) {
      await issueCommand("bool.smooth_union", { shape_a_id: lastTwo[0], shape_b_id: lastTwo[1], blend_radius_mm: 3, label: "Toolbar Smooth Union" });
      pushTimeline("Toolbar", `Blended ${lastTwo.join(" and ")} smooth union.`);
    } else if (action === "variable_fillet" && selectedId) {
      await issueCommand("mesh.variable_fillet", { object_id: selectedId, min_radius_mm: 1, max_radius_mm: 4, mode: "axial_z", wavelength_mm: 22, label: `${state.objects[selectedId].label} Fillet` });
      pushTimeline("Toolbar", `Applied variable fillet to ${selectedId}.`);
    } else if (action === "modulate" && selectedId) {
      await issueCommand("mesh.modulate_volume", { object_id: selectedId, mode: "gyroid", amplitude_mm: 1.6, wavelength_mm: 18, label: `${state.objects[selectedId].label} Modulated` });
      pushTimeline("Toolbar", `Modulated ${selectedId}.`);
    } else if (action === "smooth" && selectedId) {
      await issueCommand("mesh.smooth", { object_id: selectedId, distance_mm: 1.2, label: `${state.objects[selectedId].label} Smooth` });
      pushTimeline("Toolbar", `Smoothed ${selectedId}.`);
    } else if (["union", "subtract", "intersect"].includes(action) && lastTwo.length === 2) {
      const types = { union: "bool.union", subtract: "bool.subtract", intersect: "bool.intersect" };
      await issueCommand(types[action], { shape_a_id: lastTwo[0], shape_b_id: lastTwo[1], label: `${action} result` });
      pushTimeline("Toolbar", `${action} on ${lastTwo.join(" and ")}.`);
    } else if (action === "fit") { scene.focusAll(); }
    else if (action === "grid") { toggleGridVisibility(); }
    else if (action === "theme") { applyThemeToggle(); }
    else if (action === "manip_translate") { setManipulatorMode("translate"); }
    else if (action === "manip_rotate") { setManipulatorMode("rotate"); }
    else if (action === "manip_scale") { setManipulatorMode("scale"); }
    else if (action === "manip_measure") { measureCurrentSelection(); }
    else if (action === "manip_dimension") { setManipulatorMode("dimension"); }
    else if (action === "manip_section") { setManipulatorMode("section"); }
    else if (action === "manip_extrude") { setManipulatorMode("extrude"); setSelectionMode("face"); }
    else if (action === "manip_fillet") { setManipulatorMode("fillet"); setSelectionMode("edge"); }
    else if (action === "manip_pattern") { setManipulatorMode("pattern"); }
    else if (action === "select_body") { setSelectionMode("body"); }
    else if (action === "select_face") { setSelectionMode("face"); }
    else if (action === "select_edge") { setSelectionMode("edge"); }
    else if (action === "select_vertex") { setSelectionMode("vertex"); }
    else if (["sel", "move", "orbit"].includes(action)) { pushTimeline("Viewport Mode", action.toUpperCase()); }
    else {
      const needsTwo = ["union", "subtract", "intersect", "smooth_union"].includes(action);
      const needsSelection = ["shell", "gyroid", "schwartz", "voronoi", "conformal", "variable_fillet", "modulate", "smooth"].includes(action);
      const message = needsTwo
        ? "Create at least two shapes before running this boolean operation."
        : needsSelection
          ? "Create or select a shape before running this operation."
          : `No toolbar handler is available for '${action}'.`;
      pushFeed("system", "Toolbar", message);
    }
  } catch (error) {
    pushFeed("error", "Toolbar Error", String(error.message || error));
    if (sbError) sbError.textContent = `Error: ${error.message || error}`;
  }
}

function applyThemeToggle() {
  const theme = toggleTheme(store.get().theme);
  scene.updateTheme(theme);
  store.set((s) => ({ ...s, theme }));
}

function openSettingsPage() {
  window.location.hash = "#/settings";
}

function setManipulatorMode(mode = "select") {
  const safeMode = scene.setManipulatorMode(mode);
  store.set((s) => ({ ...s, manipulator: { ...s.manipulator, mode: safeMode } }));
  if (sbMode) sbMode.textContent = safeMode.slice(0, 4).toUpperCase();
  pushTimeline("Manipulator", `${safeMode} mode active.`);
}

function setSelectionMode(mode = "object") {
  scene.setSelectionMode(mode);
  store.set((s) => ({ ...s, selectionMode: mode }));
  pushTimeline("Selection", `${mode} selection active.`);
}

function measureCurrentSelection() {
  const selected = store.get().selectedId ? store.get().objects[store.get().selectedId] : null;
  if (!selected) {
    pushFeed("error", "Measurement", "Select a shape before measuring.");
    return;
  }
  setManipulatorMode("measure");
  scene.measureSelected({
    volumeCubicMm: selected.volumeCubicMm,
    volume_cubic_mm: selected.volumeCubicMm,
  });
}

async function measureSelected() {
  const { selectedId } = store.get();
  if (!selectedId) return;
  const message = await issueCommand("measure.all", { object_id: selectedId }, "measurement");
  pushTimeline("Measurement", `Measured ${selectedId}.`);
  return message;
}

async function critiqueSelected() {
  const state = store.get();
  const selected = state.selectedId ? state.objects[state.selectedId] : null;
  if (!selected) return;
  aiSocket.send({ type: "design_critique", cls: "voxel_component", label: selected.label, params: { volume_cubic_mm: selected.volumeCubicMm, triangle_count: selected.triangleCount }, material: "pla", volume_cm3: selected.volumeCubicMm / 1000, tris: selected.triangleCount });
  pushTimeline("Critique", `Requested critique for ${selected.objectId}.`);
}

/* ── Workflow runner (unchanged logic) ────────────────── */
async function runWorkflow() {
  const current = store.get();
  if (current.workflow.running || current.workflow.nodes.length === 0) return;
  store.set((s) => ({ ...s, workflow: { ...s.workflow, running: true, nodes: s.workflow.nodes.map((n) => ({ ...n, status: "idle" })) } }));
  const resolvedOutputs = new Map();
  try {
    for (const node of store.get().workflow.nodes) {
      store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes: s.workflow.nodes.map((item) => item.id === node.id ? { ...item, status: "active" } : item) } }));
      const command = buildWorkflowCommand(node, resolvedOutputs);
      if (command.expect === "advisory") {
        if (command.outputShapeId) resolvedOutputs.set(node.id, command.outputShapeId);
        store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes: s.workflow.nodes.map((item) => item.id === node.id ? { ...item, status: "done", outputShapeId: command.outputShapeId || item.outputShapeId } : item) } }));
        pushFeed("system", "Workflow", command.message || `${node.label} staged.`);
        pushTimeline("Workflow", `${node.label} staged.`);
        continue;
      }
      if (command.expect === "phase5") {
        sendPhase5Command(command.type, command.params, command.label || "Workflow Solver");
        if (command.outputShapeId) resolvedOutputs.set(node.id, command.outputShapeId);
        store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes: s.workflow.nodes.map((item) => item.id === node.id ? { ...item, status: "done", outputShapeId: command.outputShapeId || item.outputShapeId } : item) } }));
        pushTimeline("Workflow", `${node.label} submitted to ${command.label || "solver"}.`);
        continue;
      }
      const result = await issueCommand(command.type, command.params, command.expect);
      store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes: s.workflow.nodes.map((item) => item.id === node.id ? { ...item, status: "done", outputShapeId: result.type === "geometry_ready" ? result.objectId : item.outputShapeId } : item) } }));
      if (result.type === "geometry_ready") resolvedOutputs.set(node.id, result.objectId);
      pushTimeline("Workflow", `${node.label} completed.`);
    }
  } catch (error) {
    pushFeed("error", "Workflow Error", String(error.message || error));
    store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes: s.workflow.nodes.map((item) => item.status === "active" ? { ...item, status: "error" } : item) } }));
  } finally {
    store.set((s) => ({ ...s, workflow: { ...s.workflow, running: false } }));
  }
}

function buildWorkflowCommand(node, resolvedOutputs) {
  const d = { ...node.data };
  const lastOutput = () => Array.from(resolvedOutputs.values()).at(-1) || "";
  const resolve = (ref) => ref ? (resolvedOutputs.get(ref) ?? ref) : lastOutput();
  const sourceShape = () => resolve(d.sourceRef) || d.shape_id || "";
  const requireSourceShape = (label) => {
    const shapeId = sourceShape();
    if (!shapeId) throw new Error(`${label} needs a geometry input or previous shape output.`);
    return shapeId;
  };
  const advisory = (message, outputShapeId = sourceShape()) => ({
    type: "workflow.advisory",
    expect: "advisory",
    outputShapeId,
    message,
    params: { node_type: node.type, data: d },
  });
  switch (node.type) {
    case "geometry_input": return advisory(`Using existing shape ${d.shape_id || "from prior selection"}.`, d.shape_id || lastOutput());
    case "scalar_field_input":
    case "stress_field":
    case "temperature_field":
    case "physics_spec":
    case "field_add":
    case "field_subtract":
    case "field_multiply":
    case "field_max":
    case "field_min":
    case "field_normalize":
    case "field_threshold":
    case "field_remap":
    case "field_blend":
    case "gradient_field":
    case "viewport_output":
    case "report":
    case "build_plan":
    case "note":
      return advisory(`${node.label || node.type} captured in the workflow graph.`);
    case "run_fea":
      return { type: "solve_fea", expect: "phase5", label: "Workflow FEA", outputShapeId: requireSourceShape("FEA"), params: { shape_id: requireSourceShape("FEA"), material: d.material || "aluminum_6061", load_force_n: +d.load_force_n || 1200 } };
    case "run_cfd":
      return { type: "solve_cfd", expect: "phase5", label: "Workflow CFD", outputShapeId: requireSourceShape("CFD"), params: { shape_id: requireSourceShape("CFD"), velocity_ms: +d.velocity_ms || 35 } };
    case "run_cht":
      return { type: "solve_cht", expect: "phase5", label: "Workflow CHT", outputShapeId: requireSourceShape("CHT"), params: { shape_id: requireSourceShape("CHT"), inlet_temperature_c: +d.inlet_temperature_c || 25 } };
    case "topology_optimize":
      return { type: "solve_topology", expect: "phase5", label: "Workflow Topology", outputShapeId: requireSourceShape("Topology"), params: { shape_id: requireSourceShape("Topology"), volume_fraction: +d.volume_fraction || 0.35, iterations: +d.iterations || 30 } };
    case "field_driven_shell":
      return { type: "mesh.shell", expect: "shape", params: { label: d.label || "Field Driven Shell", object_id: requireSourceShape("Field-driven shell"), thickness_mm: +d.max_thickness_mm || +d.min_thickness_mm || 2 } };
    case "field_driven_lattice":
      return { type: "ai.lattice.voronoi", expect: "shape", params: { label: d.label || "Field Driven Lattice", reference_shape_id: requireSourceShape("Field-driven lattice"), node_count: +d.node_count || 64, beam_radius_mm: +d.max_beam_radius_mm || +d.min_beam_radius_mm || 1.2, wall_thickness_mm: +d.wall_thickness_mm || 1.6 } };
    case "sphere":    return { type: "shape.sphere",   expect: "shape",  params: { label: d.label, radius_mm: +d.radius_mm || 45, center: { x: 0, y: 0, z: 0 } } };
    case "box":       return { type: "shape.box",      expect: "shape",  params: { label: d.label, center: { x: 0, y: 0, z: 0 }, length_mm: +d.length_mm || 90, width_mm: +d.width_mm || 65, depth_mm: +d.depth_mm || 48 } };
    case "cylinder":  return { type: "shape.cylinder", expect: "shape",  params: { label: d.label, center: { x: 0, y: 0, z: 0 }, radius_mm: +d.radius_mm || 24, length_mm: +d.length_mm || 80 } };
    case "cone":
    case "torus":
    case "helix_sweep":
    case "loft":
    case "revolve":
    case "extrude_profile":
    case "diamond_tpms":
    case "lidinoid_tpms":
    case "neovius_tpms":
    case "stochastic_lattice":
    case "octet_truss":
    case "volume_bcc":
    case "fcc_lattice":
    case "penrose_pattern":
    case "quasi_crystal":
    case "helix_heatx":
    case "rover_wheel":
    case "import_mesh":
      return advisory(`${node.label || node.type} is represented in the graph and will use the next available advanced execution surface.`);
    case "shell":     return { type: "mesh.shell",     expect: "shape",  params: { label: d.label, object_id: resolve(d.sourceRef), thickness_mm: +d.thickness_mm || 3 } };
    case "gyroid":    return { type: "ai.lattice.gyroid",   expect: "shape", params: { label: d.label, reference_shape_id: resolve(d.sourceRef), cell_size_mm: +d.cell_size_mm || 12, wall_thickness_mm: +d.wall_thickness_mm || 2 } };
    case "schwartz":  return { type: "ai.lattice.schwartz",  expect: "shape", params: { label: d.label, reference_shape_id: resolve(d.sourceRef), cell_size_mm: +d.cell_size_mm || 14, wall_thickness_mm: +d.wall_thickness_mm || 1.8 } };
    case "voronoi":   return { type: "ai.lattice.voronoi",   expect: "shape", params: { label: d.label, reference_shape_id: resolve(d.sourceRef), node_count: +d.node_count || 36, beam_radius_mm: +d.beam_radius_mm || 1.1, wall_thickness_mm: +d.wall_thickness_mm || 2 } };
    case "conformal": return { type: "lattice.conformal",     expect: "shape", params: { label: d.label, object_id: resolve(d.sourceRef), lattice_type: d.lattice_type || "octet", cell_size_mm: +d.cell_size_mm || 12, beam_radius_mm: +d.beam_radius_mm || 0.95, layers: +d.layers || 1 } };
    case "smooth_union": return { type: "bool.smooth_union", expect: "shape", params: { label: d.label, shape_a_id: resolve(d.shapeARef), shape_b_id: resolve(d.shapeBRef), blend_radius_mm: +d.blend_radius_mm || 3 } };
    case "modulate":  return { type: "mesh.modulate_volume", expect: "shape", params: { label: d.label, object_id: resolve(d.sourceRef), mode: d.mode || "gyroid", amplitude_mm: +d.amplitude_mm || 1.6, wavelength_mm: +d.wavelength_mm || 18 } };
    case "union":     return { type: "bool.union",     expect: "shape", params: { label: d.label, shape_a_id: resolve(d.shapeARef), shape_b_id: resolve(d.shapeBRef) } };
    case "subtract":  return { type: "bool.subtract",  expect: "shape", params: { label: d.label, shape_a_id: resolve(d.shapeARef), shape_b_id: resolve(d.shapeBRef) } };
    case "intersect": return { type: "bool.intersect", expect: "shape", params: { label: d.label, shape_a_id: resolve(d.shapeARef), shape_b_id: resolve(d.shapeBRef) } };
    case "joint":     return { type: "solve_kinematics", expect: "kinematics", params: { joints: [{ id: node.id, type: d.joint_type || "revolute", angle_deg: +d.angle_deg || 0, length_mm: +d.length_mm || 80 }] } };
    case "animation": return { type: "solve_kinematics", expect: "kinematics", params: { joints: [{ id: "animated_joint", type: "revolute", angle_deg: 45, length_mm: 80 }], frames: +d.frames || 48, duration_s: +d.duration_s || 2.4 } };
    case "export":
    case "export_vdb":
    case "export_kaiju":
      return { type: node.type === "export_vdb" ? "export.openvdb" : node.type === "export_kaiju" ? "export.kaiju" : "export.stl", expect: "export", params: { shape_id: resolve(d.sourceRef), path: d.path } };
    default: return advisory(`Unknown node '${node.type}' was kept as a non-destructive planning node.`);
  }
}

function loadWorkflowTemplate(nodeGraphPanel, templateName = "classic_tpms") {
  if (templateName && templateName !== "classic_tpms" && typeof nodeGraphPanel.createTemplate === "function") {
    setWorkflowNodes(nodeGraphPanel.createTemplate(templateName));
    pushTimeline("Workflow", `Loaded ${templateName.replaceAll("_", " ")} template.`);
    return;
  }
  const sphere = nodeGraphPanel.createNode("sphere"); sphere.data.label = "TPMS Host Sphere"; sphere.data.radius_mm = 46;
  const schwartz = nodeGraphPanel.createNode("schwartz"); schwartz.data.label = "Template Schwartz"; schwartz.data.sourceRef = sphere.id; schwartz.data.cell_size_mm = 14; schwartz.data.wall_thickness_mm = 1.8;
  const modulate = nodeGraphPanel.createNode("modulate"); modulate.data.label = "Template Modulation"; modulate.data.sourceRef = schwartz.id; modulate.data.mode = "gyroid"; modulate.data.amplitude_mm = 1.2; modulate.data.wavelength_mm = 20;
  const exportNode = nodeGraphPanel.createNode("export"); exportNode.data.sourceRef = modulate.id; exportNode.data.path = "outputs/exports/workflow_template_result.stl";
  setWorkflowNodes([sphere, schwartz, modulate, exportNode]);
}

/* ── Panel initialisation ─────────────────────────────── */
const iconStripPanel = document.getElementById("icon-strip-panel");
const workspaceToolMenu = document.querySelector("[data-role='workspace-tool-menu']");

// Icon strip — quick action buttons using the strip-btn style
const toolStripMarkup = `
  <div class="strip-group" data-group="NAV">
    <button class="strip-btn active" data-action="sel" title="Select">${ICONS.sel}<span class="strip-label">SEL</span></button>
    <button class="strip-btn" data-action="move" title="Move">${ICONS.move}<span class="strip-label">MOVE</span></button>
    <button class="strip-btn" data-action="orbit" title="Orbit">${ICONS.orbit}<span class="strip-label">ORBIT</span></button>
  </div>
  <div class="strip-group" data-group="PRIM">
    <button class="strip-btn" data-action="sphere" title="Sphere 50mm">${ICONS.sphere}<span class="strip-label">SPH</span></button>
    <button class="strip-btn" data-action="box" title="Box 80mm">${ICONS.box}<span class="strip-label">BOX</span></button>
    <button class="strip-btn" data-action="cylinder" title="Cylinder">${ICONS.cyl}<span class="strip-label">CYL</span></button>
  </div>
  <div class="strip-group" data-group="OPS">
    <button class="strip-btn" data-action="shell" title="Shell 3mm">${ICONS.shell}<span class="strip-label">SHLL</span></button>
    <button class="strip-btn" data-action="gyroid" title="Gyroid">${ICONS.gyroid}<span class="strip-label">GYR</span></button>
    <button class="strip-btn" data-action="union" title="Union">${ICONS.bool}<span class="strip-label">BOOL</span></button>
  </div>
  <div class="strip-group" data-group="VIEW">
    <button class="strip-btn" data-action="fit" title="Fit scene (F)">${ICONS.fit}<span class="strip-label">FIT</span></button>
    <button class="strip-btn" data-action="grid" title="Toggle grid (G)">${ICONS.grid}<span class="strip-label">GRID</span></button>
    <button class="strip-btn" data-action="theme" title="Toggle theme">${ICONS.theme}<span class="strip-label">THME</span></button>
  </div>
`;
iconStripPanel.innerHTML = toolStripMarkup;
if (workspaceToolMenu) workspaceToolMenu.innerHTML = toolStripMarkup;

// Nav mode buttons (decorative active state only)
const navModes = ["sel", "move", "orbit"];
function bindToolMenuActions(root) {
  root?.querySelectorAll("[data-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const action = btn.dataset.action;
      if (navModes.includes(action)) {
        document.querySelectorAll("[data-action]").forEach((button) => {
          if (navModes.includes(button.dataset.action)) button.classList.remove("active");
        });
        document.querySelectorAll(`[data-action="${action}"]`).forEach((button) => button.classList.add("active"));
      }
      runToolbarAction(action);
      workspaceMenu?.removeAttribute("open");
    });
  });
}
bindToolMenuActions(iconStripPanel);
bindToolMenuActions(workspaceToolMenu);

const toolbarPanel = createToolbarPanel(document.getElementById("ops-panel"), {
  sphere: () => runToolbarAction("sphere"), box: () => runToolbarAction("box"), cylinder: () => runToolbarAction("cylinder"),
  shell: () => runToolbarAction("shell"), gyroid: () => runToolbarAction("gyroid"), schwartz: () => runToolbarAction("schwartz"),
  voronoi: () => runToolbarAction("voronoi"), conformal: () => runToolbarAction("conformal"), volume_bcc: () => runToolbarAction("volume_bcc"),
  smooth_union: () => runToolbarAction("smooth_union"), variable_fillet: () => runToolbarAction("variable_fillet"), modulate: () => runToolbarAction("modulate"),
  smooth: () => runToolbarAction("smooth"), union: () => runToolbarAction("union"), subtract: () => runToolbarAction("subtract"), intersect: () => runToolbarAction("intersect"),
  manip_translate: () => runToolbarAction("manip_translate"), manip_rotate: () => runToolbarAction("manip_rotate"), manip_scale: () => runToolbarAction("manip_scale"),
  manip_measure: () => runToolbarAction("manip_measure"), manip_dimension: () => runToolbarAction("manip_dimension"), manip_section: () => runToolbarAction("manip_section"), manip_extrude: () => runToolbarAction("manip_extrude"),
  manip_fillet: () => runToolbarAction("manip_fillet"), manip_pattern: () => runToolbarAction("manip_pattern"),
  select_body: () => runToolbarAction("select_body"), select_face: () => runToolbarAction("select_face"), select_edge: () => runToolbarAction("select_edge"), select_vertex: () => runToolbarAction("select_vertex"),
  fit: () => scene.focusAll(), grid: () => toggleGridVisibility(), theme: () => applyThemeToggle(),
  voice_mode: () => { activateRightTab("sectors"); document.getElementById("voice-sector-panel")?.scrollIntoView({ block: "nearest" }); },
  web_search: () => { activateRightTab("sectors"); document.getElementById("web-search-sector-panel")?.scrollIntoView({ block: "nearest" }); },
  memory: () => { activateRightTab("sectors"); document.getElementById("memory-sector-panel")?.scrollIntoView({ block: "nearest" }); sendMemoryList(aiSocket, { limit: 12 }); },
  checkpoints: () => { activateRightTab("sectors"); document.getElementById("checkpoint-sector-panel")?.scrollIntoView({ block: "nearest" }); sendCheckpointList(aiSocket); },
  ai_selector: () => {
    aiSelector.toggle();
    pushTimeline("AI Selector", aiSelector.active ? "Click-and-command selector enabled." : "Click-and-command selector disabled.");
  },
  schedule_jobs: () => {
    setWorkflowOpen(false, false);
    activateModule("scheduler");
    activateWorkspacePage("scheduler");
    sendPhase5Command("schedule_status", {}, "AI Scheduler");
  }
});

const smartToolsPanel = createSmartToolsPanel(document.getElementById("smart-tools-panel"), {
  onLookup: (payload) => sendPhase5Command("standards_lookup", payload, "Standards Lookup"),
  onCatalog: () => sendPhase5Command("smart_tools_catalog", {}, "Smart Tools"),
  onAutoSize: ({ tool, context }) => sendPhase5Command("smart_tool_auto_size", { tool, context }, "Smart Tool Auto-Size"),
  onGenerate: ({ tool, context }) => sendPhase5Command(`smart_tool_${tool}`, { tool, context, execute: true }, "Smart Tool Generate"),
  onDragPlace: ({ tool, context }) => {
    patchReport("smartToolResult", { action: "drag", tool, result: { tool, params: context, summary: `${tool} ready to place in viewport.` } });
    pushTimeline("Smart Tools", `Drag-to-place prepared for ${tool}.`);
  }
});

const interrogationPanel = createInterrogationPanel(document.getElementById("interrogation-panel"), {
  onRun: ({ analysis, payload }) => {
    const commandType = analysis === "fits" ? "interrogate_fits" : `interrogate_${analysis}`;
    sendPhase5Command(commandType, { ...payload, scene: sceneSnapshotForInterrogation() }, "Design Interrogation");
  },
  onHighlight: (overlays) => scene.setInterrogationOverlays(overlays || []),
  onExport: (report) => {
    downloadJsonReport("kaiju_interrogation", report);
    pushTimeline("Design Interrogation", "Exported interrogation report JSON.");
  }
});

const massPropertiesPanel = createMassPropertiesPanel(document.getElementById("mass-properties-panel"), {
  onRefreshMass: ({ material, density }) => {
    const shapeId = selectedShapeId();
    sendPhase5Command("interrogate_mass", {
      shape_id: shapeId,
      material,
      density_g_cm3: density,
      scene: sceneSnapshotForInterrogation()
    }, "Mass Properties");
  },
  onShowOverlay: (report) => scene.setMassPropertiesOverlay(report)
});

const schedulerPanel = createSchedulerPanel(document.getElementById("scheduler-panel"), {
  onSchedule: (payload) => sendPhase5Command("schedule_optimization", payload, "AI Scheduler"),
  onRefresh: () => sendPhase5Command("schedule_status", {}, "AI Scheduler"),
  onStatus: (jobId) => sendPhase5Command("schedule_status", { job_id: jobId }, "AI Scheduler"),
  onPause: (jobId) => sendPhase5Command("schedule_pause", { job_id: jobId }, "AI Scheduler"),
  onResume: (jobId) => sendPhase5Command("schedule_resume", { job_id: jobId }, "AI Scheduler"),
  onCancel: (jobId) => sendPhase5Command("schedule_cancel", { job_id: jobId }, "AI Scheduler"),
  onOvernight: (payload) => sendPhase5Command("overnight_explore", payload, "Overnight Exploration")
});

const selfImprovementPanel = createSelfImprovementPanel(document.getElementById("self-improvement-panel"), {
  onPredict: (params) => {
    sendSelfImprovePredict(aiSocket, params);
    pushTimeline("Self-Improvement", "Pre-solver prediction requested.");
  },
  onSuggest: (params) => {
    sendSelfImproveSuggest(aiSocket, { design_context: params, design_id: selectedShapeId() });
    pushTimeline("Self-Improvement", "Improvement suggestions requested.");
  },
  onPatternFind: (params) => {
    sendPatternFind(aiSocket, params);
    pushTimeline("Pattern Library", "Pattern search requested.");
  },
  onPatternList: (category) => {
    sendPatternList(aiSocket, category);
    pushTimeline("Pattern Library", "Pattern list requested.");
  },
  onRetrain: () => {
    sendSelfImproveRetrain(aiSocket);
    pushTimeline("Self-Improvement", "Predictor retrain requested.");
  }
});

const capabilitiesPanel = createCapabilitiesPanel(document.getElementById("capabilities-panel"), {
  onBuild: (prompt) => {
    if (!ensureCaspianReady()) return;
    pushFeed("user", "CEM Lab", prompt);
    aiSocket.send({ type: "ai_message", content: prompt, build_mode: "cem_first" });
    pushTimeline("CEM Lab", prompt);
  },
  onDraft: (prompt) => {
    activateWorkspacePage("workspace");
    activateModule("workspace");
    aiPanel.setDraft?.(prompt);
    aiPanel.focus?.();
    pushTimeline("CEM Lab", "Drafted prompt into Caspian chat.");
  },
  onOpen: (page) => {
    if (page === "workflow") {
      setWorkflowOpen(true);
      return;
    }
    activateWorkspacePage(page);
    activateModule(page);
  },
});

const productBuilderPanel = createProductBuilderPanel(document.getElementById("product-builder-panel"), {
  onPlan: (prompt) => {
    sendProductPlan(aiSocket, prompt);
    pushTimeline("Product Builder", "Product plan requested.");
  },
  onBuild: (prompt) => {
    const existingPlan = store.get().reports.productBuilderResult?.plan;
    sendProductBuild(aiSocket, existingPlan ? { plan: existingPlan, execute: false } : { prompt, execute: false });
    pushTimeline("Product Builder", "Product build requested.");
  },
  onValidate: () => {
    const assembly = store.get().reports.productBuilderResult?.assembly;
    if (!assembly) {
      pushFeed("error", "Product Builder", "Build a product assembly before validation.");
      return;
    }
    sendProductValidate(aiSocket, assembly);
    pushTimeline("Product Builder", "Product validation requested.");
  },
  onIterate: (feedback) => {
    const assembly = store.get().reports.productBuilderResult?.assembly;
    if (!assembly) {
      pushFeed("error", "Product Builder", "Build a product assembly before iteration.");
      return;
    }
    sendProductIterate(aiSocket, assembly, feedback);
    pushTimeline("Product Builder", "Product iteration requested.");
  }
});

const referenceCemPanel = createReferenceCemPanel(document.getElementById("reference-cem-panel"), {
  onCatalog: () => {
    aiSocket.send({ type: "reference_cem_catalog" });
    pushTimeline("Reference CEM", "Refreshing reference module catalog.");
  },
  onDesign: (kind, params) => {
    aiSocket.send({ type: "reference_cem_design", kind, params, execute: false });
    pushTimeline("Reference CEM", `Design report requested for ${kind}.`);
  },
  onBuild: (kind, params) => {
    aiSocket.send({ type: "reference_cem_design", kind, params, execute: true });
    pushTimeline("Reference CEM", `Build preview requested for ${kind}.`);
  }
});

const modelTreePanel = createModelTreePanel(document.getElementById("model-tree-panel"), {
  onSelect: (objectId) => selectObject(objectId),
  onFocus:  (objectId) => scene.focusShape(objectId),
  onFocusAll: () => scene.focusAll(),
  onDelete: (objectId) => deleteShape(objectId),
  onReorder: reorderObjects,
  onToggleVisibility: (objectId, visible) => toggleObjectVisibility(objectId, visible),
  onComponentVisibility: (componentId, visible, objectId) => {
    if (objectId) toggleObjectVisibility(objectId, visible);
    sendAssemblySetVisibility(aiSocket, { componentId, visible });
    pushTimeline("Assembly", `${visible ? "Showing" : "Hiding"} ${componentId}.`);
  },
  onComponentLoad: (componentId, lod = 3) => {
    sendAssemblyLoad(aiSocket, { componentId, lod });
    pushTimeline("Assembly", `Loading ${componentId} at LOD ${lod}.`);
  },
  onComponentUnload: (componentId) => {
    sendAssemblyUnload(aiSocket, { componentId });
    pushTimeline("Assembly", `Unloading ${componentId} to bounding box.`);
  },
  onComponentLod: (componentId, lod = 2) => {
    sendAssemblySetLod(aiSocket, { componentId, lod });
    pushTimeline("Assembly", `Setting ${componentId} to LOD ${lod}.`);
  },
  onComponentIsolate: (componentIds) => {
    sendAssemblyIsolate(aiSocket, componentIds);
    pushTimeline("Assembly", `Isolating ${componentIds.join(", ")}.`);
  },
  onComponentFreeze: (componentId) => {
    sendAssemblyConstrain(aiSocket, { type: "lock", component_a: componentId });
    pushTimeline("Assembly", `Locking ${componentId}.`);
  },
  onCollapse: () => toggleLayoutPanel("left")
});

const propertiesPanel = createPropertiesPanel(document.getElementById("properties-panel"), {
  onMeasure: () => measureSelected()
});

const simulationPanel = createSimulationPanel(document.getElementById("simulation-panel"), {
  onMeasure: () => measureSelected(),
  onCritique: () => critiqueSelected(),
  onRunModal: () => {
    const id = requireSelectedShape("Modal Analysis");
    if (id) sendPhase5Command("solve_modal", { shape_id: id, num_modes: 5, material: "pla" }, "Modal Analysis");
  },
  onRunCoupled: () => {
    const id = requireSelectedShape("Coupled Solver");
    if (id) sendPhase5Command("solve_coupled", { shape_id: id, cold_temperature_c: 20, hot_temperature_c: 120 }, "Coupled Solver");
  },
  onRunTopology: () => {
    const id = requireSelectedShape("Topology Optimization");
    if (id) sendPhase5Command("solve_topology", { shape_id: id, volume_fraction: 0.35, iterations: 30 }, "Topology Optimization");
  },
  onRunTransient: () => {
    const id = requireSelectedShape("Transient Dynamics");
    if (id) sendPhase5Command("solve_transient", { shape_id: id, peak_load_n: -1000, total_time_s: 0.05, time_step_s: 0.0025 }, "Transient Dynamics");
  }
});

const advancedVizPanel = createAdvancedVizPanel(document.getElementById("advanced-viz-panel"), {
  getLatestDataset: latestSimulationDataset,
  onLoad: (dataset) => {
    pushFeed("system", "Advanced Visualization", dataset);
    pushTimeline("Advanced Visualization", `Loaded ${dataset.label || dataset.type || "solver dataset"}.`);
  },
  onClear: () => {
    pushTimeline("Advanced Visualization", "Cleared advanced viewer.");
  }
});

const exportPanel = createExportPanel(document.getElementById("export-panel"), {
  onExport: async ({ shapeId, format, path }) => {
    if (!shapeId || !path) return;
    try {
      if (format === "gcode") {
        sendToolpathRequest(aiSocket, { shapeId, mode: "printer", infill: "grid", infillDensity: 0.25 });
        store.set((s) => ({ ...s, exports: [...s.exports, { shapeId, format, path }] }));
        pushTimeline("Export", `${shapeId} queued for G-Code generation at ${path}.`);
        return;
      }
      const type = format === "openvdb" ? "export.openvdb" : "export.stl";
      await issueCommand(type, { shape_id: shapeId, path }, "export");
      pushTimeline("Export", `${shapeId} exported to ${path}.`);
    } catch (error) {
      pushFeed("error", "Export Error", String(error.message || error));
    }
  }
});

const bomPanel = createBomPanel(document.getElementById("bom-panel"), {
  getState: () => store.get(),
  onCreateAssembly: (payload) => {
    sendAssemblyCreate(aiSocket, payload);
    pushTimeline("Assembly", `Creating ${payload.name || "assembly"}.`);
  },
  onRefresh: () => {
    sendAssemblyBillOfMaterials(aiSocket);
    pushTimeline("Assembly", "BOM refresh requested.");
  },
  onMemoryBudget: (budgetMb) => {
    sendAssemblySetMemoryBudget(aiSocket, budgetMb);
    pushTimeline("Assembly", `Memory budget set to ${budgetMb} MB.`);
  },
  onExplode: (factor) => {
    scene.setExplodedView(factor, store.get().assembly?.active);
    sendAssemblyExplode(aiSocket, factor);
  },
  onLoad: (componentId) => sendAssemblyLoad(aiSocket, { componentId, lod: 3 }),
  onUnload: (componentId) => sendAssemblyUnload(aiSocket, { componentId }),
  onSetLod: (componentId, lod) => sendAssemblySetLod(aiSocket, { componentId, lod }),
  onIsolate: (componentId) => sendAssemblyIsolate(aiSocket, [componentId])
});

function ensureCaspianReady() {
  if (aiHandshakeReady && aiSocket.isOpen()) return true;
  aiSocket.connect();
  pushFeed("error", "Caspian Offline", "Caspian is still connecting. Wait for Caspian Online, then send again.");
  return false;
}

const aiPanel = createAiBarPanel(document.getElementById("ai-panel"), {
  onSend: async (content) => {
    pushFeed("user", "Chat", content);
    if (!ensureCaspianReady()) return;
    const state = store.get();
    const scene = {
      selectedId: state.selectedId,
      objectCount: state.objectOrder.length,
      objects: state.objectOrder.slice(-10).map((id) => ({
        id,
        label: state.objects[id]?.label || id,
        volumeCubicMm: state.objects[id]?.volumeCubicMm ?? null,
        lastEventLabel: state.objects[id]?.lastEventLabel || "",
      })),
    };
    aiSocket.send({ type: "ai_chat", content, scene });
    pushTimeline("AI Chat", content);
  },
  onBuild: async (content) => {
    pushFeed("user", "Build", content);
    if (!ensureCaspianReady()) return;
    const quickWorkflow = buildQuickWorkflow(content, store.get());
    if (quickWorkflow) {
      try { pushFeed("system", "AI Quick Route", "Detected geometry intent — executing directly."); await runQuickWorkflow(content, quickWorkflow); }
      catch (error) { pushFeed("error", "Build Route Error", String(error.message || error)); }
      return;
    }
    aiSocket.send({ type: "ai_message", content, build_mode: "cem_first" });
    pushTimeline("AI Build", content);
  },
  onAutopilot: (content) => {
    pushFeed("user", "Autopilot", content);
    if (!ensureCaspianReady()) return;
    aiSocket.send({ type: "autonomous_design", content });
    pushTimeline("Autopilot", content);
  },
  onMultimodal: (content, assetPath) => {
    const assetPaths = assetPath ? [assetPath] : [];
    pushFeed("user", "Multimodal Prompt", { content, assetPaths });
    if (!ensureCaspianReady()) return;
    aiSocket.send({ type: "multimodal_design", content, asset_paths: assetPaths });
    pushTimeline("Multimodal", `${content}${assetPath ? ` (${assetPath})` : ""}`);
  },
  onUploadAsset: (file) => uploadAssetFile(file),
  onSpatialEdit: (instruction) => {
    const selection = store.get().spatialSelection;
    if (!selection?.objectId) { pushFeed("error", "Blue Selector", "Select a shape region first."); return; }
    pushFeed("user", "Blue Edit", { instruction, selection });
    if (!ensureCaspianReady()) return;
    aiSocket.send({ type: "spatial_edit", instruction, selection });
    pushTimeline("Blue Selector", instruction);
  },
  onCadSearch: (query) => {
    pushFeed("user", "CAD Search", query);
    if (!ensureCaspianReady()) return;
    aiSocket.send({ type: "cad_search", query });
    pushTimeline("CAD Search", query);
  },
  onVoiceInput: () => {
    activateRightTab("sectors");
    activateWorkspacePage("sectors");
    activateModule("sectors");
    document.getElementById("voice-sector-panel")?.scrollIntoView({ block: "nearest" });
    pushTimeline("Voice", "Opened voice tools from Caspian command bar.");
  },
  onClearFeed: () => store.set((s) => ({ ...s, feed: [] }))
});

const templatesPanel = createTemplatesPanel(document.getElementById("templates-panel"), {
  onSaveTemplate: ({ name, description }) => {
    const selectedId = store.get().selectedId;
    if (!selectedId) {
      pushFeed("error", "Templates", "No shape selected to save as template.");
      return;
    }
    aiSocket.send({ type: "save_template", name, description, shape_id: selectedId });
    pushTimeline("Templates", `Saving selected shape as template '${name}'.`);
  },
  onInstantiateTemplate: ({ template_id, scale }) => {
    aiSocket.send({ type: "instantiate_template", template_id, scale });
    pushTimeline("Templates", `Instantiating template '${template_id}' at scale ${scale}x.`);
  }
});

const pluginsPanel = createPluginsPanel(document.getElementById("plugins-panel"), {
  onReloadPlugins: () => {
    aiSocket.send({ type: "reload_plugins" });
    pushTimeline("Plugins", "Requesting all plugins hot-reload.");
  },
  onCreatePlugin: (pluginName) => {
    aiSocket.send({ type: "create_plugin", plugin_name: pluginName });
    pushTimeline("Plugins", `Generating boilerplate for plugin '${pluginName}'.`);
  },
  onInstallPlugin: (zipB64) => {
    aiSocket.send({ type: "install_plugin", zip_b64: zipB64 });
    pushTimeline("Plugins", "Installing local zip plugin package.");
  }
});

const contextGraphPanel = createContextGraphPanel(document.getElementById("context-graph-panel"), {
  onQuery: (payload) => {
    sendContextGraphQuery(aiSocket, payload);
    pushTimeline("Context Graph", `Query: ${payload.query || ""}`);
  },
  onVisualize: (payload) => {
    sendContextGraphVisualize(aiSocket, payload);
    pushTimeline("Context Graph", "Visualization requested.");
  },
  onSuggest: (payload) => {
    sendContextGraphSuggest(aiSocket, payload);
    pushTimeline("Context Graph", "Material suggestions requested.");
  },
  onAddNode: (payload) => {
    sendContextGraphAddNode(aiSocket, payload);
    pushTimeline("Context Graph", `Node added: ${payload.label || "manual node"}`);
  },
  onAutoLearn: (enabled) => {
    sendContextGraphAutoLearn(aiSocket, enabled);
    pushTimeline("Context Graph", `Auto-learning ${enabled ? "enabled" : "disabled"}.`);
  }
});

let selectedWorkflowNodeId = "";
const workflowHistory = [];
function rememberWorkflowSnapshot() {
  const snapshot = store.get().workflow.nodes;
  workflowHistory.push(JSON.stringify(snapshot));
  if (workflowHistory.length > 30) workflowHistory.shift();
}
function setWorkflowNodes(nodes) {
  rememberWorkflowSnapshot();
  store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes } }));
  emitCaspianEvent("node_graph.updated", { node_graph: { nodes, selectedNodeId: selectedWorkflowNodeId } });
  scheduleCaspianContextSync("node_graph_updated");
}

const nodeGraphPanel = createNodeGraphPanel(document.getElementById("node-graph-panel"), {
  onAddNode: (type, position) => {
    if (!type) return;
    const node = nodeGraphPanel.createNode(type, position);
    selectedWorkflowNodeId = node.id;
    setWorkflowNodes([...store.get().workflow.nodes, node]);
  },
  onPatchNode: (nodeId, field, value) => {
    store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes: s.workflow.nodes.map((n) => n.id === nodeId ? { ...n, data: { ...n.data, [field]: value } } : n) } }));
    emitCaspianEvent("node_graph.connection.made", { node_id: nodeId, field, value, node_graph: { nodes: store.get().workflow.nodes } });
    scheduleCaspianContextSync("node_graph_patch");
  },
  onDuplicateNode: (nodeId) => {
    const node = store.get().workflow.nodes.find((n) => n.id === nodeId);
    if (!node) return;
    const dup = nodeGraphPanel.createNode(node.type);
    dup.data = { ...node.data };
    dup.label = node.label;
    selectedWorkflowNodeId = dup.id;
    setWorkflowNodes([...store.get().workflow.nodes, dup]);
  },
  onRemoveNode: (nodeId) => {
    setWorkflowNodes(store.get().workflow.nodes.filter((n) => n.id !== nodeId));
    if (selectedWorkflowNodeId === nodeId) selectedWorkflowNodeId = "";
  },
  onRemoveSelected: () => {
    if (!selectedWorkflowNodeId) return;
    setWorkflowNodes(store.get().workflow.nodes.filter((n) => n.id !== selectedWorkflowNodeId));
    selectedWorkflowNodeId = "";
  },
  onSelectNode: (nodeId) => {
    selectedWorkflowNodeId = nodeId;
    store.set((s) => ({ ...s, workflow: { ...s.workflow, selectedNodeId: nodeId } }));
    emitCaspianEvent("node_graph.updated", { selectedNodeId: nodeId, node_graph: { nodes: store.get().workflow.nodes } });
  },
  onReplaceWorkflow: (nodes) => {
    const safeNodes = Array.isArray(nodes) ? nodes.filter((node) => node && typeof node.type === "string") : [];
    selectedWorkflowNodeId = safeNodes[0]?.id || "";
    setWorkflowNodes(safeNodes);
    pushTimeline("Workflow", `Loaded ${safeNodes.length} node(s) from workflow file.`);
  },
  onUndo: () => {
    const previous = workflowHistory.pop();
    if (!previous) return;
    store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes: JSON.parse(previous) } }));
  },
  onTemplate: (templateName) => loadWorkflowTemplate(nodeGraphPanel, templateName),
  onRun: () => runWorkflow(),
  onClose: () => setWorkflowOpen(false)
});

const sectorPanels = [
  createModalPanel(document.getElementById("modal-sector-panel"), {
    onRunModal: ({ shapeId, numModes, material }) => {
      const id = shapeId || requireSelectedShape("Modal Analysis");
      if (!id) return;
      sendPhase5Command("solve_modal", { shape_id: id, num_modes: numModes, material }, "Modal Analysis");
    }
  }),
  createCoupledPanel(document.getElementById("coupled-sector-panel"), {
    onRunCoupled: ({ shapeId, coldTemperatureC, hotTemperatureC }) => {
      const id = shapeId || requireSelectedShape("Coupled Solver");
      if (!id) return;
      sendPhase5Command("solve_coupled", { shape_id: id, cold_temperature_c: coldTemperatureC, hot_temperature_c: hotTemperatureC }, "Coupled Solver");
    },
    onRunCht: ({ shapeId, inletTemperatureC, solidInitialTemperatureC }) => {
      const id = shapeId || requireSelectedShape("CHT Solver");
      if (!id) return;
      sendPhase5Command("solve_cht", { shape_id: id, inlet_temperature_c: inletTemperatureC, solid_initial_temperature_c: solidInitialTemperatureC }, "CHT Solver");
    }
  }),
  createTopologyPanel(document.getElementById("topology-sector-panel"), {
    onRunTopology: ({ shapeId, volumeFraction, iterations }) => {
      const id = shapeId || requireSelectedShape("Topology Optimization");
      if (!id) return;
      sendPhase5Command("solve_topology", { shape_id: id, volume_fraction: volumeFraction, iterations }, "Topology Optimization");
    }
  }),
  createToolpathPanel(document.getElementById("toolpath-sector-panel"), {
    onGenerateToolpath: ({ shapeId, mode, infill, infillDensity }) => {
      const id = shapeId || requireSelectedShape("Toolpath");
      if (!id) return;
      sendToolpathRequest(aiSocket, { shapeId: id, mode, infill, infillDensity });
      pushTimeline("Toolpath", `Toolpath requested for ${id}.`);
    }
  }),
  createMemoryPanel(document.getElementById("memory-sector-panel"), {
    onMemoryStore: (payload) => { sendMemoryStore(aiSocket, payload); pushTimeline("Memory", "Storing memory entry."); },
    onMemoryRecall: (payload) => { sendMemoryRecall(aiSocket, payload); pushTimeline("Memory", "Recalling memory entries."); },
    onMemoryList: (payload) => { sendMemoryList(aiSocket, payload); pushTimeline("Memory", "Listing memory entries."); },
    onMemoryDelete: ({ id }) => pushFeed("system", "Memory Delete", `Delete requested for ${id || "entry"}; backend delete hook is not available yet.`)
  }),
  createBrowserPanel(document.getElementById("browser-sector-panel"), {
    onBrowserNavigate: (payload) => sendBrowserNavigate(aiSocket, payload),
    onBrowserScrape: (payload) => sendBrowserScrape(aiSocket, payload),
    onBrowserScreenshot: (payload) => sendBrowserScreenshot(aiSocket, payload)
  }),
  createVoicePanel(document.getElementById("voice-sector-panel"), {
    onVoiceTranscribe: (payload) => sendVoiceTranscribe(aiSocket, payload),
    onVoiceSynthesize: (payload) => sendVoiceSynthesize(aiSocket, payload)
  }),
  createWebSearchPanel(document.getElementById("web-search-sector-panel"), {
    onWebSearch: (payload) => sendWebSearch(aiSocket, payload),
    onWebRead: (payload) => sendWebRead(aiSocket, payload)
  }),
  createCheckpointPanel(document.getElementById("checkpoint-sector-panel"), {
    onCheckpointSave: (payload) => sendCheckpointSave(aiSocket, { ...payload, files: ["kaiju/gui/src/app.js", "kaiju/gui/index.css", "kaiju/gui/src/styles"] }),
    onCheckpointList: () => sendCheckpointList(aiSocket),
    onCheckpointRestore: (payload) => sendCheckpointRestore(aiSocket, payload)
  }),
  createTodoPanel(document.getElementById("todo-sector-panel"), {
    onTodoAdd: (payload) => sendPhase5Command("todo_add", payload, "Todo"),
    onTodoList: () => sendPhase5Command("todo_list", {}, "Todo"),
    onTodoComplete: ({ todoId }) => sendPhase5Command("todo_complete", { todo_id: todoId }, "Todo")
  }),
  createAssemblyPanel(document.getElementById("assembly-sector-panel"), {
    onSolveKinematics: ({ joints, linkLengthsMm }) => sendPhase5Command("solve_kinematics", { joints, link_lengths_mm: linkLengthsMm }, "Kinematics")
  }),
  createMaterialBrowserPanel(document.getElementById("material-sector-panel"), {
    onMaterialsList: (payload) => sendPhase5Command("materials_list", payload, "Materials"),
    onMaterialsCompare: ({ materials }) => sendPhase5Command("materials_compare", { materials }, "Materials")
  }),
  createImageGenPanel(document.getElementById("image-sector-panel"), {
    onGenerateImage: (payload) => sendPhase5Command("generate_image", payload, "Image Generation"),
    onSaveImage: () => pushFeed("system", "Image Generation", "Generated images are stored in the result payload; file-save is a backend follow-up.")
  }),
  createFeaPanel(document.getElementById("fea-sector-panel"), {
    onRunFea: ({ fixedFace, loadForce }) => {
      const id = requireSelectedShape("FEA");
      if (!id) return;
      sendPhase5Command("solve_fea", { shape_id: id, fixed_face: fixedFace, load_force_n: loadForce }, "FEA");
    },
    onRunModal: (params) => sendPhase5Command("phase6_run_feature", { feature: "modal_resonance_analysis", params }, "Phase 6 Modal"),
    onRunFatigue: (params) => sendPhase5Command("phase6_run_feature", { feature: "fatigue_life_prediction", params }, "Phase 6 Fatigue"),
    onTransientFrame: (frame) => {
      const id = selectedShapeId();
      if (!id) return;
      const count = store.get().objects[id]?.mesh?.vertices?.length / 3 || 32;
      scene.applyScalarField(id, Array.from({ length: count }, (_, index) => ((index + frame) % 100) / 100), "thermal");
    },
    onTransientPlayback: () => {
      const id = selectedShapeId();
      if (!id) return;
      const count = store.get().objects[id]?.mesh?.vertices?.length / 3 || 32;
      scene.setTransientAnimation(
        Array.from({ length: 24 }, (_, frame) => ({ scalars: Array.from({ length: count }, (_, index) => ((index + frame * 4) % 100) / 100) })),
        { objectId: id, durationMs: 2200, palette: "thermal" }
      );
    },
    onOverlayChange: applySimulationOverlayRequest
  }),
  createCfdPanel(document.getElementById("cfd-sector-panel"), {
    onSolve: ({ velocity }) => {
      const id = requireSelectedShape("CFD");
      if (!id) return;
      sendPhase5Command("solve_cfd", { shape_id: id, velocity_ms: velocity }, "CFD");
    },
    onOverlayChange: applySimulationOverlayRequest,
    onColorMapChange: (colorMap) => pushFeed("system", "CFD Color Map", colorMap)
  }),
  createGenerativeUiPanel(document.getElementById("generative-sector-panel"), {
    onParamChange: (shapeId, params) => {
      aiSocket.send({ type: "parametric_update", shape_id: shapeId, params });
      pushTimeline("Generative UI", `Parameter update queued for ${shapeId}.`);
    },
    onMaterialChange: ({ shapeId, material }) => {
      patchObjectResult(shapeId, "materialKey", material);
      pushTimeline("Generative UI", `Material set to ${material}.`);
    }
  })
];

moduleButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    const moduleName = btn.dataset.module;
    if (moduleName === "workspace") {
      setWorkflowOpen(false, false);
      activateWorkspacePage("workspace");
      activateModule("workspace");
      requestAnimationFrame(() => scene.resize?.());
      return;
    }
    if (moduleName === "workflow") {
      setWorkflowOpen(!document.body.classList.contains("workflow-open"));
      return;
    }
    setWorkflowOpen(false, false);
    activateModule(moduleName);
    activateWorkspacePage(moduleName);
    requestAnimationFrame(() => scene.resize?.());
  });
});

/* ── Viewport action buttons ──────────────────────────── */
document.querySelectorAll("[data-viewport-action]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const action = btn.dataset.viewportAction;
    if (action === "fit") scene.focusAll();
    else if (action === "tree") toggleLayoutPanel("left");
    else if (action === "help") openHelpPanel();
    else if (action === "grid") toggleGridVisibility();
    else if (action === "settings") openSettingsPage();
    else if (action === "theme") applyThemeToggle();
  });
});

/* ── Store subscription ───────────────────────────────── */
store.subscribe((state) => {
  const labels = { ai: `AI ${state.connection.ai}`, geometry: `GEO ${state.connection.geometry}`, mesh: `MESH ${state.connection.mesh}` };
  Object.entries(statusChips).forEach(([key, chip]) => {
    if (!chip) return;
    chip.dataset.state = state.connection[key];
    chip.querySelector("span:last-child").textContent = labels[key].split(" ")[0];
  });

  summarizeSelection(state);
  summarizeViewport(state);
  summarizeSimulationHud(state);
  if (sbMode && !String(sbMode.textContent || "").includes("mm") && !String(sbMode.textContent || "").includes("deg")) {
    sbMode.textContent = (state.manipulator?.mode || "select").slice(0, 4).toUpperCase();
  }
  modelTreePanel.update(state);
  propertiesPanel.update(state);
  bomPanel.update(state);
  simulationPanel.update(state);
  exportPanel.update(state);
  aiPanel.update(state);
  nodeGraphPanel.update(state);
  toolbarPanel.update(state);
  smartToolsPanel.update(state);
  interrogationPanel.update(state);
  massPropertiesPanel.update(state);
  schedulerPanel.update(state);
  selfImprovementPanel.update(state);
  capabilitiesPanel.update(state);
  productBuilderPanel.update(state);
  referenceCemPanel.update(state);
  contextGraphPanel.update(state);
  advancedVizPanel.update(state);
  aiSelector.setSelectedObject(state.selectedId || state.objectOrder.at(-1) || "");
  sectorPanels.forEach((panel) => panel.update?.(state));
});

/* ── AI socket messages (identical logic to original) ─── */
aiSocket.addEventListener("status", (e) => {
  const status = e.detail.status;
  if (status !== "online") {
    aiHandshakeReady = false;
    window.clearTimeout(aiHandshakeTimer);
    patchConnections("ai", status);
    return;
  }

  patchConnections("ai", aiHandshakeReady ? "online" : "connecting");
  window.clearTimeout(aiHandshakeTimer);
  aiHandshakeTimer = window.setTimeout(() => {
    if (!aiHandshakeReady && aiSocket.status === "online") {
      pushFeed("error", "AI Connection", "Connected to port 5051, but Caspian did not send its startup greeting. Restarting the websocket link.");
      patchConnections("ai", "connecting");
      aiSocket.reconnect();
    }
  }, 8000);
});
meshStream.addEventListener("status", (e) => patchConnections("mesh", e.detail.status));

aiSocket.addEventListener("message", (event) => {
  const message = event.detail;
  switch (message.type) {
    case "ai_connected":
      aiHandshakeReady = true;
      window.clearTimeout(aiHandshakeTimer);
      patchConnections("ai", "online");
      pushFeed("system", "AI Connected", message.message || "Connected.");
      aiSocket.send({ type: "get_templates" });
      aiSocket.send({ type: "get_plugins" });
      aiSocket.send({ type: "smart_tools_catalog" });
      aiSocket.send({ type: "context_graph_visualize", depth: 2 });
      aiSocket.send({ type: "assembly_bill_of_materials" });
      aiSocket.send({ type: "pattern_list" });
      aiSocket.send({ type: "reference_cem_catalog" });
      aiSocket.send({ type: "caspian_context_request" });
      emitCaspianContextSnapshot("ai_connected");
      break;
    case "ai_reply":          pushFeed("assistant", "Caspian", message.message || ""); break;
    case "ai_thinking":       pushFeed("system", "AI Thinking", message.message || ""); break;
    case "caspian_context_snapshot":
      patchReport("caspianContext", message.context || message);
      break;
    case "caspian_context_updated":
      patchReport("caspianContext", message.context || message);
      break;
    case "caspian_suggestion":
      patchReport("caspianSuggestion", message);
      pushFeed("assistant", "Caspian Suggestion", message.summary || message);
      if (message.action) pushTimeline("Caspian", message.summary || "Suggestion ready.");
      break;
    case "caspian_autonomous_action":
      patchReport("caspianAutonomousAction", message);
      pushFeed("assistant", "Caspian Action", message.summary || message);
      if (message.action === "queue_fea" && message.auto_execute && message.params?.shape_id) {
        sendPhase5Command("solve_fea", message.params, "Caspian Autonomous FEA");
      }
      break;
    case "caspian_node_graph":
      if (Array.isArray(message.nodes)) {
        setWorkflowNodes(message.nodes);
        setWorkflowOpen(true);
      }
      patchReport("caspianWorkflow", message);
      pushFeed("assistant", "Caspian Workflow", message.summary || "Workflow graph created.");
      break;
    case "cem_route":
      patchReport("cemRoute", message.route || message);
      pushFeed("system", "CEM Route", message.summary || message.route || "CEM-first route selected.");
      break;
    case "platform_upload_result":
      patchReport("platformUploadResult", message);
      pushFeed("system", "Platform Upload", message.summary || message);
      break;
    case "phase8_status":     pushFeed("system", "Phase 8", message); break;
    case "ai_error":
    case "error":             pushFeed("error", "Error", message.message || message.payload || "Unknown error"); pushTimeline("Error", message.message || ""); if (sbError) sbError.textContent = `Error: ${message.message || ""}`; break;
    case "geometry_ready":
      upsertObject({ objectId: message.objectId, label: message.label, mesh: message.mesh, volumeCubicMm: message.data?.volume_cubic_mm ?? 0, bounds: message.data?.bounds ?? null });
      scene.focusShape(message.objectId);
      pushFeed("system", "Geometry Ready", `${message.label || message.objectId} mesh ready.`);
      pushTimeline("Geometry", `${message.objectId} mesh ready.`);
      if (sbError) sbError.textContent = "";
      break;
    case "measurement":
      if (message.data?.objectId) store.set((s) => ({ ...s, objects: { ...s.objects, [message.data.objectId]: { ...s.objects[message.data.objectId], bounds: message.data.bounds ?? s.objects[message.data.objectId]?.bounds, volumeCubicMm: message.data.volume_cubic_mm ?? s.objects[message.data.objectId]?.volumeCubicMm, lastEventLabel: "measurement" } } }));
      pushFeed("system", "Measurement", message.data || {});
      break;
    case "export_ready":
      store.set((s) => ({ ...s, exports: [...s.exports, { shapeId: message.shapeId, format: message.format, path: message.path }] }));
      emitCaspianEvent("export.triggered", { ...message, scene: buildCaspianContextSnapshot() });
      scheduleCaspianContextSync("export_ready");
      pushFeed("system", "Export Ready", `${message.shapeId} → ${message.path}`);
      break;
    case "gsl_plan":          store.set((s) => ({ ...s, reports: { ...s.reports, gslPlan: message.plan } })); pushFeed("system", "GSL Plan", message.plan); break;
    case "design_audit":      store.set((s) => ({ ...s, reports: { ...s.reports, audit: message } })); pushFeed("system", "Design Audit", message); break;
    case "performance_report": store.set((s) => ({ ...s, reports: { ...s.reports, performance: message } })); pushFeed("system", "Performance", message); break;
    case "design_critique_result": store.set((s) => ({ ...s, reports: { ...s.reports, critique: message } })); pushFeed("assistant", "Design Critique", message.summary || ""); break;
    case "cad_search_results": store.set((s) => ({ ...s, reports: { ...s.reports, cadSearchResults: message.results || [] } })); pushFeed("system", "CAD Search", message.results || []); break;
    case "part_search_results": store.set((s) => ({ ...s, reports: { ...s.reports, partSearchResults: message.results || [] } })); pushFeed("system", "Part Search", message.results || []); break;
    case "autonomous_design_result":
      patchReport("autonomousDesignResult", message.result || message);
      applySimulationVisuals(message, "autonomousDesignResult");
      pushFeed("assistant", "Autonomous Design", message.result?.summary || message.result || {});
      if (message.result?.final_shape_id) pushTimeline("Autonomous Design", `Advanced design ready as ${message.result.final_shape_id}.`);
      break;
    case "multimodal_design_result": pushFeed("assistant", "Multimodal Design", message.result?.summary || message.result || {}); break;
    case "spatial_selection":  store.set((s) => ({ ...s, spatialSelection: message.selection || null, selectedId: message.selection?.object_id || s.selectedId })); pushFeed("system", "Blue Selector", message.selection || {}); break;
    case "spatial_edit_result": pushFeed("assistant", "Blue Edit Result", message.result || {}); break;
    case "manipulator_result": pushFeed("system", "Manipulator", message.message || `${message.action || "operation"} accepted.`); patchReport("manipulatorResult", message); break;
    case "sim_progress": patchReport("simProgress", message); pushFeed("system", "Simulation Progress", message); break;
    case "browser_result": patchReport("browserResult", message); pushFeed("system", "Caspian Browser", message); break;
    case "memory_result": patchReport("memoryResult", message); pushFeed("system", "Caspian Memory", message); break;
    case "voice_result": patchReport("voiceResult", message); pushFeed("system", "Caspian Voice", message); break;
    case "web_result": patchReport("webResult", message); pushFeed("system", "Caspian Web", message); break;
    case "image_result": patchReport("imageResult", message); pushFeed("system", "Caspian Image", message); break;
    case "checkpoint_result": patchReport("checkpointResult", message); pushFeed("system", "Caspian Checkpoint", message); break;
    case "todo_result": patchReport("todoResult", message); pushFeed("system", "Caspian Todo", message); break;
    case "optional_skills_result": patchReport("optionalSkillsResult", message); pushFeed("system", "Caspian Skills", message); break;
    case "caspian_subsystem_result": patchReport("caspianSubsystemResult", message); pushFeed("system", "Caspian Subsystems", message); break;
    case "fea_result":
      patchReport("feaResult", message);
      patchObjectResult(message.shape_id || message.shapeId, "feaResult", message.result || message);
      applySimulationVisuals({ ...(message.result || message), shape_id: message.shape_id || message.shapeId }, "feaResult");
      emitCaspianEvent("simulation.fea.completed", { ...message, scene: buildCaspianContextSnapshot() });
      scheduleCaspianContextSync("fea_result");
      pushFeed("system", "FEA", message.result || message);
      break;
    case "cfd_result":
      patchReport("cfdResult", message);
      patchObjectResult(message.shape_id || message.shapeId, "cfdResult", message.result || message);
      applySimulationVisuals({ ...(message.result || message), shape_id: message.shape_id || message.shapeId }, "cfdResult");
      emitCaspianEvent("simulation.cfd.completed", { ...message, scene: buildCaspianContextSnapshot() });
      scheduleCaspianContextSync("cfd_result");
      pushFeed("system", "CFD", message.result || message);
      break;
    case "modal_result": patchReport("modalResult", message); pushFeed("system", "Modal Analysis", message.result || message); break;
    case "coupled_result": patchReport("coupledResult", message); pushFeed("system", "Coupled Solver", message.result || message); break;
    case "transient_result": patchReport("transientResult", message); pushFeed("system", "Transient Dynamics", message.result || message); break;
    case "topology_result": patchReport("topologyResult", message); pushFeed("system", "Topology Optimization", message.result || message); break;
    case "cht_result": patchReport("chtResult", message); pushFeed("system", "CHT Solver", message.result || message); break;
    case "toolpath_result": patchReport("toolpathResult", message); pushFeed("system", "Toolpath", message.result || message); break;
    case "kinematics_result": patchReport("kinematicsResult", message); scene.setAssemblyJoints((message.result || message).joints || []); pushFeed("system", "Kinematics", message.result || message); break;
    case "materials_result": patchReport("materialsResult", message); pushFeed("system", "Material Database", message.result || message); break;
    case "standards_result": patchReport("standardsResult", message); pushFeed("system", "Standards", message.result?.summary || message.result || message); break;
    case "phase6_feature_catalog":
      patchReport("phase6FeatureCatalog", message.catalog || message);
      break;
    case "phase6_feature_result":
      patchReport("phase6FeatureResult", message.result || message);
      applySimulationVisuals(message.result?.result || message.result || message, "phase6FeatureResult");
      pushFeed("system", "Phase 6 Feature", message.result?.result?.summary || message.result?.summary || message.feature || message);
      break;
    case "smart_tools_catalog": patchReport("smartToolsCatalog", message); break;
    case "smart_tool_result": patchReport("smartToolResult", message); pushFeed("system", "Smart Tools", message.result?.summary || message.result || message); break;
    case "interrogation_result": {
      patchReport("interrogationResult", message);
      store.set((s) => ({
        ...s,
        reports: {
          ...s.reports,
          interrogationHistory: [message, ...(s.reports.interrogationHistory || [])].slice(0, 20)
        }
      }));
      scene.setInterrogationOverlays(message.overlays || message.result?.overlays || []);
      pushFeed("system", "Design Interrogation", message.summary || message.result?.summary || message);
      break;
    }
    case "mass_properties_result":
      patchReport("massPropertiesResult", message.result || message);
      patchReport("interrogationResult", message);
      scene.setMassPropertiesOverlay(message.result || message);
      pushFeed("system", "Mass Properties", message.result?.summary || message.summary || message);
      break;
    case "fit_analysis_result":
      patchReport("fitAnalysisResult", message.result || message);
      patchReport("interrogationResult", message);
      pushFeed("system", "ISO Fits", message.result?.summary || message.summary || message);
      break;
    case "ai_click_command_result":
      patchReport("aiClickCommandResult", message);
      pushFeed("system", "AI Click Command", message.summary || message);
      if (message.final_shape_id) pushTimeline("AI Selector", `Created ${message.final_shape_id}.`);
      break;
    case "task_automation_result":
      patchReport("taskAutomationResult", message);
      pushFeed("system", "Task Automation", message.summary || message);
      break;
    case "scheduler_result":
      patchReport("schedulerResult", message);
      pushFeed("system", "AI Scheduler", message.summary || message.status?.summary || message.job?.summary || message);
      break;
    case "overnight_result":
      patchReport("overnightResult", message);
      pushFeed("system", "Overnight Exploration", message.summary || message.job?.summary || message);
      break;
    case "self_improvement_result":
      patchReport("selfImprovementResult", message);
      pushFeed("system", "Self-Improvement", message.summary || message);
      break;
    case "pattern_library_result":
      patchReport("patternLibraryResult", message);
      break;
    case "product_builder_result":
      patchReport("productBuilderResult", message);
      pushFeed("system", "Product Builder", message.summary || message);
      break;
    case "reference_cem_catalog":
      patchReport("referenceCemCatalog", message.catalog || message);
      break;
    case "reference_cem_result":
      patchReport("referenceCemResult", message.result || message);
      applySimulationVisuals(message, "referenceCemResult");
      pushFeed("system", "Reference CEM", message.summary || message.result?.summary || message);
      if (message.result?.final_shape_id) pushTimeline("Reference CEM", `Preview built as ${message.result.final_shape_id}.`);
      break;
    case "context_graph_result": patchReport("contextGraphResult", message); pushFeed("system", "Context Graph", `${message.count ?? 0} node(s) matched.`); break;
    case "context_graph_visualization": patchReport("contextGraphVisualization", message.graph || message); break;
    case "context_graph_suggestions": patchReport("contextGraphSuggestions", message); pushFeed("system", "Context Graph Suggestions", `${message.count ?? 0} suggestion(s).`); break;
    case "context_graph_node_added":
    case "context_graph_edge_added":
      patchReport("contextGraphVisualization", message.graph || message);
      pushFeed("system", "Context Graph", message.node?.id || message.edge?.edge_type || "Graph updated.");
      break;
    case "context_graph_indexed":
      patchReport("contextGraphIndex", message);
      break;
    case "context_graph_auto_learn":
      pushFeed("system", "Context Graph", `Auto-learning ${message.enabled ? "enabled" : "disabled"}.`);
      break;
    case "assembly_result":
      patchReport("assemblyResult", message);
      store.set((s) => ({
        ...s,
        assembly: {
          ...s.assembly,
          active: message.assembly || s.assembly.active,
          bom: message.bom || s.assembly.bom,
          loadingReport: message.loading_report || s.assembly.loadingReport,
          explodeFactor: typeof message.explode_factor === "number" ? message.explode_factor : s.assembly.explodeFactor
        }
      }));
      if (message.assembly) scene.updateAssemblyComponents(message.assembly);
      if (typeof message.explode_factor === "number") scene.setExplodedView(message.explode_factor, message.assembly || store.get().assembly?.active);
      if (message.action === "camera_update") break;
      pushFeed("system", "Assembly", `${message.action || "updated"} complete.`);
      break;
    case "bom_result":
      patchReport("bomResult", message);
      store.set((s) => ({
        ...s,
        assembly: {
          ...s.assembly,
          active: message.assembly || s.assembly.active,
          bom: message.result || message
        }
      }));
      if (message.assembly) scene.updateAssemblyComponents(message.assembly);
      break;
    case "templates_list":
      templatesPanel.updateTemplates(message.templates || {});
      break;
    case "plugins_list":
      pluginsPanel.updateInventory(message.inventory || {});
      if (message.message) {
        pushFeed("system", "Plugins Hub", message.message);
      }
      break;
    default: pushFeed("system", message.type || "event", message); break;
  }
});

/* ── Keybindings ──────────────────────────────────────── */
bindKeybindings({
  focusAiBar:   () => { activateWorkspacePage("workspace"); activateModule("workspace"); aiPanel.focus(); },
  focusExport:  () => { activateRightTab("export"); exportPanel.focus(); },
  focusSectors: () => { activateRightTab("sectors"); },
  fitScene:     () => scene.focusAll(),
  toggleGrid:   () => toggleGridVisibility(),
  toggleTheme:  () => applyThemeToggle(),
  showShortcuts: () => shortcutsPanel.toggle(),
  setManipulatorMode: (mode) => {
    if (mode === "extrude") setSelectionMode("face");
    if (mode === "fillet") setSelectionMode("edge");
    setManipulatorMode(mode);
  },
  measureSelected: () => measureCurrentSelection(),
  undo:         () => { if (!scene.undoManipulator()) undoViewport(); },
  redo:         () => { if (!scene.redoManipulator()) redoViewport(); },
  alignCamera:  (vector) => scene.alignCamera(vector)
});

/* ── Bootstrap ────────────────────────────────────────── */
async function bootstrap() {
  aiSocket.connect();
  aiSocket.send({ type: "phase6_feature_catalog" });
  try { await pingGeometryServer(); patchConnections("geometry", "online"); }
  catch { patchConnections("geometry", "error"); pushFeed("error", "Geometry Offline", "Mesh preview server on http://localhost:5052 not reachable."); }
  pushTimeline("Workspace", "Kaiju GUI initialised.");
}
bootstrap();
