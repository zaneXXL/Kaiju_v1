# Kaiju Solver Reference

## Structural And Modal

`simulation/calculix_bridge.py` wraps CalculiX workflows. It supports:

- Static structural solves through `solve_structural`.
- Modal sweeps through `solve_modal`.
- Coupled thermo-mechanical runs through `solve_coupled_thermo_mechanical`.
- Transient dynamic runs through `solve_transient_dynamic` with `*DYNAMIC`, `*AMPLITUDE`, and time-series output.

GUI entry points: `solve_fea`, `solve_modal`, `solve_coupled`, and `solve_transient`.

## CFD And CHT

`simulation/su2_bridge.py` provides:

- External flow solving through `solve_external_flow`.
- Conjugate heat transfer through `solve_cht_coupled`, exchanging wall/interface temperature state until convergence or iteration limit.

GUI entry points: `solve_cfd` and `solve_cht`.

## Topology Optimization

`simulation/topology_optimizer.py` implements a practical SIMP-style density optimizer. Inputs can be a stress-field path or an inline sample payload. Outputs include a density field path, final volume fraction, retained sample count, and iteration history.

GUI entry point: `solve_topology`.

## Manufacturing

`manufacturing/toolpath_generator.py` creates printer/CNC-style G-Code previews and estimates time, material, and cost. Supported infill modes include grid, honeycomb, and gyroid.

GUI entry point: `generate_toolpath`.

## Kinematics

`simulation/kinematics_bridge.py` supports revolute/prismatic/fixed/ball-style joint descriptions, forward kinematics, inverse planar solving, and animation-friendly keyframe payloads.

GUI entry point: `solve_kinematics`.

## Materials

`ai_bridge/knowledge_graph.py` contains the expanded material database. Use `materials_list` for category/search and `materials_compare` for side-by-side material evaluation.
