# KAIJU — Master Implementation Plan
## AI-Native Large Computational Engineering Model

> **Vision**: Kaiju is a Large Computational Engineering Model (LCEM) — more powerful than LEAP 71's Noyron. It encodes expert engineering logic, physics, manufacturing constraints, and AI-driven autonomous design into one platform. Pure implicit/voxel geometry via PicoGK + ShapeKernel. AI backbone via Caspian. Full simulation via CalculiX + SU2. No B-Rep. No FreeCAD. No Eden.

---

## Architecture

```
┌───────────────────────────────────────────────────────────────┐
│              KAIJU WEB GUI (localhost:3000)                     │
│  Three.js 3D Viewport · Node Graph · AI Command Bar            │
│  Blue Selector · Model Tree · Properties · Simulation Panel    │
│  Tech: Vite + Vanilla HTML/CSS/JS + Three.js (WebGL)           │
└────────────────────────┬──────────────────────────────────────┘
                         │ WebSocket :5051 + REST :5050
┌────────────────────────▼──────────────────────────────────────┐
│                   CASPIAN AI AGENT (Python)                       │
│  Multi-LLM · Browser Harness · Skills · Memory · Vision       │
├───────────────────────────────────────────────────────────────┤
│                KAIJU CEM ENGINE (Python)                       │
│  DIIR Compiler · Rule Engine · Knowledge Graph · GSL Reasoner  │
│  Autonomous Improvement · Scheduling · Performance Prediction  │
├───────────────────────────────────────────────────────────────┤
│              SIMULATION BRIDGE (Python)                        │
│  Gmsh · CalculiX · SU2 · ParaView (all vendored in kaiju/)    │
│  ScalarField extraction · Feedback loop to geometry            │
└────────────────────────┬──────────────────────────────────────┘
                         │ gRPC :5050
┌────────────────────────▼──────────────────────────────────────┐
│              GEOMETRY SERVER (C# / .NET 8.0)                   │
│  PicoGK Voxels · ShapeKernel · IImplicit SDF · ScalarField     │
│  Lattice · TPMS · Boolean · Mesh · OpenVDB · Slice · Export    │
│  Mesh streaming endpoint (vertex/face data → Three.js)         │
└────────────────────────┬──────────────────────────────────────┘
                         │ P/Invoke
┌────────────────────────▼──────────────────────────────────────┐
│              PicoGK NATIVE (C++ / OpenVDB)                     │
└───────────────────────────────────────────────────────────────┘
```

---

## What Exists Today

| Layer | Status | Files |
|---|---|---|
| PicoGK Voxel Engine | ✅ Source | 34 C# files (Voxels, Mesh, Lattice, ScalarField, VectorField, Viewer, Slice, OpenVDB) |
| ShapeKernel (GeoShape) | ✅ Source | BaseShapes, Lattice Functions, Modulations, Splines, Frames, Visualizations |
| DIIR Compiler | ✅ 116KB | 40+ object classes, engineering rule engine, geometry type detection |
| AI Orchestrator | ✅ Refactored | WebSocket server, wired to Caspian LLM backend |
| Caspian Agent | ✅ Integrated | 60+ tools, browser harness, multi-LLM, kaiju_cad_tool bridge |
| Knowledge Graph | ✅ Complete | Component relationships for mechanical assemblies |
| Prompt System | ✅ 4 files | Hybrid CAD, procedural design, engineering shapes, system extension |

---

## PHASE 1 — Engine Foundation
**Goal**: Get PicoGK compiling, create the gRPC bridge, verify geometry operations.

