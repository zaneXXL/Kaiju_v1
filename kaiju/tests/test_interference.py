from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from design_interrogation import mass_properties_from_payload
from interference_checker import InterferenceChecker, interference_payload_from_components


REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "upgrade_phase5_report.json"


def box_payload(object_id: str, minimum: tuple[float, float, float], maximum: tuple[float, float, float]) -> dict:
    return {
        "objectId": object_id,
        "label": object_id,
        "bounds": {
            "min": {"x": minimum[0], "y": minimum[1], "z": minimum[2]},
            "max": {"x": maximum[0], "y": maximum[1], "z": maximum[2]},
        },
        "volume_cubic_mm": max(0.0, maximum[0] - minimum[0]) * max(0.0, maximum[1] - minimum[1]) * max(0.0, maximum[2] - minimum[2]),
    }


def write_report(payload: dict) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    existing = {}
    if REPORT_PATH.exists():
        existing = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    checks_by_name = {item.get("name", str(index)): item for index, item in enumerate(existing.get("checks", []))}
    for item in payload.get("checks", []):
        checks_by_name[item.get("name", str(len(checks_by_name)))] = item
    checks = list(checks_by_name.values())
    existing.update(payload)
    existing["checks"] = checks
    existing["phase"] = "upgrade_v2_phase5"
    existing["passed"] = all(item.get("passed", False) for item in checks)
    REPORT_PATH.write_text(json.dumps(existing, indent=2), encoding="utf-8")


def test_interference_detection() -> dict:
    checker = InterferenceChecker.from_components([
        box_payload("shape_a", (0, 0, 0), (10, 10, 10)),
        box_payload("shape_b", (5, 5, 5), (15, 15, 15)),
        box_payload("shape_c", (12, 0, 0), (22, 10, 10)),
    ], clearance_warning_mm=3.0)
    collision = checker.check_pair("shape_a", "shape_b").to_dict()
    clearance = checker.check_pair("shape_a", "shape_c").to_dict()

    assert collision["type"] == "interference"
    assert collision["severity"] == "critical"
    assert collision["volume_mm3"] == 125.0
    assert collision["min_clearance_mm"] < 0
    assert clearance["type"] == "clearance"
    assert clearance["min_clearance_mm"] == 2.0
    assert clearance["severity"] == "warning"
    return {"name": "interference_collision_and_clearance", "passed": True, "collision": collision, "clearance": clearance}


def test_interference_payload_overlays() -> dict:
    payload = interference_payload_from_components([
        box_payload("part_001", (0, 0, 0), (20, 20, 20)),
        box_payload("part_002", (10, 10, 10), (25, 25, 25)),
    ])
    assert payload["status"] == "critical"
    assert payload["overlays"]
    assert payload["overlays"][0]["type"] == "bbox"
    return {"name": "interference_payload_overlay", "passed": True, "overlay_count": len(payload["overlays"])}


def test_motion_sweep_detection() -> dict:
    checker = InterferenceChecker.from_components([
        box_payload("slider", (0, 0, 0), (4, 4, 4)),
        box_payload("stop", (12, 0, 0), (16, 4, 4)),
    ])
    sweep = checker.check_motion_sweep("slider", [{"x": 0, "y": 0, "z": 0}, {"x": 12, "y": 0, "z": 0}])
    assert sweep
    assert sweep[0].severity == "critical"
    return {"name": "motion_sweep_collision", "passed": True, "result": sweep[0].to_dict()}


def test_mass_properties_tensor() -> dict:
    result = mass_properties_from_payload(
        box_payload("mass_box", (0, 0, 0), (10, 20, 30)),
        material="aluminum_6061",
        density_g_cm3=2.7,
    ).to_dict()
    assert round(result["mass_g"], 3) == 16.2
    assert result["moments_of_inertia_g_mm2"]["Ixx"] > 0
    assert result["center_of_gravity_mm"] == {"x": 5.0, "y": 10.0, "z": 15.0}
    assert any(item["type"] == "point" for item in result["overlays"])
    return {"name": "mass_properties_tensor", "passed": True, "mass_g": result["mass_g"], "inertia": result["moments_of_inertia_g_mm2"]}


def test_gui_phase5_hooks() -> dict:
    app_js = PROJECT_ROOT / "gui" / "src" / "app.js"
    scene_js = PROJECT_ROOT / "gui" / "src" / "viewport" / "scene.js"
    panel_js = PROJECT_ROOT / "gui" / "src" / "panels" / "interrogation-panel.js"
    mass_js = PROJECT_ROOT / "gui" / "src" / "panels" / "mass-properties.js"
    app_text = app_js.read_text(encoding="utf-8")
    scene_text = scene_js.read_text(encoding="utf-8")
    panel_text = panel_js.read_text(encoding="utf-8")
    mass_text = mass_js.read_text(encoding="utf-8")

    for token in ["data-module=\"interrogation\"", "interrogation_result", "mass_properties_result", "fit_analysis_result"]:
        assert token in app_text
    for token in ["interrogationRoot", "setInterrogationOverlays", "setMassPropertiesOverlay"]:
        assert token in scene_text
    for token in ["createInterrogationPanel", "data-interrogation-run", "data-analysis-type", "data-export-report"]:
        assert token in panel_text
    for token in ["moments_of_inertia_g_mm2", "Show CG", "Recalculate"]:
        assert token in mass_text
    return {"name": "gui_phase5_hooks", "passed": True}


def run() -> list[dict]:
    return [
        test_interference_detection(),
        test_interference_payload_overlays(),
        test_motion_sweep_detection(),
        test_mass_properties_tensor(),
        test_gui_phase5_hooks(),
    ]


if __name__ == "__main__":
    checks = run()
    write_report({"interference_checks": checks, "checks": checks})
    print(json.dumps({"passed": True, "checks": checks}, indent=2))
