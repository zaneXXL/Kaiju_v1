import "../index.css";
import { createAiBarPanel } from "./panels/ai-bar.js";
import { createExportPanel } from "./panels/export-panel.js";
import { createModelTreePanel } from "./panels/model-tree.js";
import { createNodeGraphPanel } from "./panels/node-graph.js";
import { createPropertiesPanel } from "./panels/properties.js";
import { createSimulationPanel } from "./panels/simulation.js";
import { createToolbarPanel } from "./panels/toolbar.js";
import { fetchMeshPreview, pingGeometryServer } from "./services/geometry-client.js";
import { MeshStreamService } from "./services/mesh-stream.js";
import { WsClient } from "./services/ws-client.js";
import { bootstrapTheme, toggleTheme } from "./utils/theme.js";
import { bindKeybindings } from "./utils/keybindings.js";
import { KaijuScene } from "./viewport/scene.js";

const appRoot = document.getElementById("app");
const initialTheme = bootstrapTheme();

function nowLabel() {
  return new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date());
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
  feed: [], exports: [], timeline: [],
  reports: { gslPlan: null, audit: null, performance: null, critique: null, cadSearchResults: [], partSearchResults: [] },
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
    <div class="brand-block">
      <div class="brand-mark">K</div>
      <div class="brand-copy">
        <h1>KAIJU</h1>
        <p>LCEM · WORKSPACE</p>
      </div>
    </div>

    <nav class="module-nav" aria-label="Modules">
      <button type="button" class="mod-btn active" data-module="workspace">Workspace</button>
      <button type="button" class="mod-btn" data-module="ops">Ops</button>
      <button type="button" class="mod-btn" data-module="workflow">Workflow</button>
      <button type="button" class="mod-btn" data-module="simulation">Simulation</button>
      <button type="button" class="mod-btn" data-module="export">Export</button>
    </nav>

    <div class="topbar-meta">
      <div class="status-chip" data-status-chip="ai"><span class="status-dot"></span><span>AI</span></div>
      <div class="status-chip" data-status-chip="geometry"><span class="status-dot"></span><span>GEO</span></div>
      <div class="status-chip" data-status-chip="mesh"><span class="status-dot"></span><span>MESH</span></div>
      <span class="chip" data-role="scene-stats">0 obj</span>
      <button type="button" class="tb-btn" data-viewport-action="fit">${ICONS.fit}<span>Fit</span></button>
      <button type="button" class="tb-btn" data-viewport-action="theme">${ICONS.theme}<span>Theme</span></button>
      <button type="button" class="tb-btn tb-primary" data-viewport-action="refresh">${ICONS.refresh}<span>Refresh</span></button>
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
              <button type="button" class="icon-button" data-viewport-action="refresh" title="Refresh mesh">${ICONS.refresh}</button>
              <button type="button" class="icon-button" data-viewport-action="theme" title="Toggle theme">${ICONS.theme}</button>
            </div>
          </div>

          <div class="viewport-bottom-bar">
            <div class="viewport-card" id="viewport-summary">
              <strong>Viewport idle</strong>
              <p>Create geometry from the toolbar or AI to begin streaming meshes.</p>
            </div>
            <div class="vp-coords">
              <span><span class="coord-label">X</span><span class="coord-val" id="coord-x">0.0</span></span>
              <span><span class="coord-label">Y</span><span class="coord-val" id="coord-y">0.0</span></span>
              <span><span class="coord-label">Z</span><span class="coord-val" id="coord-z">0.0</span></span>
            </div>
            <div class="viewport-card" id="viewport-selection" style="min-width:140px">No selection</div>
          </div>
        </div>
      </section>

      <!-- NODE GRAPH -->
      <section id="node-graph-panel"></section>
    </main>

    <!-- RIGHT PANEL — tabbed -->
    <aside class="right-panel-container">
      <div class="right-tab-bar">
        <button type="button" class="rtab active" data-rtab="ops">OPS</button>
        <button type="button" class="rtab" data-rtab="properties">PROPS</button>
        <button type="button" class="rtab" data-rtab="simulation">SIM</button>
        <button type="button" class="rtab" data-rtab="export">EXPORT</button>
        <button type="button" class="rtab" data-rtab="ai">AI</button>
      </div>
      <div class="right-content">
        <div class="rtab-pane active" id="ops-panel"></div>
        <div class="rtab-pane" id="properties-panel"></div>
        <div class="rtab-pane" id="simulation-panel"></div>
        <div class="rtab-pane" id="export-panel"></div>
        <div class="rtab-pane" id="ai-panel"></div>
      </div>
    </aside>

  </div><!-- /workspace-grid -->

  <!-- STATUS BAR -->
  <footer class="kaiju-statusbar">
    <span class="sb-item sb-conn">● KAIJU · AI WORKSPACE</span>
    <span class="sb-item sb-bright" data-role="sb-mode">SEL</span>
    <span class="sb-item" data-role="sb-error"></span>
    <span class="sb-spacer"></span>
    <span class="sb-item sb-accent">PicoGK · ShapeKernel · OCCT · FreeCAD</span>
    <span class="sb-item" data-role="sb-fps">FPS —</span>
    <span class="sb-item" data-role="sb-verts">0 verts</span>
  </footer>

