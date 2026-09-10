from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE_DIR = PROJECT_ROOT / "ai_bridge"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(AI_BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE_DIR))

from cem_library.common import export_geometry_artifact, generic_performance_report, write_json_report
from geometry_client import GeometryGrpcClient
from knowledge_graph import append_design_history
from simulation.calculix_bridge import CalculiXBridge
from simulation.gmsh_bridge import GmshBridge


@dataclass
class ElectricMotorSpec:
    label: str = "actuation_motor"
    material_key: str = "aluminum_6061"
    process_key: str = "cnc_milling"
    torque_nm: float = 12.0
    rpm: float = 3200.0
    voltage_v: float = 48.0
    cooling_method: str = "liquid_jacket"
    mesh_size_mm: float = 3.2

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ElectricMotorReport:
    status: str
    label: str
    material: str
    process: str
    stator_shape_id: str
    rotor_shape_id: str
    shaft_shape_id: str
    summary: str
    geometry: dict[str, Any]
    electromagnetic_analysis: dict[str, Any]
    thermal_simulation: dict[str, Any]
    performance_report: dict[str, Any]
    report_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "label": self.label,
            "material": self.material,
            "process": self.process,
            "stator_shape_id": self.stator_shape_id,
            "rotor_shape_id": self.rotor_shape_id,
            "shaft_shape_id": self.shaft_shape_id,
            "summary": self.summary,
            "geometry": self.geometry,
            "electromagnetic_analysis": self.electromagnetic_analysis,
            "thermal_simulation": self.thermal_simulation,
            "performance_report": self.performance_report,
            "report_path": self.report_path,
        }


