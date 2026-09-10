import { emptyState, escapeHtml, formatNumber, getReport, metricGrid } from "./panel-kit.js";

const MATERIALS = {
  aluminum_6061: { label: "Aluminum 6061", density: 2.7 },
  steel: { label: "Steel", density: 7.85 },
  stainless_316l: { label: "Stainless 316L", density: 8.0 },
  titanium_ti64: { label: "Titanium Ti-6Al-4V", density: 4.43 },
  pla: { label: "PLA", density: 1.24 },
  nylon: { label: "Nylon", density: 1.14 }
};

function localMassEstimate(selected, materialKey) {
  const material = MATERIALS[materialKey] || MATERIALS.aluminum_6061;
  const bounds = selected?.bounds || {};
  const span = (axis) => Math.max(0, Number(bounds.max?.[axis] ?? 0) - Number(bounds.min?.[axis] ?? 0));
  const sx = span("x");
  const sy = span("y");
  const sz = span("z");
  const volume = Number(selected?.volumeCubicMm ?? selected?.volume_cubic_mm ?? sx * sy * sz);
  const mass = (volume / 1000) * material.density;
  return {
    shape_id: selected?.objectId || "",
    material: materialKey,
    density_g_cm3: material.density,
    volume_cubic_mm: volume,
    volume_cm3: volume / 1000,
    mass_g: mass,
    surface_area_mm2: 2 * ((sx * sy) + (sx * sz) + (sy * sz)),
    center_of_gravity_mm: {
      x: ((Number(bounds.min?.x ?? 0) + Number(bounds.max?.x ?? 0)) / 2),
      y: ((Number(bounds.min?.y ?? 0) + Number(bounds.max?.y ?? 0)) / 2),
      z: ((Number(bounds.min?.z ?? 0) + Number(bounds.max?.z ?? 0)) / 2)
    },
    moments_of_inertia_g_mm2: {
      Ixx: mass * (sy * sy + sz * sz) / 12,
      Iyy: mass * (sx * sx + sz * sz) / 12,
      Izz: mass * (sx * sx + sy * sy) / 12,
      Ixy: 0,
      Ixz: 0,
      Iyz: 0
    },
    method: "live frontend bbox estimate"
  };
}

export function createMassPropertiesPanel(container, callbacks = {}) {
  let activeMaterial = "aluminum_6061";

  container.innerHTML = `
    <section class="mass-props-panel">
      <div class="panel-header">
        <div>
          <p class="panel-eyebrow">Advanced Mass Properties</p>
          <h2>Mass Tensor</h2>
        </div>
        <div class="mass-props-actions">
          <button type="button" class="ghost-button" data-role="show-overlay">Show CG</button>
          <button type="button" class="ghost-button primary" data-role="refresh-mass">Recalculate</button>
        </div>
      </div>
      <div class="mass-props-controls">
        <label>
          <span>Material</span>
          <select data-role="material">
            ${Object.entries(MATERIALS).map(([key, value]) => `<option value="${key}">${escapeHtml(value.label)}</option>`).join("")}
          </select>
        </label>
      </div>
      <div data-role="body"></div>
    </section>
  `;

  const body = container.querySelector("[data-role='body']");
  const materialSelect = container.querySelector("[data-role='material']");

  materialSelect.addEventListener("change", () => {
    activeMaterial = materialSelect.value;
    callbacks.onMaterialChange?.(activeMaterial);
  });
  container.querySelector("[data-role='refresh-mass']").addEventListener("click", () => {
    const material = MATERIALS[activeMaterial] || MATERIALS.aluminum_6061;
    (callbacks.onRefreshMass || callbacks.onRunMass)?.({ material: activeMaterial, density: material.density });
  });
  container.querySelector("[data-role='show-overlay']").addEventListener("click", () => {
    callbacks.onShowOverlay?.(lastRenderedResult || {});
  });

  let lastRenderedResult = null;

  function renderTensor(tensor = {}) {
    const cells = ["Ixx", "Ixy", "Ixz", "Ixy", "Iyy", "Iyz", "Ixz", "Iyz", "Izz"];
    return `
      <div class="mass-tensor-grid">
        ${cells.map((key) => `
          <div>
            <span>${key}</span>
            <strong>${formatNumber(tensor[key], 1)}</strong>
          </div>
        `).join("")}
      </div>
    `;
  }

  function render(result, selected) {
    lastRenderedResult = result;
    if (!selected && !result?.shape_id) {
      body.innerHTML = emptyState("Select a shape to calculate volume, mass, center of gravity, surface area, and inertia tensor.");
      return;
    }
    const components = Array.isArray(result.components) ? result.components : [];
    body.innerHTML = `
      <div class="mass-props-stack">
        <div class="badge-row">
          <span class="badge">${escapeHtml(result.shape_id || selected?.objectId || "shape")}</span>
          <span class="badge">${escapeHtml(result.material || activeMaterial)}</span>
          <span class="badge">${escapeHtml(result.method || "bbox-solid approximation")}</span>
        </div>
        ${metricGrid([
          { label: "Mass", value: `${formatNumber(result.mass_g, 2)} g` },
          { label: "Volume", value: `${formatNumber(result.volume_cm3, 3)} cm3` },
          { label: "Surface Area", value: `${formatNumber(result.surface_area_mm2, 1)} mm2` },
          { label: "Density", value: `${formatNumber(result.density_g_cm3, 3)} g/cm3` }
        ])}
        <article class="analysis-card">
          <h4>Center of Gravity</h4>
          <p class="mono">
            X ${formatNumber(result.center_of_gravity_mm?.x, 3)} mm /
            Y ${formatNumber(result.center_of_gravity_mm?.y, 3)} mm /
            Z ${formatNumber(result.center_of_gravity_mm?.z, 3)} mm
          </p>
        </article>
        <article class="analysis-card">
          <h4>Moments of Inertia (g mm2)</h4>
          ${renderTensor(result.moments_of_inertia_g_mm2)}
        </article>
        ${components.length ? `
          <article class="analysis-card">
            <h4>Assembly Components</h4>
            <div class="interrogation-results-table">
              ${components.map((item) => `
                <button type="button" class="interrogation-result-row severity-ok">
                  <span>${escapeHtml(item.shape_id || "component")}</span>
                  <strong>${formatNumber(item.mass_g, 2)} g</strong>
                  <em>${escapeHtml(item.material || "material")}</em>
                </button>
              `).join("")}
            </div>
          </article>
        ` : ""}
      </div>
    `;
  }

  return {
    update(state) {
      const selected = state.selectedId ? state.objects[state.selectedId] : null;
      const report = getReport(state, "massPropertiesResult");
      const result = report?.shape_id || report?.mass_g || report?.components ? report : selected ? localMassEstimate(selected, activeMaterial) : {};
      render(result, selected);
    }
  };
}
