import { escapeHtml, metricGrid, jsonPreview, emptyState } from "./panel-kit.js";

const CAPABILITY_GROUPS = [
  {
    id: "cem",
    eyebrow: "CEM-first",
    title: "Engineering Generators",
    summary: "Spec-first design modules that turn requirements into geometry, analysis metadata, and exports.",
    actions: [
      {
        label: "Rocket Nozzle",
        prompt: "Build a 3500 N regenerative rocket nozzle with cooling channels and structural thermal checks",
        tags: ["Propulsion", "Thermal", "FEA"],
      },
      {
        label: "Lattice Aircraft",
        prompt: "Build a small airplane with lattice infill, CFD pressure field, and FEA wing-root stress",
        tags: ["Aircraft", "CFD", "Lattice"],
      },
      {
        label: "Electric Motor",
        prompt: "Create an electric motor with rotor, stator, shaft, 12 Nm torque, 3200 rpm, and thermal analysis",
        tags: ["Motor", "EM", "Thermal"],
      },
      {
        label: "Heat Exchanger",
        prompt: "Design a counterflow heat exchanger with gyroid channels and pressure drop targets",
        tags: ["HeatX", "Flow", "Thermal"],
      },
      {
        label: "Loaded Bracket",
        prompt: "Build a lightweight bracket that survives 500 pounds of load with FEA and mass reduction",
        tags: ["Structural", "FEA", "Optimization"],
      },
      {
        label: "Pressure Vessel",
        prompt: "Build a gyroid reinforced pressure vessel for 250 psi with safety factor reporting",
        tags: ["Pressure", "Gyroid", "Safety"],
      },
    ],
  },
  {
    id: "geometry",
    eyebrow: "Geometry Kernel",
    title: "PicoGK / ShapeKernel Runtime",
    summary: "Direct voxel geometry, booleans, mesh modifiers, lattices, helical sweeps, and manufacturing exports.",
    actions: [
      { label: "Sphere Shell", prompt: "Create a 50mm sphere and shell it to 3mm", tags: ["Primitive", "Shell"] },
      { label: "Gyroid Cylinder", prompt: "Create a cylinder and fill it with a gyroid lattice", tags: ["Cylinder", "TPMS"] },
      { label: "Helical Sweep", prompt: "Create a spring helix with 6 turns and 4mm tube radius", tags: ["Sweep", "Helix"] },
      { label: "Voronoi Lattice", prompt: "Build a Voronoi lattice block for lightweighting", tags: ["Voronoi", "Lattice"] },
    ],
  },
  {
    id: "simulation",
    eyebrow: "Simulation",
    title: "Solved Fields And Overlays",
    summary: "CalculiX/SU2/Gmsh bridges plus proxy fields for live visualization when full solvers are unavailable.",
    actions: [
      { label: "Run FEA", prompt: "Run FEA on the selected shape with aluminum 6061 and 2200 N load", tags: ["CalculiX", "Stress"] },
      { label: "Run CFD", prompt: "Run CFD on the selected shape at 42 m/s and show streamlines", tags: ["SU2", "Flow"] },
      { label: "Modal Check", prompt: "Run modal resonance analysis on the selected shape", tags: ["Modal", "Frequency"] },
      { label: "Topology", prompt: "Run topology optimization on the selected shape with 35 percent target mass", tags: ["Adjoint", "Mass"] },
    ],
  },
  {
    id: "ai",
    eyebrow: "Caspian",
    title: "AI Workflow And Memory",
    summary: "Natural chat, build routing, context graph, design memory, product planning, plugins, and automation.",
    actions: [
      { label: "Explain Workspace", prompt: "What can you do in this workspace and what should I build next?", tags: ["Chat", "Guide"] },
      { label: "Critique Design", prompt: "Critique the selected design for manufacturability, mass, and simulation risk", tags: ["Audit", "DFM"] },
      { label: "Build Product", prompt: "Plan a product assembly with housing, fasteners, and functional parts", tags: ["Assembly", "BOM"] },
      { label: "Schedule Optimize", prompt: "Schedule a 6 hour lightweight optimization for the selected design", tags: ["Scheduler", "Loop"] },
    ],
  },
];

const LIVE_COMMANDS = [
  "shape.sphere",
  "shape.box",
  "shape.cylinder",
  "bool.union",
  "bool.subtract",
  "bool.intersect",
  "mesh.shell",
  "mesh.offset",
  "mesh.fillet",
  "mesh.smooth",
  "ai.lattice.gyroid",
  "ai.lattice.schwartz",
  "ai.lattice.voronoi",
  "lattice.volume",
  "lattice.conformal",
  "ai.sweep.helix",
  "field.driven.shell",
  "export.stl",
  "export.openvdb",
];

function reportFrom(state, key) {
  return state?.reports?.[key]?.result || state?.reports?.[key] || null;
}

function statusPill(label, state = "ready") {
  return `<span class="capability-pill" data-state="${escapeHtml(state)}">${escapeHtml(label)}</span>`;
}

function renderAction(action) {
  return `
    <article class="capability-action-card">
      <div>
        <h4>${escapeHtml(action.label)}</h4>
        <p>${escapeHtml(action.prompt)}</p>
      </div>
      <div class="capability-tags">
        ${(action.tags || []).map((tag) => statusPill(tag)).join("")}
      </div>
      <div class="capability-action-row">
        <button type="button" class="panel-button primary" data-cap-build="${escapeHtml(action.prompt)}">Build</button>
        <button type="button" class="panel-button ghost" data-cap-draft="${escapeHtml(action.prompt)}">Draft</button>
      </div>
    </article>
  `;
}