</div>
`;

/* ── DOM references ───────────────────────────────────── */
const viewportCanvas    = document.getElementById("viewport-canvas");
const viewportSummary   = document.getElementById("viewport-summary");
const viewportSelection = document.getElementById("viewport-selection");
const sceneStatsChip    = document.querySelector("[data-role='scene-stats']");
const sbVerts           = document.querySelector("[data-role='sb-verts']");
const sbFps             = document.querySelector("[data-role='sb-fps']");
const sbError           = document.querySelector("[data-role='sb-error']");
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
    });
  });
});

/* ── Right-panel tab switching ────────────────────────── */
const rtabs  = document.querySelectorAll(".rtab");
const rpanes = document.querySelectorAll(".rtab-pane");
const moduleButtons = document.querySelectorAll(".mod-btn");

function activateRightTab(tabName) {
  rtabs.forEach((tab) => tab.classList.toggle("active", tab.dataset.rtab === tabName));
  rpanes.forEach((pane) => pane.classList.toggle("active", pane.id === `${tabName}-panel`));
}

function activateModule(moduleName) {
  moduleButtons.forEach((btn) => btn.classList.toggle("active", btn.dataset.module === moduleName));
}

rtabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    activateRightTab(tab.dataset.rtab);
    if (tab.dataset.rtab === "simulation") activateModule("simulation");
    else if (tab.dataset.rtab === "export") activateModule("export");
    else activateModule("workspace");
  });
});

/* ── Services ─────────────────────────────────────────── */
const aiSocket   = new WsClient(import.meta.env.VITE_AI_WS_URL ?? "ws://localhost:5051/ai", { name: "AI orchestrator" });
const meshStream = new MeshStreamService();
const scene      = new KaijuScene(viewportCanvas, { theme: initialTheme, onSelect: (sel) => selectObject(sel) });

/* ── Store helpers ────────────────────────────────────── */
function pushFeed(kind, label, payload) {
  store.set((s) => ({ ...s, feed: [...s.feed, { kind, label, payload, time: nowLabel() }] }));
}
function pushTimeline(label, message) {
  store.set((s) => ({ ...s, timeline: [...s.timeline, { label, message, time: nowLabel() }] }));
}
function patchConnections(key, status) {
  store.set((s) => ({ ...s, connection: { ...s.connection, [key]: status } }));
}

/* ── Scene stats → DOM ────────────────────────────────── */
function syncSceneStats() {
  const stats = scene.getSceneStats();
  const count = stats.objectCount;
  const tris  = Math.round(stats.triangleCount).toLocaleString();
  sceneStatsChip.textContent = `${count} obj · ${tris}t`;
  if (sbVerts) sbVerts.textContent = `${tris} verts`;
}

/* ── Selection summary ────────────────────────────────── */
function summarizeSelection(state) {
  const selected = state.selectedId ? state.objects[state.selectedId] : null;
  if (!selected) { viewportSelection.textContent = "No selection"; return; }
  const pt = state.spatialSelection?.point;
  viewportSelection.innerHTML = `
    <strong>${selected.label || selected.objectId}</strong>
    <p>${selected.objectId} · ${(selected.volumeCubicMm / 1000).toFixed(2)} cm³ · ${selected.triangleCount.toLocaleString()} tris${pt ? ` · ${pt.x.toFixed(1)}, ${pt.y.toFixed(1)}, ${pt.z.toFixed(1)}` : ""}</p>`;
}

function summarizeViewport(state) {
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
function reorderObjects(fromId, toId) {
  store.set((state) => {
    const order = [...state.objectOrder];
    const fi = order.indexOf(fromId), ti = order.indexOf(toId);
    if (fi === -1 || ti === -1) return state;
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
  if (nextId && detail.point) aiSocket.send({ type: "spatial_select", selection: { objectId: nextId, point: detail.point, normal: detail.normal ?? null } });
}

function upsertObject(payload, eventLabel = "geometry_ready") {
  const triangleCount = Math.floor((payload.mesh?.faces?.length ?? 0) / 3);
  store.set((state) => {
    const current = state.objects[payload.objectId] ?? {};
    const objectOrder = state.objectOrder.includes(payload.objectId) ? state.objectOrder : [...state.objectOrder, payload.objectId];
    return {
      ...state,
      objects: { ...state.objects, [payload.objectId]: { ...current, objectId: payload.objectId, label: payload.label || current.label || payload.objectId, mesh: payload.mesh, volumeCubicMm: payload.volumeCubicMm ?? current.volumeCubicMm ?? 0, bounds: payload.bounds ?? current.bounds ?? null, triangleCount, lastEventLabel: eventLabel } },
      objectOrder,
      selectedId: state.selectedId ?? payload.objectId
    };
  });
  scene.addOrUpdateShape(payload);
  scene.selectShape(store.get().selectedId);
  syncSceneStats();
}

async function refreshShapeMesh(shapeId) {
  if (!shapeId) return;
  patchConnections("mesh", "connecting");
  try {
    const streamed = await meshStream.refresh(shapeId);
    upsertObject({ objectId: streamed.shapeId, label: streamed.label, mesh: { vertices: streamed.vertices ?? streamed.mesh?.vertices ?? [], faces: streamed.faces ?? streamed.mesh?.faces ?? [] }, volumeCubicMm: store.get().objects[shapeId]?.volumeCubicMm ?? 0, bounds: store.get().objects[shapeId]?.bounds ?? null }, "mesh_stream");
    patchConnections("mesh", "online");
    pushTimeline("Mesh Stream", `Refreshed live mesh for ${shapeId}.`);
  } catch {
    patchConnections("mesh", "error");
    const fetched = await fetchMeshPreview(shapeId);
    upsertObject({ objectId: fetched.shapeId, label: fetched.label, mesh: fetched.mesh, volumeCubicMm: fetched.volumeCubicMm, bounds: store.get().objects[shapeId]?.bounds ?? null }, "mesh_rest");
  }
}

/* ── Command system ───────────────────────────────────── */
async function issueCommand(type, params, expect = "shape", timeoutMs = 90000) {
  const matcher = (msg) => {
    if (msg.type === "error" || msg.type === "ai_error") return true;
    if (expect === "shape") return msg.type === "geometry_ready";
    if (expect === "measurement") return msg.type === "measurement";
    if (expect === "export") return msg.type === "export_ready";
    return false;
  };
  const wait = aiSocket.waitFor(matcher, { timeoutMs });
  aiSocket.send({ type, params });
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

function buildQuickWorkflow(text, state) {
  const n = text.toLowerCase();
  if (n.includes("search") || n.includes("import") || n.includes("cad")) return null;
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
    else if (action === "grid") { scene.toggleGrid(); }
    else if (action === "theme") { applyThemeToggle(); }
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
  const resolve = (ref) => resolvedOutputs.get(ref) ?? ref;
  switch (node.type) {
    case "sphere":    return { type: "shape.sphere",   expect: "shape",  params: { label: d.label, radius_mm: +d.radius_mm || 45, center: { x: 0, y: 0, z: 0 } } };
    case "box":       return { type: "shape.box",      expect: "shape",  params: { label: d.label, center: { x: 0, y: 0, z: 0 }, length_mm: +d.length_mm || 90, width_mm: +d.width_mm || 65, depth_mm: +d.depth_mm || 48 } };
    case "cylinder":  return { type: "shape.cylinder", expect: "shape",  params: { label: d.label, center: { x: 0, y: 0, z: 0 }, radius_mm: +d.radius_mm || 24, length_mm: +d.length_mm || 80 } };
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
    case "export":    return { type: "export.stl",     expect: "export", params: { shape_id: resolve(d.sourceRef), path: d.path } };
    default: throw new Error(`Unsupported node type ${node.type}.`);
  }
}

function loadWorkflowTemplate(nodeGraphPanel) {
  const sphere = nodeGraphPanel.createNode("sphere"); sphere.data.label = "TPMS Host Sphere"; sphere.data.radius_mm = 46;
  const schwartz = nodeGraphPanel.createNode("schwartz"); schwartz.data.label = "Template Schwartz"; schwartz.data.sourceRef = sphere.id; schwartz.data.cell_size_mm = 14; schwartz.data.wall_thickness_mm = 1.8;
  const modulate = nodeGraphPanel.createNode("modulate"); modulate.data.label = "Template Modulation"; modulate.data.sourceRef = schwartz.id; modulate.data.mode = "gyroid"; modulate.data.amplitude_mm = 1.2; modulate.data.wavelength_mm = 20;
  const exportNode = nodeGraphPanel.createNode("export"); exportNode.data.sourceRef = modulate.id; exportNode.data.path = "exports/phase7_template_result.stl";
  store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes: [sphere, schwartz, modulate, exportNode] } }));
}

/* ── Panel initialisation ─────────────────────────────── */
const iconStripPanel = document.getElementById("icon-strip-panel");

// Icon strip — quick action buttons using the strip-btn style
iconStripPanel.innerHTML = `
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

