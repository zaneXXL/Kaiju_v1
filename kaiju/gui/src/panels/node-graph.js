const NODE_CATEGORIES = [
  {
    id: "input",
    label: "Input Nodes",
    nodes: {
      geometry_input: { label: "Geometry Input", commandType: "input.geometry", expects: "shape", refs: [], fields: [{ key: "shape_id", label: "Shape ID", type: "text" }] },
      scalar_field_input: { label: "Scalar Field Input", commandType: "input.scalar_field", expects: "field", fields: [{ key: "field_path", label: "Field JSON", type: "text" }] },
      stress_field: { label: "Stress Field", commandType: "input.stress_field", expects: "field", fields: [{ key: "field_path", label: "FEA Field", type: "text" }] },
      temperature_field: { label: "Temperature Field", commandType: "input.temperature_field", expects: "field", fields: [{ key: "field_path", label: "Thermal Field", type: "text" }] },
      import_mesh: { label: "Import Mesh", commandType: "import.mesh", expects: "shape", fields: [{ key: "path", label: "STL/OBJ/STEP", type: "text" }] },
      physics_spec: { label: "Physics Spec Input", commandType: "input.physics_spec", expects: "spec", fields: [{ key: "spec_type", label: "Spec Type", type: "text" }, { key: "material", label: "Material", type: "text" }] },
    },
  },
  {
    id: "geometry",
    label: "Geometry Generators",
    nodes: {
      sphere: { label: "Sphere", commandType: "shape.sphere", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "radius_mm", label: "Radius mm", type: "number", step: "1" }] },
      box: { label: "Box", commandType: "shape.box", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "length_mm", label: "Length", type: "number", step: "1" }, { key: "width_mm", label: "Width", type: "number", step: "1" }, { key: "depth_mm", label: "Depth", type: "number", step: "1" }] },
      cylinder: { label: "Cylinder", commandType: "shape.cylinder", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "radius_mm", label: "Radius mm", type: "number", step: "1" }, { key: "length_mm", label: "Length", type: "number", step: "1" }] },
      cone: { label: "Cone", commandType: "shape.cone", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "radius_bottom_mm", label: "Bottom Radius", type: "number" }, { key: "radius_top_mm", label: "Top Radius", type: "number" }, { key: "height_mm", label: "Height", type: "number" }] },
      torus: { label: "Torus", commandType: "shape.torus", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "major_radius_mm", label: "Major Radius", type: "number" }, { key: "minor_radius_mm", label: "Minor Radius", type: "number" }] },
      helix_sweep: { label: "Helix Sweep", commandType: "ai.sweep.helix", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "radius_mm", label: "Radius", type: "number" }, { key: "turns", label: "Turns", type: "number" }, { key: "pitch_mm", label: "Pitch", type: "number" }] },
      loft: { label: "Loft", commandType: "ai.surface.loft", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "sections", label: "Sections", type: "number" }] },
      revolve: { label: "Revolve", commandType: "ai.surface.revolve", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "angle_deg", label: "Angle", type: "number" }] },
      extrude_profile: { label: "Extrude Profile", commandType: "ai.profile.extrude", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "depth_mm", label: "Depth", type: "number" }] },
      gyroid: { label: "Gyroid TPMS", commandType: "ai.lattice.gyroid", expects: "shape", refs: [{ key: "sourceRef", label: "Reference" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "cell_size_mm", label: "Cell Size", type: "number", step: "1" }, { key: "wall_thickness_mm", label: "Wall", type: "number", step: "0.5" }] },
      schwartz: { label: "Schwarz-P TPMS", commandType: "ai.lattice.schwartz", expects: "shape", refs: [{ key: "sourceRef", label: "Reference" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "cell_size_mm", label: "Cell Size", type: "number" }, { key: "wall_thickness_mm", label: "Wall", type: "number" }] },
      diamond_tpms: { label: "Diamond TPMS", commandType: "ai.lattice.diamond", expects: "shape", refs: [{ key: "sourceRef", label: "Reference" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "cell_size_mm", label: "Cell Size", type: "number" }] },
      lidinoid_tpms: { label: "Lidinoid TPMS", commandType: "ai.lattice.lidinoid", expects: "shape", refs: [{ key: "sourceRef", label: "Reference" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "cell_size_mm", label: "Cell Size", type: "number" }] },
      neovius_tpms: { label: "Neovius TPMS", commandType: "ai.lattice.neovius", expects: "shape", refs: [{ key: "sourceRef", label: "Reference" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "cell_size_mm", label: "Cell Size", type: "number" }] },
      voronoi: { label: "Voronoi Fill", commandType: "ai.lattice.voronoi", expects: "shape", refs: [{ key: "sourceRef", label: "Reference" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "node_count", label: "Nodes", type: "number" }, { key: "beam_radius_mm", label: "Beam mm", type: "number", step: "0.1" }] },
      voronoi_sphere: { label: "Voronoi Sphere", commandType: "ai.lattice.voronoi_sphere", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "radius_mm", label: "Radius", type: "number" }, { key: "node_count", label: "Nodes", type: "number" }] },
      voronoi_box: { label: "Voronoi Box", commandType: "ai.lattice.voronoi_box", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "size_mm", label: "Size", type: "number" }, { key: "node_count", label: "Nodes", type: "number" }] },
      stochastic_lattice: { label: "Stochastic Lattice", commandType: "ai.lattice.stochastic", expects: "shape", refs: [{ key: "sourceRef", label: "Host" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "density", label: "Density", type: "number", step: "0.05" }] },
      octet_truss: { label: "Octet Truss", commandType: "lattice.octet", expects: "shape", refs: [{ key: "sourceRef", label: "Host" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "cell_size_mm", label: "Cell", type: "number" }, { key: "beam_radius_mm", label: "Beam", type: "number" }] },
      volume_bcc: { label: "BCC Lattice", commandType: "lattice.volume_bcc", expects: "shape", refs: [{ key: "sourceRef", label: "Host" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "cell_size_mm", label: "Cell", type: "number" }, { key: "beam_radius_mm", label: "Beam", type: "number" }] },
      fcc_lattice: { label: "FCC Lattice", commandType: "lattice.fcc", expects: "shape", refs: [{ key: "sourceRef", label: "Host" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "cell_size_mm", label: "Cell", type: "number" }] },
      penrose_pattern: { label: "Penrose Pattern", commandType: "pattern.penrose", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "scale_mm", label: "Scale", type: "number" }] },
      quasi_crystal: { label: "Quasi Crystal", commandType: "pattern.quasi_crystal", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "symmetry", label: "Symmetry", type: "number" }] },
      helix_heatx: { label: "Helix Heat Exchanger", commandType: "reference_cem_design", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "length_mm", label: "Length", type: "number" }, { key: "outer_radius_mm", label: "Outer Radius", type: "number" }] },
      rover_wheel: { label: "Rover Wheel CEM", commandType: "reference_cem_design", expects: "shape", fields: [{ key: "label", label: "Label", type: "text" }, { key: "radius_mm", label: "Radius", type: "number" }, { key: "spoke_count", label: "Spokes", type: "number" }] },
    },
  },
  {
    id: "modifier",
    label: "Modifiers",
    nodes: {
      union: { label: "Boolean Union", commandType: "bool.union", expects: "shape", refs: [{ key: "shapeARef", label: "Shape A" }, { key: "shapeBRef", label: "Shape B" }], fields: [{ key: "label", label: "Label", type: "text" }] },
      subtract: { label: "Boolean Subtract", commandType: "bool.subtract", expects: "shape", refs: [{ key: "shapeARef", label: "Base" }, { key: "shapeBRef", label: "Tool" }], fields: [{ key: "label", label: "Label", type: "text" }] },
      intersect: { label: "Boolean Intersect", commandType: "bool.intersect", expects: "shape", refs: [{ key: "shapeARef", label: "Shape A" }, { key: "shapeBRef", label: "Shape B" }], fields: [{ key: "label", label: "Label", type: "text" }] },
      smooth_union: { label: "Smooth Union", commandType: "bool.smooth_union", expects: "shape", refs: [{ key: "shapeARef", label: "Shape A" }, { key: "shapeBRef", label: "Shape B" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "blend_radius_mm", label: "Blend mm", type: "number", step: "0.5" }] },
      smooth_subtract: { label: "Smooth Subtract", commandType: "bool.smooth_subtract", expects: "shape", refs: [{ key: "shapeARef", label: "Base" }, { key: "shapeBRef", label: "Tool" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "blend_radius_mm", label: "Blend", type: "number" }] },
      smooth_intersect: { label: "Smooth Intersect", commandType: "bool.smooth_intersect", expects: "shape", refs: [{ key: "shapeARef", label: "Shape A" }, { key: "shapeBRef", label: "Shape B" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "blend_radius_mm", label: "Blend", type: "number" }] },
      offset: { label: "Offset Surface", commandType: "mesh.offset", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "offset_mm", label: "Offset", type: "number" }] },
      shell: { label: "Shell", commandType: "mesh.shell", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "thickness_mm", label: "Thickness", type: "number", step: "0.5" }] },
      fillet: { label: "Fillet", commandType: "mesh.fillet", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "radius_mm", label: "Radius", type: "number" }] },
      chamfer: { label: "Chamfer", commandType: "mesh.chamfer", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "distance_mm", label: "Distance", type: "number" }] },
      smooth: { label: "Smooth", commandType: "mesh.smooth", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "iterations", label: "Iterations", type: "number" }] },
      trim: { label: "Trim", commandType: "mesh.trim", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "label", label: "Label", type: "text" }] },
      mirror: { label: "Mirror", commandType: "mesh.mirror", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "axis", label: "Axis", type: "text" }] },
      pattern_linear: { label: "Pattern Linear", commandType: "pattern.linear", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "count", label: "Count", type: "number" }, { key: "spacing_mm", label: "Spacing", type: "number" }] },
      pattern_circular: { label: "Pattern Circular", commandType: "pattern.circular", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "count", label: "Count", type: "number" }, { key: "radius_mm", label: "Radius", type: "number" }] },
      scale: { label: "Scale", commandType: "transform.scale", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "factor", label: "Factor", type: "number", step: "0.1" }] },
      rotate: { label: "Rotate", commandType: "transform.rotate", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "axis", label: "Axis", type: "text" }, { key: "angle_deg", label: "Angle", type: "number" }] },
      translate: { label: "Translate", commandType: "transform.translate", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "x_mm", label: "X", type: "number" }, { key: "y_mm", label: "Y", type: "number" }, { key: "z_mm", label: "Z", type: "number" }] },
      variable_fillet: { label: "Variable Fillet", commandType: "field.variable_fillet", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }, { key: "fieldRef", label: "Field" }], fields: [{ key: "min_radius_mm", label: "Min Radius", type: "number" }, { key: "max_radius_mm", label: "Max Radius", type: "number" }] },
      modulate: { label: "Modulate Volume", commandType: "mesh.modulate_volume", expects: "shape", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "label", label: "Label", type: "text" }, { key: "mode", label: "Mode", type: "text" }, { key: "amplitude_mm", label: "Amplitude", type: "number", step: "0.1" }, { key: "wavelength_mm", label: "Wavelength", type: "number", step: "1" }] },
    },
  },
  {
    id: "field",
    label: "Field Operations",
    nodes: {
      field_add: { label: "Field Add", commandType: "field.add", expects: "field", refs: [{ key: "fieldARef", label: "Field A" }, { key: "fieldBRef", label: "Field B" }], fields: [] },
      field_subtract: { label: "Field Subtract", commandType: "field.subtract", expects: "field", refs: [{ key: "fieldARef", label: "Field A" }, { key: "fieldBRef", label: "Field B" }], fields: [] },
      field_multiply: { label: "Field Multiply", commandType: "field.multiply", expects: "field", refs: [{ key: "fieldARef", label: "Field A" }, { key: "fieldBRef", label: "Field B" }], fields: [] },
      field_max: { label: "Field Max", commandType: "field.max", expects: "field", refs: [{ key: "fieldARef", label: "Field A" }, { key: "fieldBRef", label: "Field B" }], fields: [] },
      field_min: { label: "Field Min", commandType: "field.min", expects: "field", refs: [{ key: "fieldARef", label: "Field A" }, { key: "fieldBRef", label: "Field B" }], fields: [] },
      field_normalize: { label: "Field Normalize", commandType: "field.normalize", expects: "field", refs: [{ key: "sourceRef", label: "Field" }], fields: [] },
      field_threshold: { label: "Field Threshold", commandType: "field.threshold", expects: "field", refs: [{ key: "sourceRef", label: "Field" }], fields: [{ key: "threshold", label: "Threshold", type: "number", step: "0.01" }] },
      field_remap: { label: "Field Remap", commandType: "field.remap", expects: "field", refs: [{ key: "sourceRef", label: "Field" }], fields: [{ key: "out_min", label: "Out Min", type: "number" }, { key: "out_max", label: "Out Max", type: "number" }] },
      field_blend: { label: "Field Blend", commandType: "field.blend", expects: "field", refs: [{ key: "fieldARef", label: "Field A" }, { key: "fieldBRef", label: "Field B" }], fields: [{ key: "weight", label: "Weight", type: "number", step: "0.05" }] },
      gradient_field: { label: "Gradient Field", commandType: "field.gradient", expects: "field", refs: [{ key: "sourceRef", label: "Field" }], fields: [] },
    },
  },
  {
    id: "simulation",
    label: "Simulation Nodes",
    nodes: {
      run_fea: { label: "Run FEA", commandType: "solve_fea", expects: "simulation", refs: [{ key: "sourceRef", label: "Geometry" }], fields: [{ key: "material", label: "Material", type: "text" }, { key: "load_force_n", label: "Load N", type: "number" }] },
      run_cfd: { label: "Run CFD", commandType: "solve_cfd", expects: "simulation", refs: [{ key: "sourceRef", label: "Geometry" }], fields: [{ key: "velocity_ms", label: "Velocity m/s", type: "number" }] },
      run_cht: { label: "Run CHT", commandType: "solve_cht", expects: "simulation", refs: [{ key: "sourceRef", label: "Geometry" }], fields: [{ key: "inlet_temperature_c", label: "Inlet C", type: "number" }] },
      topology_optimize: { label: "Topology Optimize", commandType: "solve_topology", expects: "simulation", refs: [{ key: "sourceRef", label: "Geometry" }], fields: [{ key: "volume_fraction", label: "Volume Fraction", type: "number", step: "0.05" }] },
      field_driven_shell: { label: "Field-Driven Shell", commandType: "field_driven_shell", expects: "shape", refs: [{ key: "sourceRef", label: "Geometry" }, { key: "fieldRef", label: "Stress Field" }], fields: [{ key: "min_thickness_mm", label: "Min Wall", type: "number" }, { key: "max_thickness_mm", label: "Max Wall", type: "number" }] },
      field_driven_lattice: { label: "Field-Driven Lattice", commandType: "field_driven_lattice", expects: "shape", refs: [{ key: "sourceRef", label: "Geometry" }, { key: "fieldRef", label: "Stress Field" }], fields: [{ key: "min_beam_radius_mm", label: "Min Beam", type: "number" }, { key: "max_beam_radius_mm", label: "Max Beam", type: "number" }] },
    },
  },
  {
    id: "output",
    label: "Output Nodes",
    nodes: {
      viewport_output: { label: "Viewport Output", commandType: "output.viewport", expects: "output", refs: [{ key: "sourceRef", label: "Source" }], fields: [] },
      export: { label: "Export STL", commandType: "export.stl", expects: "export", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "path", label: "Path", type: "text" }] },
      export_vdb: { label: "Export VDB", commandType: "export.openvdb", expects: "export", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "path", label: "Path", type: "text" }] },
      export_kaiju: { label: "Export .kaiju", commandType: "export.kaiju", expects: "export", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "path", label: "Path", type: "text" }] },
      report: { label: "Report", commandType: "report.engineering", expects: "report", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "title", label: "Title", type: "text" }] },
      build_plan: { label: "Build Plan", commandType: "report.build_plan", expects: "report", refs: [{ key: "sourceRef", label: "Source" }], fields: [{ key: "process", label: "Process", type: "text" }] },
      note: { label: "Note", commandType: "note", expects: "annotation", fields: [{ key: "label", label: "Title", type: "text" }, { key: "body", label: "Note", type: "textarea" }] },
    },
  },
];

