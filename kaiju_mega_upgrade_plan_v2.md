# 🔥 KAIJU MEGA UPGRADE PLAN V2
## The Biggest Upgrade in Kaiju History

> **This is the definitive, exhaustive upgrade plan for the Kaiju LCEM platform.**
> An AI agent will execute **Phases 1–8**. Phases 9–12 contain future capabilities that are **🚫 OFF LIMITS** — they are for later discussion between the user and their development partner.

---

## Current System Inventory (Post Phase 1-6 Completion)

Before any work begins, the AI must understand the full topology as it exists TODAY:

| Layer | Location | Key Files | Status |
|---|---|---|---|
| **C# Geometry Server** | `kaiju/Server/` | `GeometryServer.cs`, `GeometryStore.cs`, `GeometryStore.Phase7.cs`, `CommandDispatcher.cs`, `FieldEngine.cs` | ✅ Working |
| **C# Voxel Engine** | `kaiju/Voxel/` | 34 PicoGK files (Mesh, Lattice, SDF, ScalarField, Viewer, etc.) | ✅ Working |
| **C# Shape Kernel** | `kaiju/GeoShape/` | BaseShapes (13 files), Frames, Functions, Modulations, Splines, Utilities, Visualizations | ✅ Working |
| **C# Advanced Lattice** | `kaiju/Server/Phase7/` | `AdvancedLatticeFactory.cs`, `SdfModeling.cs`, `TpmsLibrary.cs` | ✅ Working |
| **Proto Definitions** | `kaiju/proto/` | `kaiju.proto` gRPC service contract | ✅ Working |
| **Python AI Bridge** | `kaiju/ai_bridge/` | `ai_orchestrator.py` (431KB), `diir.py` (151KB), `knowledge_graph.py` (37KB), `sim_loop.py`, `simulation_runner.py`, `design_memory.py`, `scheduler.py`, `autonomous_design.py`, `design_auditor.py`, + 12 more | ✅ Working |
| **Simulation Solvers** | `kaiju/simulation/` | `calculix_bridge.py` (42KB), `su2_bridge.py`, `gmsh_bridge.py`, `topology_optimizer.py`, `kinematics_bridge.py` | ✅ Working |
| **Specialized CEMs** | `kaiju/cem/` | `heat_exchanger.py`, `rocket_nozzle.py`, `electric_motor.py`, `structural.py`, `common.py` | ✅ Working |
| **Manufacturing** | `kaiju/manufacturing/` | `toolpath_generator.py` | ✅ Working |
| **Caspian Agent** | `kaiju/caspian/` | `run_agent.py` (765KB), `caspian_state.py` (116KB), 62 tools, 48 agent files, 16 gateway files, 16 optional-skill categories | ✅ Working |
| **Web GUI** | `kaiju/gui/` | Vite + Three.js, `app.js` (84KB), 27 panels, 6 pages, 16 services, 4 viewport modules, 19 settings sub-panels | ✅ Working |
| **Reference CEMs** | `kaiju/CEM-master/`, `HelixHeatX-main/`, `LatticeLibrary-main/`, `QuasiCrystals-main/`, `RoverWheel-main/` | Physics algorithms, propulsion, heat exchanger, lattice, crystal, wheel generation | 📚 Reference Only |
| **Tests** | `kaiju/tests/` | 28 test/crosscheck scripts, `run_all.py`, `smoke_test.py`, reports directory | ✅ Working |
| **Docs** | `kaiju/docs/` | `SKILL.md`, `architecture.md`, `api_reference.md`, `gui_panels.md`, `solver_reference.md`, `vision.txt` | ✅ Exists |
| **Plugins** | `kaiju/plugins/` | `ribbed_plate_plugin/` | ✅ Working |

### Current Capabilities Summary

Kaiju can currently:
- **Generate 3D geometry** via AI text commands (voxel-based, SDF implicit, lattice, TPMS)
- **Run FEA** (static structural, transient dynamic via CalculiX)
- **Run CFD** (fluid dynamics via SU2)
- **Topology optimization** (SIMP method)
- **Kinematics** (joint definitions, forward/inverse kinematics)
- **Manufacturing** (G-Code toolpath generation, layer slicing)
- **Coupled multi-physics** (thermal-mechanical, CHT)
- **Autonomous design loops** (AI-driven iterative refinement)
- **Knowledge graph** (material database, design memory)
- **Scan-to-3D** (image/point cloud to mesh)
- **Plugin system** (extensible plugin architecture)
- **Full Caspian integration** (browser, voice, memory, web search, image gen, checkpoints, todos)
- **Generative UI** (parameter sliders that update geometry in real-time)
- **Node graph** (visual programming for geometry pipelines)
- **Export** (STL, OBJ, STEP, G-Code)

---

## PHASE 1 — CONTEXT GRAPH (Knowledge Graph → Power Graph)
**Priority**: 🔴 CRITICAL
**Estimated Effort**: Large

> Upgrade the existing `knowledge_graph.py` from a flat material/design database into a **powerful, relational Context Graph** that understands relationships between designs, materials, simulation results, manufacturing constraints, and user intent.

### 1.1 Refactor `knowledge_graph.py` → Context Graph Architecture

**File**: `kaiju/ai_bridge/knowledge_graph.py` (37KB → ~65KB)

The current knowledge graph stores materials and design history. The upgrade transforms it into:

| Current Capability | Upgraded Capability |
|---|---|
| Flat material list | **Relational graph** with nodes for Materials, Designs, SimResults, Constraints, Manufacturing profiles |
| Simple lookup | **Graph traversal** — "Find all designs that used Titanium AND passed FEA at >500 MPa" |
| No relationships | **Edge types**: `USED_IN`, `OUTPERFORMS`, `FAILED_AT`, `MANUFACTURED_BY`, `SIMILAR_TO`, `DERIVED_FROM` |
| No inference | **AI inference** — "Based on 12 past heat exchangers, gyroid at 0.8mm wall thickness is optimal for this thermal load" |
| Static data | **Dynamic learning** — every successful design run auto-adds nodes + edges |

**Implementation details:**

```python
# New classes to add inside knowledge_graph.py

class GraphNode:
    """Universal node in the Context Graph"""
    id: str
    node_type: str  # "material", "design", "sim_result", "constraint", "mfg_profile", "user_intent"
    data: dict
    tags: List[str]
    created_at: datetime
    confidence: float  # 0.0-1.0 for AI-inferred nodes

class GraphEdge:
    """Relationship between two nodes"""
    source_id: str
    target_id: str
    edge_type: str  # "USED_IN", "OUTPERFORMS", "FAILED_AT", etc.
    weight: float   # strength of relationship
    metadata: dict

class ContextGraph:
    """The Power Context Graph"""
    nodes: Dict[str, GraphNode]
    edges: List[GraphEdge]
    
    def query(self, cypher_like_query: str) -> List[GraphNode]
    def find_similar(self, design_id: str, top_k: int) -> List[Tuple[GraphNode, float]]
    def suggest_material(self, constraints: dict) -> List[GraphNode]
    def get_design_lineage(self, design_id: str) -> List[GraphNode]  # full ancestry
    def auto_index(self, design_result: dict) -> None  # auto-learn from new results
    def export_subgraph(self, root_id: str, depth: int) -> dict  # for GUI visualization
```

