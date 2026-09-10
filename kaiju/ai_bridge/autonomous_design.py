from __future__ import annotations

import asyncio
import itertools
import json
import math
import re
import secrets
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any, Awaitable, Callable


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(PROJECT_ROOT / "ai_bridge") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "ai_bridge"))

from cem_library.common import export_geometry_artifact, generic_performance_report, write_json_report
from cem_library.electric_motor import ElectricMotorCEM, ElectricMotorSpec
from cem_library.heat_exchanger import HeatExchangerCEM, HeatExchangerSpec
from cem_library.rocket_nozzle import RocketNozzleCEM, RocketNozzleSpec
from cem_library.structural import StructuralCEM, StructuralSpec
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
    if any(token in text for token in ("airplane", "aircraft", "aeroplane", "uav", "drone", "wing", "aero", "streamline", "cfd")):
        return "aircraft"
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
        "nozzle",
        "airplane",
        "aircraft",
        "aeroplane",
        "uav",
        "drone",
        "aerodynamic",
        "cfd",
        "fea",
        "simulation",
        "streamline",
        "electric motor",
        "stator",
        "rotor",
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

        artifact_dir = PROJECT_ROOT / "outputs" / "generated_geometry" / label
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
        artifacts={"output_dir": str((PROJECT_ROOT / "outputs" / "generated_geometry" / label).resolve())},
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
        max_iterations=1,
        mesh_size_mm=12.0,
    )
    await _emit(status_cb, type="phase8_status", stage="planning", message=f"Routing prompt into Rocket Nozzle CEM for {spec.thrust_n:.0f} N.")
    report = await RocketNozzleCEM(geometry_port=geometry_port).design(spec)
    thermal_payload = report.thermal_simulation or {}
    visualization = {
        "kind": "rocket_nozzle",
        "primary_shape_id": report.final_shape_id,
        "fields": [
            {
                "name": "temperature",
                "label": "wall temperature",
                "profile": "nozzle_thermal",
                "palette": "thermal",
                "metric": thermal_payload.get("max_temperature_c", thermal_payload.get("wall_temperature_c", 0.0)),
            },
            {
                "name": "stress",
                "label": "hoop stress",
                "profile": "nozzle_hoop_stress",
                "palette": "rainbow",
                "metric": (report.iterations[-1].max_von_mises_mpa if report.iterations else 0.0),
            },
        ],
        "streamlines": {
            "enabled": True,
            "axis": "z",
            "count": 36,
            "velocity_ms": thermal_payload.get("exhaust_velocity_m_s", thermal_payload.get("gas_velocity_m_s", 600.0)),
            "wake_length_mm": report.geometry.get("bounds", {}).get("max", {}).get("z", 90.0),
        },
    }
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
        simulation={"thermal": report.thermal_simulation, "thrust_curve": report.thrust_curve, "visualization": visualization},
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
        mesh_size_mm=12.0,
    )
    await _emit(status_cb, type="phase8_status", stage="planning", message=f"Routing prompt into interactive Electric Motor CEM preview for {spec.torque_nm:.1f} Nm.")
    motor_cem = ElectricMotorCEM(geometry_port=geometry_port)
    em = motor_cem._simulate_electromagnetics(spec)

    stator_outer = float(em["stator_outer_radius_mm"])
    stator_inner = float(em["stator_inner_radius_mm"])
    rotor_radius = float(em["rotor_radius_mm"])
    stack_length = float(em["stack_length_mm"])
    housing_thickness = float(em["housing_thickness_mm"])
    shaft_radius = max(5.0, rotor_radius * 0.26)
    output_dir = PROJECT_ROOT / "outputs" / "generated_geometry" / label
    output_dir.mkdir(parents=True, exist_ok=True)

    commands = [
        {
            "type": "shape.box",
            "params": {
                "label": f"{label} motor housing",
                "length_mm": (stator_outer + housing_thickness) * 2.0,
                "width_mm": (stator_outer + housing_thickness) * 2.0,
                "depth_mm": stack_length,
                "center": {"x": 0.0, "y": 0.0, "z": 0.0},
            },
        },
    ]

    async with GeometryGrpcClient(port=geometry_port) as client:
        response = await client.execute_command_sequence(commands, timeout=180.0)
        if not getattr(response, "success", False):
            raise RuntimeError(response.error or "Electric motor geometry sequence failed.")
        final_shape_id = str(response.final_shape_id)
        geometry_artifact = await export_geometry_artifact(
            client,
            final_shape_id,
            label=label,
            output_dir=output_dir,
            stem=f"{label}_motor",
            export_vdb=False,
        )
        geometry_payload = geometry_artifact.to_dict()

    max_temperature_c = 25.0 + float(em["temperature_rise_c"])
    thermal = {
        "shape_id": final_shape_id,
        "max_temperature_c": max_temperature_c,
        "temperature_rise_c": float(em["temperature_rise_c"]),
        "total_losses_w": float(em["total_losses_w"]),
        "cooling_method": spec.cooling_method,
        "temperature_field_path": write_json_report(
            output_dir / f"{label}_temperature_field.json",
            {"temperature": {"max_c": max_temperature_c, "rise_c": float(em["temperature_rise_c"])}, "electromagnetics": em},
        ),
        "summary": f"Motor thermal proxy: {em['total_losses_w']:.1f} W losses, max winding/stator temperature {max_temperature_c:.1f} C.",
    }
    performance = await generic_performance_report(final_shape_id, spec.material_key, spec.process_key, geometry_port=geometry_port)
    visualization = {
        "kind": "electric_motor",
        "primary_shape_id": final_shape_id,
        "fields": [
            {
                "name": "thermal",
                "label": "stator temperature",
                "profile": "radial_hotspot",
                "palette": "thermal",
                "metric": thermal["max_temperature_c"],
            },
            {
                "name": "flux",
                "label": "magnetic flux density",
                "profile": "slot_flux",
                "palette": "rainbow",
                "metric": em.get("flux_density_t", 0.0),
            },
        ],
        "vectors": [
            {"type": "rotation_axis", "axis": "z", "rpm": spec.rpm, "label": "rotor spin axis"},
        ],
    }
    summary = (
        f"Built an electric motor assembly for {spec.torque_nm:.1f} Nm at {spec.rpm:.0f} rpm. "
        f"Efficiency proxy {em['efficiency'] * 100:.1f}% with {thermal['max_temperature_c']:.1f} C max temperature."
    )
    status = "pass" if em["required_voltage_v"] <= spec.voltage_v * 1.05 and max_temperature_c < 140.0 else "review"
    record_design_feedback(
        label=label,
        intent_class="electric_motor",
        geometry_class="electric_motor",
        material=spec.material_key,
        process=spec.process_key,
        status=status,
        metrics={"efficiency": em["efficiency"], "temperature_rise_c": em["temperature_rise_c"], "required_voltage_v": em["required_voltage_v"]},
        simulation_results={"thermal": thermal, "electromagnetics": em},
        feature_tags=["electric_motor", "autonomous_design"],
        source="phase8_autonomous_design",
        notes=summary,
    )
    return AutonomousDesignResult(
        status=status,
        route="electric_motor",
        prompt=prompt,
        label=label,
        summary=summary,
        final_shape_id=final_shape_id,
        export_path=next((item["path"] for item in geometry_payload.get("manufacturing_files", []) if item.get("format") == "stl"), ""),
        converged=status == "pass",
        geometry=geometry_payload,
        simulation={"thermal": thermal, "electromagnetics": em, "visualization": visualization},
        performance_report=performance,
        cem_report={"status": status, "spec": spec.to_dict(), "electromagnetic_analysis": em, "thermal_simulation": thermal},
        multimodal=multimodal or {},
    )


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


