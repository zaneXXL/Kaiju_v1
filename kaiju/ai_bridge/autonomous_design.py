from __future__ import annotations

import asyncio
import json
import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
import sys
from typing import Any, Awaitable, Callable


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(PROJECT_ROOT / "ai_bridge") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "ai_bridge"))

from cem.common import export_geometry_artifact, generic_performance_report
from cem.electric_motor import ElectricMotorCEM, ElectricMotorSpec
from cem.heat_exchanger import HeatExchangerCEM, HeatExchangerSpec
from cem.rocket_nozzle import RocketNozzleCEM, RocketNozzleSpec
from cem.structural import StructuralCEM, StructuralSpec
from design_auditor import audit_phase2_design
from design_memory import build_design_memory_brief, record_design_feedback
from geometry_client import GeometryGrpcClient
from knowledge_graph import load_knowledge_graph


StatusCallback = Callable[[dict[str, Any]], Awaitable[None] | None]


@dataclass
class AutonomousDesignResult:
    status: str
    route: str
    prompt: str
    label: str
    summary: str
    final_shape_id: str = ""
    export_path: str = ""
    converged: bool = False
    iterations: list[dict[str, Any]] = field(default_factory=list)
    geometry: dict[str, Any] = field(default_factory=dict)
    simulation: dict[str, Any] = field(default_factory=dict)
    audit: dict[str, Any] = field(default_factory=dict)
    performance_report: dict[str, Any] = field(default_factory=dict)
    knowledge_feedback: dict[str, Any] = field(default_factory=dict)
    multimodal: dict[str, Any] = field(default_factory=dict)
    cem_report: dict[str, Any] = field(default_factory=dict)
    artifacts: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _safe_label(text: str, fallback: str) -> str:
    cleaned = re.sub(r"[^a-z0-9 _-]+", "", text.lower()).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    return (cleaned[:48] or fallback).strip("_")


