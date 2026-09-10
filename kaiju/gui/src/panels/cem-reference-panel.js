import { emptyState, escapeHtml, formatNumber, jsonPreview, metricGrid, progressBar } from "./panel-kit.js";

const MODULES = [
  { kind: "propulsion", label: "Propulsion", source: "CEM-reference" },
  { kind: "heat_exchanger", label: "HelixHeatX", source: "HelixHeatX" },
  { kind: "advanced_lattice", label: "Lattice", source: "LatticeLibrary" },
  { kind: "metamaterial", label: "QuasiCrystal", source: "QuasiCrystals" },
  { kind: "wheel", label: "Rover Wheel", source: "RoverWheel" },
];

const FIELDSETS = {
  propulsion: [
    ["label", "text", "reference_propulsion_stack"],
    ["thrust_n", "number", 1200],
    ["chamber_pressure_bar", "number", 28],
    ["chamber_temp_k", "number", 3300],
    ["exit_pressure_bar", "number", 1],
    ["length_mm", "number", 180],
    ["chamber_radius_mm", "number", 38],
    ["cooling_channel_count", "number", 18],
  ],
  heat_exchanger: [
    ["label", "text", "helix_heatx_core"],
    ["length_mm", "number", 120],
    ["outer_radius_mm", "number", 38],
    ["helix_radius_mm", "number", 21],
    ["turns", "number", 6],
    ["hot_channel_radius_mm", "number", 3.2],
    ["cold_channel_radius_mm", "number", 3],
    ["fin_count", "number", 24],
  ],
  advanced_lattice: [
    ["label", "text", "reference_advanced_lattice"],
    ["cell_array.mode", "select", "regular", ["regular", "conformal", "graded"]],
    ["cell_array.volume_type", "select", "box", ["box", "sphere", "cylinder"]],
    ["cell_array.size_x_mm", "number", 80],
    ["cell_array.size_y_mm", "number", 60],
    ["cell_array.size_z_mm", "number", 40],
    ["cell_array.cell_size_mm", "number", 10],
    ["lattice_type.topology", "select", "octet", ["grid", "octet", "bcc", "fcc", "diamond", "kelvin", "voronoi"]],
    ["beam_thickness.radius_mm", "number", 1.2],
  ],
  metamaterial: [
    ["label", "text", "penrose_metamaterial"],
    ["pattern", "select", "penrose", ["penrose", "radial", "aperiodic"]],
    ["radius_mm", "number", 70],
    ["rings", "number", 7],
    ["beam_radius_mm", "number", 0.9],
    ["target_band_hz", "number", 2500],
  ],
  wheel: [
    ["label", "text", "reference_rover_wheel"],
    ["outer_radius_mm", "number", 90],
    ["hub_radius_mm", "number", 28],
    ["width_mm", "number", 48],
    ["tread_pattern", "select", "chevron", ["chevron", "sine", "ribbed", "regolith"]],
    ["layer_count", "number", 3],
    ["spoke_count", "number", 18],
    ["beam_radius_mm", "number", 1.6],
  ],
};

function setDeep(target, path, value) {
  const parts = path.split(".");
  let cursor = target;
  for (const part of parts.slice(0, -1)) {
    cursor[part] = cursor[part] || {};
    cursor = cursor[part];
  }
  cursor[parts.at(-1)] = value;
}

function readPayload(root, kind) {
  const payload = {};
  root.querySelectorAll(`[data-cem-field][data-kind="${kind}"]`).forEach((field) => {
    const name = field.getAttribute("name");
    const raw = field.type === "number" || field.type === "range" ? Number(field.value) : String(field.value || "").trim();
    setDeep(payload, name, raw);
  });
  return payload;
}

function resultFromState(state) {
  const report = state?.reports?.referenceCemResult || null;
  return report?.result || report || null;
}

function fieldValue(field, result) {
  const [name, , fallback] = field;
  const spec = result?.spec || {};
  const value = name.split(".").reduce((acc, key) => acc?.[key], spec);
  return value ?? fallback;
}

