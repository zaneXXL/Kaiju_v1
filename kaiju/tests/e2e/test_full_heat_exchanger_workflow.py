from __future__ import annotations

import json

from phase8_common import write_report
from ai_bridge.deterministic_loop import build_deterministic_spec_envelope, run_deterministic_loop


def run_test() -> dict:
    envelope = build_deterministic_spec_envelope(
        "Design a counterflow heat exchanger with 2 kW heat duty and max pressure drop 10000 Pa"
    )
    result = run_deterministic_loop(envelope["spec_data"], max_iterations=3).to_dict()
    checks = {
        "heat_exchanger_spec": envelope.get("spec_type") == "HeatExchangerSpec",
        "cfd_payload": bool(result.get("final_cfd")),
        "pressure_drop_bounded": result.get("final_cfd", {}).get("pressure_drop_pa", 1e9) <= 10000.1,
        "heat_transfer_positive": result.get("final_cfd", {}).get("heat_transfer_w", 0) > 0,
        "converged": result.get("converged") is True,
    }
    report = {"phase8_slot": "e2e.full_heat_exchanger_workflow", "passed": all(checks.values()), "checks": checks, "result": result}
    write_report("phase8_e2e_full_heat_exchanger_workflow", report)
    return report


def test_full_heat_exchanger_workflow() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
