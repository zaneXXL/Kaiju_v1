# 🦖 KAIJU — THE GREAT RECONSTRUCTION
## Master Phase Plan v3.0 — The Noyron Upgrade
### *"The World's First AI-Fronted Deterministic Computational Engineering Platform"*

> **Author:** Antigravity AI  
> **Project Creator:** ZaneOmotoye | Mantiz  
> **Contact:** zaneomotoye1@gmail.com | +234 7036732988  
> **Date:** 2026-05-28  
> **Status:** 🔴 PLANNED — Awaiting Execution

---

## 🎯 RECONSTRUCTION OBJECTIVE

Transform Kaiju from its current state (AI-assisted parametric CAD tool with direct function calling) into the world's most advanced **AI-Fronted Deterministic Computational Engineering Model (CEM)**, matching and surpassing LEAP71's Noyron architecture.

### The Core Transformation:
```
BEFORE (Current):
  User Input → Caspian AI (LLM) → Guesses Parameters → C# Geometry Function Call → Shape

AFTER (Target):
  User Natural Language → Caspian AI (Router/Intent Extractor) → Physics Specification Object
       → Deterministic Rule Engine → Implicit Voxel Builder → Autonomous Solver Loop
       (FEA + CFD + Topology Optimizer) → Verified, Optimal Shape → Real-Time Visual Output
```

---

## 📁 FOLDER STRUCTURE — BEFORE & AFTER

### Current Problems
- `HelixHeatX-main/`, `LatticeLibrary-main/`, `QuasiCrystals-main/`, `RoverWheel-main/` — scattered LEAP71 upstream reference libraries in root
- `CEM-master/` — duplicate/reference code, not integrated
- `archive/` — contains `phase7_artifacts/` through `phase9h_artifacts/` — old development debris
- `tests/` — 46 test files named `phase2_crosscheck.py` through `phase9h_crosscheck.py` — unintuitive naming
- `gui/` — contains `phase6_complete_smoke.png`, `phase6_visibility_probe.png` in root — wrong location
- `gui/src/styles/` — CSS files named `07-v2-phase-panels.css`, `09-phase8-polish.css` — phase-number naming bleeds into production code
- `gui/src/panels/phase5-panel-kit.js` — phase naming in production file
- `Server/Phase7/` subdirectory — architectural phase baked into folder name
- `ai_bridge/knowledge_graph_history.json` — large 200KB file in wrong location, should be in data store
- `autonomous_outputs/`, `cem_outputs/`, `scheduler_runs/`, `simulation_work/` — outputs scattered at root level

### Target Clean Structure
```
kaiju/
├── core/                          ← C# Geometry Engine (was: Server/ + Voxel/)
│   ├── engine/                    ← GeometryServer, GeometryStore, CommandDispatcher
│   ├── solvers/                   ← AdvancedLatticeFactory, SdfModeling, TpmsLibrary
│   └── kernel/                    ← All PicoGK_*.cs files
├── cem_library/                   ← Kaiju's own CEM modules (was: cem/)
│   ├── heat_exchangers/
│   ├── structural/
│   ├── propulsion/
│   ├── lattices/
│   └── metamaterials/
├── reference_libraries/           ← LEAP71 upstream libraries (was: scattered at root)
│   ├── HelixHeatX/                ← was: HelixHeatX-main/
│   ├── LatticeLibrary/            ← was: LatticeLibrary-main/
│   ├── QuasiCrystals/             ← was: QuasiCrystals-main/
│   ├── RoverWheel/                ← was: RoverWheel-main/
│   ├── GeoShape/                  ← unchanged
│   └── CEM-reference/             ← was: CEM-master/
├── caspian/                       ← Unchanged (AI orchestration brain)
├── ai_bridge/                     ← AI↔Geometry bridge
├── simulation/                    ← FEA/CFD solver bridges
├── manufacturing/                 ← Toolpath, CAM
├── gui/                           ← Frontend (Vite/JS)
├── plugins/                       ← Plugin system
├── data/                          ← All data stores (was: scattered JSON files, knowledge_graph_history)
│   ├── knowledge/
│   ├── patterns/
│   └── standards/
├── outputs/                       ← All runtime outputs (was: autonomous_outputs, cem_outputs, etc.)
│   ├── generated_geometry/
│   ├── simulation_results/
│   ├── scheduler_runs/
│   └── exports/
├── tests/                         ← All tests, renamed logically
├── docs/                          ← Documentation
├── _delete_bin/                   ← Files staged for deletion (redundant, old debris)
└── assets/                        ← Logos, branding
```

---

## 🗑️ FILES TO MOVE TO _DELETE_BIN (Staged for Recycle)

| File/Folder | Reason |
|---|---|
| `archive/phase7_artifacts/` through `phase9h_artifacts/` | Old development artifacts, not needed in production |
| `gui/phase6_complete_smoke.png` | Development probe image in wrong location |
| `gui/phase6_visibility_probe.png` | Development probe image in wrong location |
| `tests/phase2_crosscheck.py` through `phase9h_crosscheck.py` | Phase-number named test files (replaced with semantic names) |
| `ai_bridge/knowledge_graph_history.json` | 200KB history file — move to `data/knowledge/` |
| `ai_bridge/assemblies.json` | Move to `data/` |
| `ai_bridge/pattern_library.json` | Move to `data/patterns/` |
| `ai_bridge/generated/` | Move to `outputs/generated_geometry/` |
| `CEM-master/` | Reference code — move to `reference_libraries/CEM-reference/` |
| `ai_orchestrator.stderr.20260524_174815.log` | Stale development log |
| `ai_orchestrator.stdout.20260524_174815.log` | Stale development log |
| `geometry_server.stderr.log` | Stale dev log |

---

# ═══════════════════════════════════════════════════════════
# PHASE 1 — FOLDER RESTRUCTURING & CODEBASE CLEANUP
# ═══════════════════════════════════════════════════════════

**Goal:** Clean the entire workspace. Move files to logical positions. Stage redundant files for deletion. Update all imports and references throughout the codebase.

## Phase 1A — Directory Restructuring

**1. Create new directory skeleton:**
```powershell
mkdir core/engine, core/solvers, core/kernel
mkdir reference_libraries/HelixHeatX, reference_libraries/LatticeLibrary
mkdir reference_libraries/QuasiCrystals, reference_libraries/RoverWheel
mkdir reference_libraries/GeoShape, reference_libraries/CEM-reference
mkdir data/knowledge, data/patterns, data/standards
mkdir outputs/generated_geometry, outputs/simulation_results
mkdir outputs/scheduler_runs, outputs/exports
mkdir _delete_bin/old_archives, _delete_bin/old_logs, _delete_bin/probe_images
mkdir assets
```

**2. Move reference libraries:**
```powershell
Move-Item HelixHeatX-main/* reference_libraries/HelixHeatX/
Move-Item LatticeLibrary-main/* reference_libraries/LatticeLibrary/
Move-Item QuasiCrystals-main/* reference_libraries/QuasiCrystals/
Move-Item RoverWheel-main/* reference_libraries/RoverWheel/
Move-Item GeoShape/* reference_libraries/GeoShape/
Move-Item CEM-master/* reference_libraries/CEM-reference/
```

**3. Move core C# files:**
```powershell
Move-Item Server/* core/engine/
Move-Item Voxel/* core/kernel/
```

**4. Move data and output files:**
```powershell
Move-Item ai_bridge/knowledge_graph_history.json data/knowledge/
Move-Item ai_bridge/pattern_library.json data/patterns/
Move-Item ai_bridge/assemblies.json data/
Move-Item autonomous_outputs/* outputs/generated_geometry/
Move-Item cem_outputs/* outputs/generated_geometry/
Move-Item scheduler_runs/* outputs/scheduler_runs/
Move-Item simulation_work/* outputs/simulation_results/
```

**5. Stage deletion files:**
```powershell
Move-Item archive/ _delete_bin/old_archives/
Move-Item *.log _delete_bin/old_logs/
Move-Item gui/phase6_*.png _delete_bin/probe_images/
Move-Item Kaiju-logo.png assets/
```