function renderField(field, kind, result) {
  const [name, type, fallback, options = []] = field;
  const label = name.split(".").at(-1).replaceAll("_", " ");
  const value = fieldValue(field, result) ?? fallback;
  if (type === "select") {
    return `
      <label class="reference-cem-field">
        <span>${escapeHtml(label)}</span>
        <select data-cem-field data-kind="${escapeHtml(kind)}" name="${escapeHtml(name)}">
          ${options.map((option) => `<option value="${escapeHtml(option)}" ${String(option) === String(value) ? "selected" : ""}>${escapeHtml(option)}</option>`).join("")}
        </select>
      </label>
    `;
  }
  return `
    <label class="reference-cem-field">
      <span>${escapeHtml(label)}</span>
      <input data-cem-field data-kind="${escapeHtml(kind)}" name="${escapeHtml(name)}" type="${type}" value="${escapeHtml(value)}" step="any">
    </label>
  `;
}

function propulsionSvg(result) {
  const sections = result?.cross_section || result?.sections || [];
  if (!sections.length) return "";
  const maxZ = Math.max(...sections.map((p) => Number(p.z_mm ?? p.z ?? 0)), 1);
  const maxR = Math.max(...sections.map((p) => Number(p.radius_mm ?? p.radius ?? 0)), 1);
  const upper = sections.map((p) => `${20 + Number(p.z_mm ?? p.z ?? 0) / maxZ * 320},${90 - Number(p.radius_mm ?? p.radius ?? 0) / maxR * 70}`).join(" ");
  const lower = [...sections].reverse().map((p) => `${20 + Number(p.z_mm ?? p.z ?? 0) / maxZ * 320},${90 + Number(p.radius_mm ?? p.radius ?? 0) / maxR * 70}`).join(" ");
  return `<polyline points="${upper} ${lower}" />`;
}

function heatExchangerSvg(result) {
  const turns = Number(result?.spec?.turns || 6);
  const pathA = Array.from({ length: 120 }, (_, i) => {
    const t = i / 119;
    const x = 24 + t * 320;
    const y = 90 + Math.sin(t * turns * Math.PI * 2) * 44;
    return `${i ? "L" : "M"} ${x.toFixed(1)} ${y.toFixed(1)}`;
  }).join(" ");
  const pathB = Array.from({ length: 120 }, (_, i) => {
    const t = i / 119;
    const x = 24 + t * 320;
    const y = 90 + Math.sin(t * turns * Math.PI * 2 + Math.PI) * 44;
    return `${i ? "L" : "M"} ${x.toFixed(1)} ${y.toFixed(1)}`;
  }).join(" ");
  return `<path d="${pathA}" /><path d="${pathB}" class="alt" />`;
}

function metamaterialSvg(result) {
  const wire = result?.wireframe || {};
  const points = wire.points || [];
  const beams = (wire.beams || []).slice(0, 220);
  if (!points.length || !beams.length) return "";
  const xy = (index) => {
    const p = points[index] || [0, 0];
    return [180 + Number(p[0]) * 1.5, 90 + Number(p[1]) * 1.5];
  };
  return beams.map(([a, b]) => {
    const [x1, y1] = xy(a);
    const [x2, y2] = xy(b);
    return `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" />`;
  }).join("");
}

function genericSvg(kind, result) {
  if (kind === "propulsion") return propulsionSvg(result);
  if (kind === "heat_exchanger") return heatExchangerSvg(result);
  if (kind === "metamaterial") return metamaterialSvg(result);
  if (kind === "wheel") {
    return `<circle cx="180" cy="90" r="70" /><circle cx="180" cy="90" r="24" class="alt" />${Array.from({ length: 18 }, (_, i) => {
      const a = i / 18 * Math.PI * 2;
      return `<line x1="180" y1="90" x2="${(180 + Math.cos(a) * 70).toFixed(1)}" y2="${(90 + Math.sin(a) * 70).toFixed(1)}" />`;
    }).join("")}`;
  }
  return `<rect x="70" y="40" width="220" height="100" rx="14" />${Array.from({ length: 9 }, (_, i) => `<line x1="${80 + i * 24}" y1="48" x2="${80 + i * 24}" y2="132" />`).join("")}`;
}

function visual(kind, result) {
  return `
    <svg class="reference-cem-svg" viewBox="0 0 360 180" role="img" aria-label="${escapeHtml(kind)} preview">
      ${genericSvg(kind, result)}
    </svg>
  `;
}

function metricsFor(result) {
  const metrics = result?.metrics || result?.physics || result?.thermal || result?.terrain_model || {};
  return Object.entries(metrics).slice(0, 8).map(([key, value]) => ({
    label: key.replaceAll("_", " "),
    value: typeof value === "number" ? formatNumber(value, 3) : Array.isArray(value) ? value.join(" x ") : String(value),
  }));
}

