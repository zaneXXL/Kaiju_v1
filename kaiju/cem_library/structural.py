from __future__ import annotations

import argparse
import asyncio
import json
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
    export_geometry_artifact,
    generic_performance_report,
    write_json_report,
)
from geometry_client import GeometryGrpcClient
from knowledge_graph import append_design_history, load_knowledge_graph
from simulation.calculix_bridge import CalculiXBridge
from simulation.gmsh_bridge import GmshBridge


@dataclass
class StructuralSpec:
    component_type: str = "bracket"
    label: str = "loaded_bracket"
    material_key: str = "pla"
    process_key: str = "fdm"
    length_mm: float = 84.0
    width_mm: float = 24.0
    thickness_mm: float = 8.0
    rib_height_mm: float = 18.0
    hole_radius_mm: float = 3.6
    mesh_size_mm: float = 2.5
    load_magnitude_n: float = -1800.0
    fixed_axis: str = "x"
    fixed_mode: str = "min"
    load_axis: str = "x"
    load_mode: str = "max"
    load_direction: str = "z"
    max_iterations: int = 2
    load_cases: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StructuralIteration:
    iteration: int
    shape_id: str
    stl_path: str
    mesh_path: str
    max_von_mises_mpa: float
    max_displacement_mm: float
    volume_cubic_mm: float
    estimated_mass_g: float
    stress_field_path: str
    displacement_field_path: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StructuralReport:
    status: str
    component_type: str
    label: str
    material: str
    process: str
    allowable_stress_mpa: float
    initial_shape_id: str
    final_shape_id: str
    improved: bool
    converged: bool
    summary: str
    geometry: dict[str, Any]
    performance_report: dict[str, Any]
    iterations: list[StructuralIteration] = field(default_factory=list)
    report_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "component_type": self.component_type,
            "label": self.label,
            "material": self.material,
            "process": self.process,
            "allowable_stress_mpa": self.allowable_stress_mpa,
            "initial_shape_id": self.initial_shape_id,
            "final_shape_id": self.final_shape_id,
            "improved": self.improved,
            "converged": self.converged,
            "summary": self.summary,
            "geometry": self.geometry,
            "performance_report": self.performance_report,
            "iterations": [iteration.to_dict() for iteration in self.iterations],
            "report_path": self.report_path,
        }