**6. Delete to recycle bin:**
All files in `_delete_bin/` are moved to the Windows Recycle Bin via PowerShell `Shell.Application` COM object.

## Phase 1B — Import & Reference Update

All Python `import`, C# `using`, and JavaScript `import` statements must be updated to reflect the new paths:

**C# `Kaiju.csproj`:**
- Update all `<Compile Include="...">` paths from `Server/`, `Voxel/` → `core/engine/`, `core/kernel/`

**Python `ai_bridge/`:**
- Update all `from simulation import ...` paths
- Update all data file paths from hardcoded relative `ai_bridge/pattern_library.json` → `data/patterns/pattern_library.json`

**JavaScript `gui/src/`:**
- Search/replace all phase-number naming in CSS class names: `phase5`, `phase6`, `phase7`, `phase8`, `phase9` → semantic names

## Phase 1C — CSS & JS Phase-Naming Cleanup

**Rename CSS files (semantic naming):**
| Old Name | New Name |
|---|---|
| `07-v2-phase-panels.css` | `07-panel-components.css` |
| `08-final-overrides.css` | `08-overrides.css` |
| `09-phase8-polish.css` | `09-workspace-polish.css` |
| `10-reference-cem.css` | `10-cem-reference-panel.css` |

**Rename panel files:**
| Old Name | New Name |
|---|---|
| `phase5-panel-kit.js` | `panel-kit.js` |
| `reference-cem-panel.js` | `cem-reference-panel.js` |

**Rename test files (semantic naming):**
| Old Name | New Name |
|---|---|
| `phase2_crosscheck.py` | `test_geometry_server.py` |
| `phase3_crosscheck.py` | `test_solver_integration.py` |
| `phase4_crosscheck.py` | `test_field_engine.py` |
| `phase5_crosscheck.py` | `test_ai_bridge.py` |
| `phase6_crosscheck.py` | `test_gui_backend.py` |
| `phase7_crosscheck.py` | `test_advanced_geometry.py` |
| `phase8_crosscheck.py` | `test_node_graph.py` |
| `phase9_reference_cem_crosscheck.py` | `test_cem_reference.py` |
| `phase9a` → `phase9h` | `test_deterministic_engine_a` → `test_deterministic_engine_h` |

**Server/Phase7/ → core/solvers/advanced/:**
All C# files in `Server/Phase7/` (`AdvancedLatticeFactory.cs`, `SdfModeling.cs`, `TpmsLibrary.cs`) move to `core/solvers/advanced/`.

---

# ═══════════════════════════════════════════════════════════
# PHASE 2 — THE DETERMINISTIC ENGINE (NOYRON UPGRADE)
# ═══════════════════════════════════════════════════════════

**Goal:** Rebuild Kaiju's geometry creation pipeline from AI-guesses-parameters to deterministic physics-specification objects with an autonomous solver feedback loop, exactly as Noyron operates but with AI natural language as the input interface.

## Phase 2A — Physics Specification Object System

Create a **Specification Object** layer in C# that sits between Caspian AI output and the PicoGK geometry primitives. Every geometry request must first be validated against physical constraints before any voxel is created.

**New file: `core/engine/SpecificationObjects/`**

```csharp
// HeatExchangerSpec.cs
public class HeatExchangerSpec : IGeometrySpec
{
    // Physical inputs (what the user wants)
    public float FluidInletTempK { get; set; }
    public float FluidOutletTempK { get; set; }
    public float FluidFlowRateLitreSec { get; set; }
    public string FluidType { get; set; }        // "water", "oil", "air", "CO2"
    public float MaxPressureDropPa { get; set; }
    public string Material { get; set; }

    // Derived design constraints (calculated by the Rule Engine)
    public float MinWallThicknessMM { get; }     // = f(Material.YieldStrength, MaxPressureDropPa)
    public float MinChannelDiameterMM { get; }   // = f(FlowRate, ViscosityAtTemp)
    public float RequiredSurfaceAreaCM2 { get; } // = f(HeatTransferCoefficient, ΔT, Power)

    // Validate() throws if spec is physically impossible
    public ValidationResult Validate();
}

// StructuralSpec.cs
public class StructuralSpec : IGeometrySpec
{
    public float MaxLoadN { get; set; }
    public float SafetyFactor { get; set; }      // Minimum 1.5 for aerospace
    public string Material { get; set; }
    public float MaxDisplacementMM { get; set; }
    public float TargetMassFraction { get; set; }// Topology target (e.g., 0.35 = 35% of solid)
    public Vector3 LoadDirection { get; set; }
    public float[] BoundaryFixtures { get; set; }
    public ValidationResult Validate();
}

// PropulsionSpec.cs, AcousticSpec.cs, ThermalSpec.cs ...
```

**Supported Specification Types (Phase 2A):**
1. `HeatExchangerSpec` — Thermal engineering (channels, gyroids, TPMS infills)
2. `StructuralSpec` — Brackets, mounts, frames (topology optimization, lattice fill)
3. `PropulsionSpec` — Nozzles, impellers, manifolds
4. `AerodynamicSpec` — Airfoil surfaces, fairings, ducts
5. `LatticeSpec` — Standalone lattice/TPMS geometry with density/cell constraints
6. `MedicalImplantSpec` — Bone-mimicking TPMS porosity for biocompatibility
7. `AcousticSpec` — Baffles, mufflers, sound-absorbing geometries

## Phase 2B — Rule Engine

Create a deterministic **Rule Engine** that validates and derives all geometric parameters from the specification object. No AI can override these rules.

**New file: `core/engine/RuleEngine/KaijuRuleEngine.cs`:**

```csharp
public class KaijuRuleEngine
{
    // Rule 1: Material safety margin enforcement
    // Wall thickness must never be < yield-stress-based minimum
    private float EnforceMinWallThickness(string material, float pressurePa)
    {
        var mat = MaterialDatabase.Get(material);
        return (pressurePa * SafetyFactor) / mat.YieldStrengthPa * 1000f; // in mm
    }

    // Rule 2: Heat transfer adequacy
    // Channel surface area must meet heat duty Q = U * A * LMTD
    private float DeriveRequiredSurfaceAreaCM2(HeatExchangerSpec spec)
    {
        float Q = spec.FluidFlowRateLitreSec * spec.FluidDensity * spec.FluidCp * (spec.FluidOutletTempK - spec.FluidInletTempK);
        float LMTD = CalculateLMTD(spec);
        float U = MaterialDatabase.GetHeatTransferCoeff(spec.Material, spec.FluidType);
        return (Q / (U * LMTD)) * 10000f; // m² to cm²
    }

    // Rule 3: Manufacturing printability (LPBF/SLM constraints)
    private bool ValidateOverhang(float wallAngleDeg) => wallAngleDeg >= 45f;
    private bool ValidateMinFeatureSize(float featureMM) => featureMM >= 0.3f;

    // Rule 4: Topology optimization mass target validity
    private float ClampVolumeFraction(float requested) => Math.Clamp(requested, 0.15f, 0.85f);
}
```

**Material Database (new file `data/standards/MaterialDatabase.json`):**
- 40+ engineering materials with: Density, Young's Modulus, Yield Strength, Thermal Conductivity, Max Temp, Print Method compatibility
- Materials: AlSi10Mg, Ti6Al4V, Inconel 718, GRCop-42, SS316L, Carbon PEEK, PETG, ABS, etc.

## Phase 2C — The Autonomous Solver Feedback Loop

This is the Noyron-equivalent closed loop. Once a candidate geometry is produced, Kaiju runs physics validation automatically and morphs the geometry if it fails.

**New file: `ai_bridge/deterministic_loop.py`:**

