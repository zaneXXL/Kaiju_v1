from __future__ import annotations

import json

from phase8_common import read_json, write_report
from ai_bridge.material_ai import suggest_materials


def run_test() -> dict:
    material_db = read_json("data/standards/MaterialDatabase.json")
    cost_db = read_json("data/standards/MaterialCostDatabase.json")
    recommendation = suggest_materials({"max_density_kg_m3": 5000, "min_yield_mpa": 250}, limit=3)
    checks = {
        "materials_present": len(material_db.get("materials", [])) >= 2,
        "costs_present": len(cost_db.get("materials", [])) >= 2 or len(cost_db.get("costs", [])) >= 2,
        "recommendations_present": len(recommendation.get("recommendations", [])) == 3,
        "recommendations_scored": all("score" in item for item in recommendation.get("recommendations", [])),
    }
    report = {
        "phase8_slot": "unit.material_database",
        "passed": all(checks.values()),
        "checks": checks,
        "top_recommendation": recommendation.get("recommendations", [{}])[0],
    }
    write_report("phase8_unit_material_database", report)
    return report


def test_material_database() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
