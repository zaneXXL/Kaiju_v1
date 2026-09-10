from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from deterministic_loop import (  # noqa: E402
    DeterministicDesignLoop,
    build_deterministic_spec_envelope,
    derive_spec_parameters,
    should_route_deterministic_spec,
)


def run_test() -> dict:
    material_path = PROJECT_ROOT / "data" / "standards" / "MaterialDatabase.json"
    material_db = json.loads(material_path.read_text(encoding="utf-8"))
    materials = material_db.get("materials", [])

    prompt = "Build a lightweight aluminum bracket that survives 500 pounds with safety factor 2"
    envelope = build_deterministic_spec_envelope(prompt)
    spec = envelope["spec_data"]

    loop = DeterministicDesignLoop(work_dir=PROJECT_ROOT / "outputs" / "test_phase2_loop")
    result = loop.run(envelope, max_iterations=3, job_name="phase2_structural_probe")

    hx = derive_spec_parameters({
        "spec_type": "HeatExchangerSpec",
        "material": "GRCop_42",
        "hot_flow_rate_litre_sec": 0.6,
        "hot_inlet_temp_k": 390,
        "hot_outlet_temp_k": 330,
        "max_operating_pressure_pa": 800000,
    })

    checks = {
        "material_count_40_plus": len(materials) >= 40,
        "routes_physics_prompt": should_route_deterministic_spec(prompt),
        "structural_spec_detected": envelope["spec_type"] == "StructuralSpec",
        "load_converted_to_newtons": 2220 <= spec["max_load_n"] <= 2226,
        "derived_structural_limits": spec["derived_min_wall_thickness_mm"] > 0 and spec["derived_max_allowable_stress_mpa"] > 0,
        "loop_returns_iterations": result.total_iterations >= 1 and bool(result.final_shape_id),
        "heat_exchanger_derivation": hx["derived_heat_duty_w"] > 0 and hx["derived_required_surface_area_cm2"] > 0,
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "spec_probe": {
            "spec_type": envelope["spec_type"],
            "missing_required_fields": envelope["missing_required_fields"],
            "derived_min_wall_thickness_mm": spec["derived_min_wall_thickness_mm"],
            "iterations": result.total_iterations,
            "converged": result.converged,
        },
        "material_count": len(materials),
    }


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
