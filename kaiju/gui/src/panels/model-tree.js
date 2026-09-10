function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function formatVolume(volumeCubicMm) {
  return `${(Number(volumeCubicMm || 0) / 1000).toFixed(2)} cm3`;
}

const ICON_FOCUS  = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="9"/></svg>`;
const ICON_DELETE = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16"/><path d="M10 11v6M14 11v6"/><path d="M5 7l1 13a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-13"/><path d="M9 7V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v3"/></svg>`;
const ICON_EYE = `<svg class="eye" viewBox="0 0 24 24"><path d="M12 6.2c4.7 0 8.1 3.6 9.4 5.8-1.3 2.2-4.7 5.8-9.4 5.8S3.9 14.2 2.6 12c1.3-2.2 4.7-5.8 9.4-5.8Zm0 2.2a3.6 3.6 0 1 0 0 7.2 3.6 3.6 0 0 0 0-7.2Z"/></svg>`;
const ICON_EYE_SLASH = `<svg class="eye-slash" viewBox="0 0 24 24"><path d="m4.4 3.1 16.5 16.5-1.3 1.3-3.1-3.1A10.7 10.7 0 0 1 12 18.7C7.2 18.7 3.8 15 2.4 12c.7-1.5 2.2-3.3 4.2-4.5L3.1 4.4l1.3-1.3Zm5.1 8.2a2.6 2.6 0 0 0 3.2 3.2l-3.2-3.2ZM12 5.3c4.8 0 8.2 3.7 9.6 6.7a12.5 12.5 0 0 1-2.8 3.6l-2.5-2.5A4.5 4.5 0 0 0 10.9 7.7L8.8 5.6c1-.2 2.1-.3 3.2-.3Z"/></svg>`;

function assemblyComponents(state) {
  const assembly = state.assembly?.active;
  const components = assembly?.components || {};
  const order = Array.isArray(assembly?.component_order) && assembly.component_order.length
    ? assembly.component_order
    : Object.keys(components);
  return order.map((componentId) => components[componentId]).filter(Boolean);
}

function componentDepth(component, components) {
  let depth = 0;
  let parentId = component.parent_id;
  while (parentId && components[parentId] && depth < 12) {
    depth += 1;
    parentId = components[parentId].parent_id;
  }
  return depth;
}

function renderMemoryBar(state) {
  const assembly = state.assembly?.active;
  const report = state.assembly?.loadingReport || {};
  if (!assembly) return "";
  const budget = Number(report.memory_budget_mb || 2048);
  const used = Number(assembly.loaded_memory_mb || report.memory_used_mb || 0);
  const pct = budget > 0 ? Math.min(100, Math.round((used / budget) * 100)) : 0;
  return `
    <div class="assembly-memory-bar" title="${used.toFixed(2)} MB loaded of ${budget.toFixed(0)} MB">
      <span style="width:${pct}%"></span>
      <small>${used.toFixed(2)} MB / ${budget.toFixed(0)} MB</small>
    </div>
  `;
}

function renderObjectRows(state) {
  const order = state.objectOrder ?? [];
  if (order.length === 0) {
    return `
      <div class="empty-state empty-state--tree">
        <strong>No geometry yet</strong>
        <span>Create a primitive, use Build in AI, or run a workflow. Shapes will appear here with visibility, focus, and delete controls.</span>
      </div>
    `;
  }

  return order.map((objectId, index) => {
    const object = state.objects[objectId];
    const selected = state.selectedId === objectId;
    const hidden = !!object.hidden;
    const checkpoints = state.reports?.checkpointResult?.checkpoints ?? state.reports?.checkpointResult?.result?.checkpoints ?? [];
    const hasCheckpoint = Array.isArray(checkpoints) && checkpoints.some((item) => JSON.stringify(item).includes(objectId));
    return `
      <article class="tree-row" data-selected="${selected}" data-hidden="${hidden}" data-object-id="${escapeHtml(objectId)}" draggable="true">
        <div class="tree-handle">${String(index + 1).padStart(2, "0")}</div>
        <div class="tree-meta">
          <strong>${hasCheckpoint ? "* " : ""}${escapeHtml(object.label || objectId)}</strong>
          <span>${escapeHtml(objectId)} - ${formatVolume(object.volumeCubicMm)}</span>
        </div>
        <div class="tree-actions">
          <button type="button" class="tree-eye-toggle" data-op="visibility" data-object-id="${escapeHtml(objectId)}" aria-pressed="${hidden}" title="${hidden ? "Show" : "Hide"}">
            ${ICON_EYE}
            ${ICON_EYE_SLASH}
          </button>
          <button type="button" class="mini-button" data-op="focus" data-object-id="${escapeHtml(objectId)}" title="Focus">${ICON_FOCUS}</button>
          <button type="button" class="mini-button tree-delete-button" data-op="delete" data-object-id="${escapeHtml(objectId)}" title="Delete shape">${ICON_DELETE}</button>
        </div>
      </article>
    `;
  }).join("");
}