```python
class DeterministicDesignLoop:
    """
    Implements the Noyron-style autonomous closed-loop:
    Generate → Mesh → Solve → Analyze → Correct → Repeat until converged
    """
    
    def run(self, spec: IGeometrySpec, max_iterations: int = 15):
        iteration = 0
        candidate_shape_id = None
        
        while iteration < max_iterations:
            # 1. Generate candidate geometry from spec
            if iteration == 0:
                candidate_shape_id = self.geometry_client.generate_from_spec(spec)
            else:
                candidate_shape_id = self.geometry_client.apply_corrections(
                    candidate_shape_id, correction_params
                )
            
            # 2. Auto-mesh the voxel shape for solver input
            mesh_path = self.gmsh_bridge.mesh(candidate_shape_id)
            
            # 3. Run physics solvers
            fea_result = None
            cfd_result = None
            
            if spec.requires_structural:
                fea_result = self.calculix_bridge.run_fea(mesh_path, spec.boundary_conditions)
            
            if spec.requires_fluid:
                cfd_result = self.su2_bridge.run_cfd(mesh_path, spec.fluid_conditions)
            
            # 4. Evaluate against spec targets
            verdict = self.rule_engine.evaluate(spec, fea_result, cfd_result)
            
            if verdict.is_converged:
                # Shape meets all physical requirements!
                return DesignResult(
                    shape_id=candidate_shape_id,
                    iterations=iteration + 1,
                    fea_result=fea_result,
                    cfd_result=cfd_result,
                    convergence_report=verdict
                )
            
            # 5. Extract correction parameters from failed evaluation
            correction_params = self.correction_engine.derive_corrections(verdict)
            # e.g. { "wall_thickness_delta_mm": +0.4, "channel_count_delta": +2 }
            
            iteration += 1
        
        raise ConvergenceError(f"Design did not converge after {max_iterations} iterations")
```

## Phase 2D — Caspian AI as a Physics-Aware Intent Router

Upgrade Caspian's role from "LLM that guesses coordinates" to "Physics-Aware Intent Extractor that populates Specification Objects."

**New Caspian system prompt extension for Specification Mode:**

The system prompt instructs Caspian to:
1. **Parse intent** from natural language (e.g., "I need a bracket that holds 2000N")
2. **Identify specification type** (StructuralSpec)
3. **Extract physical values** from user message (Load: 2000N, Material: Ti6Al4V if mentioned)
4. **Ask clarifying questions for missing required fields** (e.g., "What direction is the primary load? Where are the fixed mounting points?")
5. **Populate and return a Specification Object** as structured JSON
6. **Hand off to the Rule Engine** — NOT directly call geometry primitives

**Response format from Caspian (new):**
```json
{
  "mode": "deterministic_spec",
  "spec_type": "StructuralSpec",
  "spec_data": {
    "max_load_n": 2000.0,
    "safety_factor": 2.0,
    "material": "Ti6Al4V",
    "target_mass_fraction": 0.35,
    "load_direction": [0, -1, 0],
    "boundary_fixtures": ["bottom_face"]
  },
  "missing_required_fields": [],
  "user_message": "I need a bracket that holds 2000N vertical load with Ti6Al4V"
}
```

**Legacy mode** (still supported for quick geometry): Caspian can still directly call geometry commands for simple shapes (sphere, box, lattice) when no physics constraint is specified.

---

# ═══════════════════════════════════════════════════════════
# PHASE 3 — REAL-TIME SIMULATION VISUALIZATION
# ═══════════════════════════════════════════════════════════

**Goal:** Render FEA stress maps (von Mises heatmaps with colored contour bands) and CFD flow streamlines directly onto the 3D model in the viewport in real-time — matching the quality of the images provided (CalculiX CGX and SU2 ParaView outputs).

## Phase 3A — Simulation Result Parser

Build a bridge that parses raw CalculiX and SU2 output data into a standardized vertex-level color field that Three.js can consume.

**CalculiX output format (`.frd` file):**
- Contains: Node coordinates, displacement vectors, stress tensors at each node
- Parse: Extract von Mises stress at each vertex → normalize to [0, 1] color scale

**SU2 output format (`.csv`/`.vtk` file):**
- Contains: Grid points, velocity vectors, pressure, Mach number at each cell
- Parse: Extract pressure and velocity magnitude → normalize → generate streamlines

**New file: `simulation/result_parser.py`:**
```python
class SimulationResultParser:
    
    def parse_calculix_frd(self, frd_path: str) -> VertexColorField:
        """Parse CalculiX .frd output into vertex-level stress colors."""
        nodes = []
        von_mises = []
        
        # Parse *NODE and *ELEMENT sections
        # Calculate von Mises stress: σ_vm = sqrt(0.5*((σ1-σ2)²+(σ2-σ3)²+(σ3-σ1)²))
        # Normalize: color = (σ_vm - σ_min) / (σ_max - σ_min)
        # Map to color spectrum: blue (0) → cyan → green → yellow → red (1)
        
        return VertexColorField(nodes=nodes, colors=self._stress_to_heatmap(von_mises))
    
    def parse_su2_vtk(self, vtk_path: str) -> StreamlineField:
        """Parse SU2 .vtk output into flow streamline data."""
        # Extract velocity vectors at each grid point
        # Integrate streamlines using RK4 method
        # Return list of polyline paths with velocity magnitude as color
        ...
    
    def _stress_to_heatmap(self, values: list[float]) -> list[tuple[float,float,float]]:
        """Map scalar values to Blue→Cyan→Green→Yellow→Red colormap (CalculiX style)."""
        colors = []
        for v in values:
            # Standard jet colormap implementation
            r = max(0, min(1, 1.5 - abs(4*v - 3)))
            g = max(0, min(1, 1.5 - abs(4*v - 2)))
            b = max(0, min(1, 1.5 - abs(4*v - 1)))
            colors.append((r, g, b))
        return colors
```

## Phase 3B — Simulation Visualization Overlay (Three.js)

Upgrade the Three.js viewport to support vertex color rendering and streamline visualization on top of the existing geometry.

**New file: `gui/src/viewport/simulation-overlay.js`:**

```javascript
export class SimulationOverlay {
    constructor(scene, renderer) {
        this.scene = scene;
        this.streamlineGroup = new THREE.Group();
        this.heatmapMesh = null;
        scene.add(this.streamlineGroup);
    }
    
    /**
     * Apply FEA stress heatmap to the selected mesh.
     * Colors each vertex based on von Mises stress value.
     */
    applyStressHeatmap(geometry, vertexColorData) {
        const colors = new Float32Array(geometry.attributes.position.count * 3);
        
        vertexColorData.forEach((color, index) => {
            colors[index * 3]     = color[0]; // R
            colors[index * 3 + 1] = color[1]; // G
            colors[index * 3 + 2] = color[2]; // B
        });
        
        geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));
        
        // Switch to vertex color material
        this.heatmapMesh = new THREE.Mesh(
            geometry,
            new THREE.MeshPhongMaterial({ vertexColors: true, side: THREE.DoubleSide })
        );
        
        this.scene.add(this.heatmapMesh);
    }
    
    /**
     * Render CFD flow streamlines as animated tube geometry.
     * Each streamline is a colored tube whose color encodes flow velocity.
     */
    renderStreamlines(streamlineData) {
        this.streamlineGroup.clear();
        
        streamlineData.lines.forEach(line => {
            const points = line.points.map(p => new THREE.Vector3(p.x, p.y, p.z));
            const curve = new THREE.CatmullRomCurve3(points);
            const tubeGeo = new THREE.TubeGeometry(curve, 20, 0.15, 6, false);
            
            // Color by velocity magnitude
            const velocityColor = this._velocityToColor(line.velocity_magnitude);
            const tubeMat = new THREE.MeshPhongMaterial({ color: velocityColor });
            
            this.streamlineGroup.add(new THREE.Mesh(tubeGeo, tubeMat));
        });
    }
    
    /**
     * Render animated particles flowing along CFD streamlines.
     * Creates the "living flow" visual effect.
     */
    animateParticles(streamlineData) { ... }
    
    /**
     * Display color legend bar (like CalculiX CGX) on screen overlay.
     */
    renderColorLegend(minValue, maxValue, unit, title) { ... }
    
    clearAll() { ... }
}
```

## Phase 3C — Simulation Panel Upgrade

Upgrade the existing FEA and CFD panels to use the new visual overlay system.