class ElectricMotorCEM:
    def __init__(self, geometry_port: int = 5050) -> None:
        self.geometry_port = geometry_port
        self.output_root = PROJECT_ROOT / "outputs" / "generated_geometry" / "electric_motor"
        self.work_root = PROJECT_ROOT / "outputs" / "simulation_results" / "electric_motor_cem"
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.work_root.mkdir(parents=True, exist_ok=True)
        self._mesher = GmshBridge(self.work_root)
        self._thermal_solver = CalculiXBridge()

    def _cooling_thermal_resistance(self, cooling_method: str) -> float:
        method = cooling_method.strip().lower()
        if "liquid" in method:
            return 0.42
        if "forced" in method:
            return 0.78
        return 1.55

    def _simulate_electromagnetics(self, spec: ElectricMotorSpec) -> dict[str, Any]:
        omega = spec.rpm * (2.0 * math.pi / 60.0)
        pole_pairs = max(2, min(8, round(spec.rpm / 1800.0)))
        slot_count = pole_pairs * 6
        flux_density_t = 0.92 if "liquid" in spec.cooling_method.lower() else 0.78
        torque_density_nm_per_cm3 = 0.055 if "liquid" in spec.cooling_method.lower() else 0.036
        active_volume_cm3 = max(spec.torque_nm / max(torque_density_nm_per_cm3, 1.0e-6), 80.0)

        stack_length_mm = max(54.0, min(110.0, 48.0 + (spec.torque_nm * 2.1)))
        rotor_radius_mm = math.sqrt((active_volume_cm3 * 1000.0) / (math.pi * stack_length_mm * 2.15))
        stator_inner_radius_mm = rotor_radius_mm * 1.16
        stator_outer_radius_mm = stator_inner_radius_mm * 1.38
        housing_thickness_mm = max(3.0, stator_outer_radius_mm * 0.10)

        for _ in range(6):
            airgap_radius_m = rotor_radius_mm / 1000.0
            active_length_m = stack_length_mm / 1000.0
            torque_constant = max(
                0.05,
                0.0065 * pole_pairs * slot_count * flux_density_t * airgap_radius_m * active_length_m * 1000.0,
            )
            phase_current_a = spec.torque_nm / max(torque_constant, 1.0e-6)
            phase_resistance_ohm = 0.038 * (stack_length_mm / 70.0) * (rotor_radius_mm / 24.0) / (1.15 if "liquid" in spec.cooling_method.lower() else 1.0)
            back_emf_v = torque_constant * omega
            required_voltage_v = back_emf_v + (phase_current_a * phase_resistance_ohm * 1.35)
            if required_voltage_v <= spec.voltage_v * 0.92:
                break
            stack_length_mm *= 1.07
            rotor_radius_mm *= 1.04
            stator_inner_radius_mm = rotor_radius_mm * 1.16
            stator_outer_radius_mm = stator_inner_radius_mm * 1.38
            housing_thickness_mm = max(3.0, stator_outer_radius_mm * 0.10)

        electrical_frequency_hz = spec.rpm * pole_pairs / 60.0
        stator_volume_cm3 = (math.pi * ((stator_outer_radius_mm ** 2) - (stator_inner_radius_mm ** 2)) * stack_length_mm) / 1000.0
        stator_mass_kg = stator_volume_cm3 * 0.0077
        copper_loss_w = 3.0 * (phase_current_a ** 2) * phase_resistance_ohm
        iron_loss_w = 0.78 * stator_mass_kg * electrical_frequency_hz * (flux_density_t ** 2)
        windage_loss_w = 0.035 * spec.torque_nm * omega
        mechanical_power_w = spec.torque_nm * omega
        total_losses_w = copper_loss_w + iron_loss_w + windage_loss_w
        electrical_power_w = mechanical_power_w + total_losses_w
        efficiency = mechanical_power_w / max(electrical_power_w, 1.0e-6)
        cooling_resistance_k_w = self._cooling_thermal_resistance(spec.cooling_method)
        temperature_rise_c = total_losses_w * cooling_resistance_k_w

        return {
            "pole_pairs": pole_pairs,
            "slot_count": slot_count,
            "stack_length_mm": stack_length_mm,
            "rotor_radius_mm": rotor_radius_mm,
            "stator_inner_radius_mm": stator_inner_radius_mm,
            "stator_outer_radius_mm": stator_outer_radius_mm,
            "housing_thickness_mm": housing_thickness_mm,
            "torque_constant_nm_per_a": torque_constant,
            "phase_current_a": phase_current_a,
            "phase_resistance_ohm": phase_resistance_ohm,
            "back_emf_v": back_emf_v,
            "required_voltage_v": required_voltage_v,
            "mechanical_power_w": mechanical_power_w,
            "electrical_power_w": electrical_power_w,
            "copper_loss_w": copper_loss_w,
            "iron_loss_w": iron_loss_w,
            "windage_loss_w": windage_loss_w,
            "total_losses_w": total_losses_w,
            "efficiency": efficiency,
            "temperature_rise_c": temperature_rise_c,
            "cooling_resistance_k_w": cooling_resistance_k_w,
            "electrical_frequency_hz": electrical_frequency_hz,
            "flux_density_t": flux_density_t,
        }

    async def _build_geometry(self, client: GeometryGrpcClient, spec: ElectricMotorSpec, sizing: dict[str, Any]) -> tuple[str, str, str, str]:
        stator_outer_radius_mm = float(sizing["stator_outer_radius_mm"])
        stator_inner_radius_mm = float(sizing["stator_inner_radius_mm"])
        housing_thickness_mm = float(sizing["housing_thickness_mm"])
        rotor_radius_mm = float(sizing["rotor_radius_mm"])
        stack_length_mm = float(sizing["stack_length_mm"])
        slot_count = int(sizing["slot_count"])
        shaft_radius_mm = max(5.0, rotor_radius_mm * 0.26)
        slot_geometry_count = max(6, min(slot_count, 8))
        coolant_path_count = 4

        housing = await client.create_cylinder(
            stator_outer_radius_mm + housing_thickness_mm,
            stack_length_mm,
            center=(0.0, 0.0, 0.0),
            label=f"{spec.label} Housing",
            timeout=80.0,
        )
        stator_bore = await client.create_cylinder(
            stator_inner_radius_mm,
            stack_length_mm + 6.0,
            center=(0.0, 0.0, 0.0),
            label=f"{spec.label} Stator Bore",
            timeout=80.0,
        )
        stator = await client.bool_subtract(housing.shape_id, stator_bore.shape_id, label=f"{spec.label} Stator Ring", timeout=90.0)
        thermal_proxy_shape_id = str(stator.shape_id)
        current_stator_id = str(stator.shape_id)

        slot_radius_mm = stator_inner_radius_mm * 0.82
        slot_tool_radius_mm = max(2.0, (stator_outer_radius_mm - stator_inner_radius_mm) * 0.28)
        for index in range(slot_geometry_count):
            theta = (2.0 * math.pi * index) / slot_geometry_count
            slot = await client.create_cylinder(
                slot_tool_radius_mm,
                stack_length_mm + 8.0,
                center=(slot_radius_mm * math.cos(theta), slot_radius_mm * math.sin(theta), 0.0),
                label=f"{spec.label} Slot {index + 1}",
                timeout=80.0,
            )
            stator = await client.bool_subtract(current_stator_id, slot.shape_id, label=f"{spec.label} Slotted Stator {index + 1}", timeout=90.0)
            current_stator_id = str(stator.shape_id)

        coolant_radius_mm = stator_outer_radius_mm + (housing_thickness_mm * 0.35)
        coolant_hole_radius_mm = max(1.6, housing_thickness_mm * 0.28)
        for index in range(coolant_path_count):
            theta = (2.0 * math.pi * index) / coolant_path_count
            coolant = await client.create_cylinder(
                coolant_hole_radius_mm,
                stack_length_mm + 10.0,
                center=(coolant_radius_mm * math.cos(theta), coolant_radius_mm * math.sin(theta), 0.0),
                label=f"{spec.label} Cooling Path {index + 1}",
                timeout=80.0,
            )
            stator = await client.bool_subtract(current_stator_id, coolant.shape_id, label=f"{spec.label} Cooled Stator {index + 1}", timeout=90.0)
            current_stator_id = str(stator.shape_id)
        stator_shape_id = current_stator_id

        rotor = await client.create_cylinder(
            rotor_radius_mm,
            stack_length_mm * 0.94,
            center=(0.0, 0.0, 0.0),
            label=f"{spec.label} Rotor",
            timeout=80.0,
        )
        shaft = await client.create_cylinder(
            shaft_radius_mm,
            stack_length_mm * 1.18,
            center=(0.0, 0.0, 0.0),
            label=f"{spec.label} Shaft",
            timeout=80.0,
        )
        rotor = await client.bool_union(rotor.shape_id, shaft.shape_id, label=f"{spec.label} Rotor Assembly", timeout=80.0)
        return stator_shape_id, str(rotor.shape_id), str(shaft.shape_id), thermal_proxy_shape_id

    async def design(self, spec: ElectricMotorSpec | None = None) -> ElectricMotorReport:
        spec = spec or ElectricMotorSpec()
        output_dir = self.output_root / spec.label
        output_dir.mkdir(parents=True, exist_ok=True)
        work_dir = self.work_root / spec.label
        work_dir.mkdir(parents=True, exist_ok=True)

        em = self._simulate_electromagnetics(spec)
        thermal_proxy_bounds: tuple[float, float, float, float, float, float] | None = None

        async with GeometryGrpcClient(port=self.geometry_port) as client:
            stator_shape_id, rotor_shape_id, shaft_shape_id, thermal_proxy_shape_id = await self._build_geometry(client, spec, em)
            stator_artifact = await export_geometry_artifact(
                client,
                stator_shape_id,
                "MotorStator",
                output_dir,
                f"{spec.label}_stator",
            )
            thermal_proxy_rel = (output_dir.relative_to(PROJECT_ROOT) / f"{spec.label}_thermal_proxy.stl").as_posix()
            thermal_proxy_stl = await client.export_stl(thermal_proxy_shape_id, thermal_proxy_rel, timeout=90.0)
            rotor_stl_rel = (output_dir.relative_to(PROJECT_ROOT) / f"{spec.label}_rotor.stl").as_posix()
            rotor_vdb_rel = (output_dir.relative_to(PROJECT_ROOT) / f"{spec.label}_rotor.vdb").as_posix()
            rotor_stl = await client.export_stl(rotor_shape_id, rotor_stl_rel, timeout=60.0)
            rotor_vdb = await client.export_openvdb(rotor_shape_id, rotor_vdb_rel, timeout=60.0)
            if spec.mesh_size_mm >= 12.0:
                proxy_props = await client.get_properties(thermal_proxy_shape_id, timeout=30.0)
                bounds = proxy_props.properties.bounds
                thermal_proxy_bounds = (
                    float(bounds.min.x),
                    float(bounds.min.y),
                    float(bounds.min.z),
                    float(bounds.max.x),
                    float(bounds.max.y),
                    float(bounds.max.z),
                )
            performance_report = await generic_performance_report(
                stator_shape_id,
                spec.material_key,
                spec.process_key,
                geometry_port=self.geometry_port,
            )

        if thermal_proxy_bounds is not None:
            thermal_mesh = self._mesher.generate_box_proxy_mesh(
                thermal_proxy_bounds,
                work_dir / "thermal",
                mesh_size_mm=spec.mesh_size_mm,
                model_name=f"{spec.label}_thermal",
            )
        else:
            thermal_mesh = self._mesher.generate_volume_mesh(
                thermal_proxy_stl.path,
                work_dir / "thermal",
                mesh_size_mm=spec.mesh_size_mm,
                model_name=f"{spec.label}_thermal",
            )
        ambient_c = 28.0 if "liquid" in spec.cooling_method.lower() else 35.0
        hot_end_c = ambient_c + float(em["temperature_rise_c"])
        thermal = self._thermal_solver.solve_thermal(
            thermal_mesh.mesh_path,
            job_name=f"{spec.label}_thermal",
            material_key=spec.material_key,
            cold_face_axis="z",
            hot_face_axis="z",
            cold_temperature_c=ambient_c,
            hot_temperature_c=hot_end_c,
        )

        rotor_files = [
            {"format": "stl", "path": rotor_stl.path, "description": "Rotor manufacturing export"},
            {"format": "openvdb", "path": rotor_vdb.path, "description": "Rotor volumetric export"},
        ]
        geometry_payload = stator_artifact.to_dict()
        geometry_payload["rotor_shape_id"] = rotor_shape_id
        geometry_payload["shaft_shape_id"] = shaft_shape_id
        geometry_payload["rotor_manufacturing_files"] = rotor_files

        thermal_payload = {
            "summary": thermal.summary,
            "max_temperature_c": thermal.max_temperature_c,
            "temperature_field_path": thermal.temperature_field_path,
            "mesh_path": thermal_mesh.mesh_path,
            "proxy_stl_path": thermal_proxy_stl.path,
        }
        summary = (
            f"Motor sizing achieved {spec.torque_nm:.1f} Nm at {spec.rpm:.0f} rpm with "
            f"{float(em['efficiency']) * 100.0:.1f}% estimated efficiency, "
            f"{float(em['phase_current_a']):.1f} A phase current, and "
            f"{float(em['temperature_rise_c']):.1f} C predicted temperature rise."
        )
        status = "pass" if float(em["required_voltage_v"]) <= spec.voltage_v * 1.02 else "review"
        report = ElectricMotorReport(
            status=status,
            label=spec.label,
            material=spec.material_key,
            process=spec.process_key,
            stator_shape_id=stator_shape_id,
            rotor_shape_id=rotor_shape_id,
            shaft_shape_id=shaft_shape_id,
            summary=summary,
            geometry=geometry_payload,
            electromagnetic_analysis=em,
            thermal_simulation=thermal_payload,
            performance_report=performance_report,
        )
        report.report_path = write_json_report(output_dir / f"{spec.label}_report.json", report.to_dict())

        append_design_history(
            {
                "label": spec.label,
                "intent_class": "electric_motor",
                "material": spec.material_key,
                "process": spec.process_key,
                "metrics": {
                    "torque_nm": spec.torque_nm,
                    "rpm": spec.rpm,
                    "efficiency": em["efficiency"],
                    "phase_current_a": em["phase_current_a"],
                    "temperature_rise_c": em["temperature_rise_c"],
                    "thermal_peak_c": thermal.max_temperature_c,
                },
                "notes": summary,
            }
        )

        return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Electric Motor CEM")
    parser.add_argument("--label", default="actuation_motor")
    parser.add_argument("--material", default="aluminum_6061")
    parser.add_argument("--process", default="cnc_milling")
    parser.add_argument("--torque-nm", type=float, default=12.0)
    parser.add_argument("--rpm", type=float, default=3200.0)
    parser.add_argument("--voltage-v", type=float, default=48.0)
    parser.add_argument("--cooling", default="liquid_jacket")
    parser.add_argument("--geometry-port", type=int, default=5050)
    args = parser.parse_args()

    spec = ElectricMotorSpec(
        label=args.label,
        material_key=args.material,
        process_key=args.process,
        torque_nm=args.torque_nm,
        rpm=args.rpm,
        voltage_v=args.voltage_v,
        cooling_method=args.cooling,
    )
    report = asyncio.run(ElectricMotorCEM(geometry_port=args.geometry_port).design(spec))
    print(json.dumps(report.to_dict(), indent=2))


if __name__ == "__main__":
    main()
