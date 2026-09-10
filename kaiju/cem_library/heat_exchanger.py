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

from cem_library.common import (
    ManufacturingArtifact,
    export_geometry_artifact,
    generic_performance_report,
    write_json_report,
)
from geometry_client import GeometryGrpcClient
from knowledge_graph import append_design_history, load_knowledge_graph
from simulation.calculix_bridge import CalculiXBridge
from simulation.gmsh_bridge import GmshBridge
from simulation.su2_bridge import SU2Bridge


@dataclass
class HeatExchangerSpec:
    label: str = "counterflow_hx"
    material_key: str = "aluminum_6061"
    process_key: str = "dmls"
    length_mm: float = 72.0
    width_mm: float = 42.0
    height_mm: float = 30.0
    shell_thickness_mm: float = 2.2
    cell_size_mm: float = 14.0
    wall_thickness_mm: float = 2.1
    hot_mass_flow_kg_s: float = 0.12
    cold_mass_flow_kg_s: float = 0.10
    hot_inlet_temp_c: float = 92.0
    cold_inlet_temp_c: float = 24.0
    pressure_drop_budget_pa: float = 12000.0
    target_effectiveness: float = 0.64
    design_iterations: int = 3

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CounterflowIteration:
    iteration: int
    cell_size_mm: float
    wall_thickness_mm: float
    porosity: float
    hot_reynolds: float
    cold_reynolds: float
    hot_pressure_drop_pa: float
    cold_pressure_drop_pa: float
    effectiveness: float
    heat_duty_w: float
    hot_outlet_temp_c: float
    cold_outlet_temp_c: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HeatExchangerReport:
    status: str
    label: str
    material: str
    process: str
    final_shape_id: str
    shell_shape_id: str
    converged: bool
    summary: str
    geometry: dict[str, Any]
    thermal_simulation: dict[str, Any]
    cfd_simulation: dict[str, Any]
    performance_report: dict[str, Any]
    iterations: list[CounterflowIteration] = field(default_factory=list)
    manufacturing_files: list[dict[str, Any]] = field(default_factory=list)
    report_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "label": self.label,
            "material": self.material,
            "process": self.process,
            "final_shape_id": self.final_shape_id,
            "shell_shape_id": self.shell_shape_id,
            "converged": self.converged,
            "summary": self.summary,
            "geometry": self.geometry,
            "thermal_simulation": self.thermal_simulation,
            "cfd_simulation": self.cfd_simulation,
            "performance_report": self.performance_report,
            "iterations": [iteration.to_dict() for iteration in self.iterations],
            "manufacturing_files": list(self.manufacturing_files),
            "report_path": self.report_path,
        }


