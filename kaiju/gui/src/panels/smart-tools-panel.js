import { emptyState, escapeHtml, jsonPreview } from "./panel-kit.js";

const CATEGORIES = [
  {
    key: "bolt",
    label: "Bolts",
    library: "iso_metric_bolts",
    search: "M10 ISO 4014",
    fields: [
      ["hole_diameter_mm", "Hole diameter", 10],
      ["length_mm", "Length", 45]
    ],
    sizes: ["M4", "M5", "M6", "M8", "M10", "M12", "M16", "M20"]
  },
  {
    key: "fastener",
    label: "Fastener Set",
    library: "iso_metric_bolts",
    search: "washer nut M8",
    fields: [
      ["hole_diameter_mm", "Hole diameter", 8],
      ["length_mm", "Grip length", 40]
    ],
    sizes: ["M4", "M5", "M6", "M8", "M10", "M12", "M16", "M20"]
  },
  {
    key: "bearing",
    label: "Bearings",
    library: "iso_bearings",
    search: "6205 bearing",
    fields: [
      ["shaft_diameter_mm", "Shaft diameter", 25],
      ["radial_load_n", "Radial load N", 5000]
    ],
    sizes: ["6005", "6205", "6305", "6206", "6306"]
  },
  {
    key: "beam",
    label: "Profiles",
    library: "steel_profiles",
    search: "W150 beam",
    fields: [
      ["span_m", "Span m", 3],
      ["load_kn", "Load kN", 10]
    ],
    sizes: ["W100x19", "W150x22", "W200x36", "C100x10", "L50x50x6", "T75x75x8"]
  },
  {
    key: "pipe",
    label: "Pipes",
    library: "pipe_standards",
    search: "NPS SCH40",
    fields: [
      ["flow_lpm", "Flow L/min", 120],
      ["pressure_bar", "Pressure bar", 16],
      ["length_mm", "Length", 250]
    ],
    sizes: ["NPS_0.5_SCH40", "NPS_1_SCH40", "NPS_2_SCH40", "DN25_PN16", "DN50_PN16"]
  },
  {
    key: "thread",
    label: "Threads",
    library: "iso_metric_threads",
    search: "M10 thread",
    fields: [
      ["major_diameter_mm", "Major diameter", 10],
      ["engagement_length_mm", "Engagement", 24]
    ],
    sizes: ["M3", "M4", "M5", "M6", "M8", "M10", "M12", "M16", "M20"]
  },
  {
    key: "spring",
    label: "Springs",
    library: "",
    search: "compression spring",
    fields: [
      ["load_n", "Load N", 100],
      ["travel_mm", "Travel", 20],
      ["mean_diameter_mm", "Mean diameter", 25]
    ],
    sizes: ["Auto"]
  }
];

function currentResult(state) {
  return state?.reports?.smartToolResult?.result ?? state?.reports?.smartToolResult ?? null;
}

function currentStandards(state) {
  return state?.reports?.standardsResult?.result ?? state?.reports?.standardsResult ?? null;
}