// Nav mode buttons (decorative active state only)
const navModes = ["sel", "move", "orbit"];
iconStripPanel.querySelectorAll("[data-action]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const action = btn.dataset.action;
    if (navModes.includes(action)) {
      iconStripPanel.querySelectorAll("[data-action]").forEach((b) => { if (navModes.includes(b.dataset.action)) b.classList.remove("active"); });
      btn.classList.add("active");
    }
    runToolbarAction(action);
  });
});

const toolbarPanel = createToolbarPanel(document.getElementById("ops-panel"), {
  sphere: () => runToolbarAction("sphere"), box: () => runToolbarAction("box"), cylinder: () => runToolbarAction("cylinder"),
  shell: () => runToolbarAction("shell"), gyroid: () => runToolbarAction("gyroid"), smooth: () => runToolbarAction("smooth"),
  union: () => runToolbarAction("union"), subtract: () => runToolbarAction("subtract"), intersect: () => runToolbarAction("intersect"),
  fit: () => scene.focusAll(), grid: () => scene.toggleGrid(), theme: () => applyThemeToggle()
});

const modelTreePanel = createModelTreePanel(document.getElementById("model-tree-panel"), {
  onSelect: (objectId) => selectObject(objectId),
  onFocus:  (objectId) => scene.focusShape(objectId),
  onFocusAll: () => scene.focusAll(),
  onRefresh: (objectId) => refreshShapeMesh(objectId),
  onReorder: reorderObjects
});