**New node types to add:**
- `SimResultNode` — stores FEA/CFD results with pass/fail + metrics
- `ConstraintNode` — stores design constraints (max stress, min weight, etc.)
- `ManufacturingProfileNode` — stores printer specs, CNC capabilities, material costs
- `UserIntentNode` — stores parsed natural language requirements
- `DesignVariantNode` — tracks all variations of a design with diffs

### 1.2 Context Graph Persistence

**New file**: `kaiju/ai_bridge/context_graph_store.py`

- Save/load graph to `kaiju/ai_bridge/context_graph.json` (or SQLite for scale)
- Incremental persistence (don't rewrite the whole file every time)
- Graph versioning — ability to snapshot and diff graphs

### 1.3 Context Graph Query Language

**New file**: `kaiju/ai_bridge/graph_query.py`

A simple Cypher-like query language:
```
FIND designs WHERE material="Titanium" AND fea_stress < 500
FIND materials SIMILAR_TO "Ti-6Al-4V" WITH yield_strength > 800
TRACE lineage OF design "bracket_v3" DEPTH 5
SUGGEST material FOR constraints {density < 4.5, yield > 900, cost < 50}
```

### 1.4 Wire Into Orchestrator

**File**: `kaiju/ai_bridge/ai_orchestrator.py`

Add WebSocket handlers:
- `context_graph_query` — Execute graph queries
- `context_graph_visualize` — Return graph subgraph for GUI rendering
- `context_graph_suggest` — AI-powered suggestions based on graph
- `context_graph_add_node` — Manually add nodes
- `context_graph_auto_learn` — Toggle auto-learning from design runs

**Also modify:**
- Every existing `run_fea`, `run_cfd`, `generate_geometry` handler must now auto-feed results into the Context Graph via `auto_index()`

### 1.5 GUI Panel — Context Graph Visualizer

**New file**: `kaiju/gui/src/panels/context-graph-panel.js`

| Visual Element | Description |
|---|---|
| Force-directed graph | Interactive node-link diagram (use D3.js force simulation) |
| Node color coding | Materials=blue, Designs=green, SimResults=orange, Constraints=red |
| Edge labels | Hover to see relationship type and weight |
| Search bar | Query the graph with natural language |
| Detail sidebar | Click a node to see full properties |
| "Suggest" button | AI recommendation panel |
| Filter toggles | Show/hide node types |
| Timeline slider | See how graph evolved over time |

**New service**: `kaiju/gui/src/services/context-graph-client.js`

### 1.6 Verification

1. Unit tests: `kaiju/tests/test_context_graph.py` — Graph CRUD, queries, auto-learning
2. Integration test: Design → FEA → auto-indexed in graph → queryable
3. GUI: Panel renders, nodes draggable, search works
4. Write `kaiju/tests/reports/upgrade_phase1_report.json`

**Acceptance Criteria:** Context Graph stores and retrieves relational design knowledge. Every simulation result auto-feeds into the graph. GUI visualizes the graph interactively.

---

## PHASE 2 — SELECTIVE LOADING & ASSEMBLY MANAGEMENT
**Priority**: 🔴 CRITICAL
**Estimated Effort**: Large

> Work more efficiently on large assemblies by loading only the components you need, improving performance and focus.

### 2.1 Assembly Data Model

**New file**: `kaiju/ai_bridge/assembly_manager.py`

```python
class Component:
    """A single part in an assembly"""
    id: str
    name: str
    geometry_id: str  # reference to C# GeometryStore ID
    transform: Matrix4x4  # position, rotation, scale
    parent_id: Optional[str]
    children: List[str]
    loaded: bool  # is geometry currently in memory?
    lod_level: int  # 0=bbox only, 1=low-res, 2=medium, 3=full
    metadata: dict  # mass, material, constraints
    visible: bool
    locked: bool

class Assembly:
    """A full assembly of components"""
    id: str
    name: str
    components: Dict[str, Component]
    root_id: str
    constraints: List[AssemblyConstraint]  # mate, align, offset
    
    def load_component(self, comp_id: str, lod: int = 3) -> None
    def unload_component(self, comp_id: str) -> None
    def load_subassembly(self, root_comp_id: str, lod: int) -> None
    def get_loaded_memory_mb(self) -> float
    def get_bounding_box(self, comp_id: str) -> BBox
    def set_visibility(self, comp_id: str, visible: bool) -> None
    def isolate(self, comp_ids: List[str]) -> None  # show only these
    def freeze(self, comp_id: str) -> None  # lock component position
```

### 2.2 Selective Loading Engine

**New file**: `kaiju/ai_bridge/selective_loader.py`

| Feature | Description |
|---|---|
| **LOD System** | 4 levels: 0=bounding box, 1=simplified (10% faces), 2=medium (50%), 3=full detail |
| **Proximity Loading** | Automatically increase LOD for parts near camera |
| **Memory Budget** | Set max memory (e.g., 2GB) — auto-unload distant parts |
| **Dependency Tracking** | Loading a gear also loads its shaft if constrained |
| **Lazy Load** | Components start as bounding boxes, load on click/zoom |
| **Background Loading** | Load geometry in background thread, flash bbox → full mesh |

### 2.3 Assembly Constraint System

**Extend**: `kaiju/simulation/kinematics_bridge.py`

Add constraint types used in real CAD (like SolidWorks mates):
- `Coincident` — two faces touch
- `Concentric` — two cylindrical axes align
- `Parallel` — two faces are parallel
- `Perpendicular` — two faces are 90°
- `Distance` — fixed distance between faces/points
- `Angle` — fixed angle between faces
- `Tangent` — face tangent to curved surface
- `Lock` — freeze all DOF
- `Gear` — gear ratio between two revolute joints
- `Cam` — follower follows cam profile

### 2.4 Wire Into Orchestrator

**File**: `kaiju/ai_bridge/ai_orchestrator.py`

New handlers:
- `assembly_create` — Create new assembly
- `assembly_add_component` — Add part to assembly
- `assembly_load` / `assembly_unload` — Selective loading
- `assembly_set_lod` — Change LOD level
- `assembly_constrain` — Add constraints
- `assembly_isolate` — Show only selected parts
- `assembly_explode` — Exploded view animation
- `assembly_bill_of_materials` — Generate BOM

### 2.5 GUI Updates

**Modify**: `kaiju/gui/src/panels/model-tree.js`
- Tree view with checkboxes for visibility
- LOD indicator per component (colored dot)
- Memory usage bar
- Right-click context menu: Load, Unload, Isolate, Hide, Freeze
- Drag-and-drop reordering

**Modify**: `kaiju/gui/src/viewport/scene.js`
- Support multi-mesh scene with per-component transforms
- LOD switching (swap meshes based on camera distance)
- Bounding box rendering for unloaded components
- Exploded view animation

**New panel**: `kaiju/gui/src/panels/bom-panel.js`
- Bill of Materials table
- Mass summary, cost estimate
- Export to CSV/PDF

**New service**: `kaiju/gui/src/services/assembly-client.js`

### 2.6 Verification

1. Tests: `kaiju/tests/test_assembly_manager.py`, `kaiju/tests/test_selective_loader.py`
2. Test with 50+ component assembly — memory stays under budget
3. LOD transitions are smooth
4. Write `kaiju/tests/reports/upgrade_phase2_report.json`

**Acceptance Criteria:** Assemblies with 50+ parts can be loaded selectively. LOD system works. Memory budget is respected. Model tree reflects loaded/unloaded state.

---

## PHASE 3 — ADVANCED ON-SCREEN MANIPULATORS
**Priority**: 🟡 HIGH
**Estimated Effort**: Medium-Large

> SolidWorks-style on-screen manipulators for intuitive 3D design interaction.

### 3.1 Manipulator System Architecture

**New file**: `kaiju/gui/src/viewport/manipulators.js`

| Manipulator Type | Visual | Function |
|---|---|---|
| **Translation Gizmo** | RGB arrows (X=red, Y=green, Z=blue) + plane handles | Drag to move along axis or plane |
| **Rotation Gizmo** | RGB rings around selection | Drag to rotate around axis |
| **Scale Gizmo** | RGB cubes at ends of axes + center uniform cube | Drag to scale along axis or uniformly |
| **Dimension Gizmo** | Blue measurement lines with editable text fields | Click dimension to type exact value |
| **Extrude Handle** | Orange arrow on selected face | Drag to extrude/cut |
| **Fillet Handle** | Purple arc on selected edge | Drag to set fillet radius |
| **Pattern Handle** | Grid dots along axis | Drag to set count/spacing for linear/circular pattern |
| **Section Plane** | Semi-transparent yellow plane with drag handle | Drag to move section cut through model |

### 3.2 Gizmo Rendering Engine

**Modify**: `kaiju/gui/src/viewport/gizmo.js` (2KB → ~15KB)

- Raycasting for manipulator picking (axis/plane/ring detection)
- Snap-to-grid (configurable grid spacing)
- Snap-to-angle (15°, 30°, 45°, 90° presets)
- Constraint visualization (ghost lines showing alignment)
- Undo/redo stack for every manipulation
- Real-time dimension display while dragging
- Keyboard modifiers: Shift=constrain axis, Ctrl=snap, Alt=copy

### 3.3 Smart Selection Enhancement

**Modify**: `kaiju/gui/src/viewport/selection.js` (3KB → ~10KB)

| Selection Mode | How | Visual Feedback |
|---|---|---|
| **Vertex** | Click near vertex | Blue dot highlight |
| **Edge** | Click near edge | Blue line highlight |
| **Face** | Click on face | Blue face highlight with normal arrow |
| **Body** | Double-click or Select All | Blue wireframe overlay |
| **Multi-Select** | Ctrl+Click | Multiple blue highlights |
| **Box Select** | Drag rectangle | Semi-transparent selection box |
| **Loop Select** | Alt+Click edge | Highlight entire edge loop |
| **Chain Select** | Shift+Click edges | Highlight connected edge chain |

### 3.4 On-Screen Measurement Tools

**New file**: `kaiju/gui/src/viewport/measurement.js`

- Point-to-point distance
- Face-to-face distance
- Angular measurement between faces/edges
- Radius/diameter of curved surfaces
- Surface area of selected face(s)
- Volume of selected body
- All measurements persist as annotations in the scene

### 3.5 Wire Into App

**Modify**: `kaiju/gui/src/app.js`
- Import and register all new manipulator modules
- Keyboard shortcuts: G=translate, R=rotate, S=scale, E=extrude, F=fillet
- Mode indicator in bottom status bar
- Settings for snap, grid, display

**Modify**: `kaiju/gui/src/panels/toolbar.js`
- Add manipulator mode buttons (Translate, Rotate, Scale, Measure, Section)
- Active mode highlight

### 3.6 Communication With Backend

When a manipulator changes geometry, send to orchestrator:
- `manipulator_transform` — position/rotation/scale changes → update assembly
- `manipulator_extrude` — face extrusion → regenerate geometry via C# server
- `manipulator_fillet` — edge fillet → regenerate geometry
- `manipulator_dimension` — dimension edit → regenerate with new parameter

### 3.7 Verification

1. Visual test: All gizmos render correctly with correct colors
2. Interaction test: Drag axes move geometry
3. Snap test: Grid/angle snapping works
4. Measurement test: Distances match known geometry
5. Write `kaiju/tests/reports/upgrade_phase3_report.json`

**Acceptance Criteria:** SolidWorks-quality manipulators in the browser viewport. Translate, rotate, scale, measure, section all functional. Snap and constraint visualization working.

---

## PHASE 4 — SMART TOOLS & STANDARDS-BASED AUTO-SIZING
**Priority**: 🟡 HIGH
**Estimated Effort**: Medium

> Tools that automatically resize based on engineering standards — bolts, threads, bearings, fasteners, structural profiles conform to ISO/ANSI/DIN standards.

### 4.1 Standards Database

**New file**: `kaiju/ai_bridge/standards_db.py`

| Standard Library | Contents |
|---|---|
| **ISO Metric Threads** | M1-M100, pitch, minor/major diameter, thread depth |
| **ISO Metric Bolts** | Hex head dimensions, washer sizes, nut dimensions |
| **ISO Bearings** | Ball bearing ID/OD/width for 6000-6300 series |
| **ANSI B18.2** | US bolt/nut dimensions |
| **ISO 4014/4017** | Hex bolt full/partial thread |
| **DIN 912** | Socket head cap screws |
| **Steel Profiles** | I-beams (W-shapes), C-channels, L-angles, T-sections, hollow sections |
| **Pipe Standards** | NPS/DN pipe sizes, wall thickness schedules |
| **Sheet Metal** | Standard gauge thicknesses (10-30 gauge) |
| **O-Ring Standards** | AS568 sizes with groove dimensions |
| **Keyway Standards** | DIN 6885 key and keyway sizes |
| **Tolerance Fits** | ISO 286 hole/shaft tolerances (H7/g6, H7/p6, etc.) |

### 4.2 Smart Tool System

**New file**: `kaiju/ai_bridge/smart_tools.py`

```python
class SmartTool:
    """Base class for standards-aware parametric tools"""
    
    def auto_size(self, context: dict) -> dict:
        """Given context (hole diameter, load, material), return standard size"""
        
    def validate(self, params: dict) -> List[str]:
        """Check if parameters conform to standards, return warnings"""
        
    def suggest_alternatives(self, params: dict) -> List[dict]:
        """Suggest standard alternatives if custom size is non-standard"""

class SmartBoltTool(SmartTool):
    """Auto-sizes bolts based on application"""
    # Input: hole_diameter=10mm → Output: M10x1.5 hex bolt, 17mm head, washer, nut
    
class SmartBearingTool(SmartTool):
    """Auto-sizes bearings based on shaft diameter and load"""
    # Input: shaft_d=25mm, radial_load=5000N → Output: 6205-2RS bearing
    
class SmartBeamTool(SmartTool):
    """Auto-sizes structural profiles based on load and span"""
    # Input: span=3m, load=10kN → Output: W150x22 I-beam
    
class SmartThreadTool(SmartTool):
    """Auto-generates threads based on hole and engagement length"""
    
class SmartFastenerTool(SmartTool):
    """Complete fastener assembly: bolt + washer + nut, auto-positioned"""
    
class SmartPipeTool(SmartTool):
    """Auto-sizes pipes based on flow rate and pressure"""
    
class SmartSpringTool(SmartTool):
    """Auto-sizes compression/tension/torsion springs"""
```

### 4.3 Integration With Geometry Generation

**Modify**: `kaiju/ai_bridge/ai_orchestrator.py`

New handlers:
- `smart_tool_bolt` — Generate parametric bolt at click location
- `smart_tool_bearing` — Generate bearing from shaft context
- `smart_tool_beam` — Generate structural profile
- `smart_tool_thread` — Apply thread to cylindrical face
- `smart_tool_fastener` — Complete fastener assembly
- `smart_tool_auto_size` — AI analyzes context and suggests standard size
- `standards_lookup` — Query standards database directly

### 4.4 GUI — Smart Tool Palette

**New panel**: `kaiju/gui/src/panels/smart-tools-panel.js`

| Visual Element | Description |
|---|---|
| Category tabs | Fasteners, Bearings, Profiles, Pipes, Springs, Threads |
| Search/filter | Search by standard number or size |
| Size selector | Dropdown with standard sizes, auto-highlights recommended |
| 3D preview | Thumbnail preview of selected component |
| "Auto-Size" button | AI analyzes selected face/hole and recommends |
| Drag-to-place | Drag component from palette into viewport |
| Properties panel | Editable parameters that snap to standard values |
| Warnings | ⚠️ if user enters non-standard value |

### 4.5 Verification

1. Tests: `kaiju/tests/test_smart_tools.py`, `kaiju/tests/test_standards_db.py`
2. Bolt auto-sizing matches ISO 4014 tables
3. Bearing auto-sizing returns valid SKF-compatible sizes
4. GUI palette renders, drag-to-place works
5. Write `kaiju/tests/reports/upgrade_phase4_report.json`

**Acceptance Criteria:** Smart tools auto-size based on standards. At least 6 tool types functional. Standards database covers ISO metric fasteners, bearings, and structural profiles.

---

## PHASE 5 — DESIGN INTERROGATION
**Priority**: 🟡 HIGH
**Estimated Effort**: Medium

> Designs can be interrogated for fits, interferences, mass properties, and much more.

### 5.1 Interference Detection Engine

**New file**: `kaiju/ai_bridge/interference_checker.py`

```python
class InterferenceChecker:
    """Detect collisions and interferences between components"""
    
    def check_pair(self, comp_a_id: str, comp_b_id: str) -> InterferenceResult:
        """Check two components for interference"""
        # Returns: volume of interference, contact type (clearance/interference/touching)
        
    def check_all(self, assembly_id: str) -> List[InterferenceResult]:
        """Check all component pairs in assembly"""
        
    def check_motion_sweep(self, comp_id: str, motion_path: Path) -> List[InterferenceResult]:
        """Check if component sweeps through others during motion"""

class InterferenceResult:
    comp_a: str
    comp_b: str
    type: str  # "clearance", "interference", "touching", "contained"
    volume_mm3: float  # interference volume
    min_clearance_mm: float  # minimum clearance
    contact_points: List[Vector3]
    severity: str  # "ok", "warning", "critical"
```

### 5.2 Advanced Mass Properties

**Modify**: `kaiju/gui/src/panels/mass-properties.js` (7.8KB → ~15KB)

Upgrade the existing mass properties panel:

| Current | Upgraded |
|---|---|
| Volume, Mass | + Surface area, Center of gravity, Moments of inertia (Ixx, Iyy, Izz, Ixy, Ixz, Iyz) |
| Single material | Multi-material per component |
| No visualization | CG point displayed in viewport, principal axes arrows |
| Static display | Real-time update as design changes |

### 5.3 Fit Analysis

**New file**: `kaiju/ai_bridge/fit_analyzer.py`

| Fit Type | Analysis |
|---|---|
| **Clearance Fit** | H7/g6 — shaft slides freely in hole |
| **Transition Fit** | H7/k6 — may need light press |
| **Interference Fit** | H7/p6 — requires press fit, calculate assembly force |
| **Custom** | User specifies tolerance, system determines fit type |

Output: min/max clearance, assembly force required, temperature differential for thermal fit

### 5.4 Design Interrogation Commands (AI-Powered)

**Modify**: `kaiju/ai_bridge/ai_orchestrator.py`

Add natural language interrogation handlers:
- `interrogate_interference` — "Check for interferences in this assembly"
- `interrogate_mass` — "What is the total mass? Where is the center of gravity?"
- `interrogate_fits` — "What fit type is this shaft in this hole?"
- `interrogate_wall_thickness` — "Find all walls thinner than 1.5mm"
- `interrogate_draft_angle` — "Check if all faces have sufficient draft for injection molding"
- `interrogate_undercut` — "Find undercuts that prevent mold release"
- `interrogate_printability` — "Can this part be 3D printed without supports?"
- `interrogate_symmetry` — "Is this part symmetric about the XY plane?"
- `interrogate_compare` — "Compare this design to the previous version — what changed?"

### 5.5 GUI — Interrogation Panel

**New panel**: `kaiju/gui/src/panels/interrogation-panel.js`

| Visual Element | Description |
|---|---|
| Analysis type selector | Dropdown: Interference, Mass, Fits, Wall Thickness, Draft, Printability |
| Run button | Execute selected analysis |
| Results table | Sortable results with severity coloring |
| 3D Highlights | Clicking a result highlights the affected region in viewport |
| Report export | PDF/JSON report generation |
| History | Past interrogation results with comparison |

### 5.6 Viewport Overlays for Interrogation

**Modify**: `kaiju/gui/src/viewport/scene.js`

- Interference volumes rendered as transparent red regions
- Wall thickness heatmap (thin=red, thick=blue)
- Draft angle coloring (sufficient=green, insufficient=red)
- CG point and principal axes visualization
- Min clearance dimension lines

### 5.7 Verification

1. Tests: `kaiju/tests/test_interference.py`, `kaiju/tests/test_fit_analyzer.py`
2. Known interference geometry returns correct results
3. Mass properties match CalculiX calculations
4. GUI panel renders results with viewport highlighting
5. Write `kaiju/tests/reports/upgrade_phase5_report.json`

**Acceptance Criteria:** Interference detection finds collisions. Mass properties include moments of inertia. Fit analysis returns correct ISO tolerances. GUI highlights problem areas in 3D.

---

## PHASE 6 — AI-POWERED DESIGN TOOLS & SCHEDULING
**Priority**: 🔴 CRITICAL
**Estimated Effort**: Very Large

> AI automates repetitive tasks, schedules long-running design optimization jobs, and provides intelligent design assistance.

### 6.1 AI Design Assistant — Click-and-Command

**Concept**: Click on the blue selector circle → click on a location in the CAD → tell AI what to do.

**New file**: `kaiju/gui/src/viewport/ai-selector.js`

```javascript
class AISelector {
    // Blue circular selector that follows cursor
    // Click once: activate selector mode (cursor becomes blue circle)
    // Click on geometry: select reference point/face/edge
    // Click elsewhere: set target location
    // AI command bar appears: type instruction
    // Examples:
    //   "Add a rib between these two faces"
    //   "Make this section hollow with 2mm wall"
    //   "Mirror this feature about this plane"
    //   "Add fillets to all edges of this face"
    //   "Create a bolt pattern here with 6 M8 bolts"
}
```

**Modify**: `kaiju/gui/src/panels/ai-bar.js`
- Context-aware suggestions based on what's selected
- History of recent AI commands
- Favorites/bookmarks for frequently used commands
- Voice input button (ties into Caspian voice)

### 6.2 AI Repeating Task Automation

**New file**: `kaiju/ai_bridge/task_automator.py`

```python
class TaskAutomator:
    """Automate repetitive design tasks"""
    
    def record_macro(self) -> None:
        """Start recording user actions as a macro"""
        
    def play_macro(self, macro_id: str, target_ids: List[str]) -> None:
        """Replay macro on different geometry"""
        
    def detect_pattern(self, history: List[Action]) -> Optional[Macro]:
        """AI detects repetitive patterns and suggests automation"""
        
    def batch_apply(self, operation: str, targets: List[str]) -> List[Result]:
        """Apply same operation to multiple components"""
```

### 6.3 Design Scheduling System (Time-Based Optimization)

**Modify**: `kaiju/ai_bridge/scheduler.py` (21KB → ~40KB)

The user says: *"Build me a very efficient lightweight square that can withstand 500 pounds of pressure in 6 hours."*

The scheduler will:

```python
class DesignScheduler:
    """Schedule long-running AI design optimization jobs"""
    
    def schedule_optimization(self,
        prompt: str,              # "lightweight square withstanding 500 lbs"
        deadline_hours: float,    # 6.0
        target_metric: str,       # "minimize_mass"
        constraints: dict,        # {"max_stress": 500*6.895, "material": "aluminum"}
        iterations: int = 100,    # max design iterations
        improvement_threshold: float = 0.01  # stop if <1% improvement
    ) -> ScheduledJob:
        """
        Creates a job that:
        1. Generates initial design from prompt
        2. Runs FEA to check stress
        3. Uses topology optimization to remove material
        4. Checks if constraints met
        5. If not: modify geometry, re-run FEA
        6. Loop until deadline or convergence
        7. Returns best design found
        """
    
    def get_job_status(self, job_id: str) -> JobStatus:
        """Returns current iteration, best result, time remaining, convergence graph"""
    
    def cancel_job(self, job_id: str) -> None
    def pause_job(self, job_id: str) -> None
    def resume_job(self, job_id: str) -> None
```

### 6.4 Overnight Improvement Loop

**Modify**: `kaiju/ai_bridge/autonomous_design.py` (24KB → ~45KB)

```python
class OvernightOptimizer:
    """Run design permutations overnight"""
    
    def start_exploration(self,
        base_design_id: str,
        parameter_ranges: dict,    # {"wall_thickness": (0.5, 5.0), "lattice_type": ["gyroid", "diamond", "octet"]}
        objective: str,            # "minimize_mass" or "maximize_stiffness"
        constraints: dict,
        max_hours: float = 8.0,
        strategy: str = "bayesian"  # or "genetic", "random", "grid"
    ) -> ExplorationJob
    
    # Strategies:
    # "bayesian" — Bayesian optimization (smart exploration)
    # "genetic" — Genetic algorithm (population-based)
    # "random" — Random search (baseline)
    # "grid" — Grid search (exhaustive)
```

### 6.5 Wire Into Orchestrator

**Modify**: `kaiju/ai_bridge/ai_orchestrator.py`

New handlers:
- `ai_click_command` — AI selector click-and-command
- `task_record_macro` / `task_play_macro` — Macro system
- `schedule_optimization` — Schedule a design optimization job
- `schedule_status` — Check job progress
- `schedule_cancel` / `pause` / `resume`
- `overnight_explore` — Start overnight exploration
- `overnight_results` — Get exploration results

### 6.6 GUI — Scheduling Dashboard

**New panel**: `kaiju/gui/src/panels/scheduler-panel.js`

| Visual Element | Description |
|---|---|
| Active Jobs list | Running jobs with progress bars, ETAs |
| Convergence graph | Real-time chart showing objective vs. iteration |
| Best-so-far preview | 3D thumbnail of current best design |
| Parameter exploration heatmap | Which parameter combos have been tried |
| Timeline | Gantt-like view of scheduled jobs |
| Results gallery | Grid of all completed designs, sortable by metric |
| "Schedule New" button | Wizard for creating optimization jobs |

**Modify**: `kaiju/gui/src/panels/toolbar.js`
- Add "Schedule" button with active job count badge

### 6.7 Verification

1. Tests: `kaiju/tests/test_task_automator.py`, `kaiju/tests/test_design_scheduler.py`
2. Scheduler creates a job, iterates, improves design
3. Overnight optimizer runs at least 10 iterations in test mode
4. GUI shows real-time convergence graph
5. Write `kaiju/tests/reports/upgrade_phase6_report.json`

**Acceptance Criteria:** Users can schedule "design this in X hours" jobs. AI click-and-command works in viewport. Overnight optimization explores parameter space and returns improved designs.

---

## PHASE 7 — SELF-IMPROVEMENT ENGINE & FULL PRODUCT BUILDS
**Priority**: 🔴 CRITICAL
**Estimated Effort**: Very Large

> Kaiju learns from every design run, improves its predictions, and can build full complete products from natural language.

### 7.1 Self-Improvement Engine

**New file**: `kaiju/ai_bridge/self_improvement.py`

```python
class SelfImprovementEngine:
    """Kaiju learns from every design run to get better over time"""
    
    def __init__(self, context_graph: ContextGraph):
        self.graph = context_graph
        self.performance_model = PerformancePredictor()
        self.design_patterns = PatternLibrary()
    
    def learn_from_result(self, design_id: str, sim_result: dict) -> None:
        """After every simulation, extract learnings"""
        # Extract: what parameters led to success/failure
        # Update internal models
        # Add patterns to library
    
    def predict_performance(self, design_params: dict) -> dict:
        """Predict FEA/CFD results WITHOUT running simulation"""
        # Uses learned patterns from past runs
        # Returns: predicted stress, displacement, weight, confidence
    
    def suggest_improvements(self, design_id: str) -> List[Suggestion]:
        """AI suggests specific improvements based on past learnings"""
        # "Based on 47 similar brackets, increasing wall thickness from 1.2mm to 1.8mm
        #  reduces max stress by ~35% with only 12% mass increase"
    
    def get_confidence_score(self, prediction: dict) -> float:
        """How confident is Kaiju in this prediction? (0.0-1.0)"""
    
    def retrain(self, force: bool = False) -> None:
        """Retrain internal models from accumulated data"""
```

### 7.2 Performance Predictor (ML-Lite)

**Modify**: `kaiju/ai_bridge/performance_predictor.py` (6.9KB → ~20KB)

- Store feature vectors from past designs (geometry params + sim results)
- k-NN based prediction for similar designs
- Linear regression for parameter sensitivity
- Confidence intervals on predictions
- "This design will likely fail at X stress" warnings BEFORE running FEA

### 7.3 Design Pattern Library

**New file**: `kaiju/ai_bridge/pattern_library.py`

```python
class DesignPattern:
    """A reusable design pattern learned from past successes"""
    name: str              # "Gyroid infill for thermal management"
    category: str          # "thermal", "structural", "lightweight"
    applicable_when: dict  # conditions when this pattern applies
    parameters: dict       # recommended parameter ranges
    success_rate: float    # how often this pattern led to passing designs
    examples: List[str]    # design IDs that used this pattern

class PatternLibrary:
    patterns: List[DesignPattern]
    
    def find_applicable(self, design_context: dict) -> List[DesignPattern]:
        """Find patterns that apply to the current design context"""
    
    def auto_extract(self, design_id: str, result: dict) -> Optional[DesignPattern]:
        """Automatically extract a new pattern from a successful design"""
```

### 7.4 Full Product Builder

**New file**: `kaiju/ai_bridge/product_builder.py`

The user says: *"Build me a complete drone frame with motor mounts, landing gear, and battery compartment."*

```python
class ProductBuilder:
    """Build complete multi-component products from natural language"""
    
    def plan_product(self, prompt: str) -> ProductPlan:
        """
        AI decomposes natural language into component list:
        1. Main frame body
        2. 4x motor mounts (parametric, auto-sized for motor diameter)
        3. Landing gear legs (structural analysis for landing load)
        4. Battery compartment (volumetric fit for specified battery)
        5. Top plate with antenna mount
        """
    
    def build_component(self, comp_spec: ComponentSpec) -> str:
        """Generate geometry for one component"""
    
    def assemble(self, plan: ProductPlan) -> Assembly:
        """Position all components, add constraints, check interferences"""
    
    def validate(self, assembly: Assembly) -> ValidationReport:
        """Run all checks: interference, mass properties, structural"""
    
    def iterate(self, assembly: Assembly, feedback: str) -> Assembly:
        """User feedback → AI modifies and re-validates"""

class ProductPlan:
    name: str
    components: List[ComponentSpec]
    assembly_order: List[str]  # order to assemble
    constraints: List[ConstraintSpec]
    estimated_time_minutes: float
    
class ComponentSpec:
    name: str
    description: str
    geometry_prompt: str  # AI prompt for geometry generation
    material: str
    constraints: dict  # size, weight, strength requirements
    dependencies: List[str]  # components this depends on
```

### 7.5 Wire Into Orchestrator

**Modify**: `kaiju/ai_bridge/ai_orchestrator.py`

New handlers:
- `self_improve_learn` — Force learning from recent results
- `self_improve_predict` — Get AI prediction without running simulation
- `self_improve_suggest` — Get improvement suggestions
- `self_improve_confidence` — Get prediction confidence
- `product_plan` — Generate product plan from prompt
- `product_build` — Execute product build
- `product_validate` — Run all validations
- `product_iterate` — Iterate based on feedback
- `pattern_find` — Find applicable design patterns
- `pattern_list` — List all patterns in library

### 7.6 GUI Updates

**New panel**: `kaiju/gui/src/panels/self-improvement-panel.js`
- Prediction accuracy graph over time
- Pattern library browser
- Confidence score display for current design
- "What-if" slider: change a parameter, see predicted outcome instantly

**New panel**: `kaiju/gui/src/panels/product-builder-panel.js`
- Natural language input for product description
- Component list with status indicators (planned/building/built/validated)
- Assembly visualization with progress
- Validation report with pass/fail indicators
- "Iterate" chat interface for refinement

**New service**: `kaiju/gui/src/services/self-improvement-client.js`
**New service**: `kaiju/gui/src/services/product-builder-client.js`

### 7.7 Verification

1. Tests: `kaiju/tests/test_self_improvement.py`, `kaiju/tests/test_product_builder.py`
2. Self-improvement: After 10 design runs, prediction accuracy improves
3. Product builder: "Build a bracket with 4 mounting holes" → generates complete assembly
4. Write `kaiju/tests/reports/upgrade_phase7_report.json`

**Acceptance Criteria:** Self-improvement engine learns from every simulation. Performance predictions available before running solvers. Full products can be built from natural language prompts.

---

## PHASE 8 — GUI VISUAL OVERHAUL & POLISH
**Priority**: 🔴 CRITICAL
**Estimated Effort**: Very Large

> Make Kaiju look and feel like a world-class $10,000/seat engineering platform.

### 8.1 Design System Overhaul

**Modify**: `kaiju/gui/index.css`

| Aspect | Current | Upgraded |
|---|---|---|
| **Color Palette** | Basic dark theme | Premium dark theme with accent gradients (deep navy #0A0E27, electric blue #4A9EFF, warm amber #FFB347) |
| **Typography** | System fonts | Inter (UI) + JetBrains Mono (code/values) from Google Fonts |
| **Borders** | Solid 1px | Subtle gradient borders with glassmorphism |
| **Shadows** | Basic box-shadow | Multi-layer depth shadows with colored glow |
| **Panels** | Flat backgrounds | Glassmorphism with backdrop-filter: blur(20px) |
| **Scrollbars** | Default | Custom thin scrollbars with accent color |
| **Buttons** | Flat | Gradient buttons with hover glow + micro-animation |
| **Inputs** | Basic | Floating labels, focus glow, validation states |
| **Icons** | Mixed | Unified icon set (Lucide or Phosphor) |
| **Spacing** | Inconsistent | 4px grid system |
| **Animations** | None/jerky | Smooth 200ms ease-out transitions everywhere |

### 8.2 Viewport Chrome

**Modify**: `kaiju/gui/src/viewport/scene.js`

| Feature | Description |
|---|---|
| **Grid Floor** | Infinite perspective grid with fade-to-distance |
| **Environment HDR** | Studio lighting HDRI for realistic reflections |
| **Material Preview** | PBR materials (brushed metal, anodized aluminum, carbon fiber) |
| **Edge Display** | Optional edge lines on geometry (black wireframe over shaded) |
| **Background** | Gradient or HDRI environment (user selectable) |
| **Ambient Occlusion** | SSAO post-processing for depth |
| **Anti-aliasing** | MSAA or FXAA |
| **Navigation Cube** | 3D orientation cube in corner (click face to snap view) |

### 8.3 Panel Animations & Micro-Interactions

**Apply to ALL 27+ panels:**

| Interaction | Animation |
|---|---|
| Panel open | Slide in from side with 200ms ease-out + fade |
| Panel close | Slide out + fade |
| Tab switch | Cross-fade with slight vertical shift |
| Button hover | Scale(1.02) + glow + color shift |
| Button click | Scale(0.98) + ripple effect |
| Loading states | Skeleton screens with shimmer animation |
| Success | Green checkmark with confetti particles |
| Error | Red shake animation + error glow |
| Drag | Shadow elevation increase + slight opacity |
| Tooltip | Fade in with slight upward shift, 150ms delay |
| Progress bars | Gradient animation + percentage counter |
| Charts | Animated draw-on with easing |
| Toggle | Smooth slide with color transition |
| Notifications | Slide in from top-right, auto-dismiss with progress bar |

### 8.4 Redesign Core Panels

#### AI Command Bar (`ai-bar.js`)
- Full-width translucent bar at bottom
- Typewriter effect for AI responses
- Syntax highlighting for engineering values
- Inline 3D thumbnail previews for geometry references
- Voice input waveform animation
- Suggested commands as chips

#### Toolbar (`toolbar.js`)
- Vertical icon bar on left side (like Figma/Blender)
- Icon tooltips with keyboard shortcuts
- Active tool highlight with colored underline
- Collapsible sections with smooth accordion

#### Model Tree (`model-tree.js`)
- Indented tree with expand/collapse animation
- Component icons based on type (body, face, edge, assembly)
- LOD indicator dots (green=full, yellow=medium, gray=unloaded)
- Drag handle with reorder ghost preview
- Search/filter with highlight matching

#### Properties Panel (`properties.js`)
- Tabbed sections: Geometry, Material, Simulation, Manufacturing
- Editable fields with inline validation
- Color swatches for material visualization
- Mini charts for historical values

### 8.5 Dashboard Redesign

**Modify**: `kaiju/gui/src/pages/dashboard.js`

| Section | Visual |
|---|---|
| **Hero Stats** | 4 big metric cards with gradient backgrounds: Designs Created, Simulations Run, Time Saved, Success Rate |
| **Recent Designs** | Horizontal scroll carousel with 3D thumbnails |
| **Active Jobs** | Live-updating cards with progress rings |
| **Context Graph Mini** | Small force-directed graph preview |
| **Quick Actions** | Large icon buttons: New Design, Open Recent, Run Simulation, Schedule Job |
| **System Health** | Server status indicators with uptime |

### 8.6 Settings Page Redesign

**Modify**: `kaiju/gui/src/pages/settings.js`

- Sidebar navigation with icons and categories
- Search settings functionality
- Reset-to-default buttons per section
- Preview pane for visual settings
- Import/export settings as JSON

### 8.7 Splash Screen / Loading

**New file**: `kaiju/gui/src/pages/splash.js`

- Kaiju logo animation (SVG morph or particle assembly)
- Loading progress bar with status text
- "Connecting to Geometry Server... ✓"
- "Starting AI Orchestrator... ✓"  
- "Loading Context Graph... ✓"
- Smooth transition to main app

### 8.8 Keyboard Shortcuts Overlay

**New file**: `kaiju/gui/src/panels/shortcuts-panel.js`

- Press `?` to show all keyboard shortcuts
- Grouped by category: Navigation, Selection, Tools, Panels, View
- Searchable
- Printable cheat sheet

### 8.9 Verification

1. Visual review of every panel and page
2. Animation smoothness check (no jank)
3. Responsive layout check (resize browser)
4. Dark mode consistency check
5. `npm run build` — Must compile
6. Lighthouse performance audit
7. Write `kaiju/tests/reports/upgrade_phase8_report.json`

**Acceptance Criteria:** Kaiju looks and feels like a premium $10K/seat engineering platform. Glassmorphism, micro-animations, consistent design system, professional typography, polished viewport.

---

## PHASE 9 — REFERENCE CEM INTEGRATION 
> **STOP.** Integrate the reference CEM projects (CEM-master, HelixHeatX, LatticeLibrary, QuasiCrystals, RoverWheel) as native Kaiju capabilities.

### 9.1 CEM-Master Integration
- Port physics algorithms (FluidDynamics, GasDynamics, Thermal, FractalMath, Mechanics)
- Port propulsion engine components (Combustor, Compressor, Turbine, Exhaust Nozzle)
- Create `kaiju/cem/propulsion.py` as a new CEM module
- GUI: Propulsion design panel with cross-section visualizer

### 9.2 HelixHeatX Integration
- Port heat exchanger generation as a Kaiju CEM template
- Create `kaiju/cem/advanced_heat_exchanger.py`
- GUI: Helix heat exchanger wizard with parameter sliders

### 9.3 LatticeLibrary Full Integration
- Port conformal lattice arrays beyond current implementation
- Add ICellArray, ILatticeType, IBeamThickness as first-class concepts in CommandDispatcher
- GUI: Advanced lattice editor with cell array visualizer

### 9.4 QuasiCrystals Integration
- Port Penrose tiling and quasicrystal generation
- Create `kaiju/cem/metamaterial.py`
- GUI: Metamaterial pattern designer

### 9.5 RoverWheel Integration
- Port parametric wheel generation (tread patterns, layers, elements)
- Create `kaiju/cem/wheel_design.py`
- GUI: Wheel designer with tread pattern selector

---

## PHASE 10 — ADVANCED CAPABILITIES (🚫 DO NOT IMPLEMENT)

### 10.1 Holographic WebXR & Spatial Computing
WebXR for Apple Vision Pro / Meta Quest with real-time 3D CFD manipulation. Hand tracking for direct geometry manipulation in AR/VR.

### 10.2 Digital Twin IoT Telemetry Sync
Live sensor data from physical hardware (vibration, temperature, strain gauges) streaming into viewport via WebSockets. Real-time stress overlay on the 3D model. Anomaly detection triggers automatic redesign.

### 10.3 Real-Time Video to Fixed CAD
Webcam 3D reconstruction of broken parts using multi-view stereo + NeRF. AI analyzes failure mode (fatigue, overload, corrosion) and autonomously generates reinforced replacement.

### 10.4 Automated Factory & CNC 5-Axis Toolpathing
Full 5-axis CNC simulation with collision detection, tool wear prediction, and cost/carbon quoting. Integration with Haas, Fanuc, and Siemens CNC post-processors.

### 10.5 Medical & Bio-Mechanical Engineering (Osseointegration)
CT/MRI DICOM import, custom implant generation with variable-porosity TPMS lattices. FDA 510(k) compliance checking. Patient-specific surgical guides.

---

## PHASE 11 — FRONTIER SCIENCE (🚫 DO NOT IMPLEMENT)

### 11.1 Acoustic & Electromagnetic Metamaterials
FDTD electromagnetic solvers for RF metamaterials, acoustic FEM for noise cancellation baffles, phononic crystal design for vibration isolation.

### 11.2 Programmable Matter (4D Printing)
Shape-memory alloy simulation, self-folding origami structures, temporal shape morphing under thermal/electrical stimuli.

### 11.3 Automated Patent & Compliance Auditing
NLP patent prior-art search, ISO/ASTM/FAA regulatory compliance verification, automated design-rule checking against industry standards.

### 11.4 Material Science AI (Custom Alloy Generation)
Deep learning material property prediction, alloy composition optimization, multi-objective material selection under competing constraints.

---

## PHASE 12 — ULTIMATE VISION (🚫 DO NOT IMPLEMENT)

### 12.1 Kinematic Assembly AI (Full Multi-Body Dynamics)
Planetary gear design, bearing selection, friction modeling, rigid-body physics with Bullet/PhysX, fatigue life prediction under cyclic loads.

### 12.2 Autonomous Multi-Agent Engineering
Multiple Kaiju instances collaborating: one designs the airframe, another designs the propulsion, a third runs interference checks. Agent-to-agent negotiation on interface specifications.

### 12.3 Cloud-Scale Distributed Simulation
Distribute FEA/CFD across GPU clusters. 100M+ element meshes. Real-time DOE (Design of Experiments) with 1000s of parallel simulations.

### 12.4 Generative Manufacturing Process Planning
AI plans the entire manufacturing process: casting → machining → heat treatment → surface finish → inspection → assembly. Full process FMEA.

---

## Summary — What the AI Must Do (Phases 1–9)

| Phase | Name | Effort | New Files | Modified Files | New GUI Panels | Tests |
|---|---|---|---|---|---|---|
| Phase 1 | Context Graph | Large | 2 (context_graph_store.py, graph_query.py) | knowledge_graph.py, ai_orchestrator.py | 1 (context-graph-panel.js) | 1 |
| Phase 2 | Selective Loading | Large | 3 (assembly_manager.py, selective_loader.py, bom-panel.js) | model-tree.js, scene.js, kinematics_bridge.py, ai_orchestrator.py | 1 (bom-panel.js) | 2 |
| Phase 3 | Manipulators | Medium-Large | 2 (manipulators.js, measurement.js) | gizmo.js, selection.js, toolbar.js, app.js | 0 | 1 |
| Phase 4 | Smart Tools | Medium | 2 (standards_db.py, smart_tools.py) | ai_orchestrator.py | 1 (smart-tools-panel.js) | 2 |
| Phase 5 | Design Interrogation | Medium | 2 (interference_checker.py, fit_analyzer.py) | mass-properties.js, scene.js, ai_orchestrator.py | 1 (interrogation-panel.js) | 2 |
| Phase 6 | AI Design & Scheduling | Very Large | 3 (ai-selector.js, task_automator.py, scheduler-panel.js) | scheduler.py, autonomous_design.py, ai-bar.js, ai_orchestrator.py | 1 (scheduler-panel.js) | 2 |
| Phase 7 | Self-Improvement & Products | Very Large | 4 (self_improvement.py, pattern_library.py, product_builder.py, product-builder-panel.js) | performance_predictor.py, ai_orchestrator.py | 2 (self-improvement-panel.js, product-builder-panel.js) | 2 |
| Phase 8 | GUI Visual Overhaul | Very Large | 2 (splash.js, shortcuts-panel.js) | index.css, ALL panels (27+), ALL pages (6), scene.js, toolbar.js, dashboard.js, settings.js | 2 (splash.js, shortcuts-panel.js) | 1 |

### Totals

| Metric | Count |
|---|---|
| **Total new Python files** | 10 |
| **Total new JS files** | 11 |
| **Total modified Python files** | ~12 |
| **Total modified JS files** | ~40+ |
| **Total new GUI panels** | 9 |
| **Total test scripts** | 13 |
| **Estimated total LOC added** | ~15,000-20,000 |

---

## Execution Rules for the AI Agent

> [!IMPORTANT]
> 1. **Execute Phases 1-8 in order.** Each phase builds on the previous.
> 2. **Do NOT skip phases.** Each phase must be fully completed and verified before moving to the next.
> 3. **Do NOT implement Phases 9-12.** They are future-only.
> 4. **Cross-check after every phase.** Run `python -m py_compile` on all modified `.py` files. Run `npm run build` for GUI changes. Run `dotnet build` for C# changes.
> 5. **Write test reports** for every phase: `kaiju/tests/reports/upgrade_phaseN_report.json`
> 6. **Move all test files** created during this upgrade into `kaiju/tests/`
> 7. **Update `kaiju/tests/run_all.py`** to include all new tests
> 8. **All existing tests must still pass** after each phase
> 9. **Preserve all existing functionality** — this is purely additive
> 10. **Document all new WebSocket handlers** in `kaiju/docs/api_reference.md`

> [!CAUTION]
> Phases 9-12 are **extremely ambitious** and involve integrating external simulation frameworks, hardware connectivity, and research-level AI. They are recorded here as the long-term vision for Kaiju but must **NOT** be attempted without explicit discussion and approval.
