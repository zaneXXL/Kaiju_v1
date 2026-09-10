from __future__ import annotations

import json

from phase8_common import write_report
from ai_bridge.deterministic_loop import build_deterministic_spec_envelope, run_deterministic_loop


def run_test() -> dict:
    envelope = build_deterministic_spec_envelope(
        "Build a lightweight aluminum bracket for 500 N load with safety factor 2 and less than 1 mm deflection"
    )
    result = run_deterministic_loop(envelope["spec_data"], max_iterations=3)
    payload = result.to_dict()
    checks = {
        "spec_mode": envelope.get("mode") == "deterministic_spec",
        "structural_spec": envelope.get("spec_type") == "StructuralSpec",
        "iterations_ran": payload["total_iterations"] >= 1,
        "fea_payload": bool(payload.get("final_fea")),
        "converged": payload.get("converged") is True,
    }
    report = {"phase8_slot": "integration.deterministic_loop", "passed": all(checks.values()), "checks": checks, "result": payload}
    write_report("phase8_integration_deterministic_loop", report)
    return report


def test_deterministic_loop() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
