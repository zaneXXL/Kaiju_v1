const NODE_DEFINITIONS = {
  sphere:      { label: "Sphere",       commandType: "shape.sphere",          expects: "shape",  fields: [{ key: "label", label: "Label", type: "text" }, { key: "radius_mm", label: "Radius mm", type: "number", step: "1" }] },
  box:         { label: "Box",          commandType: "shape.box",             expects: "shape",  fields: [{ key: "label", label: "Label", type: "text" }, { key: "length_mm", label: "Length", type: "number", step: "1" }, { key: "width_mm", label: "Width", type: "number", step: "1" }, { key: "depth_mm", label: "Depth", type: "number", step: "1" }] },
  cylinder:    { label: "Cylinder",     commandType: "shape.cylinder",        expects: "shape",  fields: [{ key: "label", label: "Label", type: "text" }, { key: "radius_mm", label: "Radius mm", type: "number", step: "1" }, { key: "length_mm", label: "Length", type: "number", step: "1" }] },
  shell:       { label: "Shell",        commandType: "mesh.shell",            expects: "shape",  refs: [{ key: "sourceRef", label: "Source" }],                                                         fields: [{ key: "label", label: "Label", type: "text" }, { key: "thickness_mm", label: "Thickness", type: "number", step: "0.5" }] },
  gyroid:      { label: "Gyroid",       commandType: "ai.lattice.gyroid",     expects: "shape",  refs: [{ key: "sourceRef", label: "Reference" }],                                                     fields: [{ key: "label", label: "Label", type: "text" }, { key: "cell_size_mm", label: "Cell Size", type: "number", step: "1" }, { key: "wall_thickness_mm", label: "Wall", type: "number", step: "0.5" }] },
  schwartz:    { label: "Schwartz",     commandType: "ai.lattice.schwartz",   expects: "shape",  refs: [{ key: "sourceRef", label: "Reference" }],                                                     fields: [{ key: "label", label: "Label", type: "text" }, { key: "cell_size_mm", label: "Cell Size", type: "number", step: "1" }, { key: "wall_thickness_mm", label: "Wall", type: "number", step: "0.5" }] },
  voronoi:     { label: "Voronoi",      commandType: "ai.lattice.voronoi",    expects: "shape",  refs: [{ key: "sourceRef", label: "Reference" }],                                                     fields: [{ key: "label", label: "Label", type: "text" }, { key: "node_count", label: "Nodes", type: "number", step: "1" }, { key: "beam_radius_mm", label: "Beam mm", type: "number", step: "0.1" }] },
  conformal:   { label: "Conformal",    commandType: "lattice.conformal",     expects: "shape",  refs: [{ key: "sourceRef", label: "Host" }],                                                          fields: [{ key: "label", label: "Label", type: "text" }, { key: "lattice_type", label: "Type", type: "text" }, { key: "cell_size_mm", label: "Cell Size", type: "number", step: "1" }, { key: "beam_radius_mm", label: "Beam mm", type: "number", step: "0.1" }, { key: "layers", label: "Layers", type: "number", step: "1" }] },
  smooth_union:{ label: "Smooth Union", commandType: "bool.smooth_union",     expects: "shape",  refs: [{ key: "shapeARef", label: "Shape A" }, { key: "shapeBRef", label: "Shape B" }],               fields: [{ key: "label", label: "Label", type: "text" }, { key: "blend_radius_mm", label: "Blend mm", type: "number", step: "0.5" }] },
  modulate:    { label: "Modulate",     commandType: "mesh.modulate_volume",  expects: "shape",  refs: [{ key: "sourceRef", label: "Source" }],                                                        fields: [{ key: "label", label: "Label", type: "text" }, { key: "mode", label: "Mode", type: "text" }, { key: "amplitude_mm", label: "Amplitude", type: "number", step: "0.1" }, { key: "wavelength_mm", label: "Wavelength", type: "number", step: "1" }] },
  union:       { label: "Union",        commandType: "bool.union",            expects: "shape",  refs: [{ key: "shapeARef", label: "Shape A" }, { key: "shapeBRef", label: "Shape B" }],               fields: [{ key: "label", label: "Label", type: "text" }] },
  subtract:    { label: "Subtract",     commandType: "bool.subtract",         expects: "shape",  refs: [{ key: "shapeARef", label: "Base" }, { key: "shapeBRef", label: "Tool" }],                     fields: [{ key: "label", label: "Label", type: "text" }] },
  intersect:   { label: "Intersect",    commandType: "bool.intersect",        expects: "shape",  refs: [{ key: "shapeARef", label: "Shape A" }, { key: "shapeBRef", label: "Shape B" }],               fields: [{ key: "label", label: "Label", type: "text" }] },
  export:      { label: "Export STL",   commandType: "export.stl",            expects: "export", refs: [{ key: "sourceRef", label: "Source" }],                                                        fields: [{ key: "path", label: "Path", type: "text" }] }
};

