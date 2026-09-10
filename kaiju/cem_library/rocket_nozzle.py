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
from knowledge_graph import append_design_history, load_knowledge_graph
from simulation.calculix_bridge import CalculiXBridge
from simulation.gmsh_bridge import GmshBridge


G0 = 9.80665


@dataclass
class RocketNozzleSpec:
    label: str = "regen_nozzle"
    material_key: str = "stainless_steel_316l"
    process_key: str = "dmls"
    thrust_n: float = 3500.0
    propellant: str = "lox_rp1"
    chamber_pressure_bar: float = 28.0
    expansion_ratio: float = 9.5
    cooling_requirement: str = "regenerative"
    max_iterations: int = 2
    mesh_size_mm: float = 2.8

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RocketIteration:
    iteration: int
    shape_id: str
    stl_path: str
    mesh_path: str
    max_von_mises_mpa: float
    max_displacement_mm: float
    stress_field_path: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RocketNozzleReport:
    status: str
    label: str
    material: str
    process: str
    propellant: str
    final_shape_id: str
    converged: bool
    summary: str
    geometry: dict[str, Any]
    thermal_simulation: dict[str, Any]
    performance_report: dict[str, Any]
    thrust_curve: list[dict[str, Any]]
    iterations: list[RocketIteration] = field(default_factory=list)
    report_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "label": self.label,
            "material": self.material,
            "process": self.process,
            "propellant": self.propellant,
            "final_shape_id": self.final_shape_id,
            "converged": self.converged,
            "summary": self.summary,
            "geometry": self.geometry,
            "thermal_simulation": self.thermal_simulation,
            "performance_report": self.performance_report,
            "thrust_curve": list(self.thrust_curve),
            "iterations": [iteration.to_dict() for iteration in self.iterations],
            "report_path": self.report_path,
        }