const propertiesPanel = createPropertiesPanel(document.getElementById("properties-panel"), {
  onMeasure: () => measureSelected()
});

const simulationPanel = createSimulationPanel(document.getElementById("simulation-panel"), {
  onMeasure: () => measureSelected(),
  onCritique: () => critiqueSelected()
});

const exportPanel = createExportPanel(document.getElementById("export-panel"), {
  onExport: async ({ shapeId, format, path }) => {
    if (!shapeId || !path) return;
    try {
      const type = format === "openvdb" ? "export.openvdb" : "export.stl";
      await issueCommand(type, { shape_id: shapeId, path }, "export");
      pushTimeline("Export", `${shapeId} exported to ${path}.`);
    } catch (error) {
      pushFeed("error", "Export Error", String(error.message || error));
    }
  }
});

const aiPanel = createAiBarPanel(document.getElementById("ai-panel"), {
  onSend: async (content) => {
    pushFeed("user", "Prompt", content);
    const quickWorkflow = buildQuickWorkflow(content, store.get());
    if (quickWorkflow) {
      try { pushFeed("system", "AI Quick Route", "Detected geometry intent — executing directly."); await runQuickWorkflow(content, quickWorkflow); }
      catch (error) { pushFeed("error", "AI Quick Route Error", String(error.message || error)); }
      return;
    }
    aiSocket.send({ type: "ai_message", content });
    pushTimeline("AI Prompt", content);
  },
  onAutopilot: (content) => { pushFeed("user", "Autopilot", content); aiSocket.send({ type: "autonomous_design", content }); pushTimeline("Autopilot", content); },
  onMultimodal: (content, assetPath) => { const assetPaths = assetPath ? [assetPath] : []; pushFeed("user", "Multimodal Prompt", { content, assetPaths }); aiSocket.send({ type: "multimodal_design", content, asset_paths: assetPaths }); pushTimeline("Multimodal", `${content}${assetPath ? ` (${assetPath})` : ""}`); },
  onSpatialEdit: (instruction) => {
    const selection = store.get().spatialSelection;
    if (!selection?.objectId) { pushFeed("error", "Blue Selector", "Select a shape region first."); return; }
    pushFeed("user", "Blue Edit", { instruction, selection });
    aiSocket.send({ type: "spatial_edit", instruction, selection });
    pushTimeline("Blue Selector", instruction);
  },
  onCadSearch: (query) => { aiSocket.send({ type: "cad_search", query }); pushFeed("user", "CAD Search", query); pushTimeline("CAD Search", query); },
  onClearFeed: () => store.set((s) => ({ ...s, feed: [] }))
});

