# KAIJU MEGA UPGRADE PLAN
## The Biggest Phase Plan in Kaiju History

> **Purpose**: This is the definitive, exhaustive upgrade plan for the Kaiju LCEM platform. It covers every system, every file, every GUI panel, and every integration point. An AI agent will execute Phases 1–6. Phase 7 contains future capabilities that are **OFF LIMITS** — they are for later discussion between the user and their development partner.

---

## Current System Inventory

Before any work begins, the AI must understand the full topology:

| Layer | Location | Key Files |
|---|---|---|
| **C# Geometry Server** | `kaiju/Server/` | `GeometryServer.cs`, `GeometryStore.cs`, `GeometryStore.Phase7.cs`, `CommandDispatcher.cs`, `FieldEngine.cs` |
| **C# Voxel Engine** | `kaiju/Voxel/` | PicoGK wrappers, SDF implicit kernels |
| **C# Shape Kernel** | `kaiju/GeoShape/` | BaseShapes, Lattice, Modulations, Splines |
| **Proto Definitions** | `kaiju/proto/` | `kaiju.proto` gRPC service contract |
| **Python AI Bridge** | `kaiju/ai_bridge/` | `ai_orchestrator.py` (384KB), `diir.py` (151KB), `knowledge_graph.py`, `sim_loop.py`, `simulation_runner.py`, `design_memory.py`, `templates_db.py`, `plugin_system.py`, + 14 crosscheck scripts |
| **Simulation Solvers** | `kaiju/simulation/` | `calculix_bridge.py`, `su2_bridge.py`, `gmsh_bridge.py`, `setup_solvers.py` |
| **Specialized CEMs** | `kaiju/cem/` | `heat_exchanger.py`, `rocket_nozzle.py`, `electric_motor.py`, `structural.py` |
| **Caspian (currently "Caspian") Agent** | `kaiju/caspian/` | `run_agent.py` (765KB), `caspian_state.py` (116KB), `caspian_constants.py`, `caspian_logging.py`, `caspian_time.py`, `caspian_cli/` (59 files), `agent/` (48 files), `tools/` (62 files), `gateway/` (16 files), `browser_harness/`, `skills/`, `plugins/`, `providers/` |
| **Web GUI** | `kaiju/gui/` | Vite + Three.js, `src/app.js` (50KB), 13 panels, 6 pages, 11 services, 4 viewport modules, 16 settings sub-panels |
| **Plugins** | `kaiju/plugins/` | `ribbed_plate_plugin/` |
| **Start Script** | `start-kaiju.ps1` | PowerShell orchestrator |

---

## PHASE 1 — CODEBASE HYGIENE & ORGANIZATION
**Priority**: 🔴 CRITICAL — Do this first before touching any logic

### 1.1 Consolidate All Test Scripts Into One Folder

Create `kaiju/tests/` and move every crosscheck/test script there:

**Files to move:**
- `kaiju/ai_bridge/phase2_crosscheck.py` → `kaiju/tests/phase2_crosscheck.py`
- `kaiju/ai_bridge/phase4_crosscheck.py` → `kaiju/tests/phase4_crosscheck.py`
- `kaiju/ai_bridge/phase5_crosscheck.py` → `kaiju/tests/phase5_crosscheck.py`
- `kaiju/ai_bridge/phase6_crosscheck.py` → `kaiju/tests/phase6_crosscheck.py`
- `kaiju/ai_bridge/phase7_crosscheck.py` → `kaiju/tests/phase7_crosscheck.py`
- `kaiju/ai_bridge/phase8_crosscheck.py` → `kaiju/tests/phase8_crosscheck.py`
- `kaiju/ai_bridge/phase9a_crosscheck.py` → `kaiju/tests/phase9a_crosscheck.py`
- `kaiju/ai_bridge/phase9b_crosscheck.py` → `kaiju/tests/phase9b_crosscheck.py`
- `kaiju/ai_bridge/phase9c_crosscheck.py` → `kaiju/tests/phase9c_crosscheck.py`
- `kaiju/ai_bridge/phase9d_crosscheck.py` → `kaiju/tests/phase9d_crosscheck.py`
- `kaiju/ai_bridge/phase9e_crosscheck.py` → `kaiju/tests/phase9e_crosscheck.py`
- `kaiju/ai_bridge/phase9f_crosscheck.py` → `kaiju/tests/phase9f_crosscheck.py`
- `kaiju/ai_bridge/phase9g_crosscheck.py` → `kaiju/tests/phase9g_crosscheck.py`
- `kaiju/ai_bridge/phase9h_crosscheck.py` → `kaiju/tests/phase9h_crosscheck.py`
- `kaiju/ai_bridge/rule_test.py` → `kaiju/tests/rule_test.py`