### 1.1 Acquire PicoGK Native Library
- Download or build `PicoGKnative.dll` from [github.com/leap71/PicoGK](https://github.com/leap71/PicoGK)
- Place in build output directory
- Update `Kaiju.csproj` with native library copy target

### 1.2 Smoke Test Program
- **[NEW]** `kaiju/Program.cs` — Create sphere, shell it, add gyroid infill, boolean, export STL
- Verify: BoolAdd, BoolSubtract, BoolIntersect, Offset, Shell, Fillet, Smoothen, RenderImplicit, IntersectImplicit, RenderLattice, ScalarField, RayCast, CalculateProperties, STL export

### 1.3 gRPC Contract
- **[NEW]** `kaiju/proto/kaiju.proto` — Full service: primitives, booleans, modification, implicit/SDF, lattice, fields, export, query, command sequences
- **[NEW]** `kaiju/Server/GeometryServer.cs` — gRPC host on port 5050, shape registry (ID → Voxels)
- **[NEW]** `kaiju/Server/CommandDispatcher.cs` — Executes DIIR command sequences, resolves $N placeholders
- **[MODIFY]** `kaiju/Kaiju.csproj` — Add `Grpc.AspNetCore` package

### 1.4 Python gRPC Client
- **[MODIFY]** `kaiju/caspian/tools/kaiju_cad_tool.py` — Replace WebSocket with gRPC stub
- **[MODIFY]** `kaiju/ai_bridge/ai_orchestrator.py` — Wire `run_command_sequence()` to gRPC

### 🔒 CROSSCHECK GATE 1
> Verify: C# compiles, gRPC server starts, Python can create a sphere and export STL via gRPC. Fix any issues before proceeding.

---

## PHASE 2 — CEM Core (Kaiju's Noyron)
**Goal**: Build the Computational Engineering Model — the deterministic engineering brain.

### 2.1 GSL Reasoner (Geometry Script Language)
The AI "thinks" in operations (Unions, Offsets, Shells) not vertices.
- **[MODIFY]** `kaiju/ai_bridge/diir.py` — Formalize the GSL layer:
  - Logical Translation: NL intent → operation sequence
  - Abstract Modeling: topology-level reasoning
  - Multi-step planning: 50+ step autonomous build plans
  - Constraint reasoning: spatial relationships between parts

### 2.2 Autonomous Design Improvement Engine
Real-time "Design Auditor" that runs continuously:
- **[NEW]** `kaiju/ai_bridge/design_auditor.py`
  - Structural Analysis: detect thin walls, stress concentrations, sharp corners
  - Proportion Optimization: Golden Ratio, functional proportion rules
  - Auto-Refinement: auto-apply fillets, smoothing, aerodynamic corrections
  - Voxel-aware: uses PicoGK's `CalculateProperties()` and `bRayCastToSurface()`

### 2.3 Procedural & Mathematical Intelligence
Already partially in DIIR. Formalize and expand:
- L-Systems & Crystal Growth (branching structures)
- SDF smooth blends between parts
- Mandelbulbs & Fractals (heat exchange, sound dampening surfaces)
- Supershapes (Gielis formula → infinite geometric variety)
- Noise fields (Perlin/Simplex for organic surfaces)

### 2.4 Manufacturability Awareness
- **[MODIFY]** `kaiju/ai_bridge/diir.py` — Expand rule engine:
  - 3D Print: overhang detection, support structure analysis, minimum feature size
  - CNC: undercut detection, tool accessibility, draft angles
  - Casting: parting line analysis, shrinkage compensation
  - Material Intelligence: Metal vs Plastic structural adaptation
  - Printer-specific profiles (FDM nozzle size, SLA layer height, SLS powder)

### 2.5 Performance Prediction (Noyron-equivalent)
Beyond geometry — predict how the part will perform:
- **[NEW]** `kaiju/ai_bridge/performance_predictor.py`
  - Thermal behavior prediction from geometry + material
  - Mechanical strength estimation (cross-section analysis)
  - Weight/volume/center-of-mass calculation (via PicoGK `CalculateProperties`)
  - Manufacturing cost estimation (volume × material cost + print time)
  - Generate prediction report alongside geometry

### 2.6 Knowledge Graph Upgrade
- **[MODIFY]** `kaiju/ai_bridge/knowledge_graph.py`
  - Material properties database (Young's modulus, yield strength, thermal conductivity)
  - Manufacturing process database (FDM, SLA, SLS, DMLS, CNC parameters)
  - Component compatibility rules (which materials work with which processes)
  - Historical design data (previous designs feed back into the system)

### 🔒 CROSSCHECK GATE 2
> Verify: DIIR compiler produces correct voxel commands for all 40+ classes. Design auditor catches invalid geometry. Performance predictor generates reports. Knowledge graph expanded with materials + processes.

---

## PHASE 3 — Simulation Integration
**Goal**: Full FEA/CFD loop — geometry → mesh → simulate → extract fields → improve geometry.

### 3.1 Vendored Solver Setup

All solvers are downloaded into `kaiju/vendor/` — self-contained, no system installs needed.
The AI building this phase MUST download these automatically during setup.

```
kaiju/vendor/
  gmsh/           ← pip install gmsh --target=kaiju/vendor/gmsh
  calculix/       ← download pre-built ccx.exe from GitHub releases
  su2/            ← download pre-built SU2_CFD.exe from su2code.github.io
  paraview/       ← download pvpython from paraview.org (headless only)
  picogk_native/  ← PicoGKnative.dll (from Phase 1)
```

- **[NEW]** `kaiju/simulation/setup_solvers.py` — Auto-download script:
  - Downloads CalculiX Windows binary from GitHub releases → `vendor/calculix/`
  - Downloads SU2 Windows binary from su2code.github.io → `vendor/su2/`
  - Runs `pip install gmsh --target=vendor/gmsh`
  - Downloads ParaView pvpython → `vendor/paraview/`
  - Verifies all executables exist and are runnable

### 3.2 Solver Bridge Wrappers

#### CalculiX (FEA — Structural / Thermal)
- **[NEW]** `kaiju/simulation/calculix_bridge.py`
  - Points to `vendor/calculix/ccx.exe` (NOT system install)
  - Generate `.inp` input decks from PicoGK mesh exports
  - Run CalculiX headless via subprocess
  - Parse `.frd` results (stress, displacement, temperature)
  - Extract stress/displacement as scalar fields

#### SU2 (CFD — Aerodynamics / Flow)
- **[NEW]** `kaiju/simulation/su2_bridge.py`
  - Points to `vendor/su2/SU2_CFD.exe` (NOT system install)
  - Generate `.cfg` configs from geometry
  - Run SU2 headless via subprocess
  - Parse surface pressure, drag, lift coefficients
  - Extract flow fields

#### Gmsh (Meshing)
- **[NEW]** `kaiju/simulation/gmsh_bridge.py`
  - Imports from `vendor/gmsh` (NOT system pip)
  - Take STL from PicoGK → generate volume mesh (tet/hex)
  - Surface classification, boundary layer meshing
  - Mesh quality checks before solver submission
  - Python API: `gmsh.merge()` → `gmsh.model.mesh.generate(3)`

### 3.2 Autonomous Simulation Loop
- **[NEW]** `kaiju/ai_bridge/sim_loop.py`
  - The AI runs simulations WITHOUT asking permission
  - Pipeline: Design → Export STL → Gmsh mesh → CalculiX/SU2 solve → Read results → Import ScalarField → Improve design → Repeat
  - Convergence criteria: stress < yield, weight minimized, safety factor met
  - Generates improvement report each iteration

### 3.3 Field-Driven Design
- **[NEW]** `kaiju/Server/FieldEngine.cs`
  - Import simulation results as ScalarField
  - Distance fields from surfaces
  - Ramp mapping (field value → geometric parameter)
  - Field-driven lattice (vary cell size / beam thickness by stress)
  - Field-driven shell (thicken where stressed, thin where not)
- **[MODIFY]** `kaiju/ai_bridge/diir.py` — Add DIIR classes:
  - `field_driven_lattice`, `field_driven_shell`, `stress_optimized`, `thermal_optimized`

### 🔒 CROSSCHECK GATE 3
> Verify: Full pipeline works end-to-end. Create a bracket → mesh it → run CalculiX → read stress → thicken weak areas → re-simulate → confirm improvement. Fix any solver integration issues.

---

## PHASE 4 — Specialized CEMs
**Goal**: Domain-specific Computational Engineering Models (like Noyron RP, HX, EA).

### 4.1 Kaiju HX — Heat Exchanger CEM
- **[NEW]** `kaiju/cem/heat_exchanger.py`
  - Input: flow rates, temperatures, pressure drop budget, material
  - Generates: TPMS/gyroid heat exchange surfaces, optimized channel routing
  - Uses: thermal simulation (CalculiX) + CFD (SU2) in feedback loop
  - Output: geometry + predicted thermal performance + manufacturing files

### 4.2 Kaiju RP — Rocket/Propulsion CEM
- **[NEW]** `kaiju/cem/rocket_nozzle.py`
  - Input: thrust, propellant, chamber pressure, cooling requirements
  - Generates: nozzle contour, regenerative cooling channels, injector plate
  - Uses: thermal + structural simulation
  - Output: geometry + predicted thrust curve + thermal margins

### 4.3 Kaiju EA — Electric Actuation CEM
- **[NEW]** `kaiju/cem/electric_motor.py`
  - Input: torque, RPM, voltage, cooling method
  - Generates: rotor geometry, stator windings layout, cooling paths
  - Uses: electromagnetic simulation (Elmer, Phase 2 solver stack)

### 4.4 Kaiju General — Structural Components CEM
- **[NEW]** `kaiju/cem/structural.py`
  - Brackets, mounts, housings, enclosures
  - Topology optimization via iterative simulation
  - Input: load cases, mounting points, material, manufacturing method
  - Output: optimized geometry + stress report + weight comparison

### 🔒 CROSSCHECK GATE 4
> Verify: Each CEM generates valid geometry, runs simulations, produces reports. Test HX with a simple counterflow case. Test structural with a loaded bracket.

---

## PHASE 5 — Advanced Features
**Goal**: Scan-to-3D, scheduling, external import, plugin system, context graph.

### 5.1 Scan to 3D
- **[NEW]** `kaiju/caspian/tools/scan_to_3d_tool.py`
  - Input: point cloud (PLY/XYZ) or depth images
  - Poisson surface reconstruction → mesh → PicoGK voxels
  - AI cleans and repairs scan artifacts
  - Integrates with phone LiDAR (via file import) or photogrammetry

### 5.2 External CAD Import
- **[MODIFY]** `kaiju/caspian/tools/kaiju_cad_tool.py`
  - Import: STL, OBJ, 3MF, STEP (via OpenCASCADE headless converter → STL → voxels)
  - Import from web: browser harness searches GrabCAD/Thingiverse, downloads, converts
  - Auto-scale to engineering standards

### 5.3 Scheduling / Autonomous Iteration
- **[NEW]** `kaiju/ai_bridge/scheduler.py`
  - "Build me the most efficient heat sink in 6 hours"
  - Agent plans → designs → simulates → improves → loops until deadline or convergence
  - Progress tracking, intermediate results saved
  - Improvement history with metrics (weight, stress, thermal resistance per iteration)

### 5.4 Context Graph (Massive Upgrade)
- **[MODIFY]** `kaiju/ai_bridge/knowledge_graph.py`
  - Every design feeds back into the graph (Noyron's "virtuous cycle")
  - Cross-reference designs: "this bracket pattern worked well for 500N loads"
  - Material-process compatibility matrix
  - Historical simulation results indexed by geometry class
  - Learning: the more Kaiju designs, the smarter it gets

### 5.5 Plugin / Add-in System
- **[NEW]** `kaiju/plugins/` directory
  - Plugin manifest format (YAML)
  - Caspian tool registry auto-discovers plugins
  - Community add-ins: new DIIR classes, new CEM modules, new TPMS types
  - Python plugin API: register new compilers, rules, simulation bridges

### 🔒 CROSSCHECK GATE 5
> Verify: Import an STL from GrabCAD → convert to voxels → run simulation → improve. Test scheduling with a 30-minute optimization run. Verify plugin loading.

---

## PHASE 6 — GUI (Pure Web App)
**Goal**: Professional browser-based GUI at `localhost:3000`. The other AI builds the initial version. I crosscheck, redesign, and refactor.

### 6.1 Architecture
- **Tech**: Vite + Vanilla HTML/CSS/JS + Three.js (WebGL 3D)
- **3D Engine**: Three.js renders meshes streamed from the C# Geometry Server
- **Communication**: WebSocket to AI Orchestrator (:5051), REST/WebSocket to Geometry Server (:5050)
- **No framework** — vanilla JS with ES modules, no React/Vue/Angular
- **Served locally** — `npm run dev` on port 3000

### 6.2 Project Structure
```
kaiju/gui/
  index.html              ← Main entry point
  index.css               ← Design system (CSS custom properties)
  vite.config.js          ← Dev server config
  package.json            ← Three.js dependency
  src/
    app.js                ← Main app initialization
    viewport/
      scene.js            ← Three.js scene, camera, renderer, orbit controls
      mesh-loader.js      ← Receives mesh data from geometry server, renders
      selection.js        ← Blue Selector — raycasting, click-to-select
      gizmo.js            ← Transform gizmo for selected geometry
    panels/
      node-graph.js       ← Visual workflow editor (nTop-style blocks)
      model-tree.js       ← Hierarchical shape list, drag-reorder
      properties.js       ← Parameters for selected node, sliders, inputs
      ai-bar.js           ← NL command input, history, suggestions
      toolbar.js          ← Shape creation, boolean, lattice, field tools
      export-panel.js     ← STL, OBJ, OpenVDB, 3MF export
      simulation.js       ← FEA/CFD controls, optimization progress
    services/
      ws-client.js        ← WebSocket connection to AI Orchestrator (:5051)
      geometry-client.js  ← REST/WS connection to Geometry Server (:5050)
      mesh-stream.js      ← Streams mesh vertex/face data from C# to Three.js
    utils/
      theme.js            ← Light/dark mode toggle
      keybindings.js      ← Keyboard shortcuts
```

### 6.3 Core Panels

| Panel | Function |
|---|---|
| 3D Viewport | Three.js WebGL rendering, orbit/pan/zoom, raycasting selection |
| Node Graph | Visual workflow editor — drag blocks, connect ports, nTop-style |
| Model Tree | Hierarchical shape list, drag-reorder, rename, visibility toggle |
| Properties | Parameters for selected node — sliders, numeric inputs, dropdowns |
| AI Command Bar | Natural language input, command history, autocomplete suggestions |
| Blue Selector | Click on geometry in viewport → spatial context sent to AI for editing |
| Toolbar | Shape creation, boolean ops, lattice, field, simulation launch buttons |
| Export Panel | STL, OBJ, OpenVDB, 3MF, manufacturing file generation |
| Simulation Panel | FEA/CFD controls, progress bar, result overlays on 3D viewport |

### 6.4 Mesh Streaming Pipeline
```
C# Geometry Server (PicoGK)
  → vox.mshAsMesh()          (voxels → triangle mesh)
  → Extract vertices + faces  (float[], int[])
  → Send via WebSocket/REST   (binary or JSON)
  → Three.js BufferGeometry   (GPU-accelerated rendering)
  → Real-time update on every geometry change
```

### 6.5 Design Aesthetic
Per `dev_support/docs/questions.md`: White/light + dark mode, professional, Linear/Apple/Stripe inspired. Inter + JetBrains Mono. Blue accents. Information-dense.

### 6.6 GUI Build Process
1. Other AI creates initial GUI scaffolding with Vite + Three.js
2. **I crosscheck**: layout correctness, component wiring, data flow
3. **I redesign**: aesthetic polish, animations, micro-interactions, premium feel
4. **I refactor**: CSS architecture, component structure, accessibility

### 🔒 CROSSCHECK GATE 6
> Full UI review: viewport renders geometry from C# server, AI bar sends commands via WebSocket, node graph creates workflows, mesh streaming works in real-time. Full aesthetic audit and redesign pass.

---

## PHASE 7 — nTop Feature Parity + Beyond
**Goal**: Match and exceed nTop's implicit modeling capabilities.

### 7.1 TPMS Library (C# IImplicit implementations)
- Gyroid, Schwarz P, Schwarz D, Diamond, Lidinoid, Neovius, IWP, FRD
- Walled and Solid variants
- Variable cell size via ScalarField

### 7.2 Lattice Types
- Grid, Octet, Tetrahedral, BCC, FCC, Diamond, Kelvin Cell
- Conformal latticing (follow surface curvature)
- Volume latticing (rectangular, cylindrical, spherical)

### 7.3 Advanced Boolean Operations
- Smooth union/subtract/intersect (SDF-based blending via custom IImplicit)
- Variable-radius fillet (field-driven offset)

### 7.4 Modulation System (ShapeKernel)
Already have LineModulation(1D) and SurfaceModulation(2D). Extend:
- 3D volumetric modulation
- Field-driven modulation (simulation results → shape variation)

### 🔒 CROSSCHECK GATE 7
> Verify all TPMS types render correctly. Lattice conformal mapping works. Smooth booleans produce clean geometry.

---

## PHASE 8 — AI Superpowers (Beyond Noyron)
**Goal**: Capabilities Noyron doesn't have. Kaiju's differentiators.

### 8.1 Natural Language → Geometry
"Build a lightweight pressure vessel with gyroid infill that withstands 200 PSI"
→ Caspian → DIIR → Rules → gRPC → PicoGK → Simulate → Improve → Done

### 8.2 Multi-Modal Input
- Text description → geometry
- Sketch/image → geometry (Caspian vision tools)
- Reference photo → "make something like this" (browser harness + vision)
- Voice → geometry (Caspian TTS/STT)

### 8.3 Self-Improving Design Platform
Every design Kaiju produces feeds back into the knowledge graph. The more it builds, the smarter it gets. This is the "virtuous cycle" from LEAP 71's philosophy — but AI-accelerated.

### 8.4 Blue Selector (Spatial AI Context)
Click on geometry → "make this section hollow and add cooling channels" → AI gets 3D spatial context → targeted edit on specific region

### 8.5 Collaborative Multi-CEM
Chain CEMs together: design a rocket nozzle (RP) → design its cooling system (HX) → validate structural integrity (Structural) → all autonomous.

### 🔒 CROSSCHECK GATE 8
> End-to-end test: NL prompt → geometry → simulation → improvement → export. Full pipeline verification.

---

## Execution Priority

| Phase | What | Blocker? | Who Builds | Crosscheck |
|---|---|---|---|---|
| **1** | Engine + gRPC bridge | 🔴 YES | Other AI | I verify compilation + gRPC works |
| **2** | CEM Core (GSL, Auditor, Prediction) | 🔴 YES | Other AI | I verify DIIR correctness + rule engine |
| **3** | Simulation (CalculiX + SU2 + Gmsh) | 🟡 HIGH | Other AI | I verify solver pipeline end-to-end |
| **4** | Specialized CEMs (HX, RP, EA) | 🟡 HIGH | Other AI | I verify each CEM produces valid output |
| **5** | Advanced Features (Scan, Schedule, Plugins) | 🟢 MEDIUM | Other AI | I verify feature completeness |
| **6** | GUI (Web App — Vite + Three.js) | 🟢 MEDIUM | Other AI builds → **I redesign** | I do full aesthetic + UX overhaul |
| **7** | nTop feature parity | 🟢 MEDIUM | Other AI | I verify geometry correctness |
| **8** | AI Superpowers | 🟢 MEDIUM | Other AI | I verify NL → geometry pipeline |

---

## Solver Setup (All Vendored — No System Installs)

Everything lives inside `kaiju/vendor/`. The AI runs `kaiju/simulation/setup_solvers.py` which:

```
1. Downloads CalculiX binary     → kaiju/vendor/calculix/ccx.exe
2. Downloads SU2 binary          → kaiju/vendor/su2/SU2_CFD.exe
3. pip install gmsh              → kaiju/vendor/gmsh/
4. Downloads ParaView pvpython   → kaiju/vendor/paraview/
5. Copies PicoGKnative.dll       → kaiju/vendor/picogk_native/
```

Advanced solvers (Phase 2 stack, added later):
```
6. pip install pyprecice         → kaiju/vendor/precice/
7. pip install fenics-dolfinx    → kaiju/vendor/fenics/
8. Downloads Elmer binary        → kaiju/vendor/elmer/
```

---

## What Makes Kaiju > Noyron

| Capability | Noyron | Kaiju |
|---|---|---|
| Geometry engine | PicoGK (same) | PicoGK (same) |
| Shape library | ShapeKernel (same) | ShapeKernel (same) |
| Design logic | Hardcoded C# CEMs | AI-driven + rule engine + DIIR compiler |
| Natural language | ❌ None | ✅ Caspian multi-LLM agent |
| Autonomous improvement | Manual iteration | ✅ Automated sim→improve loop |
| Web research | ❌ None | ✅ Browser harness, GrabCAD search |
| Scan to 3D | ❌ None | ✅ Point cloud → voxels |
| Plugin ecosystem | ❌ Proprietary | ✅ Open plugin system |
| Scheduling | ❌ None | ✅ "Optimize this in 6 hours" |
| Multi-modal input | ❌ None | ✅ Text, image, voice, sketch |
| Self-improving | Manual code updates | ✅ Knowledge graph feedback loop |
| GUI | ❌ CLI only | ✅ Professional Web App (Three.js + Vite) |
| Cost | $$$$ enterprise | Open source |
