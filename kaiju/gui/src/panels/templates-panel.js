export function createTemplatesPanel(container, callbacks) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Design Memory</p>
        <h2>Templates & Standards</h2>
      </div>
    </div>
    <div data-role="body" style="display:flex; flex-direction:column; gap:16px;">
      <!-- Active Save Template Card -->
      <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 8px;">
        <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">Save Current as Template</h4>
        <div style="display: flex; flex-direction: column; gap: 8px;">
          <input type="text" id="tpl-name" placeholder="Template Name (e.g. My Custom Bracket)" style="background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); color: #fff; padding: 6px 10px; border-radius: 4px; font-size: 11px; outline: none; width: 100%; box-sizing: border-box;" />
          <input type="text" id="tpl-desc" placeholder="Description of this design..." style="background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); color: #fff; padding: 6px 10px; border-radius: 4px; font-size: 11px; outline: none; width: 100%; box-sizing: border-box;" />
          <button type="button" id="btn-save-tpl" class="ghost-button" style="width: 100%; font-size: 11px; padding: 8px; cursor: pointer;">Save Selected Shape</button>
        </div>
      </div>

      <!-- Parametric Instantiation Card with scaling factor -->
      <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 10px;">
        <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">Parametric Re-scaling</h4>
        <div style="display: flex; flex-direction: column; gap: 4px;">
          <div style="display: flex; justify-content: space-between; font-size: 10px; color: #8ba4bd;">
            <span>Scale Factor</span><span id="tpl-scale-val" class="mono">1.0x</span>
          </div>
          <input type="range" id="tpl-scale" min="1" max="20" value="10" style="accent-color: #4f94ff; width: 100%; background: rgba(255,255,255,0.1); cursor: pointer;" />
          <div style="font-size: 9px; color: #8ba4bd; font-style: italic; margin-top: 2px;">
            Adjust slider to scale template dimensions (e.g. 0.8x for 20% smaller).
          </div>
        </div>
      </div>

      <!-- Templates List -->
      <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 10px; flex: 1; overflow-y: auto; max-height: 400px;">
        <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">Library Templates</h4>
        <div id="templates-list-container" style="display: flex; flex-direction: column; gap: 8px;">
          <div style="font-size: 11px; color: #8ba4bd; text-align: center; padding: 12px;">Loading library...</div>
        </div>
      </div>
    </div>
  `;

  const scaleSlider = container.querySelector("#tpl-scale");
  const scaleVal = container.querySelector("#tpl-scale-val");
  const saveBtn = container.querySelector("#btn-save-tpl");
  const tplNameInput = container.querySelector("#tpl-name");
  const tplDescInput = container.querySelector("#tpl-desc");
  const listContainer = container.querySelector("#templates-list-container");

  let currentScale = 1.0;
  let cachedTemplates = {};

  scaleSlider.addEventListener("input", (e) => {
    currentScale = Number(e.target.value) / 10;
    scaleVal.textContent = `${currentScale.toFixed(1)}x`;
  });

  saveBtn.addEventListener("click", () => {
    const name = tplNameInput.value.trim();
    const desc = tplDescInput.value.trim();
    if (!name) {
      alert("Please enter a template name.");
      return;
    }
    callbacks.onSaveTemplate?.({ name, description: desc });
    tplNameInput.value = "";
    tplDescInput.value = "";
  });

  function renderList(templates) {
    cachedTemplates = templates;
    if (!templates || Object.keys(templates).length === 0) {
      listContainer.innerHTML = `<div style="font-size: 11px; color: #8ba4bd; text-align: center; padding: 12px;">No templates found.</div>`;
      return;
    }

    listContainer.innerHTML = Object.entries(templates).map(([key, tpl]) => {
      return `
        <div class="template-item" data-key="${key}" style="background: rgba(255,255,255,0.02); border: 1px solid rgba(255,255,255,0.05); border-radius: 4px; padding: 10px; display: flex; flex-direction: column; gap: 6px; transition: all 0.2s;">
          <div style="display: flex; justify-content: space-between; align-items: center; gap: 8px;">
            <strong style="font-size: 11px; color: #fff; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">${tpl.label}</strong>
            <span class="badge" style="font-size: 8px; padding: 1px 4px; background: rgba(79, 148, 255, 0.15); color: #4f94ff; border-radius: 2px; white-space: nowrap;">${tpl.category || "General"}</span>
          </div>
          <p style="margin: 0; font-size: 10px; color: #8ba4bd; line-height: 1.3;">${tpl.description || "Parametric CAD template recipe."}</p>
          <button type="button" class="ghost-button btn-instantiate" data-key="${key}" style="font-size: 10px; padding: 6px; width: 100%; cursor: pointer; margin-top: 4px; border: 1px solid rgba(79,148,255,0.3); color: #4f94ff;">Instantiate Template</button>
        </div>
      `;
    }).join("");

    listContainer.querySelectorAll(".btn-instantiate").forEach(btn => {
      btn.addEventListener("click", (e) => {
        const key = e.target.getAttribute("data-key");
        callbacks.onInstantiateTemplate?.({ template_id: key, scale: currentScale });
      });
    });
  }

  return {
    updateTemplates(templates) {
      renderList(templates);
    }
  };
}
