from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from ai_orchestrator import _simulation_field_payload  # noqa: E402
from simulation_runner import CFDResult, FEAResult  # noqa: E402


REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "solver_visualization_payloads_report.json"


def run_test() -> dict:
    field_path = PROJECT_ROOT / "tests" / "reports" / "sample_solver_field.json"
    field_path.parent.mkdir(parents=True, exist_ok=True)
    field_path.write_text(
        json.dumps(
            {
                "name": "stress",
                "field_type": "stress",
                "unit": "MPa",
                "min_value": 0.0,
                "max_value": 3.0,
                "samples": [
                    {"position": {"x": 0, "y": 0, "z": 0}, "value": 0.0, "normalized": 0.0},
                    {"position": {"x": 1, "y": 0, "z": 0}, "value": 3.0, "normalized": 1.0},
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    fea = FEAResult(shape_id="shape_test", material="aluminum_6061", stress_field_path=str(field_path)).to_dict()
    cfd = CFDResult(shape_id="shape_test", pressure_field_path=str(field_path), velocity_ms=35.0).to_dict()
    served = _simulation_field_payload({"path": [str(field_path)], "limit": ["100"]})

    checks = {
        "fea_has_calculix_visualization": fea["visualization"]["solver"] == "CalculiX",
        "fea_exposes_stress_field_path": fea["visualization"]["fields"][0]["field_path"] == str(field_path),
        "cfd_has_su2_visualization": cfd["visualization"]["solver"] == "SU2",
        "cfd_exposes_pressure_field_path": cfd["visualization"]["fields"][0]["field_path"] == str(field_path),
        "field_endpoint_serves_samples": served["ok"] is True and len(served["field"]["samples"]) == 2,
    }
    result = {"passed": all(checks.values()), "checks": checks}
    REPORT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