function renderComponentRows(state) {
  if ((state.objectOrder ?? []).length > 0) {
    return renderObjectRows(state);
  }

  const assembly = state.assembly?.active;
  const components = assembly?.components || {};
  const rows = assemblyComponents(state);
  if (!rows.length) return renderObjectRows(state);

  return `
    ${renderMemoryBar(state)}
    ${rows.map((component, index) => {
      const geometryId = component.geometry_id || component.id;
      const selected = state.selectedId === geometryId || state.selectedId === component.id;
      const hidden = component.visible === false;
      const loaded = component.loaded !== false;
      const lod = Number(component.lod_level || 0);
      const nextLod = lod >= 3 ? 1 : lod + 1;
      const depth = componentDepth(component, components);
      const object = state.objects[geometryId] || {};
      const volume = object.volumeCubicMm || component.metadata?.volume_cubic_mm || component.metadata?.volumeCubicMm || 0;
      return `
        <article class="tree-row tree-row--component" style="--tree-indent:${depth * 12}px" data-selected="${selected}" data-hidden="${hidden}" data-loaded="${loaded}" data-component-id="${escapeHtml(component.id)}" data-object-id="${escapeHtml(geometryId)}" draggable="true">
          <div class="tree-handle">${String(index + 1).padStart(2, "0")}</div>
          <div class="tree-meta">
            <strong><span class="tree-lod-dot" data-lod="${lod}"></span>${escapeHtml(component.name || component.id)}</strong>
            <span>${escapeHtml(component.id)} - ${formatVolume(volume)} - LOD ${lod}${loaded ? "" : " - bbox"}</span>
          </div>
          <div class="tree-actions tree-component-actions">
            <button type="button" class="tree-eye-toggle" data-op="component-visibility" data-component-id="${escapeHtml(component.id)}" data-object-id="${escapeHtml(geometryId)}" aria-pressed="${hidden}" title="${hidden ? "Show" : "Hide"}">
              ${ICON_EYE}
              ${ICON_EYE_SLASH}
            </button>
            <button type="button" class="mini-button" data-op="focus" data-object-id="${escapeHtml(geometryId)}" title="Focus">${ICON_FOCUS}</button>
            <button type="button" class="mini-button" data-op="${loaded ? "component-unload" : "component-load"}" data-component-id="${escapeHtml(component.id)}">${loaded ? "Off" : "On"}</button>
            <button type="button" class="mini-button" data-op="component-lod" data-lod="${nextLod}" data-component-id="${escapeHtml(component.id)}">L${nextLod}</button>
            <button type="button" class="mini-button" data-op="component-isolate" data-component-id="${escapeHtml(component.id)}">Iso</button>
            <button type="button" class="mini-button" data-op="component-freeze" data-component-id="${escapeHtml(component.id)}">Lock</button>
          </div>
        </article>
      `;
    }).join("")}
  `;
}

export function createModelTreePanel(container, callbacks) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <h2>Model Tree</h2>
      </div>
    </div>
    <div class="model-tree" data-role="tree"></div>
  `;

  const tree = container.querySelector("[data-role='tree']");

  function bindRows() {
    tree.querySelectorAll(".tree-row").forEach((row) => {
      row.addEventListener("click", (event) => {
        if (event.target instanceof HTMLElement && event.target.closest("[data-op]")) return;
        callbacks.onSelect?.(row.dataset.objectId || row.dataset.componentId);
      });
      row.addEventListener("contextmenu", (event) => {
        event.preventDefault();
        const wasOpen = row.getAttribute("data-menu-open") === "true";
        tree.querySelectorAll(".tree-row[data-menu-open='true']").forEach((item) => {
          if (item !== row) item.removeAttribute("data-menu-open");
        });
        if (wasOpen) row.removeAttribute("data-menu-open");
        else row.setAttribute("data-menu-open", "true");
      });
      row.addEventListener("dragstart", (event) => {
        event.dataTransfer?.setData("text/plain", row.dataset.objectId ?? row.dataset.componentId ?? "");
      });
      row.addEventListener("dragover", (event) => event.preventDefault());
      row.addEventListener("drop", (event) => {
        event.preventDefault();
        const fromId = event.dataTransfer?.getData("text/plain");
        const toId = row.dataset.objectId || row.dataset.componentId;
        if (fromId && toId && fromId !== toId) callbacks.onReorder?.(fromId, toId);
      });
    });

    tree.querySelectorAll("[data-op]").forEach((button) => {
      button.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        const op = button.dataset.op;
        const objectId = button.dataset.objectId || "";
        const componentId = button.dataset.componentId || "";
        if (op === "focus") callbacks.onFocus?.(objectId);
        else if (op === "delete") callbacks.onDelete?.(objectId);
        else if (op === "visibility") callbacks.onToggleVisibility?.(objectId, button.getAttribute("aria-pressed") === "true");
        else if (op === "component-visibility") callbacks.onComponentVisibility?.(componentId, button.getAttribute("aria-pressed") === "true", objectId);
        else if (op === "component-load") callbacks.onComponentLoad?.(componentId, 3);
        else if (op === "component-unload") callbacks.onComponentUnload?.(componentId);
        else if (op === "component-lod") callbacks.onComponentLod?.(componentId, Number(button.dataset.lod || 2));
        else if (op === "component-isolate") callbacks.onComponentIsolate?.([componentId]);
        else if (op === "component-freeze") callbacks.onComponentFreeze?.(componentId);
      });
    });
  }

  return {
    update(state) {
      tree.innerHTML = renderComponentRows(state);
      bindRows();
    }
  };
}