export function createReferenceCemPanel(root, callbacks = {}) {
  let activeKind = "propulsion";
  let lastSignature = "";
  let lastState = null;

  function render(force = false) {
    if (!root) return;
    const activeElement = document.activeElement;
    if (!force && root.contains(activeElement) && /^(INPUT|SELECT|TEXTAREA)$/.test(activeElement?.tagName || "")) return;

    const result = resultFromState(lastState);
    const shownResult = result?.kind === activeKind ? result : null;
    const catalog = lastState?.reports?.referenceCemCatalog?.catalog || lastState?.reports?.referenceCemCatalog || {};
    root.innerHTML = `
      <section class="reference-cem-panel">
        <header class="reference-cem-header">
          <div>
            <p class="panel-eyebrow">Reference CEM Integration</p>
            <h2>Physics-backed engineering generators</h2>
            <span>${escapeHtml(catalog.summary || "Choose a reference module, tune it, then design or build a preview.")}</span>
          </div>
          <button type="button" class="panel-button ghost" data-cem-action="catalog">Refresh Catalog</button>
        </header>

        <nav class="reference-cem-tabs">
          ${MODULES.map((module) => `
            <button type="button" class="${module.kind === activeKind ? "active" : ""}" data-cem-tab="${escapeHtml(module.kind)}">
              <strong>${escapeHtml(module.label)}</strong>
              <span>${escapeHtml(module.source)}</span>
            </button>
          `).join("")}
        </nav>

        <div class="reference-cem-layout">
          <form class="reference-cem-card reference-cem-form" data-kind="${escapeHtml(activeKind)}">
            <div class="reference-cem-card-title">
              <p>${escapeHtml(MODULES.find((module) => module.kind === activeKind)?.source || "Reference")}</p>
              <h3>${escapeHtml(MODULES.find((module) => module.kind === activeKind)?.label || activeKind)}</h3>
            </div>
            <div class="reference-cem-fields">
              ${(FIELDSETS[activeKind] || []).map((field) => renderField(field, activeKind, shownResult)).join("")}
            </div>
            <div class="reference-cem-actions">
              <button type="button" class="panel-button" data-cem-action="design">Design</button>
              <button type="button" class="panel-button primary" data-cem-action="build">Build Preview</button>
            </div>
          </form>

          <article class="reference-cem-card reference-cem-output">
            <div class="reference-cem-visual">${visual(activeKind, shownResult)}</div>
            ${shownResult ? `
              <h3>${escapeHtml(shownResult.summary || "Reference result ready.")}</h3>
              ${metricsFor(shownResult).length ? metricGrid(metricsFor(shownResult)) : ""}
              ${shownResult.metrics?.relative_density ? progressBar(shownResult.metrics.relative_density, 1, "Relative density") : ""}
              <details>
                <summary>Command payload</summary>
                ${jsonPreview(shownResult.commands || [])}
              </details>
            ` : emptyState("No result for this module yet. Press Design to generate the reference CEM report.")}
          </article>
        </div>
      </section>
    `;
  }

  root?.addEventListener("click", (event) => {
    const tab = event.target.closest("[data-cem-tab]");
    if (tab) {
      activeKind = tab.getAttribute("data-cem-tab") || activeKind;
      render(true);
      return;
    }
    const action = event.target.closest("[data-cem-action]")?.getAttribute("data-cem-action");
    if (!action) return;
    if (action === "catalog") {
      callbacks.onCatalog?.();
      return;
    }
    const payload = readPayload(root, activeKind);
    if (action === "design") callbacks.onDesign?.(activeKind, payload);
    if (action === "build") callbacks.onBuild?.(activeKind, payload);
  });

  return {
    update(state) {
      lastState = state;
      const report = resultFromState(state);
      const signature = JSON.stringify({
        activeKind,
        resultKind: report?.kind || "",
        summary: report?.summary || "",
        catalogCount: (state?.reports?.referenceCemCatalog?.catalog?.modules || state?.reports?.referenceCemCatalog?.modules || []).length,
      });
      if (signature !== lastSignature) {
        lastSignature = signature;
        render();
      }
    },
    focus() {
      root?.querySelector("input, select, button")?.focus();
    },
  };
}