const nodeGraphPanel = createNodeGraphPanel(document.getElementById("node-graph-panel"), {
  onAddNode: (type) => { if (!type) return; store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes: [...s.workflow.nodes, nodeGraphPanel.createNode(type)] } })); },
  onPatchNode: (nodeId, field, value) => { store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes: s.workflow.nodes.map((n) => n.id === nodeId ? { ...n, data: { ...n.data, [field]: value } } : n) } })); },
  onDuplicateNode: (nodeId) => { const node = store.get().workflow.nodes.find((n) => n.id === nodeId); if (!node) return; const dup = nodeGraphPanel.createNode(node.type); dup.data = { ...node.data }; dup.label = node.label; store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes: [...s.workflow.nodes, dup] } })); },
  onRemoveNode: (nodeId) => { store.set((s) => ({ ...s, workflow: { ...s.workflow, nodes: s.workflow.nodes.filter((n) => n.id !== nodeId) } })); },
  onTemplate: () => loadWorkflowTemplate(nodeGraphPanel),
  onRun: () => runWorkflow()
});

moduleButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    const moduleName = btn.dataset.module;
    activateModule(moduleName);
    if (moduleName === "simulation") activateRightTab("simulation");
    else if (moduleName === "export") activateRightTab("export");
    else activateRightTab("ops");
  });
});

