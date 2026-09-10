# Kaiju API Reference

## WebSocket Endpoint

The GUI connects to:

```text
ws://localhost:5051/ai
```

Every request may include `request_id`; result messages echo it when supported.

## Geometry And AI Messages

- `ai_message`: Sends a natural-language prompt to the orchestrator.
- `autonomous_design`: Runs autonomous design generation.
- `multimodal_design`: Sends text plus asset paths.
- `spatial_select`: Reports a viewport point/normal selection.
- `spatial_edit`: Applies an edit instruction to a selected region.
- `cad_search`: Searches CAD/import sources.

## Caspian Subsystem Messages

- `browser_action`: `action` is `navigate`, `scrape`, or `screenshot`.
- `memory_store`, `memory_recall`, `memory_list`: Persistent design memory.
- `voice_transcribe`, `voice_synthesize`: Voice mode and TTS.
- `web_search`, `web_read`: Web search and page extraction.
- `generate_image`: Image/concept preview generation.
- `checkpoint_save`, `checkpoint_list`, `checkpoint_restore`: Design versions.
- `todo_add`, `todo_list`, `todo_complete`: Task tracking.
- `optional_skills_list`, `optional_skill_activate`: Optional skills catalog.
- `caspian_subsystem_status`: Subsystem availability summary.

## Solver Messages

- `solve_fea`: Static structural solve. Requires `shape_id`.
- `solve_cfd`: External flow solve. Requires `shape_id`.
- `solve_modal`: Modal eigenfrequency sweep. Requires `shape_id`.
- `solve_coupled`: Coupled thermo-mechanical solve. Requires `shape_id`.
- `solve_transient`: Transient dynamic solve. Requires `shape_id`.
- `solve_topology`: SIMP topology optimization. Uses `shape_id` and optional `stress_field_path`.
- `solve_cht`: Conjugate heat transfer loop.
- `generate_toolpath`: G-Code/toolpath generation from `shape_id` or `stl_path`.
- `solve_kinematics`: Forward/inverse kinematics.
- `materials_list`, `materials_compare`: Knowledge-graph material database.

## Context Graph Messages

- `context_graph_query`: Runs a Cypher-like query such as `FIND materials WHERE yield > 800`.
- `context_graph_visualize`: Returns a node-link subgraph for GUI visualization. Accepts `root_id` and `depth`.
- `context_graph_suggest`: Suggests materials from constraint values such as `density_max`, `yield_min`, and `cost_max`.
- `context_graph_add_node`: Adds a manual graph node with `id`, `node_type`, `data`, `tags`, and `confidence`.
- `context_graph_add_edge`: Adds a relationship edge with `source_id`, `target_id`, `edge_type`, `weight`, and `metadata`.
- `context_graph_auto_learn`: Enables or disables automatic graph indexing from geometry/simulation runs.
- `context_graph_indexed`: Emitted when geometry, FEA, or CFD output is auto-learned into the Context Graph.

## Assembly And Selective Loading Messages

- `assembly_create`: Creates an active assembly with optional `name` and `assembly_id`.
- `assembly_add_component`: Adds a component record with `id`, `name`, `geometry_id`, `transform`, `bbox`, `metadata`, `loaded`, and `lod_level`.
- `assembly_load`, `assembly_unload`: Loads or unloads `component_id`. Unloaded components remain visible as bounding boxes.
- `assembly_set_lod`: Sets `component_id` to LOD `0..3`.
- `assembly_set_visibility`: Shows or hides a component while preserving load state.
- `assembly_camera_update`: Sends viewport camera position and optional `focus_ids` so the loader can adjust proximity LOD.
- `assembly_set_memory_budget`: Sets `memory_budget_mb` and enforces it immediately.
- `assembly_constrain`: Adds a CAD mate/constraint such as `coincident`, `concentric`, `parallel`, `perpendicular`, `distance`, `angle`, `tangent`, `lock`, `gear`, or `cam`.
- `assembly_isolate`: Shows only `component_ids`.
- `assembly_explode`: Emits an exploded-view factor for the GUI.
- `assembly_bill_of_materials`: Returns rows and summary totals for the active assembly.