**Also move test report files:**
- `kaiju/ai_bridge/phase6_report.json` → `kaiju/tests/reports/phase6_report.json`
- `kaiju/ai_bridge/phase7_report.json` → `kaiju/tests/reports/phase7_report.json`
- `kaiju/ai_bridge/phase8_report.json` → `kaiju/tests/reports/phase8_report.json`

**Also move log files:**
- `kaiju/ai_bridge/orchestrator.stderr.log` → `kaiju/logs/orchestrator.stderr.log`
- `kaiju/ai_bridge/orchestrator.stdout.log` → `kaiju/logs/orchestrator.stdout.log`
- `kaiju/ai_bridge/phase8_orchestrator.stderr.log` → `kaiju/logs/phase8_orchestrator.stderr.log`
- `kaiju/ai_bridge/phase8_orchestrator.stdout.log` → `kaiju/logs/phase8_orchestrator.stdout.log`

**Create:**
- `kaiju/tests/__init__.py`
- `kaiju/tests/run_all.py` — A master test runner that discovers and executes all test scripts
- `kaiju/logs/` directory (if not already existing)

**After moving:** Update all `sys.path` and `import` references inside those test files so they still resolve correctly from the new `kaiju/tests/` location.

### 1.2 Clean Up Artifact Directories

Move phase artifact directories into a single archive:

- `kaiju/phase7_artifacts/` → `kaiju/archive/phase7_artifacts/`
- `kaiju/phase8_artifacts/` → `kaiju/archive/phase8_artifacts/`
- `kaiju/phase9a_artifacts/` through `kaiju/phase9h_artifacts/` → `kaiju/archive/phase9X_artifacts/`

### 1.3 Full Codebase Error Crosscheck (Round 1)

Before any feature work, the AI must:

1. **Python syntax check** — Run `python -m py_compile` on every `.py` file in `kaiju/ai_bridge/`, `kaiju/simulation/`, `kaiju/cem/`, `kaiju/plugins/`
2. **C# build check** — Run `dotnet build` from `kaiju/` to verify the C# server compiles cleanly
3. **GUI build check** — Run `npm run build` from `kaiju/gui/` to verify the Vite bundle compiles
4. **Fix any errors found** — Document each error and the fix applied
5. **Store results** — Write a `kaiju/tests/reports/phase1_hygiene_report.json` with all findings

### 1.4 Move Stray Files

- Move `kaiju/1. What Kaiju Could Become (The Ult.txt` → `kaiju/docs/vision.txt`
- Move `kaiju/SKILL.md` → `kaiju/docs/SKILL.md`

**Acceptance Criteria:** `kaiju/ai_bridge/` contains ONLY functional Python source files. No test scripts, no log files, no JSON reports. All tests runnable from `kaiju/tests/run_all.py`. C#, Python, and GUI all compile cleanly.

---

## PHASE 2 — CASPIAN → CASPIAN RENAME
**Priority**: 🔴 CRITICAL — Must happen before integration work

### 2.1 Directory Rename
create a python script `rebrand.py` in `kaiju/` use the caspian_rebrand.py as a reference to do this 

- Rename `kaiju/caspian/` → `kaiju/caspian/`

### 2.2 File Renames Inside Caspian

Inside the renamed `kaiju/caspian/` directory:

| Old Name | New Name |
|---|---|
| `caspian` (executable script) | `caspian` |
| `caspian_constants.py` | `caspian_constants.py` |
| `caspian_logging.py` | `caspian_logging.py` |
| `caspian_state.py` | `caspian_state.py` |
| `caspian_time.py` | `caspian_time.py` |
| `caspian_cli/` | `caspian_cli/` |

### 2.3 Content Replacements — Inside Caspian

use the `rebrand.py` script to do this:

| Find | Replace |
|---|---|
| `caspian_constants` | `caspian_constants` |
| `caspian_logging` | `caspian_logging` |
| `caspian_state` | `caspian_state` |
| `caspian_time` | `caspian_time` |
| `caspian_cli` | `caspian_cli` |
| `from caspian` | `from caspian` |
| `import caspian` | `import caspian` |
| `"caspian"` (in strings/UI labels) | `"caspian"` |
| `'caspian'` (in strings/UI labels) | `'caspian'` |
| `Caspian` (in comments/docs/strings) | `Caspian` |
| `CASPIAN` (in constants) | `CASPIAN` |
| `get_caspian_home` | `get_caspian_home` |