**`gui/src/panels/fea-panel.js` — Major Upgrade:**
- Run FEA button → shows animated loading spinner with "Running CalculiX..." text
- On completion → calls `simulationOverlay.applyStressHeatmap()`
- Sidebar shows: Max stress (MPa), Min stress, Factor of Safety, Critical region location
- Color legend overlaid on viewport: labeled bands with exact stress values
- Toggle buttons: **Stress Map** | **Displacement** | **Safety Factor** | **Deformed Shape**
- Click any point on the model → tooltip shows exact stress value at that vertex

**`gui/src/panels/cfd-panel.js` — Major Upgrade:**
- Run CFD button → calls SU2 bridge
- On completion → calls `simulationOverlay.renderStreamlines()`
- Toggle buttons: **Pressure Map** | **Velocity Map** | **Streamlines** | **Vorticity** | **Mach Number**
- Animated particle flow along streamlines (configurable speed)
- Drag coefficient display in sidebar
- Click model surface → shows local pressure value tooltip

## Phase 3D — ParaView Reference Integration

ParaView is the gold-standard visualization engine for CalculiX and SU2 outputs. Rather than rebuilding from scratch, Kaiju references ParaView's open-source VTK rendering pipeline:

**Strategy:**
1. Download ParaView's **VTK.js** library (WebGL-based VTK rendering)
2. Integrate VTK.js as a secondary viewport option: "Advanced Visualization Mode"
3. Primary (Three.js) viewport: Kaiju's own custom heatmap renderer (Phase 3B above)
4. Advanced Mode: Embed VTK.js viewer as an iframe panel with ParaView-quality isocontours, cutting planes, and isosurfaces
5. Update VTK.js viewer UI to match Kaiju's dark theme (override CSS, font, colors)

**Files:**
- `gui/src/viewport/vtk-viewer.js` — VTK.js integration
- `gui/src/panels/advanced-viz-panel.js` — Control panel for VTK.js modes
- Connect to CalculiX `.vtu` and SU2 `.vtk` outputs directly

---

# ═══════════════════════════════════════════════════════════
# PHASE 4 — GUI RECONSTRUCTION
# ═══════════════════════════════════════════════════════════

**Goal:** Completely rebuild the Kaiju GUI to be production-grade, clean, modern, and professionally organized. Remove phase-development clutter from user-facing UI. Move background-only features to settings. Upgrade node graph. Modernize every panel.

## Phase 4A — Layout Hierarchy Redesign

**Current Problems in `gui/src/app.js` (117KB monolithic file):**
- `app.js` contains 3500+ lines mixing routing, UI state, event handlers, API calls, and layout logic
- All phase panels (`phase5-panel-kit.js`) directly referenced in main routing
- No clear separation of concerns

**New Architecture:**
```
app.js               → Router only (handles page navigation, global state)
layout/
  shell.js           → Main shell (sidebar, topbar, workspace layout)
  sidebar.js         → Left sidebar navigation with icons
  topbar.js          → Top toolbar (tools, camera controls, view modes)
  workspace.js       → Center 3D viewport area
  panels/            → All panel definitions (imports from panels/)
```

## Phase 4B — Panels That Move to Background / Settings

The following panels currently appear in the main UI but are **background-only processes** that should not clutter the workspace:

| Panel | Current Location | New Location |
|---|---|---|
| `context-graph-panel.js` | Main sidebar | Settings → Knowledge & Memory |
| `memory-panel.js` | Main sidebar | Settings → Knowledge & Memory |
| `scheduler-panel.js` | Main panel | Settings → Automation |
| `self-improvement-panel.js` | Main panel | Settings → AI Training |
| `checkpoint-panel.js` | Main panel | Settings → Session Management |
| `todo-panel.js` | Main panel | Removed (redundant with chat) |
| `web-search-panel.js` | Main panel | Integrated into Caspian AI chat |
| `voice-panel.js` | Main panel | Collapsed into AI bar |
| `image-gen-panel.js` | Main panel | Design Tools → Concept Art |
| `modal-panel.js` | Main panel | Keep as overlay (not sidebar item) |
| `browser-panel.js` | Main panel | Settings → Developer |

**Panels that STAY in main workspace:**
- `ai-bar.js` (Caspian chat — primary input interface)
- `fea-panel.js` (Simulation — major upgrade)
- `cfd-panel.js` (Simulation — major upgrade)
- `node-graph.js` (Workflow — major upgrade)
- `model-tree.js` (Scene tree)
- `properties.js` (Property inspector)
- `mass-properties.js` (Engineering metrics)
- `topology-panel.js` (Topology optimizer)
- `assembly-panel.js` (Assembly manager)
- `bom-panel.js` (Bill of Materials)
- `export-panel.js` (Export manager)
- `smart-tools-panel.js` (CAD tools)
- `templates-panel.js` (CEM templates)
- `generative-ui.js` (AI parameter sliders)
- `interrogation-panel.js` (Design analysis)
- `material-browser.js` (Material selector)
- `plugins-panel.js` (Plugin management)

## Phase 4C — Node Graph — Advanced Upgrade

The current node graph (`node-graph.js`, 12KB) is basic. Rebuild it as an advanced visual programming environment modeled after nTop's node workflow with many more node types.

**New Node Categories:**

### 🟦 INPUT NODES
- `Geometry Input` — Connect an existing shape from the scene
- `Scalar Field Input` — Load a JSON scalar field file
- `Stress Field` — Connect FEA result output
- `Temperature Field` — Connect CFD thermal result
- `Import Mesh` — Import STL/OBJ/STEP file
- `Physics Spec Input` — Feed a Specification Object (StructuralSpec, HeatExchangerSpec, etc.)

### 🟩 GEOMETRY GENERATOR NODES
- `Sphere`, `Box`, `Cylinder`, `Cone`, `Torus`
- `Helix Sweep`, `Loft`, `Revolve`, `Extrude Profile`
- `Gyroid TPMS`, `Schwarz-P TPMS`, `Diamond TPMS`, `Lidinoid TPMS`, `Neovius TPMS`
- `Voronoi Fill`, `Voronoi Sphere`, `Voronoi Box`
- `Stochastic Lattice`, `Octet Truss`, `BCC Lattice`, `FCC Lattice`
- `Penrose Pattern`, `Quasi Crystal`
- `Helix Heat Exchanger` (from HelixHeatX library)
- `Rover Wheel CEM` (from RoverWheel library)

### 🟨 MODIFIER NODES
- `Boolean Union`, `Boolean Subtract`, `Boolean Intersect`
- `Smooth Union`, `Smooth Subtract`, `Smooth Intersect`
- `Offset Surface`, `Shell`, `Fillet`, `Chamfer`, `Smooth`
- `Trim`, `Mirror`, `Pattern Linear`, `Pattern Circular`
- `Scale`, `Rotate`, `Translate`
- `Variable Fillet` (field-driven)
- `Modulate Volume` (field-driven surface modulation)

### 🟧 FIELD OPERATION NODES
- `Field Add`, `Field Subtract`, `Field Multiply`, `Field Max`, `Field Min`
- `Field Normalize` — normalize scalar field to [0, 1]
- `Field Threshold` — create binary mask from field
- `Field Remap` — map field range to new range
- `Field Blend` — smooth interpolation between two fields
- `Gradient Field` — compute gradient of scalar field

### 🟥 SIMULATION NODES
- `Run FEA` — attach boundary conditions, run CalculiX
- `Run CFD` — define inlet/outlet, run SU2
- `Run CHT` — conjugate heat transfer (coupled thermal+fluid)
- `Topology Optimize` — SIMP loop using FEA result
- `Field-Driven Shell` — use stress field to drive wall thickness
- `Field-Driven Lattice` — use stress field to drive lattice density

### 🟪 OUTPUT NODES
- `Viewport Output` — render result to 3D viewport
- `Export STL` — write to .stl file
- `Export VDB` — write to OpenVDB
- `Export .kaiju` — write native Kaiju format
- `Report` — generate engineering report card
- `Build Plan` — generate manufacturing build card