class RocketNozzleCEM:
    _PROPELLANTS = {
        "lox_rp1": {
            "gamma": 1.22,
            "molecular_weight": 22.2,
            "chamber_temp_k": 3670.0,
            "c_star": 1660.0,
            "design_ambient_pa": 101325.0,
        },
        "lox_lch4": {
            "gamma": 1.24,
            "molecular_weight": 20.5,
            "chamber_temp_k": 3550.0,
            "c_star": 1760.0,
            "design_ambient_pa": 101325.0,
        },
        "n2o_ethanol": {
            "gamma": 1.21,
            "molecular_weight": 24.0,
            "chamber_temp_k": 3150.0,
            "c_star": 1540.0,
            "design_ambient_pa": 101325.0,
        },
    }

    def __init__(self, geometry_port: int = 5050) -> None:
        self.geometry_port = geometry_port
        self.output_root = PROJECT_ROOT / "outputs" / "generated_geometry" / "rocket_nozzle"
        self.work_root = PROJECT_ROOT / "outputs" / "simulation_results" / "rocket_nozzle_cem"
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.work_root.mkdir(parents=True, exist_ok=True)
        self._kg = load_knowledge_graph()
        self._mesher = GmshBridge(self.work_root)
        self._calculix = CalculiXBridge()

    def _allowable_stress(self, material_key: str) -> float:
        material = self._kg.get_material(material_key) or self._kg.get_material("stainless_steel_316l")
        assert material is not None
        payload = material.to_dict()
        yield_strength = float(payload.get("yield_strength_mpa", 290.0) or 290.0)
        safety_factor = float(payload.get("design_safety_factor", 1.8) or 1.8)
        return yield_strength / max(safety_factor, 1.0)

    def _max_service_temp(self, material_key: str) -> float:
        material = self._kg.get_material(material_key) or self._kg.get_material("stainless_steel_316l")
        assert material is not None
        return float(material.max_service_temp_c)

    def _solve_exit_mach(self, expansion_ratio: float, gamma: float) -> float:
        low = 1.0001
        high = 12.0
        for _ in range(80):
            mid = 0.5 * (low + high)
            area_ratio = (1.0 / mid) * ((2.0 / (gamma + 1.0)) * (1.0 + ((gamma - 1.0) * 0.5 * mid * mid))) ** ((gamma + 1.0) / (2.0 * (gamma - 1.0)))
            if area_ratio < expansion_ratio:
                low = mid
            else:
                high = mid
        return 0.5 * (low + high)

    def _thrust_curve(self, spec: RocketNozzleSpec) -> tuple[list[dict[str, Any]], dict[str, float]]:
        prop = self._PROPELLANTS.get(spec.propellant.lower(), self._PROPELLANTS["lox_rp1"])
        gamma = float(prop["gamma"])
        chamber_temp_k = float(prop["chamber_temp_k"])
        c_star = float(prop["c_star"])
        chamber_pressure_pa = spec.chamber_pressure_bar * 100000.0
        exit_mach = self._solve_exit_mach(spec.expansion_ratio, gamma)
        pressure_ratio = (1.0 + ((gamma - 1.0) * 0.5 * exit_mach * exit_mach)) ** (-gamma / (gamma - 1.0))
        exit_pressure_pa = chamber_pressure_pa * pressure_ratio
        gas_constant = 8314.462618 / float(prop["molecular_weight"])
        exhaust_velocity = math.sqrt(
            max(
                0.0,
                (2.0 * gamma / (gamma - 1.0))
                * gas_constant
                * chamber_temp_k
                * (1.0 - (pressure_ratio ** ((gamma - 1.0) / gamma))),
            )
        )
        design_pa = float(prop["design_ambient_pa"])
        cf_design = (exhaust_velocity / c_star) + ((exit_pressure_pa - design_pa) / chamber_pressure_pa) * spec.expansion_ratio
        throat_area_m2 = spec.thrust_n / max(chamber_pressure_pa * cf_design, 1.0e-9)
        mass_flow_kg_s = (chamber_pressure_pa * throat_area_m2) / max(c_star, 1.0e-9)
        exit_area_m2 = throat_area_m2 * spec.expansion_ratio
        throat_radius_mm = math.sqrt(throat_area_m2 / math.pi) * 1000.0
        exit_radius_mm = math.sqrt(exit_area_m2 / math.pi) * 1000.0
        chamber_radius_mm = max(throat_radius_mm * 2.4, throat_radius_mm + 8.0)

        curve = []
        for ambient_pa in (101325.0, 50000.0, 20000.0, 5000.0, 0.0):
            thrust = mass_flow_kg_s * exhaust_velocity + (exit_pressure_pa - ambient_pa) * exit_area_m2
            curve.append(
                {
                    "ambient_pressure_pa": ambient_pa,
                    "thrust_n": thrust,
                    "isp_s": thrust / max(mass_flow_kg_s * G0, 1.0e-9),
                }
            )

        return curve, {
            "throat_radius_mm": throat_radius_mm,
            "exit_radius_mm": exit_radius_mm,
            "chamber_radius_mm": chamber_radius_mm,
            "mass_flow_kg_s": mass_flow_kg_s,
            "exit_pressure_pa": exit_pressure_pa,
            "exhaust_velocity_m_s": exhaust_velocity,
        }

    async def _build_geometry(self, client: GeometryGrpcClient, spec: RocketNozzleSpec, sizing: dict[str, float]) -> str:
        throat_radius_mm = sizing["throat_radius_mm"]
        exit_radius_mm = sizing["exit_radius_mm"]
        chamber_radius_mm = sizing["chamber_radius_mm"]
        wall_thickness_mm = max(2.6, throat_radius_mm * 0.34)
        cooling_radius_mm = max(1.2, wall_thickness_mm * 0.42)

        exit_length_mm = max(exit_radius_mm * 2.7, 24.0)
        throat_length_mm = max(throat_radius_mm * 4.0, 12.0)
        chamber_length_mm = max(chamber_radius_mm * 3.2, 28.0)
        total_length_mm = exit_length_mm + throat_length_mm + chamber_length_mm

        z_cursor = -(total_length_mm * 0.5)
        exit_center_z = z_cursor + (exit_length_mm * 0.5)
        z_cursor += exit_length_mm
        throat_center_z = z_cursor + (throat_length_mm * 0.5)
        z_cursor += throat_length_mm
        chamber_center_z = z_cursor + (chamber_length_mm * 0.5)

        outer_exit = await client.create_cylinder(
            exit_radius_mm + wall_thickness_mm,
            exit_length_mm,
            center=(0.0, 0.0, exit_center_z),
            label=f"{spec.label} Outer Exit",
            timeout=50.0,
        )
        outer_throat = await client.create_cylinder(
            throat_radius_mm + wall_thickness_mm,
            throat_length_mm,
            center=(0.0, 0.0, throat_center_z),
            label=f"{spec.label} Outer Throat",
            timeout=50.0,
        )
        outer_chamber = await client.create_cylinder(
            chamber_radius_mm + wall_thickness_mm,
            chamber_length_mm,
            center=(0.0, 0.0, chamber_center_z),
            label=f"{spec.label} Outer Chamber",
            timeout=50.0,
        )
        outer = await client.bool_union(outer_exit.shape_id, outer_throat.shape_id, label=f"{spec.label} Outer Body A", timeout=60.0)
        outer = await client.bool_union(outer.shape_id, outer_chamber.shape_id, label=f"{spec.label} Outer Body B", timeout=60.0)

        inner_exit = await client.create_cylinder(
            exit_radius_mm,
            exit_length_mm,
            center=(0.0, 0.0, exit_center_z),
            label=f"{spec.label} Inner Exit",
            timeout=50.0,
        )
        inner_throat = await client.create_cylinder(
            throat_radius_mm,
            throat_length_mm,
            center=(0.0, 0.0, throat_center_z),
            label=f"{spec.label} Inner Throat",
            timeout=50.0,
        )
        inner_chamber = await client.create_cylinder(
            chamber_radius_mm,
            chamber_length_mm,
            center=(0.0, 0.0, chamber_center_z),
            label=f"{spec.label} Inner Chamber",
            timeout=50.0,
        )
        inner = await client.bool_union(inner_exit.shape_id, inner_throat.shape_id, label=f"{spec.label} Inner Flow A", timeout=60.0)
        inner = await client.bool_union(inner.shape_id, inner_chamber.shape_id, label=f"{spec.label} Inner Flow B", timeout=60.0)

        shell = await client.bool_subtract(outer.shape_id, inner.shape_id, label=f"{spec.label} Shell", timeout=60.0)

        flange = await client.create_cylinder(
            chamber_radius_mm + wall_thickness_mm * 1.4,
            max(4.0, wall_thickness_mm * 1.4),
            center=(0.0, 0.0, chamber_center_z + (chamber_length_mm * 0.55)),
            label=f"{spec.label} Mount Flange",
            timeout=40.0,
        )
        shell = await client.bool_union(shell.shape_id, flange.shape_id, label=f"{spec.label} Flanged Shell", timeout=60.0)

        coolant_radius_mm = max(throat_radius_mm + (wall_thickness_mm * 0.7), throat_radius_mm + cooling_radius_mm * 1.4)
        current_shape_id = str(shell.shape_id)
        for index in range(6):
            theta = (2.0 * math.pi * index) / 6.0
            channel = await client.create_cylinder(
                cooling_radius_mm,
                total_length_mm * 0.92,
                center=(coolant_radius_mm * math.cos(theta), coolant_radius_mm * math.sin(theta), 0.0),
                label=f"{spec.label} Cooling Channel {index + 1}",
                timeout=80.0,
            )
            shell = await client.bool_subtract(current_shape_id, channel.shape_id, label=f"{spec.label} Cooled Shell {index + 1}", timeout=90.0)
            current_shape_id = str(shell.shape_id)

        return current_shape_id

    async def design(self, spec: RocketNozzleSpec | None = None) -> RocketNozzleReport:
        spec = spec or RocketNozzleSpec()
        output_dir = self.output_root / spec.label
        output_dir.mkdir(parents=True, exist_ok=True)
        work_dir = self.work_root / spec.label
        work_dir.mkdir(parents=True, exist_ok=True)

        thrust_curve, sizing = self._thrust_curve(spec)
        allowable_stress_mpa = self._allowable_stress(spec.material_key)
        final_shape_id = ""
        iterations: list[RocketIteration] = []

        async with GeometryGrpcClient(port=self.geometry_port) as client:
            initial_shape_id = await self._build_geometry(client, spec, sizing)
            current_shape_id = initial_shape_id
            for iteration_index in range(spec.max_iterations):
                iteration_dir = work_dir / f"iter_{iteration_index + 1:02d}"
                iteration_dir.mkdir(parents=True, exist_ok=True)
                stl_rel = (iteration_dir.relative_to(PROJECT_ROOT) / f"{spec.label}_iter_{iteration_index + 1:02d}.stl").as_posix()
                stl_export = await client.export_stl(current_shape_id, stl_rel, timeout=60.0)
                if spec.mesh_size_mm >= 12.0:
                    properties = await client.get_properties(current_shape_id, timeout=30.0)
                    bounds = properties.properties.bounds
                    mesh_report = self._mesher.generate_box_proxy_mesh(
                        (
                            float(bounds.min.x),
                            float(bounds.min.y),
                            float(bounds.min.z),
                            float(bounds.max.x),
                            float(bounds.max.y),
                            float(bounds.max.z),
                        ),
                        iteration_dir,
                        mesh_size_mm=spec.mesh_size_mm,
                        model_name=f"{spec.label}_iter_{iteration_index + 1:02d}",
                    )
                else:
                    mesh_report = self._mesher.generate_volume_mesh(
                        stl_export.path,
                        iteration_dir,
                        mesh_size_mm=spec.mesh_size_mm,
                        model_name=f"{spec.label}_iter_{iteration_index + 1:02d}",
                    )
                structural = self._calculix.solve_structural(
                    mesh_report.mesh_path,
                    job_name=f"{spec.label}_iter_{iteration_index + 1:02d}",
                    material_key=spec.material_key,
                    fixed_axis="z",
                    fixed_mode="max",
                    load_axis="z",
                    load_mode="min",
                    load_direction="z",
                    load_magnitude_n=-(spec.thrust_n * 0.85),
                )
                iterations.append(
                    RocketIteration(
                        iteration=iteration_index + 1,
                        shape_id=current_shape_id,
                        stl_path=str(stl_export.path),
                        mesh_path=mesh_report.mesh_path,
                        max_von_mises_mpa=structural.max_von_mises_mpa,
                        max_displacement_mm=structural.max_displacement_mm,
                        stress_field_path=structural.stress_field_path,
                    )
                )
                if structural.max_von_mises_mpa <= allowable_stress_mpa or iteration_index >= spec.max_iterations - 1:
                    break

                stress_field_rel = Path(structural.stress_field_path).relative_to(PROJECT_ROOT).as_posix()
                reinforce = await client.execute_command_sequence(
                    [
                        {
                            "type": "field.driven.shell",
                            "params": {
                                "shape_id": current_shape_id,
                                "field_path": stress_field_rel,
                                "min_thickness_mm": 1.2,
                                "max_thickness_mm": 4.8,
                                "threshold": 0.62,
                                "influence_radius_mm": 5.5,
                                "sample_limit": 14,
                                "label": f"{spec.label} Reinforced Iter {iteration_index + 2}",
                            },
                        },
                        {
                            "type": "mesh.smooth",
                            "params": {
                                "shape_id": "$1",
                                "distance_mm": 0.7,
                                "label": f"{spec.label} Smoothed Iter {iteration_index + 2}",
                            },
                        },
                    ],
                    timeout=120.0,
                )
                if not reinforce.success:
                    raise RuntimeError(f"Rocket nozzle reinforcement failed: {reinforce.error}")
                current_shape_id = str(reinforce.final_shape_id or reinforce.steps[-1].shape.shape_id)

            final_shape_id = current_shape_id
            geometry_artifact = await export_geometry_artifact(
                client,
                final_shape_id,
                "RocketNozzle",
                output_dir,
                spec.label,
            )
            performance_report = await generic_performance_report(
                final_shape_id,
                spec.material_key,
                spec.process_key,
                geometry_port=self.geometry_port,
            )

        final_stl_path = next(
            artifact.path
            for artifact in geometry_artifact.manufacturing_files
            if artifact.format == "stl"
        )
        if spec.mesh_size_mm >= 12.0:
            bounds = geometry_artifact.bounds
            thermal_mesh = self._mesher.generate_box_proxy_mesh(
                (
                    float(bounds["min"]["x"]),
                    float(bounds["min"]["y"]),
                    float(bounds["min"]["z"]),
                    float(bounds["max"]["x"]),
                    float(bounds["max"]["y"]),
                    float(bounds["max"]["z"]),
                ),
                work_dir / "thermal",
                mesh_size_mm=max(12.0, spec.mesh_size_mm * 0.95),
                model_name=f"{spec.label}_thermal",
            )
        else:
            thermal_mesh = self._mesher.generate_volume_mesh(
                final_stl_path,
                work_dir / "thermal",
                mesh_size_mm=max(2.4, spec.mesh_size_mm * 0.95),
                model_name=f"{spec.label}_thermal",
            )
        chamber_hot_wall_c = min(980.0, (self._PROPELLANTS.get(spec.propellant.lower(), self._PROPELLANTS["lox_rp1"])["chamber_temp_k"] - 273.15) * 0.34)
        thermal = self._calculix.solve_thermal(
            thermal_mesh.mesh_path,
            job_name=f"{spec.label}_thermal",
            material_key=spec.material_key,
            cold_face_axis="z",
            hot_face_axis="z",
            cold_temperature_c=140.0 if spec.cooling_requirement.lower().startswith("regen") else 220.0,
            hot_temperature_c=chamber_hot_wall_c,
        )
        thermal_margin_c = self._max_service_temp(spec.material_key) - thermal.max_temperature_c
        converged = bool(iterations) and iterations[-1].max_von_mises_mpa <= allowable_stress_mpa
        thrust_sl = thrust_curve[0]["thrust_n"] if thrust_curve else spec.thrust_n
        thrust_vac = thrust_curve[-1]["thrust_n"] if thrust_curve else spec.thrust_n
        summary = (
            f"Rocket nozzle predicted {thrust_sl:.0f} N at sea level and {thrust_vac:.0f} N in vacuum. "
            f"Structural stress {iterations[0].max_von_mises_mpa:.1f} -> {iterations[-1].max_von_mises_mpa:.1f} MPa; "
            f"thermal peak {thermal.max_temperature_c:.1f} C with {thermal_margin_c:.1f} C service margin."
        )
        status = "pass" if converged and thermal_margin_c >= 0 else "review"

        thermal_payload = {
            "summary": thermal.summary,
            "max_temperature_c": thermal.max_temperature_c,
            "temperature_field_path": thermal.temperature_field_path,
            "thermal_margin_c": thermal_margin_c,
            "mesh_path": thermal_mesh.mesh_path,
        }
        report = RocketNozzleReport(
            status=status,
            label=spec.label,
            material=spec.material_key,
            process=spec.process_key,
            propellant=spec.propellant,
            final_shape_id=final_shape_id,
            converged=converged,
            summary=summary,
            geometry=geometry_artifact.to_dict(),
            thermal_simulation=thermal_payload,
            performance_report=performance_report,
            thrust_curve=thrust_curve,
            iterations=iterations,
        )
        report.report_path = write_json_report(output_dir / f"{spec.label}_report.json", report.to_dict())

        append_design_history(
            {
                "label": spec.label,
                "intent_class": "rocket_nozzle",
                "material": spec.material_key,
                "process": spec.process_key,
                "metrics": {
                    "sea_level_thrust_n": thrust_sl,
                    "vacuum_thrust_n": thrust_vac,
                    "final_stress_mpa": iterations[-1].max_von_mises_mpa if iterations else 0.0,
                    "thermal_peak_c": thermal.max_temperature_c,
                    "thermal_margin_c": thermal_margin_c,
                    "converged": converged,
                },
                "notes": summary,
            }
        )

        return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Rocket Nozzle CEM")
    parser.add_argument("--label", default="regen_nozzle")
    parser.add_argument("--material", default="stainless_steel_316l")
    parser.add_argument("--process", default="dmls")
    parser.add_argument("--thrust-n", type=float, default=3500.0)
    parser.add_argument("--propellant", default="lox_rp1")
    parser.add_argument("--chamber-pressure-bar", type=float, default=28.0)
    parser.add_argument("--expansion-ratio", type=float, default=9.5)
    parser.add_argument("--geometry-port", type=int, default=5050)
    args = parser.parse_args()

    spec = RocketNozzleSpec(
        label=args.label,
        material_key=args.material,
        process_key=args.process,
        thrust_n=args.thrust_n,
        propellant=args.propellant,
        chamber_pressure_bar=args.chamber_pressure_bar,
        expansion_ratio=args.expansion_ratio,
    )
    report = asyncio.run(RocketNozzleCEM(geometry_port=args.geometry_port).design(spec))
    print(json.dumps(report.to_dict(), indent=2))


if __name__ == "__main__":
    main()