function renderGroup(group) {
  return `
    <section class="capability-group" data-capability-group="${escapeHtml(group.id)}">
      <header>
        <p class="panel-eyebrow">${escapeHtml(group.eyebrow)}</p>
        <h3>${escapeHtml(group.title)}</h3>
        <span>${escapeHtml(group.summary)}</span>
      </header>
      <div class="capability-action-grid">
        ${group.actions.map(renderAction).join("")}
      </div>
    </section>
  `;
}

function latestRouteSummary(state) {
  const route = reportFrom(state, "cemRoute");
  if (!route) {
    return `
      <article class="capability-live-card">
        <p class="panel-eyebrow">Route</p>
        <h3>No CEM route yet</h3>
        <span>Press Build on an engineering prompt to see how Caspian classifies it.</span>
      </article>
    `;
  }
  return `
    <article class="capability-live-card">
      <p class="panel-eyebrow">Latest Route</p>
      <h3>${escapeHtml(route.domain || "engineering")}</h3>
      <span>${escapeHtml(route.reason || "CEM-first route selected.")}</span>
      ${metricGrid([
        { label: "route", value: route.route || "n/a" },
        { label: "confidence", value: `${Math.round(Number(route.confidence || 0) * 100)}%` },
        { label: "signals", value: (route.signals || []).join(", ") || "none" },
      ])}
    </article>
  `;
}

function latestResultSummary(state) {
  const result = reportFrom(state, "autonomousDesignResult");
  if (!result) {
    return `
      <article class="capability-live-card">
        <p class="panel-eyebrow">Build Result</p>
        <h3>Waiting for first CEM build</h3>
        <span>Results will show shape ID, route, status, export path, and simulation summaries.</span>
      </article>
    `;
  }
  const simulation = result.simulation || {};
  const cfdSummary = simulation.cfd?.summary || "";
  const feaSummary = simulation.fea?.summary || "";
  return `
    <article class="capability-live-card capability-live-card--result">
      <p class="panel-eyebrow">Latest CEM Build</p>
      <h3>${escapeHtml(result.label || result.route || "CEM result")}</h3>
      <span>${escapeHtml(result.summary || "CEM build complete.")}</span>
      ${metricGrid([
        { label: "status", value: result.status || "n/a" },
        { label: "route", value: result.route || "n/a" },
        { label: "shape", value: result.final_shape_id || "n/a" },
        { label: "converged", value: result.converged ? "yes" : "review" },
      ])}
      ${cfdSummary || feaSummary ? `<div class="capability-sim-notes">${[cfdSummary, feaSummary].filter(Boolean).map((item) => `<p>${escapeHtml(item)}</p>`).join("")}</div>` : ""}
    </article>
  `;
}

function featureSummary(state) {
  const catalog = reportFrom(state, "phase6FeatureCatalog")?.catalog || reportFrom(state, "phase6FeatureCatalog") || {};
  const featureCount = Number(catalog.feature_count || 0);
  const batches = catalog.batches || {};
  const batchItems = Object.entries(batches).map(([key, value]) => ({ label: key, value: String(value) }));
  return `
    <article class="capability-live-card">
      <p class="panel-eyebrow">Feature Registry</p>
      <h3>${featureCount || 38} registered tools</h3>
      <span>Physics, geometry, AI, platform, and bonus capability handlers.</span>
      ${batchItems.length ? metricGrid(batchItems) : ""}
    </article>
  `;
}

export function createCapabilitiesPanel(root, callbacks = {}) {
  let lastState = {};

  function render() {
    if (!root) return;
    root.innerHTML = `
      <section class="capabilities-panel">
        <header class="capabilities-hero">
          <div>
            <p class="panel-eyebrow">KAIJU Capability Map</p>
            <h2>CEM-first engineering workspace</h2>
            <span>
              KAIJU now treats advanced prompts as engineering specifications first:
              choose a domain, generate a design program, execute PicoGK geometry,
              then attach analysis, memory, and manufacturing outputs.
            </span>
          </div>
          <div class="capabilities-hero-actions">
            <button type="button" class="panel-button primary" data-cap-open="reference-cem">Open Ref CEM</button>
            <button type="button" class="panel-button ghost" data-cap-open="simulation">Open Simulation</button>
            <button type="button" class="panel-button ghost" data-cap-open="workflow">Open Workflow</button>
          </div>
        </header>

        <div class="capability-live-grid">
          ${latestRouteSummary(lastState)}
          ${latestResultSummary(lastState)}
          ${featureSummary(lastState)}
        </div>

        <div class="capability-command-strip" aria-label="Live geometry commands">
          ${LIVE_COMMANDS.map((command) => statusPill(command, "command")).join("")}
        </div>

        <div class="capability-groups">
          ${CAPABILITY_GROUPS.map(renderGroup).join("")}
        </div>

        <details class="capability-json-details">
          <summary>Latest CEM JSON</summary>
          ${reportFrom(lastState, "autonomousDesignResult") ? jsonPreview(reportFrom(lastState, "autonomousDesignResult")) : emptyState("No autonomous design result yet.")}
        </details>
      </section>
    `;
  }

  root?.addEventListener("click", (event) => {
    const build = event.target.closest("[data-cap-build]")?.getAttribute("data-cap-build");
    if (build) {
      callbacks.onBuild?.(build);
      return;
    }
    const draft = event.target.closest("[data-cap-draft]")?.getAttribute("data-cap-draft");
    if (draft) {
      callbacks.onDraft?.(draft);
      return;
    }
    const page = event.target.closest("[data-cap-open]")?.getAttribute("data-cap-open");
    if (page) callbacks.onOpen?.(page);
  });

  return {
    update(state) {
      lastState = state || {};
      render();
    },
  };
}