function defaultData(type) {
  const d = {
    sphere:      { label: "Node Sphere",      radius_mm: 45 },
    box:         { label: "Node Box",         length_mm: 90, width_mm: 65, depth_mm: 48 },
    cylinder:    { label: "Node Cylinder",    radius_mm: 24, length_mm: 80 },
    shell:       { label: "Node Shell",       thickness_mm: 3, sourceRef: "" },
    gyroid:      { label: "Node Gyroid",      cell_size_mm: 12, wall_thickness_mm: 2, sourceRef: "" },
    schwartz:    { label: "Node Schwartz",    cell_size_mm: 14, wall_thickness_mm: 1.8, sourceRef: "" },
    voronoi:     { label: "Node Voronoi",     node_count: 36, beam_radius_mm: 1.1, sourceRef: "" },
    conformal:   { label: "Node Conformal",   lattice_type: "octet", cell_size_mm: 12, beam_radius_mm: 0.95, layers: 1, sourceRef: "" },
    smooth_union:{ label: "Node Smooth Union",blend_radius_mm: 3, shapeARef: "", shapeBRef: "" },
    modulate:    { label: "Node Modulate",    mode: "gyroid", amplitude_mm: 1.6, wavelength_mm: 18, sourceRef: "" },
    union:       { label: "Node Union",       shapeARef: "", shapeBRef: "" },
    subtract:    { label: "Node Subtract",    shapeARef: "", shapeBRef: "" },
    intersect:   { label: "Node Intersect",   shapeARef: "", shapeBRef: "" },
    export:      { path: "exports/node_graph_result.stl", sourceRef: "" }
  };
  return d[type] ?? {};
}

export function createNodeGraphPanel(container, callbacks) {
  container.innerHTML = `
    <div class="node-graph-panel">
      <div class="node-graph-toolbar">
        <span class="panel-eyebrow" style="padding-right:8px;align-self:center">WORKFLOW</span>
        ${Object.entries(NODE_DEFINITIONS).map(([key, def]) =>
          `<button type="button" class="tonal-button" data-add-node="${key}">+ ${def.label}</button>`
        ).join("")}
        <span style="flex:1"></span>
        <button type="button" class="ghost-button" data-role="load-template">Template</button>
        <button type="button" class="action-button" data-role="run">▶ Run</button>
      </div>
      <div class="graph-lane" data-role="lane"></div>
    </div>
  `;

  const lane = container.querySelector("[data-role='lane']");

  container.querySelectorAll("[data-add-node]").forEach((btn) => {
    btn.addEventListener("click", () => callbacks.onAddNode?.(btn.dataset.addNode ?? ""));
  });
  container.querySelector("[data-role='run']").addEventListener("click",          () => callbacks.onRun?.());
  container.querySelector("[data-role='load-template']").addEventListener("click",() => callbacks.onTemplate?.());

  return {
    update(state) {
      const nodes = state.workflow.nodes;
      if (nodes.length === 0) {
        lane.innerHTML = `<div class="empty-state">Add nodes to compose a sequential workflow. Each node resolves previous outputs into live server commands.</div>`;
        return;
      }

      const options = nodes.map((n) =>
        `<option value="${n.id}">${n.label || NODE_DEFINITIONS[n.type].label}</option>`
      ).join("");

      lane.innerHTML = nodes.map((node) => {
        const def = NODE_DEFINITIONS[node.type];
        const fields = [
          ...(def.refs || []).map((ref) => `
            <div class="form-field">
              <label>${ref.label}</label>
              <select data-node-id="${node.id}" data-field="${ref.key}">
                <option value="">None</option>${options}
              </select>
            </div>
          `),
          ...def.fields.map((field) => `
            <div class="form-field">
              <label>${field.label}</label>
              <input
                data-node-id="${node.id}"
                data-field="${field.key}"
                type="${field.type}"
                step="${field.step ?? ""}"
                value="${node.data[field.key] ?? ""}"
              />
            </div>
          `)
        ].join("");

        return `
          <article class="graph-node" data-state="${node.status || "idle"}" data-node-id="${node.id}">
            <div class="graph-node-header">
              <div class="graph-node-title">
                <strong>${node.label || def.label}</strong>
                <span>${def.commandType}</span>
              </div>
              <div class="graph-node-meta">
                <span class="badge">${node.status || "idle"}</span>
                ${node.outputShapeId ? `<span class="badge" data-tone="positive">${node.outputShapeId}</span>` : ""}
              </div>
            </div>
            <div class="form-grid">${fields}</div>
            <div class="graph-node-actions">
              <button type="button" class="ghost-button" data-op="duplicate" data-node-id="${node.id}">Duplicate</button>
              <button type="button" class="ghost-button" data-op="remove"    data-node-id="${node.id}">Remove</button>
            </div>
          </article>
        `;
      }).join("");

      lane.querySelectorAll("input[data-node-id], select[data-node-id]").forEach((input) => {
        if (input instanceof HTMLSelectElement) {
          const node = nodes.find((n) => n.id === input.dataset.nodeId);
          if (node) input.value = node.data[input.dataset.field] ?? "";
        }
        input.addEventListener("input", () => {
          callbacks.onPatchNode?.(input.dataset.nodeId ?? "", input.dataset.field ?? "", input.value);
        });
      });

      lane.querySelectorAll("[data-op='duplicate']").forEach((btn) => {
        btn.addEventListener("click", () => callbacks.onDuplicateNode?.(btn.dataset.nodeId ?? ""));
      });
      lane.querySelectorAll("[data-op='remove']").forEach((btn) => {
        btn.addEventListener("click", () => callbacks.onRemoveNode?.(btn.dataset.nodeId ?? ""));
      });
    },

    createNode(type) {
      return {
        id: `node_${Math.random().toString(36).slice(2, 8)}`,
        type,
        label: NODE_DEFINITIONS[type].label,
        status: "idle",
        data: defaultData(type),
        outputShapeId: ""
      };
    }
  };
}
