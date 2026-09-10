from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
for path in (PROJECT_ROOT, AI_BRIDGE_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from cem_library.common import ManagedGeometryServer
from cem_library.electric_motor import ElectricMotorCEM, ElectricMotorSpec
from cem_library.heat_exchanger import HeatExchangerCEM, HeatExchangerSpec
from cem_library.rocket_nozzle import RocketNozzleCEM, RocketNozzleSpec
from cem_library.structural import StructuralCEM, StructuralSpec


async def run_phase4_crosscheck(geometry_port: int = 5050) -> dict[str, Any]:
    hx = await HeatExchangerCEM(geometry_port=geometry_port).design(
        HeatExchangerSpec(
            label="phase4_counterflow_hx",
            hot_mass_flow_kg_s=0.11,
            cold_mass_flow_kg_s=0.09,
            hot_inlet_temp_c=88.0,
            cold_inlet_temp_c=26.0,
            pressure_drop_budget_pa=11500.0,
        )
    )
    structural = await StructuralCEM(geometry_port=geometry_port).design(
        StructuralSpec(
            component_type="mount",
            label="phase4_loaded_bracket",
            material_key="pla",
            process_key="fdm",
            length_mm=42.0,
            width_mm=16.0,
            thickness_mm=5.0,
            rib_height_mm=8.0,
            hole_radius_mm=2.0,
            mesh_size_mm=14.0,
            load_magnitude_n=-450.0,
            max_iterations=1,
        )
    )
    rocket = await RocketNozzleCEM(geometry_port=geometry_port).design(
        RocketNozzleSpec(
            label="phase4_regen_nozzle",
            thrust_n=1200.0,
            propellant="lox_rp1",
            chamber_pressure_bar=18.0,
            expansion_ratio=5.5,
            max_iterations=1,
            mesh_size_mm=18.0,
        )
    )
    motor = await ElectricMotorCEM(geometry_port=geometry_port).design(
        ElectricMotorSpec(
            label="phase4_actuation_motor",
            torque_nm=4.0,
            rpm=3000.0,
            voltage_v=48.0,
            cooling_method="liquid_jacket",
            mesh_size_mm=18.0,
        )
    )

    gate_passed = all(
        report.status in {"pass", "review"}
        for report in (hx, structural, rocket, motor)
    )

    return {
        "crosscheck_gate_4": {
            "passed": gate_passed,
            "heat_exchanger_counterflow_test": {
                "status": hx.status,
                "effectiveness": hx.iterations[-1].effectiveness if hx.iterations else 0.0,
                "heat_duty_w": hx.iterations[-1].heat_duty_w if hx.iterations else 0.0,
                "report_path": hx.report_path,
            },
            "structural_loaded_bracket_test": {
                "status": structural.status,
                "final_stress_mpa": structural.iterations[-1].max_von_mises_mpa if structural.iterations else 0.0,
                "final_mass_g": structural.iterations[-1].estimated_mass_g if structural.iterations else 0.0,
                "report_path": structural.report_path,
            },
        },
        "heat_exchanger": hx.to_dict(),
        "structural": structural.to_dict(),
        "rocket_nozzle": rocket.to_dict(),
        "electric_motor": motor.to_dict(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 4 CEM crosscheck")
    parser.add_argument("--geometry-port", type=int, default=5050)
    parser.add_argument("--start-server", action="store_true")
    parser.add_argument("--keep-server", action="store_true")
    args = parser.parse_args()

    server = ManagedGeometryServer()
    started_server = False
    try:
        if args.start_server:
            started_server = server.start()
        payload = asyncio.run(run_phase4_crosscheck(geometry_port=args.geometry_port))
        print(json.dumps(payload, indent=2))
    finally:
        if started_server and not args.keep_server:
            server.stop()


if __name__ == "__main__":
    main()
