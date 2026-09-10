export function sendToolpathRequest(socket, { shapeId = "", stlPath = "", mode = "printer", infill = "grid", infillDensity = 0.25 } = {}) {
  socket.send({
    type: "generate_toolpath",
    shape_id: shapeId,
    stl_path: stlPath,
    mode,
    infill,
    infill_density: infillDensity,
  });
}
