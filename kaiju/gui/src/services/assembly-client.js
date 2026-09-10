function normalizeComponentId(componentId) {
  return String(componentId || "").trim();
}

export function sendAssemblyCreate(socket, { name = "Kaiju Assembly", assemblyId = "" } = {}) {
  socket.send({ type: "assembly_create", name, assembly_id: assemblyId });
}

export function sendAssemblyAddComponent(socket, component = {}) {
  socket.send({ type: "assembly_add_component", component });
}

export function sendAssemblyLoad(socket, { componentId = "", lod = 3 } = {}) {
  socket.send({ type: "assembly_load", component_id: normalizeComponentId(componentId), lod });
}

export function sendAssemblyUnload(socket, { componentId = "" } = {}) {
  socket.send({ type: "assembly_unload", component_id: normalizeComponentId(componentId) });
}

export function sendAssemblySetLod(socket, { componentId = "", lod = 2 } = {}) {
  socket.send({ type: "assembly_set_lod", component_id: normalizeComponentId(componentId), lod });
}

export function sendAssemblySetVisibility(socket, { componentId = "", visible = true } = {}) {
  socket.send({ type: "assembly_set_visibility", component_id: normalizeComponentId(componentId), visible: !!visible });
}

export function sendAssemblyConstrain(socket, constraint = {}) {
  socket.send({ type: "assembly_constrain", constraint });
}

export function sendAssemblyIsolate(socket, componentIds = []) {
  socket.send({ type: "assembly_isolate", component_ids: Array.isArray(componentIds) ? componentIds : [componentIds] });
}

export function sendAssemblyExplode(socket, factor = 0) {
  socket.send({ type: "assembly_explode", factor: Number(factor) || 0 });
}

export function sendAssemblyBillOfMaterials(socket) {
  socket.send({ type: "assembly_bill_of_materials" });
}

export function sendAssemblySetMemoryBudget(socket, memoryBudgetMb = 2048) {
  socket.send({ type: "assembly_set_memory_budget", memory_budget_mb: Number(memoryBudgetMb) || 2048 });
}

export function sendAssemblyCameraUpdate(socket, { camera = {}, focusIds = [] } = {}) {
  socket.send({ type: "assembly_camera_update", camera, focus_ids: focusIds });
}