## Manipulator Messages

- `manipulator_transform`: Commits translate, rotate, or scale edits. Payload includes `shape_id`, `mode`, `axis`, and a `transform.matrix`.
- `manipulator_extrude`: Commits a face-normal drag. Payload includes `shape_id`, selected face context, and `depth_mm`; the orchestrator maps this to a geometry rebuild command.
- `manipulator_fillet`: Commits an edge-radius drag. Payload includes `shape_id`, selected edge context, and `radius_mm`.
- `manipulator_dimension`: Updates an editable dimension with `shape_id`, `parameter`, and `value`.
- `manipulator_result`: Emitted when a manipulator command is accepted, rebuilt, or captured for parametric follow-up.

## AI Design And Scheduling Messages

- `ai_click_command`: Sends a viewport click selection plus natural-language instruction. Can return a planned local edit or execute the generated command sequence when `execute=true`.
- `task_record_macro`, `task_record_action`, `task_stop_macro`: Records repeated GUI/geometry actions into a reusable macro.
- `task_play_macro`: Expands a saved macro over one or more `target_ids`.
- `task_detect_pattern`: Analyzes recent action history and suggests automation when repeated operations are found.
- `task_batch_apply`: Applies one operation to many targets.
- `task_list_macros`: Returns saved automation macros.
- `schedule_optimization`: Creates a time-boxed design optimization job with `prompt`, `deadline_hours`, `target_metric`, `constraints`, and `iterations`.
- `schedule_status`: Returns active jobs or a specific job status when `job_id` is supplied.
- `schedule_pause`, `schedule_resume`, `schedule_cancel`: Controls a scheduled optimization job.
- `overnight_explore`: Runs a parameter-space exploration job with `base_design_id`, `parameter_ranges`, `objective`, `constraints`, `max_hours`, and `strategy`.
- `overnight_results`: Returns stored exploration results.

## Common Result Types

- `geometry_ready`: Mesh payload and shape ID.
- `measurement`: Volume/bounds/properties.
- `export_ready`: Export status.
- `context_graph_result`, `context_graph_visualization`, `context_graph_suggestions`: Context Graph payloads.
- `assembly_result`: Active assembly, loading report, BOM, and optional exploded-view factor.
- `bom_result`: Bill of Materials table and active assembly snapshot.
- `ai_click_command_result`, `task_automation_result`, `scheduler_result`, `overnight_result`: Phase 6 AI automation and scheduling payloads.
- `*_result`: Solver/subsystem result payloads.
- `sim_progress`: Long-running solver progress.
- `error` or `ai_error`: Error message payload.

## Phase 9 Reference CEM Messages

- `reference_cem_catalog`: Returns available reference CEM modules: CEM-reference propulsion, HelixHeatX, LatticeLibrary, QuasiCrystals, and RoverWheel.
- `reference_cem_design`: Generic design endpoint. Payload includes `kind`, `params`, and optional `execute`.
- `cem_propulsion_design`: Alias for `reference_cem_design` with `kind=propulsion`.
- `cem_heat_exchanger_design`: Alias for `kind=heat_exchanger`.
- `cem_lattice_design`: Alias for `kind=advanced_lattice`.
- `cem_metamaterial_design`: Alias for `kind=metamaterial`.
- `cem_wheel_design`: Alias for `kind=wheel`.
- `reference_cem_result`: Returns `summary`, source module, computed metrics, generated command payloads, and `final_shape_id` when `execute=true`.

Phase 9 lattice command aliases accepted by GeometryServer:

- `lattice.cell_array`: First-class LatticeLibrary cell-array volume lattice. Supports nested `cell_array`, `lattice_type_spec`, and `beam_thickness`.
- `lattice.advanced`: Alias for `lattice.cell_array`.
- `lattice.conformal_array`: First-class conformal lattice using the same nested LatticeLibrary concepts over an existing `shape_id`/`object_id`.