class HeatExchangerCEM:
    def __init__(self, geometry_port: int = 5050) -> None:
        self.geometry_port = geometry_port
        self.output_root = PROJECT_ROOT / "outputs" / "generated_geometry" / "heat_exchanger"
        self.work_root = PROJECT_ROOT / "outputs" / "simulation_results" / "heat_exchanger_cem"
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.work_root.mkdir(parents=True, exist_ok=True)
        self._kg = load_knowledge_graph()
        self._mesher = GmshBridge(self.work_root)
        self._thermal_solver = CalculiXBridge()
        self._su2 = SU2Bridge()

    def _material_conductivity(self, material_key: str) -> float:
        material = self._kg.get_material(material_key) or self._kg.get_material("aluminum_6061")
        assert material is not None
        return float(material.thermal_conductivity_w_mk)

    def _counterflow_step(self, spec: HeatExchangerSpec, cell_size_mm: float, wall_thickness_mm: float, iteration: int) -> CounterflowIteration:
        rho = 997.0
        mu = 8.9e-4
        cp = 4182.0
        k_fluid = 0.62
        pr = 6.1
        length_m = spec.length_mm / 1000.0
        frontal_area_m2 = (spec.width_mm * spec.height_mm) / 1_000_000.0
        porosity = max(0.42, min(0.86, 1.0 - (1.85 * wall_thickness_mm / max(cell_size_mm, 0.5))))
        active_area_m2 = max(frontal_area_m2 * porosity * 0.42, 1.0e-5)
        hydraulic_diameter_m = max(0.0015, ((cell_size_mm - (1.25 * wall_thickness_mm)) * 0.72) / 1000.0)

        velocity_hot = spec.hot_mass_flow_kg_s / max(rho * active_area_m2, 1.0e-6)
        velocity_cold = spec.cold_mass_flow_kg_s / max(rho * active_area_m2, 1.0e-6)
        re_hot = rho * velocity_hot * hydraulic_diameter_m / mu
        re_cold = rho * velocity_cold * hydraulic_diameter_m / mu

        def friction_factor(reynolds: float) -> float:
            if reynolds < 1.0:
                return 64.0
            if reynolds < 2300.0:
                return 64.0 / reynolds
            return 0.3164 / (reynolds ** 0.25)

        def nusselt(reynolds: float) -> float:
            if reynolds < 2300.0:
                return 4.36
            return 0.023 * (reynolds ** 0.8) * (pr ** 0.4)

        hot_pressure_drop_pa = friction_factor(re_hot) * (length_m / hydraulic_diameter_m) * 0.5 * rho * (velocity_hot ** 2) * 2.2
        cold_pressure_drop_pa = friction_factor(re_cold) * (length_m / hydraulic_diameter_m) * 0.5 * rho * (velocity_cold ** 2) * 2.2

        h_hot = nusselt(re_hot) * k_fluid / hydraulic_diameter_m
        h_cold = nusselt(re_cold) * k_fluid / hydraulic_diameter_m
        conductivity = self._material_conductivity(spec.material_key)
        core_volume_mm3 = spec.length_mm * spec.width_mm * spec.height_mm
        exchange_area_m2 = max(0.015, (2.8 * core_volume_mm3 / max(cell_size_mm, 1.0)) / 1_000_000.0)
        wall_resistance = (wall_thickness_mm / 1000.0) / max(conductivity, 1.0e-6)
        overall_u = 1.0 / max((1.0 / max(h_hot, 1.0)) + wall_resistance + (1.0 / max(h_cold, 1.0)), 1.0e-9)

        c_hot = spec.hot_mass_flow_kg_s * cp
        c_cold = spec.cold_mass_flow_kg_s * cp
        c_min = min(c_hot, c_cold)
        c_max = max(c_hot, c_cold)
        capacity_ratio = c_min / max(c_max, 1.0e-9)
        ntu = overall_u * exchange_area_m2 / max(c_min, 1.0e-9)
        if abs(1.0 - capacity_ratio) < 1.0e-6:
            effectiveness = ntu / max(1.0 + ntu, 1.0e-9)
        else:
            exponent = -ntu * (1.0 - capacity_ratio)
            effectiveness = (1.0 - math.exp(exponent)) / max(1.0 - (capacity_ratio * math.exp(exponent)), 1.0e-9)
        effectiveness = max(0.0, min(effectiveness, 0.97))

        heat_duty_w = effectiveness * c_min * max(spec.hot_inlet_temp_c - spec.cold_inlet_temp_c, 0.0)
        hot_outlet_temp_c = spec.hot_inlet_temp_c - (heat_duty_w / max(c_hot, 1.0e-9))
        cold_outlet_temp_c = spec.cold_inlet_temp_c + (heat_duty_w / max(c_cold, 1.0e-9))

        return CounterflowIteration(
            iteration=iteration,
            cell_size_mm=cell_size_mm,
            wall_thickness_mm=wall_thickness_mm,
            porosity=porosity,
            hot_reynolds=re_hot,
            cold_reynolds=re_cold,
            hot_pressure_drop_pa=hot_pressure_drop_pa,
            cold_pressure_drop_pa=cold_pressure_drop_pa,
            effectiveness=effectiveness,
            heat_duty_w=heat_duty_w,
            hot_outlet_temp_c=hot_outlet_temp_c,
            cold_outlet_temp_c=cold_outlet_temp_c,
        )

    def _iterate_design(self, spec: HeatExchangerSpec) -> tuple[list[CounterflowIteration], float, float, bool]:
        iterations: list[CounterflowIteration] = []
        cell_size = spec.cell_size_mm
        wall_thickness = spec.wall_thickness_mm
        converged = False

        for iteration_index in range(1, spec.design_iterations + 1):
            result = self._counterflow_step(spec, cell_size, wall_thickness, iteration_index)
            iterations.append(result)
            worst_pressure = max(result.hot_pressure_drop_pa, result.cold_pressure_drop_pa)
            if worst_pressure <= spec.pressure_drop_budget_pa and result.effectiveness >= spec.target_effectiveness:
                converged = True
                break
            if worst_pressure > spec.pressure_drop_budget_pa:
                cell_size *= 1.12
                wall_thickness = max(1.4, wall_thickness * 0.94)
            elif result.effectiveness < spec.target_effectiveness:
                cell_size = max(8.0, cell_size * 0.94)
                wall_thickness = min(cell_size * 0.24, wall_thickness * 1.08)

        return iterations, cell_size, wall_thickness, converged

    async def _build_geometry(
        self,
        client: GeometryGrpcClient,
        spec: HeatExchangerSpec,
        cell_size_mm: float,
        wall_thickness_mm: float,
    ) -> tuple[str, str, str, str]:
        outer = await client.create_box(
            spec.length_mm,
            spec.width_mm,
            spec.height_mm,
            center=(0.0, 0.0, 0.0),
            label=f"{spec.label} Envelope",
            timeout=40.0,
        )
        shell = await client.shell(
            outer.shape_id,
            spec.shell_thickness_mm,
            label=f"{spec.label} Shell",
            timeout=40.0,
        )

        core = await client.create_box(
            max(spec.length_mm - (2.0 * (spec.shell_thickness_mm + 2.0)), 12.0),
            max(spec.width_mm - (2.0 * (spec.shell_thickness_mm + 2.0)), 12.0),
            max(spec.height_mm - (2.0 * (spec.shell_thickness_mm + 2.0)), 12.0),
            center=(0.0, 0.0, 0.0),
            label=f"{spec.label} Core Envelope",
            timeout=40.0,
        )
        gyroid = await client.create_gyroid(
            cell_size_mm=cell_size_mm,
            wall_thickness_mm=wall_thickness_mm,
            reference_shape_id=core.shape_id,
            label=f"{spec.label} Gyroid Core",
            timeout=60.0,
        )
        assembly = await client.bool_union(shell.shape_id, gyroid.shape_id, label=f"{spec.label} Core Assembly", timeout=60.0)
        thermal_proxy = await client.bool_union(shell.shape_id, core.shape_id, label=f"{spec.label} Thermal Proxy", timeout=60.0)
        current_shape_id = str(assembly.shape_id)

        port_radius = max(3.5, min(spec.width_mm, spec.height_mm) * 0.14)
        port_length = spec.height_mm + 14.0
        port_positions = [
            (-spec.length_mm * 0.32, -spec.width_mm * 0.22, 0.0),
            (spec.length_mm * 0.32, -spec.width_mm * 0.22, 0.0),
            (spec.length_mm * 0.32, spec.width_mm * 0.22, 0.0),
            (-spec.length_mm * 0.32, spec.width_mm * 0.22, 0.0),
        ]
        for index, position in enumerate(port_positions, start=1):
            port = await client.create_cylinder(
                port_radius,
                port_length,
                center=position,
                label=f"{spec.label} Port {index}",
                timeout=40.0,
            )
            merged = await client.bool_union(current_shape_id, port.shape_id, label=f"{spec.label} With Port {index}", timeout=60.0)
            current_shape_id = str(merged.shape_id)

        smoothed = await client.smoothen(current_shape_id, 0.55, label=f"{spec.label} Smoothed", timeout=50.0)
        return str(smoothed.shape_id), str(shell.shape_id), str(thermal_proxy.shape_id), str(outer.shape_id)

    async def design(self, spec: HeatExchangerSpec | None = None) -> HeatExchangerReport:
        spec = spec or HeatExchangerSpec()
        iterations, final_cell_size_mm, final_wall_thickness_mm, converged = self._iterate_design(spec)
        output_dir = self.output_root / spec.label
        output_dir.mkdir(parents=True, exist_ok=True)
        work_dir = self.work_root / spec.label
        work_dir.mkdir(parents=True, exist_ok=True)

        async with GeometryGrpcClient(port=self.geometry_port) as client:
            final_shape_id, shell_shape_id, thermal_proxy_shape_id, cfd_proxy_shape_id = await self._build_geometry(client, spec, final_cell_size_mm, final_wall_thickness_mm)
            geometry_artifact = await export_geometry_artifact(
                client,
                final_shape_id,
                "HeatExchanger",
                output_dir,
                spec.label,
            )
            shell_stl_rel = (output_dir.relative_to(PROJECT_ROOT) / f"{spec.label}_shell.stl").as_posix()
            shell_stl = await client.export_stl(shell_shape_id, shell_stl_rel, timeout=60.0)
            thermal_proxy_rel = (output_dir.relative_to(PROJECT_ROOT) / f"{spec.label}_thermal_proxy.stl").as_posix()
            thermal_proxy_stl = await client.export_stl(thermal_proxy_shape_id, thermal_proxy_rel, timeout=60.0)
            cfd_proxy_rel = (output_dir.relative_to(PROJECT_ROOT) / f"{spec.label}_cfd_proxy.stl").as_posix()
            cfd_proxy_stl = await client.export_stl(cfd_proxy_shape_id, cfd_proxy_rel, timeout=60.0)
            performance_report = await generic_performance_report(
                final_shape_id,
                spec.material_key,
                spec.process_key,
                geometry_port=self.geometry_port,
            )

        thermal_mesh = self._mesher.generate_volume_mesh(
            thermal_proxy_stl.path,
            work_dir / "thermal",
            mesh_size_mm=max(4.0, min(spec.width_mm, spec.height_mm) / 8.5),
            model_name=f"{spec.label}_thermal",
        )
        thermal = self._thermal_solver.solve_thermal(
            thermal_mesh.mesh_path,
            job_name=f"{spec.label}_thermal",
            material_key=spec.material_key,
            cold_face_axis="x",
            hot_face_axis="x",
            cold_temperature_c=spec.cold_inlet_temp_c,
            hot_temperature_c=spec.hot_inlet_temp_c,
        )

        cfd_mesh = self._mesher.generate_external_flow_mesh(
            cfd_proxy_stl.path,
            work_dir / "cfd",
            mesh_size_mm=max(12.0, max(spec.length_mm, spec.width_mm, spec.height_mm) / 5.0),
            model_name=f"{spec.label}_cfd",
            inlet_padding_ratio=0.85,
            outlet_padding_ratio=1.25,
            transverse_padding_ratio=0.95,
        )
        cfd = self._su2.run_external_flow(
            cfd_mesh.element_path,
            job_name=f"{spec.label}_cfd",
            mach_number=0.045,
            angle_of_attack_deg=0.0,
            reynolds_number=max(8.0e4, (spec.cold_mass_flow_kg_s + spec.hot_mass_flow_kg_s) * 4.0e5),
        )

        thermal_payload = {
            "summary": thermal.summary,
            "max_temperature_c": thermal.max_temperature_c,
            "temperature_field_path": thermal.temperature_field_path,
            "proxy_stl_path": thermal_proxy_stl.path,
            "mesh_path": thermal_mesh.mesh_path,
        }
        cfd_payload = {
            "summary": cfd.summary,
            "drag_coefficient": cfd.drag_coefficient,
            "lift_coefficient": cfd.lift_coefficient,
            "pressure_field_path": cfd.pressure_field_path,
            "su2_mesh_path": cfd_mesh.element_path,
            "proxy_stl_path": cfd_proxy_stl.path,
            "stdout_path": cfd.stdout_path,
            "stderr_path": cfd.stderr_path,
        }

        final_iteration = iterations[-1]
        summary = (
            f"Counterflow HX achieved effectiveness {final_iteration.effectiveness:.3f} with "
            f"{final_iteration.heat_duty_w:.1f} W heat duty and "
            f"{max(final_iteration.hot_pressure_drop_pa, final_iteration.cold_pressure_drop_pa):.0f} Pa worst-case pressure drop. "
            f"Thermal simulation peak {thermal.max_temperature_c:.1f} C; air-side CFD drag {cfd.drag_coefficient:.4f}."
        )
        status = "pass" if converged else "review"

        manufacturing_files = [artifact.to_dict() for artifact in geometry_artifact.manufacturing_files]
        manufacturing_files.append(ManufacturingArtifact("stl", shell_stl.path, "Outer shell CFD export").to_dict())
        manufacturing_files.append(ManufacturingArtifact("stl", thermal_proxy_stl.path, "Thermal proxy export").to_dict())
        manufacturing_files.append(ManufacturingArtifact("stl", cfd_proxy_stl.path, "CFD proxy export").to_dict())

        report = HeatExchangerReport(
            status=status,
            label=spec.label,
            material=spec.material_key,
            process=spec.process_key,
            final_shape_id=final_shape_id,
            shell_shape_id=shell_shape_id,
            converged=converged,
            summary=summary,
            geometry=geometry_artifact.to_dict(),
            thermal_simulation=thermal_payload,
            cfd_simulation=cfd_payload,
            performance_report=performance_report,
            iterations=iterations,
            manufacturing_files=manufacturing_files,
        )
        report.report_path = write_json_report(output_dir / f"{spec.label}_report.json", report.to_dict())

        append_design_history(
            {
                "label": spec.label,
                "intent_class": "heat_exchanger",
                "material": spec.material_key,
                "process": spec.process_key,
                "metrics": {
                    "effectiveness": final_iteration.effectiveness,
                    "heat_duty_w": final_iteration.heat_duty_w,
                    "hot_pressure_drop_pa": final_iteration.hot_pressure_drop_pa,
                    "cold_pressure_drop_pa": final_iteration.cold_pressure_drop_pa,
                    "thermal_peak_c": thermal.max_temperature_c,
                    "cfd_drag": cfd.drag_coefficient,
                    "converged": converged,
                },
                "notes": summary,
            }
        )

        return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Heat Exchanger CEM")
    parser.add_argument("--label", default="counterflow_hx")
    parser.add_argument("--material", default="aluminum_6061")
    parser.add_argument("--process", default="dmls")
    parser.add_argument("--hot-flow", type=float, default=0.12)
    parser.add_argument("--cold-flow", type=float, default=0.10)
    parser.add_argument("--hot-inlet-c", type=float, default=92.0)
    parser.add_argument("--cold-inlet-c", type=float, default=24.0)
    parser.add_argument("--pressure-budget-pa", type=float, default=12000.0)
    parser.add_argument("--geometry-port", type=int, default=5050)
    args = parser.parse_args()

    spec = HeatExchangerSpec(
        label=args.label,
        material_key=args.material,
        process_key=args.process,
        hot_mass_flow_kg_s=args.hot_flow,
        cold_mass_flow_kg_s=args.cold_flow,
        hot_inlet_temp_c=args.hot_inlet_c,
        cold_inlet_temp_c=args.cold_inlet_c,
        pressure_drop_budget_pa=args.pressure_budget_pa,
    )
    report = asyncio.run(HeatExchangerCEM(geometry_port=args.geometry_port).design(spec))
    print(json.dumps(report.to_dict(), indent=2))


if __name__ == "__main__":
    main()
