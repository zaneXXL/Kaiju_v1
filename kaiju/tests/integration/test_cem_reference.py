from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = PROJECT_ROOT.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from cem_library.advanced_heat_exchanger import design_helix_heat_exchanger
from cem_library.advanced_lattice import design_advanced_lattice
from cem_library.metamaterial import design_metamaterial
from cem_library.propulsion import design_propulsion_stack
from cem_library.wheel_design import design_rover_wheel


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def read_rel(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def main() -> None:
    propulsion = design_propulsion_stack({"thrust_n": 1500, "chamber_pressure_bar": 32})
    heatx = design_helix_heat_exchanger({"turns": 7, "length_mm": 140})
    lattice = design_advanced_lattice({"cell_array": {"size_x_mm": 90, "cell_size_mm": 9}, "lattice_type": {"topology": "octet"}})
    metamaterial = design_metamaterial({"rings": 5, "radius_mm": 60})
    wheel = design_rover_wheel({"outer_radius_mm": 95, "spoke_count": 20})

    designs = {
        "propulsion": propulsion,
        "heat_exchanger": heatx,
        "advanced_lattice": lattice,
        "metamaterial": metamaterial,
        "wheel": wheel,
    }

    for key, design in designs.items():
        assert_true(bool(design.get("summary")), f"{key} missing summary")
        assert_true(bool(design.get("commands")), f"{key} missing executable commands")
        assert_true(bool(design.get("reference_sources")), f"{key} missing reference source list")

    assert_true(propulsion["physics"]["throat_radius_mm"] > 0, "propulsion throat radius not computed")
    assert_true(heatx["thermal"]["effectiveness"] > 0, "HelixHeatX effectiveness not computed")
    assert_true({"ICellArray", "ILatticeType", "IBeamThickness"} <= set(lattice["interfaces"]), "lattice interfaces missing")
    assert_true(lattice["commands"][0]["type"] in {"lattice.cell_array", "lattice.conformal_array"}, "lattice command alias not emitted")
    assert_true(len(metamaterial["wireframe"]["points"]) > 0 and len(metamaterial["wireframe"]["beams"]) > 0, "metamaterial wireframe empty")
    assert_true(len(wheel["layers"]) >= 1, "wheel layers not generated")

    dispatcher = read_rel("kaiju/core/engine/CommandDispatcher.cs")
    for token in ("lattice.cell_array", "lattice.advanced", "lattice.conformal_array", "GetObject"):
        assert_true(token in dispatcher, f"CommandDispatcher missing {token}")

    orchestrator = read_rel("kaiju/ai_bridge/ai_orchestrator.py")
    for token in ("reference_cem_catalog", "reference_cem_design", "_reference_cem_design", "lattice.cell_array"):
        assert_true(token in orchestrator, f"orchestrator missing {token}")

    app = read_rel("kaiju/gui/src/app.js")
    for token in ("createReferenceCemPanel", "reference-cem-panel", "reference_cem_catalog", "reference_cem_result"):
        assert_true(token in app, f"GUI app missing {token}")

    css_entry = read_rel("kaiju/gui/index.css")
    assert_true("10-cem-reference-panel.css" in css_entry, "CSS entry missing Reference CEM import")
    panel_css = read_rel("kaiju/gui/src/styles/10-cem-reference-panel.css")
    assert_true(".reference-cem-panel" in panel_css, "Reference CEM CSS missing panel styles")

    templates = read_rel("kaiju/ai_bridge/templates_db.py")
    for token in ("reference_propulsion_stack", "helix_heatx_reference_core", "penrose_metamaterial_panel", "rover_wheel_reference"):
        assert_true(token in templates, f"template db missing {token}")

    docs = read_rel("kaiju/docs/api_reference.md")
    assert_true("Phase 9 Reference CEM Messages" in docs, "API docs missing Phase 9 section")

    report = {
        "phase": 9,
        "status": "passed",
        "modules": {key: design.get("summary") for key, design in designs.items()},
        "command_types": sorted({cmd["type"] for design in designs.values() for cmd in design.get("commands", [])}),
    }
    report_dir = PROJECT_ROOT / "tests" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "upgrade_phase9_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
