from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import sys
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(PROJECT_ROOT / "ai_bridge") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "ai_bridge"))

from cem_library.common import generic_performance_report
from cem_library.heat_exchanger import HeatExchangerCEM, HeatExchangerSpec
from geometry_client import GeometryGrpcClient
from cem_library.rocket_nozzle import RocketNozzleCEM, RocketNozzleSpec
from cem_library.structural import StructuralCEM, StructuralSpec
from design_memory import build_design_memory_brief, record_design_feedback


@dataclass
class CollaborativeCemReport:
    status: str
    prompt: str
    summary: str
    nozzle: dict[str, Any]
    cooling_system: dict[str, Any]
    structural_validation: dict[str, Any]
    knowledge_feedback: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _num(text: str, token: str, default: float) -> float:
    import re

    match = re.search(rf"{token}[^\d]*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
    return float(match.group(1)) if match else default


async def run_collaborative_cem(prompt: str, *, geometry_port: int = 5050) -> CollaborativeCemReport:
    text = prompt.lower()
    thrust_n = _num(text, "thrust", 3500.0)
    chamber_pressure_bar = _num(text, "bar", 28.0)

    nozzle_cem = RocketNozzleCEM(geometry_port=geometry_port)
    nozzle_spec = RocketNozzleSpec(
        label="phase8_collab_nozzle",
        thrust_n=thrust_n,
        chamber_pressure_bar=chamber_pressure_bar,
        propellant="lox_lch4" if "methane" in text or "lch4" in text else "lox_rp1",
        max_iterations=1,
        mesh_size_mm=4.2,
    )
    thrust_curve, sizing = nozzle_cem._thrust_curve(nozzle_spec)

    hx_spec = HeatExchangerSpec(
        label="phase8_collab_hx",
        material_key="aluminum_6061",
        process_key="dmls",
        hot_inlet_temp_c=220.0,
        cold_inlet_temp_c=28.0,
        pressure_drop_budget_pa=16000.0,
        target_effectiveness=0.55,
        design_iterations=1,
    )
    hx_cem = HeatExchangerCEM(geometry_port=geometry_port)
    hx_iterations, final_cell_size_mm, final_wall_mm, hx_converged = hx_cem._iterate_design(hx_spec)

    structural_spec = StructuralSpec(
        label="phase8_collab_mount",
        component_type="mount",
        material_key="aluminum_6061",
        process_key="cnc_milling",
        load_magnitude_n=-(max(thrust_n * 0.35, 900.0)),
        max_iterations=1,
        mesh_size_mm=4.5,
    )
    structural = await StructuralCEM(geometry_port=geometry_port).design(structural_spec)

    async with GeometryGrpcClient(port=geometry_port) as client:
        nozzle_sequence = await client.execute_command_sequence(
            [
                {
                    "type": "shape.cylinder",
                    "params": {
                        "label": "phase8_collab_nozzle_outer",
                        "radius_mm": max(8.0, float(sizing["exit_radius_mm"]) * 0.6),
                        "length_mm": max(42.0, float(sizing["throat_radius_mm"]) * 12.0),
                        "center": {"x": 0.0, "y": 0.0, "z": 0.0},
                    },
                },
                {
                    "type": "mesh.shell",
                    "params": {
                        "thickness_mm": max(2.5, float(sizing["throat_radius_mm"]) * 0.28),
                        "label": "phase8_collab_nozzle_shell",
                    },
                },
            ],
            timeout=120.0,
        )
        nozzle_shape_id = str(nozzle_sequence.final_shape_id)
        nozzle_performance = await generic_performance_report(nozzle_shape_id, nozzle_spec.material_key, nozzle_spec.process_key, geometry_port=geometry_port)

        hx_sequence = await client.execute_command_sequence(
            [
                {
                    "type": "shape.box",
                    "params": {
                        "label": "phase8_collab_hx_host",
                        "center": {"x": 0.0, "y": 0.0, "z": 0.0},
                        "length_mm": hx_spec.length_mm,
                        "width_mm": hx_spec.width_mm,
                        "depth_mm": hx_spec.height_mm,
                    },
                },
                {
                    "type": "ai.lattice.gyroid",
                    "params": {
                        "reference_shape_id": "$1",
                        "label": "phase8_collab_hx_core",
                        "cell_size_mm": final_cell_size_mm,
                        "wall_thickness_mm": final_wall_mm,
                    },
                },
            ],
            timeout=120.0,
        )
        cooling_shape_id = str(hx_sequence.final_shape_id)
        cooling_performance = await generic_performance_report(cooling_shape_id, hx_spec.material_key, hx_spec.process_key, geometry_port=geometry_port)

    memory = build_design_memory_brief(intent_class="rocket_nozzle", geometry_class="rocket_nozzle", material=nozzle_spec.material_key, process=nozzle_spec.process_key)
    nozzle_payload = {
        "status": "pass",
        "label": nozzle_spec.label,
        "material": nozzle_spec.material_key,
        "process": nozzle_spec.process_key,
        "final_shape_id": nozzle_shape_id,
        "summary": f"Analytical propulsion nozzle sized for {thrust_n:.0f} N.",
        "geometry": {
            "exit_radius_mm": float(sizing["exit_radius_mm"]),
            "throat_radius_mm": float(sizing["throat_radius_mm"]),
            "chamber_radius_mm": float(sizing["chamber_radius_mm"]),
        },
        "thermal_simulation": {
            "exit_pressure_pa": float(sizing["exit_pressure_pa"]),
            "mass_flow_kg_s": float(sizing["mass_flow_kg_s"]),
        },
        "performance_report": nozzle_performance,
        "thrust_curve": thrust_curve,
    }
    cooling_payload = {
        "status": "pass" if hx_converged else "review",
        "label": hx_spec.label,
        "material": hx_spec.material_key,
        "process": hx_spec.process_key,
        "final_shape_id": cooling_shape_id,
        "summary": f"Analytical HX core converged={hx_converged} with effectiveness {hx_iterations[-1].effectiveness:.3f}.",
        "geometry": {
            "length_mm": hx_spec.length_mm,
            "width_mm": hx_spec.width_mm,
            "height_mm": hx_spec.height_mm,
            "cell_size_mm": final_cell_size_mm,
            "wall_thickness_mm": final_wall_mm,
        },
        "cfd_simulation": hx_iterations[-1].to_dict(),
        "performance_report": cooling_performance,
        "iterations": [iteration.to_dict() for iteration in hx_iterations],
    }
    summary = (
        f"Collaboratively designed a propulsion chain: nozzle at {thrust_n:.0f} N, "
        f"cooling core effectiveness {hx_iterations[-1].effectiveness:.3f}, "
        f"and structural mount status {structural.status}."
    )
    status = "pass" if structural.status == "pass" else "review"

    record_design_feedback(
        label="phase8_collaborative_chain",
        intent_class="collaborative_cem",
        material=nozzle_spec.material_key,
        process=nozzle_spec.process_key,
        geometry_class="rocket_nozzle_chain",
        status=status,
        metrics={
            "thrust_n": thrust_n,
            "cooling_effectiveness": hx_iterations[-1].effectiveness,
            "structural_status": structural.status,
        },
        simulation_results={
            "nozzle": nozzle_payload["thermal_simulation"],
            "cooling": cooling_payload["cfd_simulation"],
            "structural": [item.to_dict() for item in structural.iterations],
        },
        feature_tags=["collaborative_cem", "rocket_nozzle", "heat_exchanger", "structural"],
        source="phase8_collaborative_cem",
        notes=summary,
    )

    return CollaborativeCemReport(
        status=status,
        prompt=prompt,
        summary=summary,
        nozzle=nozzle_payload,
        cooling_system=cooling_payload,
        structural_validation=structural.to_dict(),
        knowledge_feedback=memory.to_dict(),
    )