/* ── Viewport action buttons ──────────────────────────── */
document.querySelectorAll("[data-viewport-action]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const action = btn.dataset.viewportAction;
    if (action === "fit") scene.focusAll();
    else if (action === "grid") scene.toggleGrid();
    else if (action === "refresh") refreshShapeMesh(store.get().selectedId || store.get().objectOrder.at(-1));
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
  modelTreePanel.update(state);
  propertiesPanel.update(state);
  simulationPanel.update(state);
  exportPanel.update(state);
  aiPanel.update(state);
  nodeGraphPanel.update(state);
  toolbarPanel.update(state);
});

/* ── AI socket messages (identical logic to original) ─── */
aiSocket.addEventListener("status", (e) => patchConnections("ai", e.detail.status));
meshStream.addEventListener("status", (e) => patchConnections("mesh", e.detail.status));

aiSocket.addEventListener("message", (event) => {
  const message = event.detail;
  switch (message.type) {
    case "ai_connected":      patchConnections("ai", "online"); pushFeed("system", "AI Connected", message.message || "Connected."); break;
    case "ai_reply":          pushFeed("assistant", "AI Reply", message.message || ""); break;
    case "ai_thinking":       pushFeed("system", "AI Thinking", message.message || ""); break;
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
      pushFeed("system", "Export Ready", `${message.shapeId} → ${message.path}`);
      break;
    case "gsl_plan":          store.set((s) => ({ ...s, reports: { ...s.reports, gslPlan: message.plan } })); pushFeed("system", "GSL Plan", message.plan); break;
    case "design_audit":      store.set((s) => ({ ...s, reports: { ...s.reports, audit: message } })); pushFeed("system", "Design Audit", message); break;
    case "performance_report": store.set((s) => ({ ...s, reports: { ...s.reports, performance: message } })); pushFeed("system", "Performance", message); break;
    case "design_critique_result": store.set((s) => ({ ...s, reports: { ...s.reports, critique: message } })); pushFeed("assistant", "Design Critique", message.summary || ""); break;
    case "cad_search_results": store.set((s) => ({ ...s, reports: { ...s.reports, cadSearchResults: message.results || [] } })); pushFeed("system", "CAD Search", message.results || []); break;
    case "part_search_results": store.set((s) => ({ ...s, reports: { ...s.reports, partSearchResults: message.results || [] } })); pushFeed("system", "Part Search", message.results || []); break;
    case "autonomous_design_result": pushFeed("assistant", "Autonomous Design", message.result?.summary || message.result || {}); break;
    case "multimodal_design_result": pushFeed("assistant", "Multimodal Design", message.result?.summary || message.result || {}); break;
    case "spatial_selection":  store.set((s) => ({ ...s, spatialSelection: message.selection || null, selectedId: message.selection?.object_id || s.selectedId })); pushFeed("system", "Blue Selector", message.selection || {}); break;
    case "spatial_edit_result": pushFeed("assistant", "Blue Edit Result", message.result || {}); break;
    default: pushFeed("system", message.type || "event", message); break;
  }
});

/* ── Keybindings ──────────────────────────────────────── */
bindKeybindings({
  focusAiBar:   () => { document.querySelector("[data-rtab='ai']")?.click(); aiPanel.focus(); },
  focusExport:  () => { document.querySelector("[data-rtab='export']")?.click(); exportPanel.focus(); },
  fitScene:     () => scene.focusAll(),
  toggleGrid:   () => scene.toggleGrid(),
  toggleTheme:  () => applyThemeToggle(),
  alignCamera:  (vector) => scene.alignCamera(vector)
});

/* ── Bootstrap ────────────────────────────────────────── */
async function bootstrap() {
  aiSocket.connect();
  try { await pingGeometryServer(); patchConnections("geometry", "online"); }
  catch { patchConnections("geometry", "error"); pushFeed("error", "Geometry Offline", "Mesh preview server on http://localhost:5052 not reachable."); }
  pushTimeline("Workspace", "Kaiju GUI initialised.");
}
bootstrap();