> **CAUTION**: Do NOT blindly replace substrings inside larger words (e.g., "heroes" contains "caspian"). Use word-boundary-aware replacements.

### 2.4 Content Replacements — Outside Caspian

Update references across the rest of the Kaiju codebase:
use the `rebrand.py` script to do this:

**Files in `kaiju/ai_bridge/`:**
- `ai_orchestrator.py` — All `from caspian_cli`, `from caspian_constants`, `from caspian_state`, `from caspian_logging` imports
- `plugin_system.py` — Any `caspian` references
- `templates_db.py` — Any `caspian` references
- `multimodal_design.py` — Any `caspian` references

**Files in `kaiju/gui/src/`:**
- `pages/auth.js`, `pages/plugins.js`, `pages/settings.js`, `pages/skills.js`
- `panels/plugins-panel.js`
- `panels/settings/cron.js`, `doctor.js`, `logs.js`, `platforms.js`, `providers.js`, `tools.js`

**Root files:**
- `implementation_plan.md` — Replace `CASPIAN` / `Caspian` references
- `caspian_gui_migration_plan.md` — Rename to `caspian_gui_migration_plan.md`
- `start-kaiju.ps1` — Update any `caspian` references

**Test files in `kaiju/tests/`:**
- All moved test scripts — Update `caspian` imports

### 2.5 Python sys.path Updates

The `ai_orchestrator.py` and other bridge files add `caspian/` to `sys.path`. Update ALL such paths:

```python
# OLD:
CASPIAN_DIR = PROJECT_ROOT / "caspian"
# NEW:
CASPIAN_DIR = PROJECT_ROOT / "caspian"
```

### 2.6 Verification

After all renames:
1. `python -m py_compile kaiju/ai_bridge/ai_orchestrator.py` — Must pass
2. `python -m py_compile kaiju/caspian/caspian_constants.py` — Must pass
3. `dotnet build` from `kaiju/` — Must pass
4. `npm run build` from `kaiju/gui/` — Must pass
5. Write `kaiju/tests/reports/phase2_rename_report.json`

**Acceptance Criteria:** Zero references to "caspian" remain anywhere in the active codebase. All compilation checks pass.

---

## PHASE 3 — DEEP CASPIAN INTEGRATION
**Priority**: 🟡 HIGH — Wire Caspian's powerful unused subsystems into Kaiju

### 3.1 Audit Caspian Subsystems Not Yet Integrated

The AI must audit every Caspian directory and identify what is **not currently wired** into the Kaiju AI Orchestrator's WebSocket event loop:

| Caspian Subsystem | Location | What It Does |
|---|---|---|
| **Browser Harness** | `caspian/browser_harness/` | Headless browser automation, web scraping, page interaction |
| **MCP Server** | `caspian/mcp_serve.py` | Model Context Protocol server for external tool integration |
| **Memory Manager** | `caspian/agent/memory_manager.py` + `memory_provider.py` | Persistent AI conversation memory and context recall |
| **Context Compressor** | `caspian/agent/context_compressor.py` | Trajectory compression for long conversations |
| **Credential Pool** | `caspian/agent/credential_pool.py` | Multi-provider API key management with rotation |
| **Image Generation** | `caspian/agent/image_gen_provider.py` + `image_gen_registry.py` | AI image generation (DALL-E, Midjourney, etc.) |
| **Voice Mode** | `caspian/tools/voice_mode.py` + `tts_tool.py` + `transcription_tools.py` | Voice input/output, TTS, Whisper transcription |
| **Vision Tools** | `caspian/tools/vision_tools.py` | Image analysis, screenshot interpretation |
| **Web Search** | `caspian/tools/web_tools.py` | Web search, page reading, URL content extraction |
| **Curator** | `caspian/agent/curator.py` | Intelligent file discovery and project understanding |
| **ACP Adapter** | `caspian/acp_adapter/` | Agent Communication Protocol for multi-agent systems |
| **Insights Engine** | `caspian/agent/insights.py` | Analytics and usage pattern insights |
| **Checkpoint Manager** | `caspian/tools/checkpoint_manager.py` | Design version checkpointing and rollback |
| **Todo Tool** | `caspian/tools/todo_tool.py` | Task management and tracking |
| **Optional Skills** | `caspian/optional-skills/` (16 categories) | Research, security, finance, health, devops, etc. |