### Node Graph UX Upgrades:
- **Right-click context menu** → add node at cursor
- **Connection validation** — nodes show red/green when connected
- **Mini-preview** on each node (tiny 3D thumbnail of its output)
- **Collapse/expand** node groups
- **Save/Load workflows** as `.kaiju-workflow` files
- **Template workflows** — prebuilt graphs for common tasks (heat exchanger, bracket, wing section)
- **Keyboard shortcuts**: `Ctrl+Z` undo, `Del` delete node, `Space` fit view
- **Node search** — press `/` to search nodes by name
- **Notes nodes** — add sticky-note annotations to workflow

## Phase 4D — AI Bar Upgrade (Caspian Chat Interface)

Upgrade the AI bar to handle the new deterministic spec mode:

- **Mode indicator badge**: "AI Assist Mode" vs "Physics Spec Mode"
- **Auto-detection**: Caspian detects when user asks for engineering geometry and switches to Spec Mode
- **Spec Card preview**: Before generating, Caspian displays the Specification Object it built as a collapsible card — user can edit values directly
- **Field clarification flow**: Missing required fields prompt inline questions: "What material would you like? (e.g., Ti6Al4V, AlSi10Mg)"
- **Solver loop progress**: Animated progress steps visible in chat ("Generating candidate... Running FEA... Checking compliance... Refining wall thickness...")
- **Real-time thumbnail**: Mini 3D viewport in the chat card shows the current iteration's geometry updating live

## Phase 4E — Settings Page Reorganization

The `settings.js` (59KB) needs restructuring into logical sections:

**New Settings Structure:**
```
Settings/
├── Account & Profile
├── Appearance
│   ├── Theme (Dark/Midnight/Light)
│   ├── Accent color
│   ├── Font size
│   └── Viewport render quality
├── AI Configuration
│   ├── Caspian AI model selection
│   ├── API keys
│   ├── Response style (technical/creative)
│   └── Physics Spec Mode (enable/disable)
├── Simulation
│   ├── FEA default settings
│   ├── CFD default settings
│   ├── Solver paths (CalculiX, SU2, Gmsh)
│   └── Max solver iterations
├── Knowledge & Memory          ← (context graph, design memory)
├── Automation                  ← (scheduler)
├── Session Management          ← (checkpoints)
├── AI Training                 ← (self-improvement loop)
├── Export Defaults
├── Material Database          ← New: browse/add materials
├── Standards & Compliance     ← New: ISO/ASTM standards
├── Developer
│   ├── API keys
│   ├── gRPC endpoint config
│   ├── Log viewer
│   └── Browser panel
└── Danger Zone
```

---

# ═══════════════════════════════════════════════════════════
# PHASE 5 — CASPIAN FULL INTEGRATION
# ═══════════════════════════════════════════════════════════

**Goal:** Caspian AI (the Python orchestration brain) must be deeply, bidirectionally connected to every part of Kaiju in real-time. Currently Caspian talks to Kaiju via HTTP/WebSocket, but some modules are loosely connected.

## Phase 5A — Unified Event Bus

Create a central real-time event bus that Caspian can subscribe to and publish to for all Kaiju subsystems:

**New file: `ai_bridge/event_bus.py`:**
```python
class KaijuEventBus:
    """
    Real-time event bus connecting Caspian to all Kaiju subsystems.
    Every significant action in Kaiju emits an event here.
    """
    
    # Events FROM Kaiju TO Caspian
    SHAPE_CREATED = "shape.created"
    SHAPE_SELECTED = "shape.selected"
    FEA_COMPLETED = "simulation.fea.completed"
    CFD_COMPLETED = "simulation.cfd.completed"
    NODE_CONNECTED = "node_graph.connection.made"
    USER_HOVER_PART = "viewport.hover"
    EXPORT_TRIGGERED = "export.triggered"
    
    # Events FROM Caspian TO Kaiju
    CASPIAN_SHAPE_COMMAND = "caspian.shape.command"
    CASPIAN_SPEC_READY = "caspian.spec.ready"
    CASPIAN_CORRECTION = "caspian.correction.apply"
    CASPIAN_ANNOTATION = "caspian.annotate"
    CASPIAN_SUGGEST = "caspian.suggestion"
```

## Phase 5B — Caspian Context Awareness

Caspian must always know:
- Every shape currently in the scene (ID, label, dimensions, material)
- The last simulation result (FEA max stress, CFD drag coefficient)
- What the user is currently hovering/selecting in the viewport
- The current node graph state (which nodes are connected)
- The current page/panel the user has open

**Implementation:** WebSocket broadcast from GUI → Caspian Python process → Updates system context. Caspian can then respond to ambient queries like: *"Why is the stress so high in the red area?"* because it has access to the latest FEA result.

## Phase 5C — Caspian Autonomous Actions

Enable Caspian to take autonomous actions in Kaiju without user prompting:

1. **Proactive simulation**: After generating a structural geometry, Caspian automatically queues an FEA run and shows results
2. **Proactive suggestions**: If FEA shows safety factor < 1.5, Caspian proactively suggests reinforcement: "I notice the bracket fails at the mounting tab. Would you like me to add a gusset and re-run the FEA?"
3. **Caspian node graph builder**: User says "Build me a workflow for a gyroid heat exchanger" → Caspian programmatically creates the full node graph and connects all nodes
4. **Caspian platform auto-upload**: When a design is approved, Caspian authenticates and publishes to the Kaiju Platform with auto-generated build plan

---

# ═══════════════════════════════════════════════════════════
# PHASE 6 — 30 POWERFUL NEW FEATURES
# ═══════════════════════════════════════════════════════════

## Batch 1: Physics & Simulation (Features 1-8)

### Feature 1: Adjoint Topology Optimization
Go beyond SIMP. Implement adjoint sensitivity analysis that computes the exact gradient of the objective function (compliance or mass) with respect to every voxel, producing organic, bone-like geometries.

**Files:** `simulation/adjoint_optimizer.py`, new C# `core/engine/AdjointField.cs`

### Feature 2: Modal & Resonance Analysis
Detect natural vibration frequencies. Prevent resonance failure in rotating machinery (impellers, rotors). Display mode shapes as animated deformation in the viewport.

**Files:** `simulation/modal_analyzer.py`, upgrade `gui/src/panels/fea-panel.js`

### Feature 3: Fatigue Life Prediction
Given cyclic loading (e.g., engine mount sees 2kN load at 50Hz), predict number of cycles before failure using S-N curve data. Output: color map of fatigue life (cycles) per surface zone.

**Files:** `simulation/fatigue_analyzer.py`

### Feature 4: Conjugate Heat Transfer (CHT) Full Pipeline
Currently partially implemented. Fully couple the FEA thermal solver with the CFD flow solver so solid wall temperatures and fluid temperatures interact realistically (critical for heat exchangers and rocket cooling channels).

**Files:** Upgrade `simulation/calculix_bridge.py` CHT mode + `simulation/su2_bridge.py` heat equation mode

### Feature 5: Acoustic Simulation
Add an acoustic boundary element solver. Design mufflers and acoustic baffles by simulating sound pressure level (SPL) distribution. Color map sound pressure on surfaces.

**Files:** `simulation/acoustic_bridge.py`

### Feature 6: Electromagnetic Field Solver
Integrate OpenEMS or similar. Design RF antenna geometries and radar-absorbing metamaterials. Color map E-field and H-field strength on surfaces.

**Files:** `simulation/em_bridge.py`

### Feature 7: Transient Simulation (Time-Stepping)
Currently static FEA only. Add time-stepping: simulate impact loads, thermal transients (part heating from room temp to 800°C over 60 seconds), and dynamic pressure waves.

**Files:** Upgrade existing `test_transient_solver.py` + `simulation/calculix_bridge.py`

### Feature 8: Manufacturing Distortion Prediction
When a metal part is 3D printed and heat-treated, it distorts. Predict this distortion and automatically pre-compensate the geometry (print a slightly warped part that becomes correct after heat treatment).

**Files:** `simulation/distortion_predictor.py`

## Batch 2: Geometry & Design (Features 9-16)

