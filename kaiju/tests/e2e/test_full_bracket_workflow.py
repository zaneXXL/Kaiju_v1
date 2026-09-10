from __future__ import annotations

import json

from phase8_common import write_report
from ai_bridge.deterministic_loop import build_deterministic_spec_envelope, run_deterministic_loop
from simulation.topology_optimizer import TopologyOptimizer


def run_test() -> dict:
    envelope = build_deterministic_spec_envelope(
        "Build a lightweight aluminum bracket for 500 N load with safety factor 2 and topology optimization"
    )
    result = run_deterministic_loop(envelope["spec_data"], max_iterations=3).to_dict()
    stress_field = {
        "samples": [
            {"position": {"x": idx, "y": 0, "z": 0}, "value": 20 + idx * 4}
            for idx in range(16)
        ]
    }
    topology = TopologyOptimizer().optimize_from_stress_field(stress_field, job_name="phase8_bracket_e2e", volume_fraction=0.42, iterations=10)
    checks = {
        "structural_spec": envelope.get("spec_type") == "StructuralSpec",
        "fea_payload": bool(result.get("final_fea")),
        "converged": result.get("converged") is True,
        "topology_iterations": len(topology.iterations) == 10,
        "topology_volume": abs(topology.final_volume_fraction - 0.42) < 0.04,
    }
    report = {
        "phase8_slot": "e2e.full_bracket_workflow",
        "passed": all(checks.values()),
        "checks": checks,
        "result": result,
        "topology": topology.to_dict(),
    }
    write_report("phase8_e2e_full_bracket_workflow", report)
    return report


def test_full_bracket_workflow() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