### 3.2 Wire Browser Harness Into Orchestrator

Add WebSocket handler `type: "browser_action"` in `ai_orchestrator.py`:
- `navigate`, `scrape`, `screenshot`
- Results via `type: "browser_result"`

### 3.3 Wire Memory System Into Orchestrator

Add handlers: `memory_store`, `memory_recall`, `memory_list`
Results via `type: "memory_result"`

### 3.4 Wire Voice/Transcription Into Orchestrator

Add handlers: `voice_transcribe`, `voice_synthesize`
Results via `type: "voice_result"`

### 3.5 Wire Web Search Into Orchestrator

Add handlers: `web_search`, `web_read`
Results via `type: "web_result"`

### 3.6 Wire Image Generation Into Orchestrator

Add handler: `generate_image`
Results via `type: "image_result"` with base64 data

### 3.7 Wire Checkpoint System Into Orchestrator

Add handlers: `checkpoint_save`, `checkpoint_list`, `checkpoint_restore`
Results via `type: "checkpoint_result"`

### 3.8 Wire Todo/Task System Into Orchestrator

Add handlers: `todo_add`, `todo_list`, `todo_complete`
Results via `type: "todo_result"`

### 3.9 Expose Optional Skills Library

Add handlers: `optional_skills_list`, `optional_skill_activate`
Results via `type: "optional_skills_result"`

### 3.10 Verification

1. Compile `ai_orchestrator.py` — Must pass
2. Verify each handler responds correctly
3. Write `kaiju/tests/reports/phase3_integration_report.json`

**Acceptance Criteria:** Every major Caspian subsystem is reachable via WebSocket from the GUI.

---

## PHASE 4 — ADVANCED SOLVER & ENGINE CAPABILITIES
**Priority**: 🟡 HIGH — Expand Kaiju's physics abilities

### 4.1 Transient Dynamic Solver

Extend `kaiju/simulation/calculix_bridge.py`:
- Add `solve_transient_dynamic()` with `*DYNAMIC` step cards
- Support time-dependent loading (`*AMPLITUDE`)
- Return time-series data

### 4.2 Topology Optimization

Create `kaiju/simulation/topology_optimizer.py`:
- SIMP method implementation
- Iterative material removal based on stress
- Returns optimized density field for C# FieldEngine

### 4.3 Thermal-Fluid Coupling (CHT)

Extend `kaiju/simulation/su2_bridge.py`:
- Add CHT solve mode coupling SU2 fluid with CalculiX thermal
- Iterative boundary condition exchange until convergence

### 4.4 G-Code / Toolpath Generation

Create `kaiju/manufacturing/toolpath_generator.py`:
- STL → 3-axis CNC G-Code and 3D printer G-Code
- Layer slicing, infill patterns (grid, honeycomb, gyroid)
- Estimated time, material usage, cost calculation

### 4.5 Kinematic Assembly Solver (Foundation)

Create `kaiju/simulation/kinematics_bridge.py`:
- Joint definitions (revolute, prismatic, fixed, ball)
- Forward/inverse kinematics
- Animation keyframe export

### 4.6 Material Database Expansion

Expand `kaiju/ai_bridge/knowledge_graph.py`:
- 50+ materials with full property sets
- Category filtering, comparison tool
- Accessible from AI command bar

### 4.7 Wire New Solvers Into Orchestrator

Add WebSocket handlers: `solve_transient`, `solve_topology`, `solve_cht`, `generate_toolpath`

### 4.8 Verification

Write tests: `test_transient_solver.py`, `test_topology_optimizer.py`, `test_toolpath_generator.py`, `test_kinematics.py`, `test_material_db.py`

**Acceptance Criteria:** All new solvers functional and callable from GUI via WebSocket.

---

## PHASE 5 — GUI PANELS & VISUAL SECTORS
**Priority**: 🔴 CRITICAL — Top priority visual upgrade

### 5.1 New GUI Panels to Create

Create in `kaiju/gui/src/panels/`:

| Panel File | Purpose | Visual Elements |
|---|---|---|
| `modal-panel.js` | Modal analysis results | Frequency spectrum chart, mode shape thumbnails, frequency table |
| `coupled-panel.js` | Coupled thermo-mechanical | Dual-axis chart (stress + temp), thermal heatmap bar, displacement toggle |
| `topology-panel.js` | Topology optimization | Iteration progress, density preview, volume fraction gauge, convergence graph |
| `toolpath-panel.js` | Manufacturing toolpath | Layer slider, time/cost display, infill selector, G-Code preview |
| `memory-panel.js` | AI memory browser | Searchable list, entry cards with tags, add/delete buttons |
| `browser-panel.js` | Browser harness | URL input, page preview, scrape results, screenshot viewer |
| `voice-panel.js` | Voice controls | Mic button, waveform visualizer, transcript display, TTS playback |
| `web-search-panel.js` | Web search | Search input, result cards, "read page" button |
| `checkpoint-panel.js` | Design versions | Timeline, restore button, diff preview, auto-save toggle |
| `todo-panel.js` | Task tracker | Task list, checkboxes, priority badges, progress bar |
| `assembly-panel.js` | Kinematic assembly | Joint list, animation controls, angle sliders, torque readout |
| `material-browser.js` | Material database | Category tabs, property cards, comparison mode, search |
| `image-gen-panel.js` | AI image generation | Prompt input, image preview, style selector, save button |

### 5.2 Existing Panels Needing Upgrades

| Panel | What to Add |
|---|---|
| `cfd-panel.js` | CHT temperature overlay toggle, streamline color mapping |
| `fea-panel.js` | Transient time-step slider, dynamic animation playback, fatigue indicator |
| `simulation.js` | Cards/buttons for: Modal, Coupled, Topology Opt, Transient |
| `generative-ui.js` | Material selector from knowledge graph |
| `plugins-panel.js` | Replace "caspian" → "caspian" branding |
| `model-tree.js` | Checkpoint indicators (star icons) |
| `toolbar.js` | Buttons: Voice Mode, Web Search, Memory, Checkpoints |
| `node-graph.js` | Kinematic joint nodes, animation timeline |
| `export-panel.js` | G-Code export option, toolpath preview |
| `properties.js` | Full material property display from knowledge graph |

### 5.3 New Settings Sub-Panels

Create in `kaiju/gui/src/panels/settings/`:

| File | Purpose |
|---|---|
| `voice.js` | Voice settings: TTS voice, Whisper model, auto-transcribe |
| `memory.js` | Memory settings: max entries, auto-save, export/import |
| `manufacturing.js` | Manufacturing: printer specs, CNC profiles, material costs |

### 5.4 New Service Clients

Create in `kaiju/gui/src/services/`:

| File | Purpose |
|---|---|
| `voice-client.js` | WebSocket audio streaming |
| `memory-client.js` | Memory CRUD via WebSocket |
| `checkpoint-client.js` | Checkpoint operations |
| `browser-client.js` | Browser harness commands |
| `manufacturing-client.js` | Toolpath and G-Code requests |

### 5.5 Viewport Enhancements

| File | Enhancement |
|---|---|
| `scene.js` | Per-vertex color for scalar field heatmaps, transient animation loop, assembly joint gizmos |
| `mesh-loader.js` | Scalar field color mapping (viridis, rainbow, thermal), wireframe overlay |
| `gizmo.js` | Measurement ruler gizmo, angular measurement arc |
| `selection.js` | Face selection mode, multi-select with Ctrl+Click |

### 5.6 CSS Theme Updates

Update `kaiju/gui/index.css`:
- Styles for all new panels
- Voice waveform animation keyframes
- Manufacturing infill preview sprites
- Rename all "caspian" color tokens → "caspian"

### 5.7 App.js Integration

Update `kaiju/gui/src/app.js`:
- Import all new panels
- Add WebSocket handlers for all new message types
- Panel activation logic and keyboard shortcuts

### 5.8 Page Updates

- `dashboard.js` — Status cards for Memory, Checkpoints, Tasks, Voice
- `settings.js` — Navigation for new settings sub-panels
- All pages — Replace "caspian" branding → "caspian"

### 5.9 Verification

1. `npm run build` — Must compile
2. Visual render check for each panel
3. Write `kaiju/tests/reports/phase5_gui_report.json`

**Acceptance Criteria:** Every new panel renders, connects to WebSocket, displays data. No broken imports. All "caspian" → "caspian".

---

## PHASE 6 — SYSTEM HARDENING & FINAL CROSSCHECK
**Priority**: 🟡 HIGH — Final quality gate