### Feature 9: 4D Printing Simulation (Shape-Memory Geometry)
Design flat sheets that fold into 3D shapes when heat is applied. Simulate the folding sequence. Output: animation of part transforming from flat → 3D shape.

**Files:** `cem_library/metamaterials/shape_memory.py`, `gui/src/viewport/animation-player.js`

### Feature 10: Generative Assembly System
Design multi-part assemblies where parts auto-fit. AI generates all mating parts simultaneously. Collision detection runs in real-time. BOM auto-generates with material costs.

**Files:** Upgrade `ai_bridge/assembly_manager.py`, add `core/engine/CollisionDetector.cs`

### Feature 11: Parametric Design History (Timeline)
Full parametric history tree — every operation (offset, fillet, lattice infill) is stored as a reversible step. User can click any step in the timeline and rewind to that state, modify parameters, then re-execute the rest of the history.

**Files:** `core/engine/DesignHistory.cs`, `gui/src/panels/history-panel.js`

### Feature 12: Real-Time Scan-to-CEM
Point a webcam at a broken physical part. Kaiju's multimodal AI reconstructs the 3D shape, identifies the failure mode using FEA, and redesigns a reinforced replacement — all in a continuous video pipeline.

**Files:** Upgrade `ai_bridge/scan_reconstruction.py`, `ai_bridge/multimodal_design.py`

### Feature 13: Conformal Cooling Channel Generator
Given any injection-molded or cast part, automatically generate conformal cooling channels that follow the surface curvature (impossible with traditional drill-hole cooling). Critical for mold tooling and rocket engine jackets.

**Files:** `cem_library/heat_exchangers/conformal_cooling.py`, upgrade `CommandDispatcher.cs`

### Feature 14: Bio-Mimicry Lattice Generator
Generate lattices that mimic biological structures: bone trabecular structure, wood cellular structure, coral skeleton. These are proven optimal structures evolved over millions of years.

**Files:** `cem_library/lattices/bio_mimicry.py`

### Feature 15: Fluid Channel Auto-Router
Given an inlet point and outlet point on a manifold, automatically route optimized fluid channels through the interior, avoiding walls and maximizing flow while minimizing pressure drop. Like PCB routing but for fluid.

**Files:** `cem_library/heat_exchangers/channel_router.py`

### Feature 16: Cross-Section Analyzer
Slice the 3D model at any plane. Display: cross-section area (mm²), second moment of area (Ixx, Iyy), centroid location, section modulus. Essential for structural beam design.

**Files:** `core/engine/SectionAnalyzer.cs`, `gui/src/panels/cross-section-panel.js`

## Batch 3: AI & Intelligence (Features 17-22)

### Feature 17: Design Comparison & Evolution
Side-by-side viewport: compare two design iterations. Highlight what changed (color-coded diff on 3D mesh). Show performance delta: "Version 2 is 18% lighter and 12% stiffer than Version 1."

**Files:** `gui/src/panels/comparison-panel.js`, `core/engine/MeshDiff.cs`

### Feature 18: AI Patent & Compliance Check
Real-time check against engineering standards (ISO, ASTM, FAA) and basic patent similarity detection. Warning badge appears if design violates a safety standard.

**Files:** `ai_bridge/compliance_checker.py`, upgrade `data/standards/` database

### Feature 19: Material Science AI (Custom Alloy Suggestion)
User describes property targets ("I need something as stiff as steel but 40% lighter"). AI searches the materials database and predicts custom composite properties using ML models.

**Files:** `ai_bridge/material_ai.py`, upgrade `data/standards/MaterialDatabase.json`

### Feature 20: Knowledge Graph Visual Explorer
Move the context graph out of the main UI and into a beautiful, interactive visual explorer in the Settings → Knowledge section. Nodes represent designs, materials, and simulation results. Edges show relationships.

**Files:** `gui/src/pages/settings.js`, upgrade `gui/src/panels/context-graph-panel.js`

### Feature 21: Automated Engineering Report Generator
One click → Kaiju generates a full PDF engineering report: 3D renders, simulation results, material specs, safety factors, manufacturing instructions, cost estimate.

**Files:** `ai_bridge/report_generator.py`, uses `fpdf2` or `WeasyPrint`

### Feature 22: Digital Twin IoT Bridge
Connect Kaiju to MQTT/WebSocket IoT sensor streams. A 3D-printed part with embedded strain gauges streams live data back. The Kaiju viewport shows live stress distribution on the real part in real-time.

**Files:** `ai_bridge/digital_twin.py`, `gui/src/services/iot-client.js`

## Batch 4: Platform & Workflow (Features 23-30)

### Feature 23: WebXR / Spatial Computing Mode
Click "Enter AR" → model appears floating in the user's room (Apple Vision Pro / Meta Quest via WebXR). Manipulate the 3D model with hand gestures. Watch CFD streamlines animate around you in physical space.

**Files:** `gui/src/viewport/xr-controller.js`

### Feature 24: Real-Time Collaboration (Multi-User)
Multiple engineers can edit the same Kaiju session simultaneously (like Figma for CAD). Each user has a colored cursor in the 3D viewport. Changes sync in real-time via WebRTC/WebSocket.

**Files:** `ai_bridge/collaboration_server.py`, `gui/src/services/collaboration-client.js`

### Feature 25: Plugin SDK & Marketplace
Publish a proper Plugin SDK so third-party developers can build Kaiju plugins. The plugin manager UI allows install, enable, disable, rate plugins. A plugin can add: new node types, new CEM templates, new material databases, new simulation solvers.

**Files:** Upgrade `plugins/`, `ai_bridge/plugin_system.py`, `gui/src/pages/plugins.js`

### Feature 26: Kaiju CLI (Command-Line Interface)
Run Kaiju headlessly from terminal. `kaiju generate --spec bracket_spec.json --output bracket.stl` runs the full deterministic pipeline, solver loop, and exports — no GUI needed. Essential for CI/CD integration in manufacturing pipelines.

**Files:** `kaiju_cli.py`, wrap all `ai_bridge/` modules

### Feature 27: Version Control & Design Branching
Git-like branching for designs. Create a "main" design and branch it: "lightweight-version" and "high-stiffness-version". Merge the branches. View the full commit history of a design.

**Files:** `core/engine/DesignVersionControl.cs`, `ai_bridge/design_vcs.py`

### Feature 28: G-Code & CNC Toolpath Generator (Full)
Upgrade the existing basic toolpath generator to produce full production-ready G-Code for 3-axis and 5-axis CNC machines. Simulate the machining process visually (tool moves over the part, removing virtual material).

**Files:** Upgrade `manufacturing/toolpath_generator.py`, `gui/src/panels/toolpath-panel.js`

### Feature 29: Kaiju Scheduler — Autonomous Overnight Design
Enhanced scheduler that runs long overnight jobs: "Run 50 variations of this bracket spec, optimize each for minimum mass while maintaining FoS > 2, present the top 5 designs in the morning."

**Files:** Upgrade `ai_bridge/scheduler.py`, upgrade `gui/src/panels/scheduler-panel.js`

### Feature 30: Multi-Material Design
Assign different materials to different regions of a single part. The voxel engine tracks material ID per region. FEA respects material property boundaries. Export multi-material STL (compatible with multi-material 3D printers like Objet or Bambu Lab AMS).

**Files:** `core/engine/MultiMaterialStore.cs`, upgrade `CommandDispatcher.cs`, `gui/src/panels/material-browser.js`

## Bonus Features (Features 31-38 — Added for Completeness)

### Feature 31: Carbon Footprint Calculator
For every exported design: calculate CO2 impact of manufacturing (kg CO2 per kg material × print mass). Compare materials: "Ti6Al4V has 3.5× higher carbon footprint than AlSi10Mg for this part."

### Feature 32: Tolerance Stack-Up Analysis
For assemblies: statistically analyze dimensional tolerance accumulation using Monte Carlo simulation. Predict assembly pass/fail rate based on manufacturing tolerances.