def _num(text: str, token: str, default: float) -> float:
    match = re.search(rf"{re.escape(token)}[^\d]*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
    if match:
        return float(match.group(1))
    generic = re.search(r"(\d+(?:\.\d+)?)", text)
    return float(generic.group(1)) if generic and token in {"thrust", "torque"} else default


def _extract_psi(text: str, default: float = 200.0) -> float:
    match = re.search(r"(\d+(?:\.\d+)?)\s*psi", text, re.IGNORECASE)
    return float(match.group(1)) if match else default


def _extract_material(text: str, default: str) -> str:
    normalized = text.lower()
    for token, material in (
        ("titanium", "titanium_ti64"),
        ("steel", "stainless_steel_316l"),
        ("stainless", "stainless_steel_316l"),
        ("aluminum", "aluminum_6061"),
        ("aluminium", "aluminum_6061"),
        ("petg", "petg"),
        ("nylon", "nylon"),
        ("pla", "pla"),
    ):
        if token in normalized:
            return material
    return default


def _extract_process(text: str, default: str) -> str:
    normalized = text.lower()
    for token, process in (
        ("fdm", "fdm"),
        ("sla", "sla"),
        ("sls", "sls"),
        ("dmls", "dmls"),
        ("cnc", "cnc_milling"),
        ("cast", "sand_casting"),
    ):
        if token in normalized:
            return process
    return default


def _route_prompt(prompt: str) -> str:
    text = prompt.lower()
    if any(token in text for token in ("rocket", "nozzle", "thruster", "propellant")):
        return "rocket_nozzle"
    if any(token in text for token in ("pressure vessel", "tank", "pressure container", "psi")):
        return "pressure_vessel"
    if any(token in text for token in ("heat exchanger", "heat-exchanger", "coolant core", "counterflow", "heat sink")):
        return "heat_exchanger"
    if any(token in text for token in ("motor", "actuator", "torque", "rpm", "stator", "rotor")):
        return "electric_motor"
    if any(token in text for token in ("bracket", "mount", "housing", "load", "structural")):
        return "structural"
    return "pressure_vessel"


async def _emit(status_cb: StatusCallback | None, **payload: Any) -> None:
    if status_cb is None:
        return
    result = status_cb(payload)
    if asyncio.iscoroutine(result):
        await result


def should_autoroute_autonomous(prompt: str) -> bool:
    text = prompt.lower()
    triggers = (
        "withstand",
        "psi",
        "pressure vessel",
        "heat exchanger",
        "rocket nozzle",
        "torque",
        "rpm",
        "optimize",
        "improve",
        "cooling system",
        "structural bracket",
    )
    return any(token in text for token in triggers)


async def _build_pressure_vessel_iteration(
    client: GeometryGrpcClient,
    *,
    label: str,
    radius_mm: float,
    length_mm: float,
    wall_mm: float,
    cell_size_mm: float,
    gyroid_wall_mm: float,
) -> Any:
    commands = [
        {
            "type": "shape.cylinder",
            "params": {
                "label": f"{label} Outer",
                "radius_mm": radius_mm,
                "length_mm": length_mm,
                "center": {"x": 0.0, "y": 0.0, "z": 0.0},
            },
        },
        {
            "type": "session.select",
            "params": {"object_id": "$1"},
        },
        {
            "type": "mesh.shell",
            "params": {
                "thickness_mm": wall_mm,
                "label": f"{label} Shell",
            },
        },
        {
            "type": "shape.cylinder",
            "params": {
                "label": f"{label} Lattice Host",
                "radius_mm": max(4.0, radius_mm - wall_mm - 1.0),
                "length_mm": max(8.0, length_mm - 2.0),
                "center": {"x": 0.0, "y": 0.0, "z": 0.0},
            },
        },
        {
            "type": "ai.lattice.gyroid",
            "params": {
                "reference_shape_id": "$3",
                "label": f"{label} Gyroid",
                "cell_size_mm": cell_size_mm,
                "wall_thickness_mm": gyroid_wall_mm,
            },
        },
        {
            "type": "bool.union",
            "params": {
                "shape_a_id": "$2",
                "shape_b_id": "$4",
                "label": f"{label} Final",
            },
        },
    ]
    return await client.execute_command_sequence(commands, timeout=180.0)


def _pressure_vessel_analytics(
    *,
    pressure_psi: float,
    radius_mm: float,
    wall_mm: float,
    cell_size_mm: float,
    gyroid_wall_mm: float,
    volume_cubic_mm: float,
    material_key: str,
) -> dict[str, Any]:
    kg = load_knowledge_graph()
    material = kg.get_material(material_key) or kg.get_material("pla")
    assert material is not None

    pressure_mpa = pressure_psi * 0.00689476
    inner_radius_mm = max(radius_mm - wall_mm, 1.0)
    base_hoop_mpa = pressure_mpa * inner_radius_mm / max(wall_mm, 0.5)
    gyroid_gain = min(0.20, max(0.03, (gyroid_wall_mm / max(cell_size_mm, 1.0)) * 0.7))
    effective_stress_mpa = base_hoop_mpa * (1.0 - gyroid_gain)
    allowable_mpa = material.yield_strength_mpa / max(material.design_safety_factor, 1.0)
    safety_factor = allowable_mpa / max(effective_stress_mpa, 1.0e-6)
    radial_deflection_mm = (pressure_mpa * inner_radius_mm * inner_radius_mm) / max(material.youngs_modulus_gpa * 1000.0 * wall_mm, 1.0e-6)
    mass_g = (volume_cubic_mm / 1000.0) * material.density_g_cm3

    return {
        "pressure_psi": pressure_psi,
        "pressure_mpa": pressure_mpa,
        "base_hoop_stress_mpa": base_hoop_mpa,
        "effective_hoop_stress_mpa": effective_stress_mpa,
        "gyroid_relief_factor": gyroid_gain,
        "allowable_stress_mpa": allowable_mpa,
        "safety_factor": safety_factor,
        "radial_deflection_mm": radial_deflection_mm,
        "estimated_mass_g": mass_g,
        "passes": safety_factor >= 1.0 and radial_deflection_mm <= max(radius_mm * 0.01, 0.8),
    }


async def _run_pressure_vessel(
    prompt: str,
    *,
    geometry_port: int = 5050,
    status_cb: StatusCallback | None = None,
    multimodal: dict[str, Any] | None = None,
) -> AutonomousDesignResult:
    text = prompt.lower()
    pressure_psi = _extract_psi(text, 200.0)
    diameter_mm = _num(text, "diameter", 0.0)
    radius_mm = diameter_mm * 0.5 if diameter_mm > 0.0 else _num(text, "radius", 60.0)
    length_mm = _num(text, "length", 180.0)
    wall_mm = _num(text, "wall", 3.4)
    cell_size_mm = _num(text, "cell", 12.0)
    gyroid_wall_mm = _num(text, "gyroid", 1.8 if "gyroid" in text else 1.6)
    material_key = _extract_material(text, "aluminum_6061" if pressure_psi > 350.0 else "pla")
    process_key = _extract_process(text, "dmls" if material_key.startswith(("aluminum", "stainless", "titanium")) else "fdm")
    label = _safe_label(prompt, "pressure_vessel")
    memory = build_design_memory_brief(
        intent_class="pressure_vessel",
        geometry_class="pressure_vessel",
        material=material_key,
        process=process_key,
    )

    await _emit(status_cb, type="phase8_status", stage="planning", message=f"Planning autonomous pressure-vessel build for {pressure_psi:.0f} PSI.", memory=memory.to_dict())

    final_shape_id = ""
    export_path = ""
    geometry_payload: dict[str, Any] = {}
    iterations: list[dict[str, Any]] = []

    async with GeometryGrpcClient(port=geometry_port) as client:
        for iteration_index in range(1, 4):
            await _emit(
                status_cb,
                type="phase8_status",
                stage="geometry",
                iteration=iteration_index,
                message=f"Generating iteration {iteration_index} with wall {wall_mm:.2f} mm and cell {cell_size_mm:.2f} mm.",
            )
            response = await _build_pressure_vessel_iteration(
                client,
                label=f"{label}_iter_{iteration_index}",
                radius_mm=radius_mm,
                length_mm=length_mm,
                wall_mm=wall_mm,
                cell_size_mm=cell_size_mm,
                gyroid_wall_mm=gyroid_wall_mm,
            )
            if not getattr(response, "success", False):
                raise RuntimeError(response.error or "Pressure-vessel geometry sequence failed.")

            final_shape_id = str(response.final_shape_id)
            volume_cubic_mm = float(response.final_properties.volume_cubic_mm)
            analytics = _pressure_vessel_analytics(
                pressure_psi=pressure_psi,
                radius_mm=radius_mm,
                wall_mm=wall_mm,
                cell_size_mm=cell_size_mm,
                gyroid_wall_mm=gyroid_wall_mm,
                volume_cubic_mm=volume_cubic_mm,
                material_key=material_key,
            )
            iteration_payload = {
                "iteration": iteration_index,
                "shape_id": final_shape_id,
                "wall_mm": wall_mm,
                "cell_size_mm": cell_size_mm,
                "gyroid_wall_mm": gyroid_wall_mm,
                "volume_cubic_mm": volume_cubic_mm,
                **analytics,
            }
            iterations.append(iteration_payload)
            await _emit(status_cb, type="phase8_status", stage="simulation", iteration=iteration_index, message="Evaluating analytical pressure-vessel performance.", metrics=iteration_payload)

            if analytics["passes"]:
                break
            wall_mm *= 1.18
            cell_size_mm = max(8.0, cell_size_mm * 0.92)
            gyroid_wall_mm = min(cell_size_mm * 0.3, gyroid_wall_mm * 1.08)

        artifact_dir = PROJECT_ROOT / "autonomous_outputs" / label
        geometry_artifact = await export_geometry_artifact(
            client,
            final_shape_id,
            label=label,
            output_dir=artifact_dir,
            stem=f"{label}_final",
            export_vdb=True,
        )
        geometry_payload = geometry_artifact.to_dict()
        export_path = next((item["path"] for item in geometry_payload.get("manufacturing_files", []) if item.get("format") == "stl"), "")

    last_iteration = iterations[-1]
    analysis_meta = {
        "intent_class": "pressure_vessel",
        "label": label,
        "material_profile": (load_knowledge_graph().get_material(material_key) or load_knowledge_graph().get_material("pla")).to_dict(),
        "manufacturing_profile": (load_knowledge_graph().get_process(process_key) or load_knowledge_graph().get_process("fdm")).to_dict(),
        "parameters": {
            "radius_mm": radius_mm,
            "length_mm": length_mm,
            "wall_thickness_mm": last_iteration["wall_mm"],
            "cell_size_mm": last_iteration["cell_size_mm"],
        },
        "warnings": [],
    }
    audit = await audit_phase2_design(meta=analysis_meta, shape_id=final_shape_id, geometry_port=geometry_port)
    performance = await generic_performance_report(final_shape_id, material_key, process_key, geometry_port=geometry_port)

    summary = (
        f"Autonomously built a gyroid-reinforced pressure vessel for {pressure_psi:.0f} PSI. "
        f"Final safety factor {last_iteration['safety_factor']:.2f} with estimated mass {last_iteration['estimated_mass_g']:.1f} g."
    )
    converged = bool(last_iteration["passes"])
    record_design_feedback(
        label=label,
        intent_class="pressure_vessel",
        geometry_class="pressure_vessel",
        material=material_key,
        process=process_key,
        status="pass" if converged else "review",
        metrics={
            "safety_factor": last_iteration["safety_factor"],
            "estimated_mass_g": last_iteration["estimated_mass_g"],
            "pressure_psi": pressure_psi,
        },
        load_case={"pressure_psi": pressure_psi},
        simulation_results=last_iteration,
        feature_tags=["gyroid", "pressure_vessel", "autonomous_design"],
        source="phase8_autonomous_design",
        notes=summary,
    )
    return AutonomousDesignResult(
        status="pass" if converged else "review",
        route="pressure_vessel",
        prompt=prompt,
        label=label,
        summary=summary,
        final_shape_id=final_shape_id,
        export_path=export_path,
        converged=converged,
        iterations=iterations,
        geometry=geometry_payload,
        simulation=last_iteration,
        audit=audit,
        performance_report=performance,
        knowledge_feedback=memory.to_dict(),
        multimodal=multimodal or {},
        artifacts={"output_dir": str((PROJECT_ROOT / "autonomous_outputs" / label).resolve())},
    )


async def _run_structural(prompt: str, *, geometry_port: int, status_cb: StatusCallback | None = None, multimodal: dict[str, Any] | None = None) -> AutonomousDesignResult:
    text = prompt.lower()
    label = _safe_label(prompt, "structural_autonomy")
    spec = StructuralSpec(
        label=label,
        component_type="mount" if "mount" in text else "bracket",
        material_key=_extract_material(text, "pla"),
        process_key=_extract_process(text, "fdm"),
        load_magnitude_n=-abs(_num(text, "load", 1800.0)),
        max_iterations=2,
    )
    await _emit(status_cb, type="phase8_status", stage="planning", message=f"Routing prompt into Structural CEM with {abs(spec.load_magnitude_n):.0f} N load.")
    report = await StructuralCEM(geometry_port=geometry_port).design(spec)
    record_design_feedback(
        label=report.label,
        intent_class="structural_component",
        geometry_class=spec.component_type,
        material=spec.material_key,
        process=spec.process_key,
        status=report.status,
        metrics=report.performance_report.get("predictions", {}),
        load_case={"load_magnitude_n": spec.load_magnitude_n},
        simulation_results={"iterations": [item.to_dict() for item in report.iterations]},
        feature_tags=["structural", spec.component_type, "autonomous_design"],
        source="phase8_autonomous_design",
        notes=report.summary,
    )
    return AutonomousDesignResult(
        status=report.status,
        route="structural",
        prompt=prompt,
        label=report.label,
        summary=report.summary,
        final_shape_id=report.final_shape_id,
        export_path=next((item["path"] for item in report.geometry.get("manufacturing_files", []) if item.get("format") == "stl"), ""),
        converged=report.converged,
        geometry=report.geometry,
        simulation={"iterations": [item.to_dict() for item in report.iterations]},
        performance_report=report.performance_report,
        cem_report=report.to_dict(),
        multimodal=multimodal or {},
    )


async def _run_heat_exchanger(prompt: str, *, geometry_port: int, status_cb: StatusCallback | None = None, multimodal: dict[str, Any] | None = None) -> AutonomousDesignResult:
    text = prompt.lower()
    label = _safe_label(prompt, "heat_exchanger_autonomy")
    spec = HeatExchangerSpec(
        label=label,
        material_key=_extract_material(text, "aluminum_6061"),
        process_key=_extract_process(text, "dmls"),
        hot_inlet_temp_c=_num(text, "hot", 92.0),
        cold_inlet_temp_c=_num(text, "cold", 24.0),
        design_iterations=3,
    )
    await _emit(status_cb, type="phase8_status", stage="planning", message="Routing prompt into Heat Exchanger CEM.")
    report = await HeatExchangerCEM(geometry_port=geometry_port).design(spec)
    record_design_feedback(
        label=report.label,
        intent_class="heat_exchanger",
        geometry_class="heat_exchanger",
        material=spec.material_key,
        process=spec.process_key,
        status=report.status,
        metrics=report.performance_report.get("predictions", {}),
        simulation_results={"thermal": report.thermal_simulation, "cfd": report.cfd_simulation},
        feature_tags=["heat_exchanger", "autonomous_design"],
        source="phase8_autonomous_design",
        notes=report.summary,
    )
    return AutonomousDesignResult(
        status=report.status,
        route="heat_exchanger",
        prompt=prompt,
        label=report.label,
        summary=report.summary,
        final_shape_id=report.final_shape_id,
        export_path=next((item["path"] for item in report.geometry.get("manufacturing_files", []) if item.get("format") == "stl"), ""),
        converged=report.converged,
        geometry=report.geometry,
        simulation={"thermal": report.thermal_simulation, "cfd": report.cfd_simulation},
        performance_report=report.performance_report,
        cem_report=report.to_dict(),
        multimodal=multimodal or {},
    )


async def _run_rocket(prompt: str, *, geometry_port: int, status_cb: StatusCallback | None = None, multimodal: dict[str, Any] | None = None) -> AutonomousDesignResult:
    text = prompt.lower()
    label = _safe_label(prompt, "rocket_nozzle_autonomy")
    spec = RocketNozzleSpec(
        label=label,
        material_key=_extract_material(text, "stainless_steel_316l"),
        process_key=_extract_process(text, "dmls"),
        thrust_n=_num(text, "thrust", 3500.0),
        chamber_pressure_bar=_num(text, "bar", 28.0),
        propellant="lox_lch4" if "methane" in text or "lch4" in text else "lox_rp1",
    )
    await _emit(status_cb, type="phase8_status", stage="planning", message=f"Routing prompt into Rocket Nozzle CEM for {spec.thrust_n:.0f} N.")
    report = await RocketNozzleCEM(geometry_port=geometry_port).design(spec)
    record_design_feedback(
        label=report.label,
        intent_class="rocket_nozzle",
        geometry_class="rocket_nozzle",
        material=spec.material_key,
        process=spec.process_key,
        status=report.status,
        metrics=report.performance_report.get("predictions", {}),
        simulation_results={"thermal": report.thermal_simulation, "thrust_curve": report.thrust_curve},
        feature_tags=["rocket_nozzle", "autonomous_design"],
        source="phase8_autonomous_design",
        notes=report.summary,
    )
    return AutonomousDesignResult(
        status=report.status,
        route="rocket_nozzle",
        prompt=prompt,
        label=report.label,
        summary=report.summary,
        final_shape_id=report.final_shape_id,
        export_path=next((item["path"] for item in report.geometry.get("manufacturing_files", []) if item.get("format") == "stl"), ""),
        converged=report.converged,
        geometry=report.geometry,
        simulation={"thermal": report.thermal_simulation, "thrust_curve": report.thrust_curve},
        performance_report=report.performance_report,
        cem_report=report.to_dict(),
        multimodal=multimodal or {},
    )


async def _run_motor(prompt: str, *, geometry_port: int, status_cb: StatusCallback | None = None, multimodal: dict[str, Any] | None = None) -> AutonomousDesignResult:
    text = prompt.lower()
    label = _safe_label(prompt, "electric_motor_autonomy")
    spec = ElectricMotorSpec(
        label=label,
        material_key=_extract_material(text, "aluminum_6061"),
        process_key=_extract_process(text, "cnc_milling"),
        torque_nm=_num(text, "torque", 12.0),
        rpm=_num(text, "rpm", 3200.0),
        voltage_v=_num(text, "voltage", 48.0),
        cooling_method="forced_air" if "air" in text else "liquid_jacket",
    )
    await _emit(status_cb, type="phase8_status", stage="planning", message=f"Routing prompt into Electric Motor CEM for {spec.torque_nm:.1f} Nm.")
    report = await ElectricMotorCEM(geometry_port=geometry_port).design(spec)
    record_design_feedback(
        label=report.label,
        intent_class="electric_motor",
        geometry_class="electric_motor",
        material=spec.material_key,
        process=spec.process_key,
        status=report.status,
        metrics=report.performance_report.get("predictions", {}),
        simulation_results={"thermal": report.thermal_simulation, "electromagnetics": report.electromagnetic_analysis},
        feature_tags=["electric_motor", "autonomous_design"],
        source="phase8_autonomous_design",
        notes=report.summary,
    )
    return AutonomousDesignResult(
        status=report.status,
        route="electric_motor",
        prompt=prompt,
        label=report.label,
        summary=report.summary,
        final_shape_id=report.stator_shape_id,
        export_path=next((item["path"] for item in report.geometry.get("manufacturing_files", []) if item.get("format") == "stl"), ""),
        converged=report.status == "pass",
        geometry=report.geometry,
        simulation={"thermal": report.thermal_simulation, "electromagnetics": report.electromagnetic_analysis},
        performance_report=report.performance_report,
        cem_report=report.to_dict(),
        multimodal=multimodal or {},
    )


async def run_autonomous_design(
    prompt: str,
    *,
    geometry_port: int = 5050,
    status_cb: StatusCallback | None = None,
    multimodal: dict[str, Any] | None = None,
) -> AutonomousDesignResult:
    route = _route_prompt(prompt)
    if route == "pressure_vessel":
        return await _run_pressure_vessel(prompt, geometry_port=geometry_port, status_cb=status_cb, multimodal=multimodal)
    if route == "heat_exchanger":
        return await _run_heat_exchanger(prompt, geometry_port=geometry_port, status_cb=status_cb, multimodal=multimodal)
    if route == "rocket_nozzle":
        return await _run_rocket(prompt, geometry_port=geometry_port, status_cb=status_cb, multimodal=multimodal)
    if route == "electric_motor":
        return await _run_motor(prompt, geometry_port=geometry_port, status_cb=status_cb, multimodal=multimodal)
    return await _run_structural(prompt, geometry_port=geometry_port, status_cb=status_cb, multimodal=multimodal)