export function createSmartToolsPanel(container, callbacks = {}) {
  let active = "bolt";
  let lastState = null;

  const config = () => CATEGORIES.find((item) => item.key === active) || CATEGORIES[0];

  function render() {
    const cat = config();
    const result = currentResult(lastState);
    const standards = currentStandards(lastState);
    const warningList = result?.warnings?.length
      ? result.warnings.map((warning) => `<li>${escapeHtml(warning)}</li>`).join("")
      : "<li>No warnings for the current standard selection.</li>";

    container.innerHTML = `
      <div class="smart-tools-panel" data-active-tool="${escapeHtml(active)}">
        <div class="panel-header smart-tools-header">
          <div>
            <p class="panel-eyebrow">Phase 4</p>
            <h2>Smart Tools</h2>
          </div>
          <span class="badge">Standards</span>
        </div>

        <div class="smart-tool-tabs" role="tablist">
          ${CATEGORIES.map((item) => `
            <button type="button" class="${item.key === active ? "active" : ""}" data-smart-tab="${item.key}" role="tab" aria-selected="${item.key === active}">
              ${escapeHtml(item.label)}
            </button>
          `).join("")}
        </div>

        <div class="smart-tool-grid">
          <section class="smart-tool-card smart-tool-controls">
            <div class="smart-tool-card-head">
              <div>
                <p class="panel-eyebrow">${escapeHtml(cat.library || "derived sizing")}</p>
                <h3>${escapeHtml(cat.label)}</h3>
              </div>
              <button type="button" class="ghost-button smart-mini" data-smart-action="lookup">Lookup</button>
            </div>

            <label class="smart-field">
              <span>Search standard</span>
              <input name="query" value="${escapeHtml(cat.search)}" placeholder="Search size, standard, designation">
            </label>

            <label class="smart-field">
              <span>Preferred size</span>
              <select name="designation">
                <option value="">Auto select</option>
                ${cat.sizes.map((size) => `<option value="${escapeHtml(size)}">${escapeHtml(size)}</option>`).join("")}
              </select>
            </label>

            <div class="smart-field-grid">
              ${cat.fields.map(([name, label, value]) => `
                <label class="smart-field">
                  <span>${escapeHtml(label)}</span>
                  <input name="${escapeHtml(name)}" type="number" step="0.01" value="${escapeHtml(value)}">
                </label>
              `).join("")}
            </div>

            <div class="smart-tool-actions">
              <button type="button" class="ghost-button smart-primary" data-smart-action="auto">Auto-Size</button>
              <button type="button" class="ghost-button smart-primary" data-smart-action="generate">Generate + Place</button>
              <button type="button" class="ghost-button" data-smart-action="catalog">Catalog</button>
            </div>
          </section>

          <section class="smart-tool-card smart-preview-card"
            draggable="true"
            data-smart-drag="component"
            title="Drag this standard component into the viewport">
            <div class="smart-preview-orbit">
              <span>${escapeHtml((result?.selection?.designation || result?.selection?.key || cat.label).slice(0, 18))}</span>
            </div>
            <div>
              <p class="panel-eyebrow">3D Preview</p>
              <h3>${escapeHtml(result?.summary || `Auto-size a ${cat.label.toLowerCase()} from engineering context.`)}</h3>
              <p>${escapeHtml(result?.standard || "Select Auto-Size to bind the tool to ISO/ANSI/DIN tables.")}</p>
            </div>
            <ul class="smart-warning-list">${warningList}</ul>
          </section>
        </div>

        <div class="smart-results-grid">
          <section class="smart-tool-card">
            <div class="smart-tool-card-head">
              <div>
                <p class="panel-eyebrow">Selection</p>
                <h3>${escapeHtml(result?.selection?.designation || result?.selection?.key || "Waiting for tool result")}</h3>
              </div>
              <span class="badge">${escapeHtml(result?.tool || active)}</span>
            </div>
            ${result ? jsonPreview({
              selection: result.selection,
              params: result.params,
              commands: (result.commands || []).map((cmd) => cmd.type),
              final_shape_id: result.final_shape_id || result.sequence?.id_map?.at?.(-1) || "",
            }) : emptyState("Use Auto-Size or Generate to preview the standard-aware command sequence.")}
          </section>

          <section class="smart-tool-card">
            <div class="smart-tool-card-head">
              <div>
                <p class="panel-eyebrow">Standards Lookup</p>
                <h3>${escapeHtml(standards?.summary || "Direct catalog search")}</h3>
              </div>
              <span class="badge">${escapeHtml(standards?.library || cat.library || "all")}</span>
            </div>
            <div class="smart-standards-list">
              ${(standards?.results || []).slice(0, 8).map((item) => `
                <button type="button" data-standard-key="${escapeHtml(item.key)}">
                  <strong>${escapeHtml(item.label || item.key)}</strong>
                  <span>${escapeHtml(item.standard || item.library)}</span>
                </button>
              `).join("") || emptyState("No standards loaded yet.")}
            </div>
          </section>
        </div>
      </div>
    `;

    bind();
  }

  function readContext() {
    const cat = config();
    const context = {
      tool: active,
      library: cat.library,
      selected_shape_id: lastState?.selectedId || "",
    };
    container.querySelectorAll("input[name], select[name]").forEach((field) => {
      const value = field.value;
      if (field.type === "number") context[field.name] = Number(value);
      else if (value) context[field.name] = value;
    });
    return context;
  }

  function bind() {
    container.querySelectorAll("[data-smart-tab]").forEach((button) => {
      button.addEventListener("click", () => {
        active = button.dataset.smartTab || "bolt";
        render();
      });
    });

    container.querySelectorAll("[data-smart-action]").forEach((button) => {
      button.addEventListener("click", () => {
        const action = button.dataset.smartAction;
        const context = readContext();
        if (action === "lookup") {
          callbacks.onLookup?.({ library: config().library, query: context.query || config().search, limit: 40 });
        } else if (action === "catalog") {
          callbacks.onCatalog?.();
        } else if (action === "auto") {
          callbacks.onAutoSize?.({ tool: active, context });
        } else if (action === "generate") {
          callbacks.onGenerate?.({ tool: active, context });
        }
      });
    });

    container.querySelector("[data-smart-drag]")?.addEventListener("dragstart", (event) => {
      const payload = { type: "kaiju.smart_tool", tool: active, context: readContext() };
      event.dataTransfer?.setData("application/json", JSON.stringify(payload));
      event.dataTransfer?.setData("text/plain", `${active}:${payload.context.designation || "auto"}`);
      callbacks.onDragPlace?.(payload);
    });

    container.querySelectorAll("[data-standard-key]").forEach((button) => {
      button.addEventListener("click", () => {
        const selector = container.querySelector("[name='designation']");
        if (selector) selector.value = button.dataset.standardKey || "";
      });
    });
  }

  render();

  return {
    update(state) {
      const previousSmart = lastState?.reports?.smartToolResult;
      const previousStandards = lastState?.reports?.standardsResult;
      lastState = state;
      if (state?.reports?.smartToolResult !== previousSmart || state?.reports?.standardsResult !== previousStandards) {
        render();
      }
    },
    focus() {
      container.querySelector("input, select, button")?.focus();
    }
  };
}