### Feature 33: Lightweight Text-to-Image Thumbnail Generator
Auto-generate beautiful marketing renders of designs (Kaiju's own geometry rendered with HDRI lighting and ray-tracing) directly from the viewport. No external tool needed.

### Feature 34: Live Geometry Streaming (Binary Protocol Upgrade)
Replace current JSON geometry transport with binary STL streaming (KJMS — Kaiju Mesh Stream). Enables: progressive LOD delivery, real-time mesh delta updates as the user moves sliders.

### Feature 35: Kaiju Model Versioning & Cloud Sync
Save Kaiju design sessions to cloud (via Kaiju Platform API). Resume any session from any device. Auto-save checkpoints every 5 minutes.

### Feature 36: Phononic Crystal & Bandgap Calculator
Design acoustic/phononic crystals — periodic structures that block specific frequencies. Applications: vibration isolation, acoustic cloaking, quantum computing substrates.

### Feature 37: Generative Sketch-to-3D (Multimodal Input)
Draw a rough 2D sketch with a mouse or stylus → Caspian interprets the sketch as a design intent → generates a 3D geometry matching the sketch outline with physical rules applied.

### Feature 38: AI-Generated Build Instructions (Step-by-Step Manufacturing Guide)
Caspian generates a visual, illustrated step-by-step manufacturing and assembly guide for every design, formatted as a downloadable PDF with 3D renders at each step.

---

# ═══════════════════════════════════════════════════════════
# PHASE 7 — PRODUCTION READINESS
# ═══════════════════════════════════════════════════════════

**Goal:** Remove all dummy data, placeholder content, and development stubs. Make every feature production-grade and user-facing-ready.

## Phase 7A — Remove All Dummy/Placeholder Data

| Location | Issue | Fix |
|---|---|---|
| `gui/src/panels/simulation.js` | Hardcoded example FEA values | Replace with live solver data |
| `gui/src/panels/bom-panel.js` | Placeholder cost values ($0.00) | Wire to real material cost DB |
| `gui/src/panels/self-improvement-panel.js` | Demo iteration data | Connect to real `self_improvement.py` |
| `gui/src/panels/memory-panel.js` | Example memory entries | Wire to real `design_memory.py` |
| `gui/src/pages/dashboard.js` | Example stats and recent designs | Wire to real session data |
| `ai_bridge/autonomous_design.py` | Some fallback synthetic data | Replace with real geometry calls |
| `simulation/topology_optimizer.py` L196-208 | `_synthetic_stress_samples()` fallback | Ensure never called in production |
| All `test_*.py` files | Should not be callable from GUI | Ensure no test code paths reachable from frontend |

## Phase 7B — Test Data Consolidation

Move ALL test data, test reports, test artifacts, and test fixtures to a single location:

```
tests/
├── fixtures/          ← All test input files (JSON specs, STL files)
├── reports/           ← All test output reports (keep existing)
├── artifacts/         ← Generated test geometry artifacts (was: archive/)
└── *.py               ← All test scripts (renamed semantically per Phase 1)
```

## Phase 7C — Error Handling Audit

Every API endpoint, every solver call, every geometry command must:
- Return a meaningful error message (not Python traceback) to the frontend
- Log to `logs/` with timestamp, severity, and context
- Show a user-friendly toast notification in the GUI
- Not crash the server process

**New file: `core/engine/ErrorRegistry.cs`** — Centralized error codes and messages
**New file: `ai_bridge/error_handler.py`** — Python error wrapper with user-friendly messages

## Phase 7D — Performance Optimization

| Issue | Fix |
|---|---|
| `app.js` is 117KB (too large) | Split into modular files (<20KB each) |
| CSS files total ~330KB | Consolidate, remove duplicate rules, minify |
| `ai_orchestrator.py` is 507KB | Profile and split into domain modules |
| `diir.py` is 155KB | Refactor into smaller focused modules |
| `knowledge_graph.py` is 64KB | Implement lazy loading for graph data |
| `CommandDispatcher.cs` is 48KB | Consider splitting by command category |

---

# ═══════════════════════════════════════════════════════════
# PHASE 8 — FULL SYSTEM TESTING
# ═══════════════════════════════════════════════════════════

**Goal:** Test every single button, workflow, panel, API route, and simulation path in Kaiju. Automated + manual testing.

## Phase 8A — Automated Test Suite Reorganization

```
tests/
├── unit/
│   ├── test_geometry_primitives.py      ← sphere, box, cylinder, helix
│   ├── test_boolean_operations.py       ← union, subtract, intersect
│   ├── test_tpms_lattices.py            ← gyroid, schwarz, diamond, voronoi
│   ├── test_field_operations.py         ← scalar field, vector field
│   ├── test_topology_optimizer.py       ← SIMP convergence
│   ├── test_rule_engine.py              ← NEW: physics rule validation
│   ├── test_spec_objects.py             ← NEW: specification object creation
│   └── test_material_database.py        ← material property lookup
├── integration/
│   ├── test_caspian_geometry_routing.py ← AI command → geometry
│   ├── test_fea_pipeline.py             ← mesh → CalculiX → result parse
│   ├── test_cfd_pipeline.py             ← mesh → SU2 → result parse
│   ├── test_deterministic_loop.py       ← NEW: full closed-loop test
│   ├── test_node_graph_execution.py     ← node graph → geometry
│   └── test_assembly_manager.py         ← multi-part assembly
├── e2e/
│   ├── test_full_heat_exchanger_workflow.py   ← End-to-end: prompt → spec → mesh → FEA → output
│   ├── test_full_bracket_workflow.py          ← End-to-end: structural design loop
│   └── test_full_gui_smoke.py                 ← Headless browser test (Playwright)
└── fixtures/
    ├── specs/     ← JSON spec files for each CEM type
    └── meshes/    ← Reference STL files for comparison
```

## Phase 8B — GUI Button/Workflow Testing (Playwright)

Every clickable element in the GUI is tested with Playwright (headless Chrome):

**Test checklist:**
- [ ] Splash screen → Dashboard navigation
- [ ] AI chat: type a prompt → shape appears in viewport
- [ ] Each geometry button in smart-tools-panel
- [ ] FEA: run simulation → heatmap appears on model
- [ ] CFD: run simulation → streamlines appear
- [ ] Node graph: add node → connect → execute → shape appears
- [ ] Export: STL, VDB, .kaiju format
- [ ] Settings: all toggles/sliders save and load correctly
- [ ] Assembly: add two parts → set joint → animate
- [ ] Material browser: search → select → apply to shape → re-run FEA
- [ ] Topology optimizer: run → shape changes
- [ ] Plugins page: install/uninstall plugin

---

# ═══════════════════════════════════════════════════════════
# PHASE 9 — KAIJU MASTER DOCUMENTATION PDF
# ═══════════════════════════════════════════════════════════

**Goal:** Generate a comprehensive, professional PDF document describing everything about Kaiju: its purpose, architecture, every module, creator details, and future capabilities.

## PDF Structure

```
KAIJU — LARGE COMPUTATIONAL ENGINEERING MODEL (LCEM)
Official Technical Reference & Vision Document
Version 3.0 — 2026

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

SECTION 1: EXECUTIVE OVERVIEW
  1.1 What is Kaiju?
  1.2 Creator: ZaneOmotoye — Vision & Mission
  1.3 Developed by: Mantiz (Creative Development & Branding)
  1.4 Contact Information
  1.5 Branding & Identity (BlackWolf logo, Mantiz logo, Kaiju infinity-knot logo)

SECTION 2: SYSTEM ARCHITECTURE
  2.1 Architecture Diagram (full system overview)
  2.2 The Three-Layer Stack: AI Brain (Python) + Geometry Engine (C#) + GUI (JavaScript)
  2.3 Communication Protocols: gRPC (geometry commands), WebSocket (real-time), REST (data)
  2.4 The Deterministic Design Loop (Noyron-style)
  2.5 Data Flow Diagram

SECTION 3: COMPLETE FOLDER STRUCTURE
  3.1 Top-Level Directory Map with descriptions
  3.2 Every folder — what it is, what it does
  3.3 Every significant file — purpose, key functions, dependencies

SECTION 4: MODULES REFERENCE
  4.1 C# Geometry Engine (core/)
    - GeometryServer.cs
    - GeometryStore.cs
    - CommandDispatcher.cs (all 50+ commands documented)
    - FieldEngine.cs
    - core/solvers/ (AdvancedLatticeFactory, TpmsLibrary, SdfModeling)
    - core/kernel/ (all PicoGK modules)
  4.2 AI Bridge (ai_bridge/)
    - ai_orchestrator.py (507KB — the master orchestrator)
    - deterministic_loop.py (NEW)
    - diir.py (Design Intent Interpretation & Routing)
    - knowledge_graph.py
    - simulation_runner.py
    - autonomous_design.py
    - assembly_manager.py
    - All other modules
  4.3 Caspian AI (caspian/)
    - Architecture of the Caspian agent
    - How it communicates with Kaiju
    - Skills system
    - Tool dispatch
  4.4 Simulation (simulation/)
    - calculix_bridge.py — FEA via CalculiX
    - su2_bridge.py — CFD via SU2
    - gmsh_bridge.py — Meshing
    - topology_optimizer.py — SIMP
    - result_parser.py (NEW) — Visualization pipeline
  4.5 GUI (gui/)
    - Page structure
    - Panel inventory (all 36 panels documented)
    - Viewport system (Three.js + VTK.js)
    - Node graph system
    - Service layer (all API clients)
  4.6 Reference Libraries (reference_libraries/)
    - HelixHeatX — heat exchanger templates
    - LatticeLibrary — lattice & implicit library
    - QuasiCrystals — penrose/quasi-crystal patterns
    - RoverWheel — rover wheel CEM
    - GeoShape — geometric primitives toolkit
  4.7 CEM Library (cem_library/)
    - All CEM modules documented

SECTION 5: THE PHYSICS ENGINE
  5.1 Implicit Modeling & Signed Distance Fields
  5.2 Voxel Operations (BoolAdd, BoolSubtract, Offset, Fillet, Shell)
  5.3 TPMS Surfaces (Gyroid, Schwarz-P, Diamond, Lidinoid)
  5.4 Lattice Systems (Voronoi, Stochastic, Conformal, BCC, FCC)
  5.5 Field-Driven Design (stress-driven shell, lattice grading)
  5.6 Topology Optimization (SIMP algorithm)

SECTION 6: SIMULATION CAPABILITIES
  6.1 Finite Element Analysis (FEA via CalculiX)
  6.2 Computational Fluid Dynamics (CFD via SU2)
  6.3 Conjugate Heat Transfer (CHT)
  6.4 Topology Optimization
  6.5 Visualization Pipeline (heatmaps, streamlines, VTK.js)

SECTION 7: AI CAPABILITIES
  7.1 Caspian AI — The Engineering Brain
  7.2 Natural Language to Physics Specification
  7.3 The Deterministic Design Loop
  7.4 Design Memory & Knowledge Graph
  7.5 Autonomous Design & Self-Improvement
  7.6 Multimodal Design (image, sketch, scan input)

SECTION 8: USER GUIDE
  8.1 Getting Started
  8.2 The AI Chat Interface
  8.3 The 3D Viewport
  8.4 Simulation Workflows
  8.5 The Node Graph
  8.6 Exporting Designs
  8.7 Settings & Configuration

SECTION 9: FUTURE CAPABILITIES ROADMAP
  9.1 Adjoint Topology Optimization
  9.2 WebXR / Spatial Computing
  9.3 Digital Twin IoT Integration
  9.4 Real-Time Collaboration
  9.5 4D Printing (Shape-Memory Structures)
  9.6 Acoustic & Electromagnetic Simulation
  9.7 Medical & Bio-Mechanical Engineering
  9.8 Automated Patent & Compliance Auditing
  9.9 Material Science AI (Custom Alloy Generation)
  9.10 The Vision: World's First Autonomous Engineering Platform

SECTION 10: TECHNICAL SPECIFICATIONS
  10.1 System Requirements
  10.2 Dependencies & Third-Party Libraries
  10.3 API Reference (REST + gRPC + WebSocket)
  10.4 File Format Reference (.kaiju, .vdb, .stl, .kjms)
  10.5 Configuration Reference

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

APPENDIX A: Full File Tree (generated automatically)
APPENDIX B: API Endpoint Reference
APPENDIX C: CEM Command Reference (all 50+ geometry commands)
APPENDIX D: Material Database Reference
APPENDIX E: Engineering Standards Reference
```

**PDF Generation:** Python `fpdf2` or `reportlab` + Pillow for images. Include:
- Kaiju logo (infinity-knot) on cover page
- BlackWolf logo (ZaneOmotoye) on creator page
- Mantiz logo on developer page
- Auto-generated folder tree diagram (ASCII art tree + color legend)
- Architecture diagram (rendered from Mermaid or drawn with matplotlib)
- Screenshots of key GUI panels
- Sample geometry renders

---

# ═══════════════════════════════════════════════════════════
# EXECUTION ORDER & TIMELINE
# ═══════════════════════════════════════════════════════════

```
PHASE 1: Folder Restructuring & Cleanup (Foundation)
  ├── 1A: Create new directory structure
  ├── 1B: Move all files to new locations
  ├── 1C: Update all imports & references
  └── 1D: Stage & delete redundant files to _delete_bin/ → Recycle Bin

PHASE 2: Deterministic Engine (Core)
  ├── 2A: Specification Object system (C#)
  ├── 2B: Rule Engine (C#)
  ├── 2C: Autonomous Solver Feedback Loop (Python)
  └── 2D: Caspian intent extractor upgrade

PHASE 3: Simulation Visualization
  ├── 3A: Result parser (Python)
  ├── 3B: Three.js simulation overlay (JavaScript)
  ├── 3C: FEA & CFD panel upgrades
  └── 3D: VTK.js integration for advanced visualization

PHASE 4: GUI Reconstruction
  ├── 4A: Layout architecture redesign
  ├── 4B: Move background panels to Settings
  ├── 4C: Node graph advanced upgrade
  ├── 4D: AI bar upgrade
  └── 4E: Settings page reorganization

PHASE 5: Caspian Full Integration
  ├── 5A: Unified event bus
  ├── 5B: Caspian context awareness
  └── 5C: Caspian autonomous actions

PHASE 6: 38 New Features
  ├── Batch 1: Physics features (1-8)
  ├── Batch 2: Geometry features (9-16)
  ├── Batch 3: AI features (17-22)
  └── Batch 4: Platform features (23-30) + Bonus (31-38)

PHASE 7: Production Readiness
  ├── 7A: Remove all dummy data
  ├── 7B: Test data consolidation
  ├── 7C: Error handling audit
  └── 7D: Performance optimization

PHASE 8: Full System Testing
  ├── 8A: Automated test suite
  └── 8B: GUI button/workflow testing (Playwright)

PHASE 9: Master Documentation PDF
  └── Generate full 100+ page technical reference PDF
```

---

## 📊 SUMMARY TABLE

| Phase | Scope | Priority |
|---|---|---|
| 1: Folder Cleanup | Restructure 50+ files/folders, rename 46 test files | 🔴 Critical |
| 2: Deterministic Engine | New spec objects, rule engine, solver loop, Caspian upgrade | 🔴 Critical |
| 3: Simulation Visualization | FEA heatmaps, CFD streamlines, VTK.js | 🔴 Critical |
| 4: GUI Reconstruction | Full rebuild of app.js, panels, node graph, settings | 🔴 Critical |
| 5: Caspian Integration | Event bus, context awareness, autonomous actions | 🔴 Critical |
| 6: 38 New Features | Physics, geometry, AI, platform upgrades | 🟡 High |
| 7: Production Readiness | Remove dummy data, error handling, performance | 🟠 High |
| 8: Full Testing | Automated + Playwright E2E | 🟡 High |
| 9: Documentation PDF | Master technical reference | 🟢 Medium |

---

> *"Kaiju is not just a CAD tool. It is the first AI-fronted autonomous computational engineering platform — where natural language meets deterministic physics, and every design is guaranteed to survive the real world."*
> 
> **— ZaneOmotoye, Creator | Mantiz, Developer**