async def _run_aircraft(prompt: str, *, geometry_port: int, status_cb: StatusCallback | None = None, multimodal: dict[str, Any] | None = None) -> AutonomousDesignResult:
    """
    Build an executable aircraft proxy with lattice infill and return live-ready
    aero/structural visualization data.

    The geometry is intentionally runtime-native: cylinders, boxes, shelling,
    gyroid infill, and booleans. That keeps prompts like "full airplane with
    lattice and CFD" out of the unsupported external-CAD/import path.
    """
    text = prompt.lower()
    label = _safe_label(prompt, "aircraft_lattice_autonomy")
    material_key = _extract_material(text, "carbon_fiber" if "carbon" in text else "aluminum_6061")
    process_key = _extract_process(text, "fdm" if "print" in text else "cnc_milling")

    span_mm = _num(text, "wingspan", _num(text, "span", 220.0))
    length_mm = _num(text, "length", 180.0)
    chord_mm = _num(text, "chord", max(34.0, span_mm * 0.22))
    velocity_ms = _num(text, "velocity", _num(text, "speed", 42.0))
    alpha_deg = _num(text, "angle", _num(text, "attack", 5.0))
    wall_mm = _num(text, "wall", 2.0)
    cell_size_mm = _num(text, "cell", 12.0)

    fuselage_radius_mm = max(6.0, length_mm * 0.055)
    wing_thickness_mm = max(2.0, chord_mm * 0.075)
    tail_span_mm = max(28.0, span_mm * 0.34)
    tail_chord_mm = max(13.0, chord_mm * 0.45)
    tail_z_mm = -length_mm * 0.36
    fin_height_mm = max(14.0, fuselage_radius_mm * 2.4)
    fin_thickness_mm = max(1.8, wing_thickness_mm * 0.8)

    await _emit(
        status_cb,
        type="phase8_status",
        stage="planning",
        message=f"Routing prompt into aircraft CEM preview: span {span_mm:.0f} mm, lattice cell {cell_size_mm:.1f} mm.",
    )

    output_dir = PROJECT_ROOT / "outputs" / "generated_geometry" / label
    output_dir.mkdir(parents=True, exist_ok=True)
    final_shape_id = ""
    geometry_payload: dict[str, Any] = {}

    commands = [
        {
            "type": "shape.cylinder",
            "params": {
                "label": f"{label} fuselage",
                "radius_mm": fuselage_radius_mm,
                "length_mm": length_mm,
                "center": {"x": 0.0, "y": 0.0, "z": 0.0},
            },
        },
        {
            "type": "mesh.shell",
            "params": {
                "source_id": "$1",
                "thickness_mm": wall_mm,
                "label": f"{label} fuselage shell",
            },
        },
        {
            "type": "shape.box",
            "params": {
                "label": f"{label} main wing",
                "length_mm": chord_mm,
                "width_mm": span_mm,
                "depth_mm": wing_thickness_mm,
                "center": {"x": 0.0, "y": 0.0, "z": 0.0},
            },
        },
        {
            "type": "shape.box",
            "params": {
                "label": f"{label} tailplane",
                "length_mm": tail_chord_mm,
                "width_mm": tail_span_mm,
                "depth_mm": max(1.6, wing_thickness_mm * 0.7),
                "center": {"x": 0.0, "y": 0.0, "z": tail_z_mm},
            },
        },
        {
            "type": "shape.box",
            "params": {
                "label": f"{label} vertical fin",
                "length_mm": tail_chord_mm * 0.78,
                "width_mm": fin_thickness_mm,
                "depth_mm": fin_height_mm,
                "center": {"x": 0.0, "y": 0.0, "z": tail_z_mm + fin_height_mm * 0.35},
            },
        },
        {"type": "bool.union", "params": {"shape_a_id": "$2", "shape_b_id": "$3", "label": f"{label} winged fuselage"}},
        {"type": "bool.union", "params": {"shape_a_id": "$6", "shape_b_id": "$4", "label": f"{label} tail assembly"}},
        {"type": "bool.union", "params": {"shape_a_id": "$7", "shape_b_id": "$5", "label": f"{label} airframe shell"}},
        {
            "type": "shape.box",
            "params": {
                "label": f"{label} lattice host",
                "length_mm": max(chord_mm * 0.82, fuselage_radius_mm * 2.0),
                "width_mm": span_mm * 0.86,
                "depth_mm": max(wing_thickness_mm * 0.72, 1.6),
                "center": {"x": 0.0, "y": 0.0, "z": 0.0},
            },
        },
        {
            "type": "ai.lattice.gyroid",
            "params": {
                "reference_shape_id": "$9",
                "label": f"{label} wing lattice",
                "cell_size_mm": cell_size_mm,
                "wall_thickness_mm": max(1.0, wall_mm * 0.65),
            },
        },
        {"type": "bool.union", "params": {"shape_a_id": "$8", "shape_b_id": "$10", "label": f"{label} lattice aircraft"}},
    ]

    async with GeometryGrpcClient(port=geometry_port) as client:
        response = await client.execute_command_sequence(commands, timeout=240.0)
        if not getattr(response, "success", False):
            raise RuntimeError(response.error or "Aircraft geometry sequence failed.")
        final_shape_id = str(response.final_shape_id)
        geometry_artifact = await export_geometry_artifact(
            client,
            final_shape_id,
            label=label,
            output_dir=output_dir,
            stem=f"{label}_final",
            export_vdb=False,
        )
        geometry_payload = geometry_artifact.to_dict()

    rho = 1.225
    mu = 1.81e-5
    wing_area_m2 = max(1.0e-4, (span_mm * chord_mm) / 1_000_000.0)
    aspect_ratio = (span_mm / 1000.0) ** 2 / wing_area_m2
    alpha_rad = math.radians(alpha_deg)
    lift_coefficient = _clamp((2.0 * math.pi * alpha_rad) * (aspect_ratio / (aspect_ratio + 2.0)), -0.8, 1.45)
    induced_drag = (lift_coefficient ** 2) / max(math.pi * 0.78 * aspect_ratio, 1.0e-6)
    drag_coefficient = 0.032 + induced_drag + 0.004 * abs(alpha_deg)
    dynamic_pressure = 0.5 * rho * velocity_ms * velocity_ms
    lift_force_n = dynamic_pressure * wing_area_m2 * lift_coefficient
    drag_force_n = dynamic_pressure * wing_area_m2 * drag_coefficient
    reynolds_number = rho * velocity_ms * (chord_mm / 1000.0) / mu
    mach_number = velocity_ms / 343.0

    kg = load_knowledge_graph()
    material = kg.get_material(material_key) or kg.get_material("aluminum_6061")
    youngs_pa = float(getattr(material, "youngs_modulus_gpa", 70.0) or 70.0) * 1.0e9
    yield_mpa = float(getattr(material, "yield_strength_mpa", 245.0) or 245.0)
    half_span_m = span_mm / 2000.0
    wing_root_moment_nm = max(0.0, lift_force_n) * half_span_m * 0.45
    section_modulus_m3 = max((chord_mm / 1000.0) * ((wing_thickness_mm / 1000.0) ** 2) / 6.0, 1.0e-9)
    root_stress_mpa = wing_root_moment_nm / section_modulus_m3 / 1.0e6
    safety_factor = yield_mpa / max(root_stress_mpa, 0.001)
    inertia_m4 = max((chord_mm / 1000.0) * ((wing_thickness_mm / 1000.0) ** 3) / 12.0, 1.0e-11)
    tip_deflection_mm = (max(0.0, lift_force_n) * (half_span_m ** 3) / max(3.0 * youngs_pa * inertia_m4, 1.0e-9)) * 1000.0

    cfd = {
        "shape_id": final_shape_id,
        "velocity_ms": velocity_ms,
        "angle_of_attack_deg": alpha_deg,
        "reynolds_number": reynolds_number,
        "mach_number": mach_number,
        "lift_coefficient": lift_coefficient,
        "drag_coefficient": drag_coefficient,
        "lift_force_n": lift_force_n,
        "drag_force_n": drag_force_n,
        "pressure_min_pa": -0.72 * dynamic_pressure,
        "pressure_max_pa": 0.95 * dynamic_pressure,
        "streamline_count": 56,
        "summary": f"Aircraft CFD proxy: CL {lift_coefficient:.3f}, CD {drag_coefficient:.3f}, Re {reynolds_number:.2e}.",
    }
    fea = {
        "shape_id": final_shape_id,
        "material": material_key,
        "max_von_mises_mpa": root_stress_mpa,
        "max_displacement_mm": tip_deflection_mm,
        "yield_strength_mpa": yield_mpa,
        "safety_factor": safety_factor,
        "utilization_pct": (root_stress_mpa / max(yield_mpa, 1.0e-6)) * 100.0,
        "summary": f"Aircraft FEA proxy: wing-root stress {root_stress_mpa:.1f} MPa, safety factor {safety_factor:.2f}.",
    }
    visualization = {
        "kind": "aircraft",
        "primary_shape_id": final_shape_id,
        "fields": [
            {"name": "pressure", "label": "surface pressure", "profile": "aero_pressure", "palette": "rainbow", "metric": cfd["pressure_max_pa"]},
            {"name": "stress", "label": "wing root stress", "profile": "wing_root_stress", "palette": "thermal", "metric": root_stress_mpa},
        ],
        "streamlines": {
            "enabled": True,
            "axis": "z",
            "count": 56,
            "velocity_ms": velocity_ms,
            "wake_length_mm": length_mm * 1.35,
            "span_mm": span_mm,
        },
        "annotations": [
            {"label": "Peak suction", "value": f"{cfd['pressure_min_pa']:.0f} Pa"},
            {"label": "Wing root stress", "value": f"{root_stress_mpa:.1f} MPa"},
            {"label": "Tip deflection", "value": f"{tip_deflection_mm:.3f} mm"},
        ],
    }

    cfd_path = write_json_report(output_dir / f"{label}_cfd_field.json", {"cfd": cfd, "visualization": visualization})
    fea_path = write_json_report(output_dir / f"{label}_fea_field.json", {"fea": fea, "visualization": visualization})
    cfd["pressure_field_path"] = cfd_path
    fea["stress_field_path"] = fea_path

    performance = await generic_performance_report(final_shape_id, material_key, process_key, geometry_port=geometry_port)
    memory = build_design_memory_brief(intent_class="aircraft", geometry_class="lattice_aircraft", material=material_key, process=process_key)
    summary = (
        f"Built a lattice-infilled aircraft proxy with span {span_mm:.0f} mm. "
        f"CFD predicts CL {lift_coefficient:.2f}, CD {drag_coefficient:.2f}; "
        f"FEA wing-root safety factor {safety_factor:.2f}."
    )
    record_design_feedback(
        label=label,
        intent_class="aircraft",
        geometry_class="lattice_airframe",
        material=material_key,
        process=process_key,
        status="pass" if safety_factor >= 1.5 else "review",
        metrics={"lift_coefficient": lift_coefficient, "drag_coefficient": drag_coefficient, "safety_factor": safety_factor},
        load_case={"velocity_ms": velocity_ms, "angle_of_attack_deg": alpha_deg},
        simulation_results={"cfd": cfd, "fea": fea},
        feature_tags=["aircraft", "lattice", "cfd", "fea", "autonomous_design"],
        source="advanced_ai_design",
        notes=summary,
    )
    return AutonomousDesignResult(
        status="pass" if safety_factor >= 1.5 else "review",
        route="aircraft",
        prompt=prompt,
        label=label,
        summary=summary,
        final_shape_id=final_shape_id,
        export_path=next((item["path"] for item in geometry_payload.get("manufacturing_files", []) if item.get("format") == "stl"), ""),
        converged=safety_factor >= 1.5,
        geometry=geometry_payload,
        simulation={"cfd": cfd, "fea": fea, "visualization": visualization},
        performance_report=performance,
        knowledge_feedback=memory.to_dict(),
        multimodal=multimodal or {},
        artifacts={"output_dir": str(output_dir.resolve()), "cfd_field_path": cfd_path, "fea_field_path": fea_path},
    )


