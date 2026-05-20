function formatVolume(volumeCubicMm) {
  return `${(Number(volumeCubicMm || 0) / 1000).toFixed(2)} cm³`;
}

const ICON_FOCUS  = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="9"/></svg>`;
const ICON_RELOAD = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/></svg>`;

export function createModelTreePanel(container, callbacks) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Assembly</p>
        <h2>Model Tree</h2>
      </div>
      <button type="button" class="ghost-button" data-role="focus-all">Fit All</button>
    </div>
    <div class="model-tree" data-role="tree"></div>
  `;

  container.querySelector("[data-role='focus-all']").addEventListener("click", () => callbacks.onFocusAll?.());
  const tree = container.querySelector("[data-role='tree']");

  return {
    update(state) {
      const order = state.objectOrder ?? [];
      if (order.length === 0) {
        tree.innerHTML = `<div class="empty-state">Geometry will appear here as the server returns shape IDs and mesh previews.</div>`;
        return;
      }

      tree.innerHTML = order.map((objectId, index) => {
        const object = state.objects[objectId];
        const selected = state.selectedId === objectId;
        return `
          <article class="tree-row" data-selected="${selected}" data-object-id="${objectId}" draggable="true">
            <div class="tree-handle">${String(index + 1).padStart(2, "0")}</div>
            <div class="tree-meta">
              <strong>${object.label || objectId}</strong>
              <span>${objectId} · ${formatVolume(object.volumeCubicMm)}</span>
            </div>
            <div class="tree-actions">
              <button type="button" class="mini-button" data-op="focus" data-object-id="${objectId}" title="Focus">${ICON_FOCUS}</button>
              <button type="button" class="mini-button" data-op="stream" data-object-id="${objectId}" title="Refresh mesh">${ICON_RELOAD}</button>
            </div>
          </article>
        `;
      }).join("");

      tree.querySelectorAll(".tree-row").forEach((row) => {
        row.addEventListener("click", (event) => {
          if (event.target instanceof HTMLElement && event.target.closest("[data-op]")) return;
          callbacks.onSelect?.(row.dataset.objectId);
        });
        row.addEventListener("dragstart", (event) => {
          event.dataTransfer?.setData("text/plain", row.dataset.objectId ?? "");
        });
        row.addEventListener("dragover", (event) => event.preventDefault());
        row.addEventListener("drop", (event) => {
          event.preventDefault();
          const fromId = event.dataTransfer?.getData("text/plain");
          const toId = row.dataset.objectId;
          if (fromId && toId && fromId !== toId) callbacks.onReorder?.(fromId, toId);
        });
      });

      tree.querySelectorAll("[data-op='focus']").forEach((btn) => {
        btn.addEventListener("click", (e) => { e.stopPropagation(); callbacks.onFocus?.(btn.dataset.objectId ?? ""); });
      });
      tree.querySelectorAll("[data-op='stream']").forEach((btn) => {
        btn.addEventListener("click", (e) => { e.stopPropagation(); callbacks.onRefresh?.(btn.dataset.objectId ?? ""); });
      });
    }
  };
}
