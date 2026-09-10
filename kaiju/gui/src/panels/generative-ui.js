export function createGenerativeUiPanel(container, callbacks) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Interactive Widget</p>
        <h2>Generative UI</h2>
      </div>
    </div>
    <div data-role="body" style="display:flex; flex-direction:column; gap:16px;"></div>
  `;

  const body = container.querySelector("[data-role='body']");
  
  // Local state to keep track of parameter values
  let currentParams = {};
  let debounceTimeout = null;

  function dispatchUpdate(shapeId, name, value) {
    currentParams[name] = value;
    if (debounceTimeout) clearTimeout(debounceTimeout);
    debounceTimeout = setTimeout(() => {
      callbacks.onParamChange?.(shapeId, currentParams);
    }, 300); // 300ms debounce
  }

  return {
    update(state) {
      const selected = state.selectedId ? state.objects[state.selectedId] : null;
      if (!selected) {
        body.innerHTML = `<div class="empty-state">Select an AI-generated shape to render dynamic parametric control sliders.</div>`;
        return;
      }

      // Generate a mock parametric schema if not already present
      const shapeType = selected.label?.toLowerCase() || "";
      let schema = {
        title: selected.label || selected.objectId,
        parameters: [
          { name: "wall_thickness", label: "Wall Thickness", type: "number", min: 0.5, max: 5.0, step: 0.1, value: currentParams.wall_thickness ?? 1.6, unit: "mm" },
          { name: "fin_density", label: "Fin Density", type: "number", min: 1, max: 20, step: 1, value: currentParams.fin_density ?? 8, unit: "fins/in" },
          { name: "length", label: "Design Length", type: "number", min: 10, max: 200, step: 5, value: currentParams.length ?? 85, unit: "mm" }
        ]
      };

      if (shapeType.includes("gyroid") || shapeType.includes("lattice") || shapeType.includes("cell")) {
        schema.parameters = [
          { name: "cell_size", label: "Lattice Cell Size", type: "number", min: 2.0, max: 20.0, step: 0.5, value: currentParams.cell_size ?? 6.5, unit: "mm" },
          { name: "wall_thickness", label: "Wall Thickness", type: "number", min: 0.2, max: 4.0, step: 0.1, value: currentParams.wall_thickness ?? 0.8, unit: "mm" },
          { name: "is_double_gyroid", label: "Double Gyroid Structure", type: "boolean", value: currentParams.is_double_gyroid ?? false }
        ];
      } else if (shapeType.includes("exchanger") || shapeType.includes("heat")) {
        schema.parameters = [
          { name: "hot_fluid_temp", label: "Hot Fluid Temp", type: "number", min: 20, max: 150, step: 1, value: currentParams.hot_fluid_temp ?? 85, unit: "°C" },
          { name: "fin_density", label: "Fin Density", type: "number", min: 5, max: 30, step: 1, value: currentParams.fin_density ?? 12, unit: "fins/in" },
          { name: "wall_thickness", label: "Boundary Wall", type: "number", min: 0.5, max: 5.0, step: 0.1, value: currentParams.wall_thickness ?? 1.5, unit: "mm" }
        ];
      }

      // Initialize parameter state with schema values
      schema.parameters.forEach(p => {
        if (!(p.name in currentParams)) {
          currentParams[p.name] = p.value;
        }
      });
      const materialReport = state.reports?.materialsResult?.result ?? state.reports?.materialsResult ?? {};
      const materials = Array.isArray(materialReport.materials) ? materialReport.materials.slice(0, 24) : [];

      body.innerHTML = `
        <div class="genui-grid" style="display:flex; flex-direction:column; gap:12px;">
          <!-- Badge -->
          <div class="badge-row">
            <span class="badge" style="background: rgba(79, 148, 255, 0.1); border: 1px solid rgba(79, 148, 255, 0.2); color: #4f94ff;">${schema.title}</span>
            <span class="badge">Schema Driven</span>
          </div>

          <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 8px;">
            <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">Knowledge Graph Material</h4>
            <select data-role="material-select" style="background: rgba(255,255,255,0.05); color: white; border: 1px solid rgba(255,255,255,0.1); padding: 6px 8px; border-radius: 8px; font-size: 11px;">
              <option value="">Select material from Phase 5 browser</option>
              ${materials.map((material) => `<option value="${material.key || material.name}" ${selected.materialKey === material.key ? "selected" : ""}>${material.name || material.key}</option>`).join("")}
            </select>
          </div>

          <!-- Dynamic parameter card -->
          <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 12px;">
            <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">AI Discovered Parameters</h4>
            
            ${schema.parameters.map((p, idx) => {
              if (p.type === "number") {
                return `
                  <div style="display: flex; flex-direction: column; gap: 4px;">
                    <div style="display: flex; justify-content: space-between; font-size: 10px; color: #8ba4bd;">
                      <span>${p.label}</span>
                      <span><strong id="val-${p.name}" style="font-family: monospace; color: white;">${currentParams[p.name]}</strong> ${p.unit}</span>
                    </div>
                    <input type="range" data-name="${p.name}" min="${p.min}" max="${p.max}" step="${p.step}" value="${currentParams[p.name]}" class="gen-slider" style="accent-color: #4f94ff;" />
                  </div>
                `;
              } else if (p.type === "boolean") {
                return `
                  <div style="display: flex; justify-content: space-between; align-items: center; padding: 4px 0;">
                    <span style="font-size: 10px; color: #8ba4bd;">${p.label}</span>
                    <input type="checkbox" data-name="${p.name}" ${currentParams[p.name] ? "checked" : ""} class="gen-checkbox" style="width: 14px; height: 14px; accent-color: #4f94ff;" />
                  </div>
                `;
              }
              return "";
            }).join("")}
          </div>

          <!-- Quick instructions -->
          <div class="analysis-card" style="padding: 12px; font-size: 10px; color: #8ba4bd; line-height: 1.4;">
            <strong style="color: white; display: block; margin-bottom: 4px;">Debounced RPC Updates</strong>
            Tweak any parameter discovered by the AI. When you stop adjusting, the geometry will automatically rebuild on the C# solver in real-time.
          </div>
        </div>
      `;

      // Attach event listeners for Sliders
      body.querySelectorAll(".gen-slider").forEach(slider => {
        slider.addEventListener("input", (e) => {
          const name = e.target.dataset.name;
          const val = Number(e.target.value);
          body.querySelector(`#val-${name}`).textContent = val;
          dispatchUpdate(selected.objectId, name, val);
        });
      });

      // Attach event listeners for Checkboxes
      body.querySelectorAll(".gen-checkbox").forEach(chk => {
        chk.addEventListener("change", (e) => {
          const name = e.target.dataset.name;
          const val = e.target.checked;
          dispatchUpdate(selected.objectId, name, val);
        });
      });

      body.querySelector("[data-role='material-select']")?.addEventListener("change", (event) => {
        callbacks.onMaterialChange?.({ shapeId: selected.objectId, material: event.target.value });
      });
    }
  };
}