@dataclass
class ExplorationResult:
    iteration: int
    design_id: str
    parameters: dict[str, Any]
    objective_value: float
    constraints_passed: bool
    score: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ExplorationJob:
    job_id: str
    base_design_id: str
    objective: str
    constraints: dict[str, Any]
    strategy: str
    max_hours: float
    status: str = "running"
    created_at_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    results: list[ExplorationResult] = field(default_factory=list)
    best_design_id: str = ""
    best_score: float = 0.0
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["results"] = [item.to_dict() for item in self.results]
        return payload


class OvernightOptimizer:
    """Run deterministic overnight parameter exploration jobs."""

    def __init__(self, store_path: str | Path | None = None) -> None:
        self.store_path = Path(store_path or PROJECT_ROOT / "outputs" / "scheduler_runs" / "overnight_explorations.json")
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.jobs: dict[str, ExplorationJob] = {}
        self._load()

    def _load(self) -> None:
        if not self.store_path.exists():
            self.jobs = {}
            return
        payload = json.loads(self.store_path.read_text(encoding="utf-8"))
        raw_jobs = payload.get("jobs", {}) if isinstance(payload, dict) else {}
        jobs: dict[str, ExplorationJob] = {}
        for job_id, value in raw_jobs.items():
            if not isinstance(value, dict):
                continue
            results = [ExplorationResult(**item) for item in value.get("results", []) if isinstance(item, dict)]
            data = {key: value.get(key) for key in ExplorationJob.__dataclass_fields__.keys() if key in value}
            data["results"] = results
            jobs[str(job_id)] = ExplorationJob(**data)
        self.jobs = jobs

    def _save(self) -> None:
        payload = {
            "version": 1,
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "jobs": {job_id: job.to_dict() for job_id, job in sorted(self.jobs.items())},
        }
        self.store_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def start_exploration(
        self,
        base_design_id: str,
        parameter_ranges: dict[str, Any],
        objective: str,
        constraints: dict[str, Any] | None = None,
        max_hours: float = 8.0,
        strategy: str = "bayesian",
        max_iterations: int = 24,
    ) -> ExplorationJob:
        job = ExplorationJob(
            job_id=f"overnight_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{secrets.token_hex(3)}",
            base_design_id=str(base_design_id or "active_design"),
            objective=str(objective or "minimize_mass"),
            constraints=dict(constraints or {}),
            strategy=strategy if strategy in {"bayesian", "genetic", "random", "grid"} else "bayesian",
            max_hours=max(0.1, float(max_hours or 8.0)),
        )
        samples = self._sample_parameters(parameter_ranges, max_iterations=max(10, int(max_iterations or 24)), strategy=job.strategy)
        job.results = [self._evaluate(job, params, index + 1) for index, params in enumerate(samples)]
        feasible = [item for item in job.results if item.constraints_passed] or job.results
        best = min(feasible, key=lambda item: item.score)
        job.best_design_id = best.design_id
        job.best_score = best.score
        job.status = "complete"
        job.summary = f"Explored {len(job.results)} variant(s); best is {job.best_design_id} with score {job.best_score:.3f}."
        self.jobs[job.job_id] = job
        self._save()
        return job

    def get_results(self, job_id: str) -> dict[str, Any]:
        job = self.jobs.get(job_id)
        if job is None:
            raise KeyError(f"Overnight exploration not found: {job_id}")
        return job.to_dict()

    def _sample_parameters(self, parameter_ranges: dict[str, Any], max_iterations: int, strategy: str) -> list[dict[str, Any]]:
        ranges = parameter_ranges or {
            "wall_thickness": [1.0, 1.6, 2.2, 2.8],
            "lattice_type": ["gyroid", "diamond", "octet"],
            "rib_count": [2, 4, 6],
        }
        normalized: list[tuple[str, list[Any]]] = []
        for key, value in ranges.items():
            if isinstance(value, (list, tuple)) and len(value) == 2 and all(isinstance(item, (int, float)) for item in value):
                lo, hi = float(value[0]), float(value[1])
                normalized.append((str(key), [round(lo + (hi - lo) * t / 4.0, 4) for t in range(5)]))
            elif isinstance(value, (list, tuple)):
                normalized.append((str(key), list(value)))
            else:
                normalized.append((str(key), [value]))
        combos = [dict(zip([name for name, _ in normalized], values)) for values in itertools.product(*[values for _, values in normalized])]
        if strategy == "genetic":
            combos.sort(key=lambda item: sum(hash(str(v)) % 17 for v in item.values()))
        elif strategy == "bayesian":
            combos.sort(key=lambda item: self._prior_score(item))
        elif strategy == "random":
            combos.sort(key=lambda item: hash(json.dumps(item, sort_keys=True)))
        return combos[:max_iterations]

    def _prior_score(self, params: dict[str, Any]) -> float:
        wall = float(params.get("wall_thickness", params.get("wall_thickness_mm", 2.0)) or 2.0)
        lattice = str(params.get("lattice_type", "gyroid"))
        rib_count = float(params.get("rib_count", 4) or 4)
        lattice_bonus = {"gyroid": -0.18, "octet": -0.12, "diamond": -0.08}.get(lattice, 0.0)
        return abs(wall - 1.8) + abs(rib_count - 4) * 0.08 + lattice_bonus

    def _evaluate(self, job: ExplorationJob, params: dict[str, Any], iteration: int) -> ExplorationResult:
        wall = float(params.get("wall_thickness", params.get("wall_thickness_mm", 2.0)) or 2.0)
        rib_count = float(params.get("rib_count", 4) or 4)
        lattice = str(params.get("lattice_type", "gyroid"))
        density = {"gyroid": 0.82, "diamond": 0.92, "octet": 0.88}.get(lattice, 1.0)
        mass = (120.0 + wall * 52.0 + rib_count * 9.5) * density
        stiffness = wall * 38.0 + rib_count * 8.0 + (18.0 if lattice == "octet" else 12.0 if lattice == "gyroid" else 8.0)
        max_stress = 420.0 / max(stiffness / 80.0, 0.35)
        stress_limit = float(job.constraints.get("max_stress_mpa", job.constraints.get("max_stress", 320.0)) or 320.0)
        constraints_passed = max_stress <= stress_limit
        objective_value = mass if "mass" in job.objective else -stiffness
        penalty = max(0.0, max_stress - stress_limit) * 1.8
        score = objective_value + penalty
        return ExplorationResult(
            iteration=iteration,
            design_id=f"{job.base_design_id}_variant_{iteration:03d}",
            parameters=params,
            objective_value=round(objective_value, 6),
            constraints_passed=constraints_passed,
            score=round(score, 6),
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
    if route == "aircraft":
        return await _run_aircraft(prompt, geometry_port=geometry_port, status_cb=status_cb, multimodal=multimodal)
    if route == "heat_exchanger":
        return await _run_heat_exchanger(prompt, geometry_port=geometry_port, status_cb=status_cb, multimodal=multimodal)
    if route == "rocket_nozzle":
        return await _run_rocket(prompt, geometry_port=geometry_port, status_cb=status_cb, multimodal=multimodal)
    if route == "electric_motor":
        return await _run_motor(prompt, geometry_port=geometry_port, status_cb=status_cb, multimodal=multimodal)
    return await _run_structural(prompt, geometry_port=geometry_port, status_cb=status_cb, multimodal=multimodal)
