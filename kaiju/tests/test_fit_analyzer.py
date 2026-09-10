from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from fit_analyzer import analyze_fit, fit_catalog_payload


REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "upgrade_phase5_report.json"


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


def test_clearance_fit() -> dict:
    result = analyze_fit(nominal_diameter_mm=25, fit_name="H7/g6").to_dict()
    assert result["fit_type"] == "clearance"
    assert result["min_clearance_mm"] > 0
    assert result["max_clearance_mm"] > result["min_clearance_mm"]
    assert result["assembly_force_n"] == 0
    return {"name": "iso_clearance_fit", "passed": True, "result": result}


def test_press_fit() -> dict:
    result = analyze_fit(nominal_diameter_mm=25, fit_name="H7/p6", contact_length_mm=30).to_dict()
    assert result["fit_type"] == "interference"
    assert result["min_clearance_mm"] < 0
    assert result["max_clearance_mm"] < 0
    assert result["assembly_force_n"] > 0
    assert result["thermal_delta_c"] > 0
    return {"name": "iso_press_fit", "passed": True, "result": result}


def test_transition_fit() -> dict:
    result = analyze_fit(nominal_diameter_mm=16, fit_name="H7/k6").to_dict()
    assert result["fit_type"] == "transition"
    assert result["min_clearance_mm"] < 0 < result["max_clearance_mm"]
    assert result["severity"] == "warning"
    return {"name": "iso_transition_fit", "passed": True, "result": result}


def test_custom_fit() -> dict:
    result = analyze_fit(
        nominal_diameter_mm=10,
        fit_name="custom",
        hole_min_mm=10.00,
        hole_max_mm=10.02,
        shaft_min_mm=10.01,
        shaft_max_mm=10.03,
    ).to_dict()
    assert result["fit_type"] == "transition"
    assert round(result["min_clearance_mm"], 3) == -0.03
    assert round(result["max_clearance_mm"], 3) == 0.01
    assert result["standard"] == "Custom tolerance"
    return {"name": "custom_transition_fit", "passed": True, "result": result}


def test_catalog_payload() -> dict:
    catalog = fit_catalog_payload()
    assert len(catalog["fits"]) >= 4
    assert any(row["name"] == "H7/p6" for row in catalog["fits"])
    return {"name": "fit_catalog_payload", "passed": True, "count": len(catalog["fits"])}


def run() -> list[dict]:
    return [
        test_clearance_fit(),
        test_press_fit(),
        test_transition_fit(),
        test_custom_fit(),
        test_catalog_payload(),
    ]


if __name__ == "__main__":
    checks = run()
    write_report({"fit_checks": checks, "checks": checks})
    print(json.dumps({"passed": True, "checks": checks}, indent=2))