### 6.1 Update start-kaiju.ps1

- Updated ASCII art with "CASPIAN" as AI backbone name
- Add health checks for each service (HTTP ping with retry)
- Add `Caspian Agent` as a service node if separate process
- Add `--skip-gui` and `--skip-agent` flags
- Remove all "caspian" references

### 6.2 Full Codebase Error Crosscheck (Round 2 — Final)

1. Python compile: every `.py` in `ai_bridge/`, `simulation/`, `cem/`, `caspian/`, `plugins/`, `tests/`, `manufacturing/`
2. C# build: `dotnet build`
3. GUI build: `npm run build`
4. Import verification: grep for `from caspian`, `import caspian` — must find zero
5. Dead code identification

### 6.3 Master Test Suite

Create `kaiju/tests/run_all.py`:
- Discovers all test files
- Runs with unittest/pytest
- Outputs `kaiju/tests/reports/final_crosscheck_report.json`

### 6.4 Integration Smoke Test

Create `kaiju/tests/smoke_test.py`:
- Start orchestrator subprocess
- Connect via WebSocket
- Send test message for each handler type
- Verify response
- Report pass/fail

### 6.5 Documentation

Create/update `kaiju/docs/`:
- `architecture.md` — System diagram with Caspian
- `api_reference.md` — Full WebSocket API reference
- `gui_panels.md` — Panel descriptions
- `solver_reference.md` — Solver usage guide

### 6.6 Final Verification

All files compile, all tests pass, no "caspian" references, documentation complete.

**Acceptance Criteria:** Kaiju is production-ready. The AI's work is done.

---

## PHASE 7 — FUTURE CAPABILITIES (🚫 DO NOT IMPLEMENT)

> **STOP HERE.** These are NOT to be implemented. They are for future discussion only.

### 7.1 Organic Topology Optimization (Adjoint Solvers)
Bone-like geometry growth using adjoint FEA/CFD sensitivity gradients.

### 7.2 Holographic WebXR & Spatial Computing
WebXR for Apple Vision Pro / Meta Quest with real-time 3D CFD manipulation.

### 7.3 Digital Twin IoT Telemetry Sync
Live sensor data from physical hardware into viewport with anomaly detection.

### 7.4 Real-Time Video to Fixed CAD
Webcam 3D reconstruction of broken parts with autonomous AI repair design.

### 7.5 Automated Factory & CNC 5-Axis Toolpathing
Full 5-axis CNC simulation with collision detection and cost/carbon quoting.

### 7.6 Kinematic Assembly AI (Full Multi-Body Dynamics)
Planetary gear design, bearing selection, friction modeling, rigid-body physics.

### 7.7 Medical & Bio-Mechanical Engineering (Osseointegration)
CT/MRI import, custom implants with variable-porosity TPMS lattices.

### 7.8 Acoustic & Electromagnetic Metamaterials
FDTD electromagnetic solvers and acoustic FEM for baffles and RF metamaterials.

### 7.9 Programmable Matter (4D Printing)
Shape-memory alloy materials that self-fold under thermal/electrical stimuli.

### 7.10 Automated Patent & Compliance Auditing
NLP patent search and ISO/ASTM/FAA regulatory compliance engines.

### 7.11 Material Science AI (Custom Alloy Generation)
Deep learning material property prediction and alloy composition optimization.

---

## Summary — What the AI Must Do (Phases 1–6)

| Phase | Effort | Files Created | Files Modified | Tests Written |
|---|---|---|---|---|
| Phase 1 | Medium | 3 | ~20 | 1 |
| Phase 2 | Large | 0 | ~80+ | 1 |
| Phase 3 | Large | 0 | ai_orchestrator.py + wiring | 1 |
| Phase 4 | Very Large | 3 new modules | 3 existing + simulation_runner | 5 |
| Phase 5 | Very Large | 21 (13 panels + 5 services + 3 settings) | 15+ existing | 1 |
| Phase 6 | Medium | 4 (tests + docs) | start-kaiju.ps1 | 2 |

**Total new files**: ~31
**Total modified files**: ~120+
**Total test scripts**: ~11

> **IMPORTANT**: After Phase 6 is complete, the user and their development partner will take over for the **GUI visual polish and redesign** — adding premium aesthetics, advanced visual sectors, micro-animations, and a complete UI overhaul to make Kaiju look and feel like a world-class engineering platform.