const NODE_DEFINITIONS = Object.fromEntries(
  NODE_CATEGORIES.flatMap((category) => Object.entries(category.nodes).map(([key, def]) => [key, { ...def, category: category.id }]))
);

const TEMPLATE_WORKFLOWS = {
  heat_exchanger: ["cylinder", "gyroid", "shell", "run_cfd", "report"],
  bracket: ["box", "shell", "run_fea", "topology_optimize", "field_driven_lattice", "viewport_output"],
  wing_section: ["physics_spec", "loft", "run_cfd", "field_threshold", "report"],
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function defaultData(type) {
  const defaults = {
    geometry_input: { shape_id: "" },
    scalar_field_input: { field_path: "outputs/simulation_results/field.json" },
    stress_field: { field_path: "outputs/simulation_results/stress_field.json" },
    temperature_field: { field_path: "outputs/simulation_results/temperature_field.json" },
    import_mesh: { path: "assets/imports/part.stl" },
    physics_spec: { spec_type: "StructuralSpec", material: "aluminum_6061" },
    sphere: { label: "Node Sphere", radius_mm: 45 },
    box: { label: "Node Box", length_mm: 90, width_mm: 65, depth_mm: 48 },
    cylinder: { label: "Node Cylinder", radius_mm: 24, length_mm: 80 },
    cone: { label: "Node Cone", radius_bottom_mm: 28, radius_top_mm: 8, height_mm: 70 },
    torus: { label: "Node Torus", major_radius_mm: 38, minor_radius_mm: 6 },
    helix_sweep: { label: "HelicalSweep", radius_mm: 22, turns: 5, pitch_mm: 9 },
    loft: { label: "Lofted Surface", sections: 5 },
    revolve: { label: "Revolved Body", angle_deg: 360 },
    extrude_profile: { label: "Extruded Profile", depth_mm: 40 },
    gyroid: { label: "Node Gyroid", cell_size_mm: 12, wall_thickness_mm: 2, sourceRef: "" },
    schwartz: { label: "Node Schwartz", cell_size_mm: 14, wall_thickness_mm: 1.8, sourceRef: "" },
    diamond_tpms: { label: "Diamond TPMS", cell_size_mm: 12, sourceRef: "" },
    lidinoid_tpms: { label: "Lidinoid TPMS", cell_size_mm: 12, sourceRef: "" },
    neovius_tpms: { label: "Neovius TPMS", cell_size_mm: 12, sourceRef: "" },
    voronoi: { label: "Node Voronoi", node_count: 36, beam_radius_mm: 1.1, sourceRef: "" },
    voronoi_sphere: { label: "Voronoi Sphere", radius_mm: 45, node_count: 80 },
    voronoi_box: { label: "Voronoi Box", size_mm: 80, node_count: 96 },
    stochastic_lattice: { label: "Stochastic Lattice", density: 0.35, sourceRef: "" },
    octet_truss: { label: "Octet Truss", cell_size_mm: 12, beam_radius_mm: 0.9, sourceRef: "" },
    volume_bcc: { label: "BCC Lattice", cell_size_mm: 12, beam_radius_mm: 0.9, sourceRef: "" },
    fcc_lattice: { label: "FCC Lattice", cell_size_mm: 12, sourceRef: "" },
    penrose_pattern: { label: "Penrose Pattern", scale_mm: 8 },
    quasi_crystal: { label: "Quasi Crystal", symmetry: 12 },
    helix_heatx: { label: "Helix HeatX", length_mm: 120, outer_radius_mm: 38 },
    rover_wheel: { label: "Rover Wheel", radius_mm: 55, spoke_count: 12 },
    union: { label: "Node Union", shapeARef: "", shapeBRef: "" },
    subtract: { label: "Node Subtract", shapeARef: "", shapeBRef: "" },
    intersect: { label: "Node Intersect", shapeARef: "", shapeBRef: "" },
    smooth_union: { label: "Node Smooth Union", blend_radius_mm: 3, shapeARef: "", shapeBRef: "" },
    smooth_subtract: { label: "Node Smooth Subtract", blend_radius_mm: 3, shapeARef: "", shapeBRef: "" },
    smooth_intersect: { label: "Node Smooth Intersect", blend_radius_mm: 3, shapeARef: "", shapeBRef: "" },
    offset: { label: "Offset", offset_mm: 2, sourceRef: "" },
    shell: { label: "Node Shell", thickness_mm: 3, sourceRef: "" },
    fillet: { label: "Fillet", radius_mm: 2, sourceRef: "" },
    chamfer: { label: "Chamfer", distance_mm: 2, sourceRef: "" },
    smooth: { label: "Smooth", iterations: 3, sourceRef: "" },
    trim: { label: "Trim", sourceRef: "" },
    mirror: { axis: "x", sourceRef: "" },
    pattern_linear: { count: 4, spacing_mm: 18, sourceRef: "" },
    pattern_circular: { count: 12, radius_mm: 40, sourceRef: "" },
    scale: { factor: 1.2, sourceRef: "" },
    rotate: { axis: "z", angle_deg: 45, sourceRef: "" },
    translate: { x_mm: 10, y_mm: 0, z_mm: 0, sourceRef: "" },
    variable_fillet: { min_radius_mm: 1, max_radius_mm: 4, sourceRef: "", fieldRef: "" },
    modulate: { label: "Node Modulate", mode: "gyroid", amplitude_mm: 1.6, wavelength_mm: 18, sourceRef: "" },
    field_threshold: { threshold: 0.5, sourceRef: "" },
    field_remap: { out_min: 0, out_max: 1, sourceRef: "" },
    field_blend: { weight: 0.5, fieldARef: "", fieldBRef: "" },
    run_fea: { material: "aluminum_6061", load_force_n: 1200, sourceRef: "" },
    run_cfd: { velocity_ms: 35, sourceRef: "" },
    run_cht: { inlet_temperature_c: 25, sourceRef: "" },
    topology_optimize: { volume_fraction: 0.35, sourceRef: "" },
    field_driven_shell: { min_thickness_mm: 1.2, max_thickness_mm: 4.5, sourceRef: "", fieldRef: "" },
    field_driven_lattice: { min_beam_radius_mm: 0.6, max_beam_radius_mm: 2.2, sourceRef: "", fieldRef: "" },
    export: { path: "outputs/exports/node_graph_result.stl", sourceRef: "" },
    export_vdb: { path: "outputs/exports/node_graph_result.vdb", sourceRef: "" },
    export_kaiju: { path: "outputs/exports/node_graph_result.kaiju", sourceRef: "" },
    report: { title: "Engineering Report", sourceRef: "" },
    build_plan: { process: "additive", sourceRef: "" },
    note: { label: "Design Note", body: "Capture assumptions, constraints, or review comments." },
  };
  return defaults[type] ?? {};
}

function nodeTitle(node, def) {
  return node.data?.label || node.label || def.label;
}

function nodeCategoryTitle(type) {
  const category = NODE_CATEGORIES.find((item) => item.id === NODE_DEFINITIONS[type]?.category);
  return category?.label || "Workflow";
}

function validateNode(node) {
  const def = NODE_DEFINITIONS[node.type] ?? {};
  const missingRefs = (def.refs || []).filter((ref) => !node.data?.[ref.key]);
  if (node.type === "note") return { state: "note", message: "Annotation" };
  if (missingRefs.length) return { state: "warning", message: `${missingRefs.length} open input${missingRefs.length === 1 ? "" : "s"}` };
  if (node.status === "error") return { state: "error", message: "Execution error" };
  if (node.outputShapeId) return { state: "valid", message: "Output ready" };
  return { state: "idle", message: "Ready" };
}

function downloadWorkflow(nodes) {
  const blob = new Blob([JSON.stringify({ version: 1, nodes }, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `kaiju_workflow_${Date.now()}.kaiju-workflow`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function createNodeGraphPanel(container, callbacks) {
  let search = "";
  let collapsedGroups = new Set();
  let lastNodes = [];
  let contextPosition = null;

  container.innerHTML = `
    <div class="node-graph-panel advanced-node-graph">
      <div class="node-graph-toolbar">
        <div class="node-graph-toolbar-copy">
          <span class="panel-eyebrow">Workflow</span>
          <strong>Advanced Command Graph</strong>
          <small>Right-click canvas to add nodes. Use / to search.</small>
        </div>
        <label class="node-search-box">
          <span>/</span>
          <input data-role="node-search" placeholder="Search nodes..." />
        </label>
        <div class="node-graph-runbar">
          <button type="button" class="ghost-button" data-role="load-template" data-template="heat_exchanger">HeatX</button>
          <button type="button" class="ghost-button" data-role="load-template" data-template="bracket">Bracket</button>
          <button type="button" class="ghost-button" data-role="save-workflow">Save</button>
          <button type="button" class="ghost-button" data-role="load-workflow">Load</button>
          <button type="button" class="ghost-button" data-role="workflow-close">Close</button>
          <button type="button" class="action-button" data-role="run">Run</button>
          <input type="file" data-role="workflow-file" accept=".kaiju-workflow,.json" hidden />
        </div>
      </div>
      <div class="node-palette" data-role="palette"></div>
      <div class="graph-lane" data-role="lane" tabindex="0"></div>
      <div class="node-context-menu" data-role="context-menu" hidden></div>
    </div>
  `;

  const lane = container.querySelector("[data-role='lane']");
  const palette = container.querySelector("[data-role='palette']");
  const searchInput = container.querySelector("[data-role='node-search']");
  const contextMenu = container.querySelector("[data-role='context-menu']");
  const fileInput = container.querySelector("[data-role='workflow-file']");

  function filteredDefinitions() {
    const q = search.trim().toLowerCase();
    return NODE_CATEGORIES.map((category) => ({
      ...category,
      nodes: Object.entries(category.nodes).filter(([_key, def]) => {
        const haystack = `${def.label} ${def.commandType} ${category.label}`.toLowerCase();
        return !q || haystack.includes(q);
      }),
    })).filter((category) => category.nodes.length);
  }

  function renderPalette() {
    palette.innerHTML = filteredDefinitions().map((category) => `
      <section class="node-palette-category ${collapsedGroups.has(category.id) ? "is-collapsed" : ""}">
        <button type="button" class="node-palette-title" data-toggle-category="${escapeHtml(category.id)}">
          <span>${escapeHtml(category.label)}</span>
          <em>${category.nodes.length}</em>
        </button>
        <div class="node-add-strip">
          ${category.nodes.map(([key, def]) =>
            `<button type="button" class="tonal-button" data-add-node="${escapeHtml(key)}">+ ${escapeHtml(def.label)}</button>`
          ).join("")}
        </div>
      </section>
    `).join("");

    palette.querySelectorAll("[data-add-node]").forEach((button) => {
      button.addEventListener("click", () => callbacks.onAddNode?.(button.dataset.addNode ?? "", contextPosition));
    });
    palette.querySelectorAll("[data-toggle-category]").forEach((button) => {
      button.addEventListener("click", () => {
        const id = button.dataset.toggleCategory || "";
        if (collapsedGroups.has(id)) collapsedGroups.delete(id);
        else collapsedGroups.add(id);
        renderPalette();
      });
    });
  }

  function renderContextMenu(x, y) {
    contextPosition = { x, y };
    contextMenu.hidden = false;
    contextMenu.style.left = `${x}px`;
    contextMenu.style.top = `${y}px`;
    contextMenu.innerHTML = `
      <strong>Add Node</strong>
      ${filteredDefinitions().slice(0, 5).map((category) => `
        <span>${escapeHtml(category.label)}</span>
        ${category.nodes.slice(0, 8).map(([key, def]) => `<button type="button" data-context-add="${escapeHtml(key)}">${escapeHtml(def.label)}</button>`).join("")}
      `).join("")}
    `;
    contextMenu.querySelectorAll("[data-context-add]").forEach((button) => {
      button.addEventListener("click", () => {
        callbacks.onAddNode?.(button.dataset.contextAdd ?? "", contextPosition);
        contextMenu.hidden = true;
      });
    });
  }

  searchInput.addEventListener("input", () => {
    search = searchInput.value;
    renderPalette();
  });
  container.querySelectorAll("[data-role='run']").forEach((button) => button.addEventListener("click", () => callbacks.onRun?.()));
  container.querySelectorAll("[data-role='workflow-close']").forEach((button) => button.addEventListener("click", () => callbacks.onClose?.()));
  container.querySelectorAll("[data-role='load-template']").forEach((button) => {
    button.addEventListener("click", () => callbacks.onTemplate?.(button.dataset.template));
  });
  container.querySelector("[data-role='save-workflow']")?.addEventListener("click", () => downloadWorkflow(lastNodes));
  container.querySelector("[data-role='load-workflow']")?.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    const payload = JSON.parse(await file.text());
    callbacks.onReplaceWorkflow?.(Array.isArray(payload.nodes) ? payload.nodes : []);
    fileInput.value = "";
  });
  lane.addEventListener("contextmenu", (event) => {
    event.preventDefault();
    const bounds = container.getBoundingClientRect();
    renderContextMenu(event.clientX - bounds.left, event.clientY - bounds.top);
  });
  document.addEventListener("click", (event) => {
    if (!container.contains(event.target)) contextMenu.hidden = true;
  });
  container.addEventListener("keydown", (event) => {
    if (event.key === "/" && document.activeElement !== searchInput) {
      event.preventDefault();
      searchInput.focus();
    }
    if (event.key === "Delete") callbacks.onRemoveSelected?.();
    if (event.key === " " && document.activeElement === lane) {
      event.preventDefault();
      lane.scrollTo({ left: 0, top: 0, behavior: "smooth" });
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") callbacks.onUndo?.();
  });

  renderPalette();

  return {
    update(state) {
      const nodes = state.workflow.nodes;
      const selectedNodeId = state.workflow.selectedNodeId || "";
      lastNodes = nodes;
      if (nodes.length === 0) {
        lane.innerHTML = `
          <div class="empty-state workflow-empty-state">
            <strong>No workflow nodes yet.</strong>
            <span>Add nodes from the categorized palette, right-click the canvas, or load a template workflow.</span>
            <button type="button" class="action-button" data-role="load-template" data-template="heat_exchanger">Load Heat Exchanger Template</button>
          </div>
        `;
        lane.querySelector("[data-role='load-template']")?.addEventListener("click", () => callbacks.onTemplate?.("heat_exchanger"));
        return;
      }

      const optionHtml = (nodeId, selectedValue) => nodes
        .filter((node) => node.id !== nodeId)
        .map((node) => {
          const def = NODE_DEFINITIONS[node.type] ?? { label: node.type };
          const selected = selectedValue === node.id ? "selected" : "";
          return `<option value="${escapeHtml(node.id)}" ${selected}>${escapeHtml(nodeTitle(node, def))}</option>`;
        })
        .join("");

      lane.innerHTML = nodes.map((node, index) => {
        const def = NODE_DEFINITIONS[node.type] ?? NODE_DEFINITIONS.sphere;
        const validation = validateNode(node);
        const fields = [
          ...(def.refs || []).map((ref) => `
            <div class="form-field">
              <label>${escapeHtml(ref.label)}</label>
              <select data-node-id="${escapeHtml(node.id)}" data-field="${escapeHtml(ref.key)}">
                <option value="">Previous output</option>
                ${optionHtml(node.id, node.data?.[ref.key] ?? "")}
              </select>
            </div>
          `),
          ...(def.fields || []).map((field) => field.type === "textarea" ? `
            <div class="form-field form-field--wide">
              <label>${escapeHtml(field.label)}</label>
              <textarea
                data-node-id="${escapeHtml(node.id)}"
                data-field="${escapeHtml(field.key)}"
              >${escapeHtml(node.data?.[field.key] ?? "")}</textarea>
            </div>
          ` : `
            <div class="form-field">
              <label>${escapeHtml(field.label)}</label>
              <input
                data-node-id="${escapeHtml(node.id)}"
                data-field="${escapeHtml(field.key)}"
                type="${escapeHtml(field.type)}"
                ${field.step ? `step="${escapeHtml(field.step)}"` : ""}
                value="${escapeHtml(node.data?.[field.key] ?? "")}"
              />
            </div>
          `),
        ].join("");

        return `
          <article class="graph-node graph-node--advanced ${selectedNodeId === node.id ? "is-selected" : ""}" data-validation="${escapeHtml(validation.state)}" data-state="${escapeHtml(node.status || "idle")}" data-node-id="${escapeHtml(node.id)}">
            <div class="graph-node-index">${index + 1}</div>
            <div class="graph-node-preview node-mini-preview" aria-hidden="true">
              <span>${escapeHtml((nodeTitle(node, def).slice(0, 2) || "N").toUpperCase())}</span>
            </div>
            <div class="graph-node-header">
              <div class="graph-node-title">
                <strong>${escapeHtml(nodeTitle(node, def))}</strong>
                <span>${escapeHtml(nodeCategoryTitle(node.type))} - ${escapeHtml(def.commandType)}</span>
              </div>
              <div class="graph-node-meta">
                <span class="badge">${escapeHtml(validation.message)}</span>
                <span class="badge">${escapeHtml(def.expects || "node")}</span>
                ${node.outputShapeId ? `<span class="badge" data-tone="positive">${escapeHtml(node.outputShapeId)}</span>` : ""}
              </div>
            </div>
            <div class="node-port-row">
              <span class="node-port node-port--input">Input</span>
              <span class="node-port-line"></span>
              <span class="node-port node-port--output">Output</span>
            </div>
            ${fields ? `<div class="form-grid">${fields}</div>` : `<div class="node-note-body">${escapeHtml(node.data?.body || "No editable fields.")}</div>`}
            <div class="graph-node-actions">
              <button type="button" class="ghost-button" data-op="select" data-node-id="${escapeHtml(node.id)}">Select</button>
              <button type="button" class="ghost-button" data-op="duplicate" data-node-id="${escapeHtml(node.id)}">Duplicate</button>
              <button type="button" class="ghost-button" data-op="remove" data-node-id="${escapeHtml(node.id)}">Remove</button>
            </div>
          </article>
        `;
      }).join("");

      lane.querySelectorAll("input[data-node-id], select[data-node-id], textarea[data-node-id]").forEach((field) => {
        field.addEventListener(field instanceof HTMLSelectElement ? "change" : "input", () => {
          callbacks.onPatchNode?.(field.dataset.nodeId ?? "", field.dataset.field ?? "", field.value);
        });
      });
      lane.querySelectorAll("[data-op='select']").forEach((button) => {
        button.addEventListener("click", () => callbacks.onSelectNode?.(button.dataset.nodeId ?? ""));
      });
      lane.querySelectorAll("[data-op='duplicate']").forEach((button) => {
        button.addEventListener("click", () => callbacks.onDuplicateNode?.(button.dataset.nodeId ?? ""));
      });
      lane.querySelectorAll("[data-op='remove']").forEach((button) => {
        button.addEventListener("click", () => callbacks.onRemoveNode?.(button.dataset.nodeId ?? ""));
      });
    },

    createNode(type, position = null) {
      const safeType = NODE_DEFINITIONS[type] ? type : "sphere";
      return {
        id: `node_${Math.random().toString(36).slice(2, 8)}`,
        type: safeType,
        label: NODE_DEFINITIONS[safeType].label,
        status: "idle",
        data: defaultData(safeType),
        outputShapeId: "",
        position,
      };
    },

    createTemplate(templateName = "heat_exchanger") {
      const types = TEMPLATE_WORKFLOWS[templateName] || TEMPLATE_WORKFLOWS.heat_exchanger;
      const nodes = types.map((type) => this.createNode(type));
      nodes.forEach((node, index) => {
        const prev = nodes[index - 1];
        if (!prev) return;
        if ("sourceRef" in node.data) node.data.sourceRef = prev.id;
        if ("shapeARef" in node.data) node.data.shapeARef = prev.id;
      });
      return nodes;
    },
  };
}
