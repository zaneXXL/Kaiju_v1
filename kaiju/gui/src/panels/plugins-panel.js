export function createPluginsPanel(container, callbacks) {
  container.innerHTML = `
    <div class="panel-header" style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
      <div>
        <p class="panel-eyebrow">Skills Hub</p>
        <h2>Plugin Marketplace</h2>
      </div>
      <button type="button" id="btn-reload-plugins" class="ghost-button" style="padding: 4px 8px; font-size: 10px; cursor: pointer; border-color: rgba(79, 148, 255, 0.4); color: #4f94ff;" title="Hot-reload plugins from disk">⚡ Reload</button>
    </div>
    <div data-role="body" style="display:flex; flex-direction:column; gap:16px;">
      
      <!-- Create & Install Actions Card -->
      <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 10px;">
        <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">Add / Develop Plugins</h4>
        
        <!-- Boilerplate generator -->
        <div style="display: flex; flex-direction: column; gap: 6px;">
          <div style="display: flex; gap: 6px;">
            <input type="text" id="plugin-boiler-name" placeholder="Plugin Name (e.g. lattice_mod)" style="flex: 1; background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); color: #fff; padding: 6px; border-radius: 4px; font-size: 11px; outline: none;" />
            <button type="button" id="btn-create-boiler" class="ghost-button" style="font-size: 11px; padding: 6px 10px; cursor: pointer;">Generate</button>
          </div>
          <div style="font-size: 9px; color: #8ba4bd; font-style: italic;">Generates standard plugin manifest, code logic, and README templates.</div>
        </div>

        <!-- Zip installer -->
        <div style="display: flex; flex-direction: column; gap: 6px; border-top: 1px solid rgba(255,255,255,0.05); padding-top: 8px;">
          <div style="display: flex; align-items: center; justify-content: space-between; font-size: 10px; color: #8ba4bd;">
            <span>Install local package (.zip)</span>
          </div>
          <input type="file" id="plugin-zip-input" accept=".zip" style="display: none;" />
          <button type="button" id="btn-trigger-upload" class="ghost-button" style="width: 100%; font-size: 11px; padding: 6px; cursor: pointer; text-align: center; border-color: rgba(79, 148, 255, 0.2); color: #4f94ff;">Upload & Install ZIP</button>
        </div>
      </div>

      <!-- Active Inventory -->
      <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 10px; flex: 1; overflow-y: auto; max-height: 480px;">
        <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">Loaded Plugins</h4>
        <div id="plugins-list-container" style="display: flex; flex-direction: column; gap: 8px;">
          <div style="font-size: 11px; color: #8ba4bd; text-align: center; padding: 12px;">Loading plugin inventory...</div>
        </div>
      </div>
      
    </div>
  `;

  const reloadBtn = container.querySelector("#btn-reload-plugins");
  const boilerNameInput = container.querySelector("#plugin-boiler-name");
  const createBoilerBtn = container.querySelector("#btn-create-boiler");
  const zipInput = container.querySelector("#plugin-zip-input");
  const uploadTriggerBtn = container.querySelector("#btn-trigger-upload");
  const listContainer = container.querySelector("#plugins-list-container");

  reloadBtn.addEventListener("click", () => {
    callbacks.onReloadPlugins?.();
  });

  createBoilerBtn.addEventListener("click", () => {
    const name = boilerNameInput.value.trim();
    if (!name) {
      alert("Please enter a plugin name.");
      return;
    }
    callbacks.onCreatePlugin?.(name);
    boilerNameInput.value = "";
  });

  uploadTriggerBtn.addEventListener("click", () => {
    zipInput.click();
  });

  zipInput.addEventListener("change", (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (evt) => {
      const b64 = evt.target.result.split(",")[1];
      callbacks.onInstallPlugin?.(b64);
      zipInput.value = ""; // Reset
    };
    reader.readAsDataURL(file);
  });

  function renderList(inventory) {
    if (!inventory || !inventory.plugins || inventory.plugins.length === 0) {
      listContainer.innerHTML = `<div style="font-size: 11px; color: #8ba4bd; text-align: center; padding: 12px;">No plugins currently loaded.</div>`;
      return;
    }

    listContainer.innerHTML = inventory.plugins.map((plugin) => {
      const hasErrors = plugin.status === "error";
      const totalExtensions = 
        (plugin.diir_classes?.length || 0) + 
        (plugin.rule_patterns?.length || 0) + 
        (plugin.tpms_types?.length || 0) + 
        (plugin.cems?.length || 0) + 
        (plugin.simulation_bridges?.length || 0) + 
        (plugin.caspian_tools?.length || 0);

      return `
        <div class="plugin-item" style="background: rgba(255,255,255,0.02); border: 1px solid ${hasErrors ? "rgba(255, 63, 63, 0.25)" : "rgba(255,255,255,0.05)"}; border-radius: 4px; padding: 10px; display: flex; flex-direction: column; gap: 6px; transition: all 0.2s;">
          <div style="display: flex; justify-content: space-between; align-items: center; gap: 8px;">
            <strong style="font-size: 11px; color: #fff; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">${plugin.manifest?.name || "Unknown"}</strong>
            <span class="badge" style="font-size: 8px; padding: 1px 4px; background: ${hasErrors ? "rgba(255, 63, 63, 0.15)" : "rgba(79, 148, 255, 0.15)"}; color: ${hasErrors ? "#ff3f3f" : "#4f94ff"}; border-radius: 2px; white-space: nowrap;">v${plugin.manifest?.version || "0.0.0"} · ${plugin.status}</span>
          </div>
          <p style="margin: 0; font-size: 10px; color: #8ba4bd; line-height: 1.3;">${plugin.manifest?.description || "Custom CEM & Geometry Plugin."}</p>
          
          ${hasErrors ? `
            <div style="font-size: 9px; color: #ff3f3f; background: rgba(255, 63, 63, 0.08); padding: 6px; border-radius: 3px; border-left: 2px solid #ff3f3f; margin-top: 4px; font-family: monospace; word-break: break-all;">
              ${plugin.error || "Unknown initialization failure."}
            </div>
          ` : ""}

          ${totalExtensions > 0 && !hasErrors ? `
            <div style="display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px;">
              ${plugin.diir_classes?.map(c => `<span style="font-size: 8px; padding: 1px 4px; background: rgba(255,255,255,0.05); color: #fff; border-radius: 2px;">DIIR: ${c}</span>`).join("")}
              ${plugin.tpms_types?.map(t => `<span style="font-size: 8px; padding: 1px 4px; background: rgba(79, 148, 255, 0.1); color: #4f94ff; border-radius: 2px;">TPMS: ${t}</span>`).join("")}
              ${plugin.cems?.map(c => `<span style="font-size: 8px; padding: 1px 4px; background: rgba(79, 255, 148, 0.1); color: #4fff94; border-radius: 2px;">CEM: ${c}</span>`).join("")}
              ${plugin.simulation_bridges?.map(b => `<span style="font-size: 8px; padding: 1px 4px; background: rgba(255, 233, 79, 0.1); color: #ffe94f; border-radius: 2px;">SIM: ${b}</span>`).join("")}
              ${plugin.caspian_tools?.map(t => `<span style="font-size: 8px; padding: 1px 4px; background: rgba(233, 79, 255, 0.1); color: #e94fff; border-radius: 2px;">TOOL: ${t}</span>`).join("")}
            </div>
          ` : ""}
        </div>
      `;
    }).join("");
  }

  return {
    updateInventory(inventory) {
      renderList(inventory);
    }
  };
}