class StructuralCEM:
    def __init__(self, geometry_port: int = 5050) -> None:
        self.geometry_port = geometry_port
        self.output_root = PROJECT_ROOT / "outputs" / "generated_geometry" / "structural"
        self.work_root = PROJECT_ROOT / "outputs" / "simulation_results" / "structural_cem"
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.work_root.mkdir(parents=True, exist_ok=True)
        self._kg = load_knowledge_graph()
        self._mesher = GmshBridge(self.work_root)
        self._calculix = CalculiXBridge()

    def _allowable_stress(self, material_key: str) -> tuple[float, float]:
        material = self._kg.get_material(material_key) or self._kg.get_material("pla")
        assert material is not None
        payload = material.to_dict()
        yield_strength = float(payload.get("yield_strength_mpa", 50.0) or 50.0)
        safety_factor = float(payload.get("design_safety_factor", 2.0) or 2.0)
        density = float(payload.get("density_g_cm3", 1.24) or 1.24)
        return yield_strength / max(safety_factor, 1.0), density

    def _resolved_load_case(self, spec: StructuralSpec) -> StructuralSpec:
        if not spec.load_cases:
            return spec
        case = spec.load_cases[0] if isinstance(spec.load_cases[0], dict) else {}
        return StructuralSpec(
            component_type=spec.component_type,
            label=spec.label,
            material_key=spec.material_key,
            process_key=spec.process_key,
            length_mm=float(case.get("length_mm", spec.length_mm) or spec.length_mm),
            width_mm=float(case.get("width_mm", spec.width_mm) or spec.width_mm),
            thickness_mm=float(case.get("thickness_mm", spec.thickness_mm) or spec.thickness_mm),
            rib_height_mm=float(case.get("rib_height_mm", spec.rib_height_mm) or spec.rib_height_mm),
            hole_radius_mm=float(case.get("hole_radius_mm", spec.hole_radius_mm) or spec.hole_radius_mm),
            mesh_size_mm=float(case.get("mesh_size_mm", spec.mesh_size_mm) or spec.mesh_size_mm),
            load_magnitude_n=float(case.get("load_magnitude_n", spec.load_magnitude_n) or spec.load_magnitude_n),
            fixed_axis=str(case.get("fixed_axis", spec.fixed_axis) or spec.fixed_axis),
            fixed_mode=str(case.get("fixed_mode", spec.fixed_mode) or spec.fixed_mode),
            load_axis=str(case.get("load_axis", spec.load_axis) or spec.load_axis),
            load_mode=str(case.get("load_mode", spec.load_mode) or spec.load_mode),
            load_direction=str(case.get("load_direction", spec.load_direction) or spec.load_direction),
            max_iterations=spec.max_iterations,
            load_cases=list(spec.load_cases),
        )

    async def _build_bracket(self, client: GeometryGrpcClient, spec: StructuralSpec) -> tuple[str, str]:
        base = await client.create_box(
            spec.length_mm,
            spec.width_mm,
            spec.thickness_mm,
            center=(0.0, 0.0, 0.0),
            label=f"{spec.label} Base",
            timeout=40.0,
        )
        rib = await client.create_box(
            max(spec.length_mm * 0.34, spec.thickness_mm * 2.5),
            spec.width_mm,
            spec.rib_height_mm,
            center=(-spec.length_mm * 0.25, 0.0, (spec.rib_height_mm - spec.thickness_mm) * 0.5),
            label=f"{spec.label} Rib",
            timeout=40.0,
        )
        body = await client.bool_union(base.shape_id, rib.shape_id, label=f"{spec.label} Body", timeout=40.0)

        hole_positions = [
            (-spec.length_mm * 0.33, -spec.width_mm * 0.30, 0.0),
            (-spec.length_mm * 0.33, spec.width_mm * 0.30, 0.0),
            (spec.length_mm * 0.31, -spec.width_mm * 0.30, 0.0),
            (spec.length_mm * 0.31, spec.width_mm * 0.30, 0.0),
        ]
        current_shape_id = body.shape_id
        for index, position in enumerate(hole_positions, start=1):
            tool = await client.create_cylinder(
                spec.hole_radius_mm,
                spec.thickness_mm + 8.0,
                center=position,
                label=f"{spec.label} Hole Tool {index}",
                timeout=40.0,
            )
            cut = await client.bool_subtract(
                current_shape_id,
                tool.shape_id,
                label=f"{spec.label} Hole Cut {index}",
                timeout=40.0,
            )
            current_shape_id = cut.shape_id
        return str(current_shape_id), "Bracket"

    async def _build_mount(self, client: GeometryGrpcClient, spec: StructuralSpec) -> tuple[str, str]:
        base = await client.create_box(
            spec.length_mm * 0.65,
            spec.width_mm,
            spec.thickness_mm,
            center=(0.0, 0.0, 0.0),
            label=f"{spec.label} Mount Base",
            timeout=40.0,
        )
        boss = await client.create_cylinder(
            spec.width_mm * 0.42,
            spec.thickness_mm * 1.7,
            center=(0.0, 0.0, 0.0),
            label=f"{spec.label} Boss",
            timeout=40.0,
        )
        mount = await client.bool_union(base.shape_id, boss.shape_id, label=f"{spec.label} Mount", timeout=40.0)
        bore = await client.create_cylinder(
            spec.hole_radius_mm,
            spec.thickness_mm * 2.4,
            center=(0.0, 0.0, 0.0),
            label=f"{spec.label} Bore",
            timeout=40.0,
        )
        mount = await client.bool_subtract(mount.shape_id, bore.shape_id, label=f"{spec.label} Bored", timeout=40.0)
        return str(mount.shape_id), "Mount"

    async def _build_housing(self, client: GeometryGrpcClient, spec: StructuralSpec) -> tuple[str, str]:
        shell = await client.create_box(
            spec.length_mm,
            spec.width_mm,
            max(spec.thickness_mm * 3.0, spec.rib_height_mm),
            center=(0.0, 0.0, 0.0),
            label=f"{spec.label} Housing Envelope",
            timeout=40.0,
        )
        housing = await client.shell(
            shell.shape_id,
            max(2.0, spec.thickness_mm * 0.35),
            label=f"{spec.label} Housing Shell",
            timeout=40.0,
        )
        return str(housing.shape_id), "Housing"

    async def _build_enclosure(self, client: GeometryGrpcClient, spec: StructuralSpec) -> tuple[str, str]:
        envelope = await client.create_box(
            spec.length_mm,
            spec.width_mm * 1.1,
            max(spec.rib_height_mm * 1.15, spec.thickness_mm * 3.2),
            center=(0.0, 0.0, 0.0),
            label=f"{spec.label} Enclosure Envelope",
            timeout=40.0,
        )
        enclosure = await client.shell(
            envelope.shape_id,
            max(2.2, spec.thickness_mm * 0.4),
            label=f"{spec.label} Enclosure Shell",
            timeout=40.0,
        )
        return str(enclosure.shape_id), "Enclosure"

    async def _build_component(self, client: GeometryGrpcClient, spec: StructuralSpec) -> tuple[str, str]:
        component_type = spec.component_type.strip().lower()
        if component_type == "bracket":
            return await self._build_bracket(client, spec)
        if component_type == "mount":
            return await self._build_mount(client, spec)
        if component_type == "housing":
            return await self._build_housing(client, spec)
        if component_type == "enclosure":
            return await self._build_enclosure(client, spec)
        raise ValueError(f"Unsupported structural component type '{spec.component_type}'.")

    async def design(self, spec: StructuralSpec | None = None) -> StructuralReport:
        spec = self._resolved_load_case(spec or StructuralSpec())
        allowable_stress_mpa, density = self._allowable_stress(spec.material_key)
        output_dir = self.output_root / spec.label
        output_dir.mkdir(parents=True, exist_ok=True)
        work_dir = self.work_root / spec.label
        work_dir.mkdir(parents=True, exist_ok=True)

        async with GeometryGrpcClient(port=self.geometry_port) as client:
            initial_shape_id, shape_label = await self._build_component(client, spec)
            current_shape_id = initial_shape_id
            iterations: list[StructuralIteration] = []

            for iteration_index in range(spec.max_iterations):
                iteration_dir = work_dir / f"iter_{iteration_index + 1:02d}"
                iteration_dir.mkdir(parents=True, exist_ok=True)
                stl_rel = (iteration_dir.relative_to(PROJECT_ROOT) / f"{spec.label}_iter_{iteration_index + 1:02d}.stl").as_posix()
                stl_export = await client.export_stl(current_shape_id, stl_rel, timeout=60.0)
                stl_path = Path(stl_export.path)

                properties = None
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
                        stl_path,
                        iteration_dir,
                        mesh_size_mm=spec.mesh_size_mm,
                        model_name=f"{spec.label}_iter_{iteration_index + 1:02d}",
                    )
                structural = self._calculix.solve_structural(
                    mesh_report.mesh_path,
                    job_name=f"{spec.label}_iter_{iteration_index + 1:02d}",
                    material_key=spec.material_key,
                    fixed_axis=spec.fixed_axis,
                    fixed_mode=spec.fixed_mode,
                    load_axis=spec.load_axis,
                    load_mode=spec.load_mode,
                    load_direction=spec.load_direction,
                    load_magnitude_n=spec.load_magnitude_n,
                )
                if properties is None:
                    properties = await client.get_properties(current_shape_id, timeout=30.0)
                volume_cubic_mm = float(properties.properties.volume_cubic_mm)
                estimated_mass_g = (volume_cubic_mm / 1000.0) * density

                iterations.append(
                    StructuralIteration(
                        iteration=iteration_index + 1,
                        shape_id=current_shape_id,
                        stl_path=str(stl_path),
                        mesh_path=mesh_report.mesh_path,
                        max_von_mises_mpa=structural.max_von_mises_mpa,
                        max_displacement_mm=structural.max_displacement_mm,
                        volume_cubic_mm=volume_cubic_mm,
                        estimated_mass_g=estimated_mass_g,
                        stress_field_path=structural.stress_field_path,
                        displacement_field_path=structural.displacement_field_path,
                    )
                )

                if structural.max_von_mises_mpa <= allowable_stress_mpa or iteration_index >= spec.max_iterations - 1:
                    break

                stress_ratio = structural.max_von_mises_mpa / max(allowable_stress_mpa, 1.0e-6)
                offset_distance_mm = min(
                    max(0.7, spec.thickness_mm * 0.14),
                    max(1.0, (stress_ratio - 1.0) * spec.thickness_mm * 0.22),
                )
                reinforced = await client.offset(
                    current_shape_id,
                    offset_distance_mm,
                    label=f"{spec.label} Reinforced Iter {iteration_index + 2}",
                    timeout=90.0,
                )
                current_shape_id = str(reinforced.shape_id)

            geometry_artifact = await export_geometry_artifact(
                client,
                current_shape_id,
                shape_label,
                output_dir,
                spec.label,
            )
            performance_report = await generic_performance_report(
                current_shape_id,
                spec.material_key,
                spec.process_key,
                geometry_port=self.geometry_port,
            )

        improved = len(iterations) >= 2 and iterations[-1].max_von_mises_mpa < iterations[0].max_von_mises_mpa
        converged = bool(iterations) and iterations[-1].max_von_mises_mpa <= allowable_stress_mpa
        weight_delta_percent = 0.0
        if len(iterations) >= 2 and iterations[0].estimated_mass_g > 0:
            weight_delta_percent = ((iterations[-1].estimated_mass_g - iterations[0].estimated_mass_g) / iterations[0].estimated_mass_g) * 100.0

        summary = (
            f"{shape_label} completed in {len(iterations)} simulation iterations. "
            f"Stress {iterations[0].max_von_mises_mpa:.2f} -> {iterations[-1].max_von_mises_mpa:.2f} MPa, "
            f"mass {iterations[0].estimated_mass_g:.2f} -> {iterations[-1].estimated_mass_g:.2f} g "
            f"({weight_delta_percent:+.1f}%)."
        ) if iterations else f"{shape_label} did not produce any simulation iterations."

        status = "pass" if converged or improved else "review"
        report = StructuralReport(
            status=status,
            component_type=spec.component_type,
            label=spec.label,
            material=spec.material_key,
            process=spec.process_key,
            allowable_stress_mpa=allowable_stress_mpa,
            initial_shape_id=initial_shape_id,
            final_shape_id=current_shape_id,
            improved=improved,
            converged=converged,
            summary=summary,
            geometry=geometry_artifact.to_dict(),
            performance_report=performance_report,
            iterations=iterations,
        )
        report.report_path = write_json_report(output_dir / f"{spec.label}_report.json", report.to_dict())

        append_design_history(
            {
                "label": spec.label,
                "intent_class": f"structural_{spec.component_type}",
                "material": spec.material_key,
                "process": spec.process_key,
                "metrics": {
                    "allowable_stress_mpa": allowable_stress_mpa,
                    "initial_stress_mpa": iterations[0].max_von_mises_mpa if iterations else 0.0,
                    "final_stress_mpa": iterations[-1].max_von_mises_mpa if iterations else 0.0,
                    "initial_mass_g": iterations[0].estimated_mass_g if iterations else 0.0,
                    "final_mass_g": iterations[-1].estimated_mass_g if iterations else 0.0,
                    "converged": converged,
                },
                "notes": summary,
            }
        )

        return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Structural CEM")
    parser.add_argument("--component-type", default="bracket", choices=("bracket", "mount", "housing", "enclosure"))
    parser.add_argument("--label", default="loaded_bracket")
    parser.add_argument("--material", default="pla")
    parser.add_argument("--process", default="fdm")
    parser.add_argument("--load-n", type=float, default=-1800.0)
    parser.add_argument("--iterations", type=int, default=2)
    parser.add_argument("--geometry-port", type=int, default=5050)
    args = parser.parse_args()

    spec = StructuralSpec(
        component_type=args.component_type,
        label=args.label,
        material_key=args.material,
        process_key=args.process,
        load_magnitude_n=args.load_n,
        max_iterations=args.iterations,
    )
    report = asyncio.run(StructuralCEM(geometry_port=args.geometry_port).design(spec))
    print(json.dumps(report.to_dict(), indent=2))


if __name__ == "__main__":
    main()
