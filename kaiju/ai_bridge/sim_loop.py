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
SIMULATION_DIR = PROJECT_ROOT / "simulation"
if str(AI_BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geometry_client import GeometryGrpcClient
from knowledge_graph import append_design_history, load_knowledge_graph
from simulation.calculix_bridge import CalculiXBridge
from simulation.gmsh_bridge import GmshBridge
from simulation.setup_solvers import setup_all


@dataclass
class SimulationIteration:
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
class OptimizationReport:
    design_name: str
    material: str
    allowable_stress_mpa: float
    initial_shape_id: str
    final_shape_id: str
    improved: bool
    converged: bool
    iterations: list[SimulationIteration] = field(default_factory=list)
    final_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "design_name": self.design_name,
            "material": self.material,
            "allowable_stress_mpa": self.allowable_stress_mpa,
            "initial_shape_id": self.initial_shape_id,
            "final_shape_id": self.final_shape_id,
            "improved": self.improved,
            "converged": self.converged,
            "iterations": [iteration.to_dict() for iteration in self.iterations],
            "final_summary": self.final_summary,
        }


class AutonomousSimulationLoop:
    def __init__(self, geometry_port: int = 5050) -> None:
        self.geometry_port = geometry_port
        self.work_root = PROJECT_ROOT / "outputs" / "simulation_results" / "phase3_loop"
        self.work_root.mkdir(parents=True, exist_ok=True)
        self._mesher = GmshBridge(self.work_root)
        self._calculix = CalculiXBridge()
        self._kg = load_knowledge_graph()

    def solver_stack_ready(self) -> bool:
        required = [
            PROJECT_ROOT / "vendor" / "gmsh",
            PROJECT_ROOT / "vendor" / "calculix" / "ccx.exe",
            PROJECT_ROOT / "vendor" / "su2" / "SU2_CFD.exe",
            PROJECT_ROOT / "vendor" / "paraview" / "pvpython.exe",
        ]
        return all(path.exists() for path in required)

    def ensure_solver_stack(self, force: bool = False) -> dict[str, Any] | None:
        if self.solver_stack_ready() and not force:
            return None
        return setup_all(force=force)

    def _allowable_stress(self, material_key: str) -> tuple[float, float]:
        material = self._kg.get_material(material_key) or self._kg.get_material("pla")
        assert material is not None
        payload = material.to_dict()
        yield_strength = float(payload.get("yield_strength_mpa", 50.0) or 50.0)
        safety_factor = float(payload.get("design_safety_factor", 2.0) or 2.0)
        density = float(payload.get("density_g_cm3", 1.24) or 1.24)
        return yield_strength / max(safety_factor, 1.0), density

    def bracket_command_sequence(self) -> list[dict[str, Any]]:
        thickness = 8.0
        length = 84.0
        width = 24.0
        depth = thickness
        hole_radius = 3.6
        hole_length = thickness + 6.0
        holes = [
            (-28.0, -7.0, 0.0),
            (-28.0, 7.0, 0.0),
            (26.0, -7.0, 0.0),
            (26.0, 7.0, 0.0),
        ]
        commands: list[dict[str, Any]] = [
            {
                "type": "shape.box",
                "params": {
                    "length_mm": length,
                    "width_mm": width,
                    "depth_mm": depth,
                    "center": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "label": "Bracket Base",
                },
            },
            {
                "type": "shape.box",
                "params": {
                    "length_mm": 28.0,
                    "width_mm": width,
                    "depth_mm": 18.0,
                    "center": {"x": -28.0, "y": 0.0, "z": 5.0},
                    "label": "Bracket Rib",
                },
            },
            {
                "type": "bool.union",
                "params": {"shape_a_id": "$1", "shape_b_id": "$2", "label": "Bracket Body"},
            },
        ]

        result_index = 3
        for hole in holes:
            commands.append(
                {
                    "type": "shape.cylinder",
                    "params": {
                        "radius_mm": hole_radius,
                        "length_mm": hole_length,
                        "center": {"x": hole[0], "y": hole[1], "z": hole[2]},
                        "label": "Bracket Hole Tool",
                    },
                }
            )
            hole_shape_index = len(commands)
            commands.append(
                {
                    "type": "bool.subtract",
                    "params": {
                        "shape_a_id": f"${result_index}",
                        "shape_b_id": f"${hole_shape_index}",
                        "label": "Bracket Hole Cut",
                    },
                }
            )
            result_index = len(commands)

        commands.append(
            {
                "type": "mesh.smooth",
                "params": {"shape_id": f"${result_index}", "distance_mm": 0.6, "label": "Bracket Smoothed"},
            }
        )
        return commands

    async def create_server_safe_bracket(self) -> str:
        async with GeometryGrpcClient(port=self.geometry_port) as client:
            reply = await client.execute_command_sequence(self.bracket_command_sequence())
            if not reply.success:
                raise RuntimeError(f"Bracket creation failed: {reply.error}")
            return str(reply.final_shape_id)

    async def optimize_bracket(
        self,
        material_key: str = "pla",
        max_iterations: int = 2,
        mesh_size_mm: float = 2.5,
        load_magnitude_n: float = -1800.0,
    ) -> OptimizationReport:
        design_dir = self.work_root / "cantilever_bracket"
        design_dir.mkdir(parents=True, exist_ok=True)
        allowable_stress_mpa, density = self._allowable_stress(material_key)

        current_shape_id = await self.create_server_safe_bracket()
        initial_shape_id = current_shape_id
        iterations: list[SimulationIteration] = []

        async with GeometryGrpcClient(port=self.geometry_port) as client:
            for iteration_index in range(max_iterations):
                iteration_dir = design_dir / f"iter_{iteration_index + 1:02d}"
                iteration_dir.mkdir(parents=True, exist_ok=True)
                stl_rel = iteration_dir.relative_to(PROJECT_ROOT) / f"bracket_iter_{iteration_index + 1:02d}.stl"
                export = await client.export_stl(current_shape_id, str(stl_rel).replace("\\", "/"))
                stl_path = Path(export.path)

                mesh_report = self._mesher.generate_volume_mesh(
                    stl_path,
                    iteration_dir,
                    mesh_size_mm=mesh_size_mm,
                    model_name=f"bracket_iter_{iteration_index + 1:02d}",
                )
                structural = self._calculix.solve_structural(
                    mesh_report.mesh_path,
                    job_name=f"bracket_iter_{iteration_index + 1:02d}",
                    material_key=material_key,
                    fixed_axis="x",
                    fixed_mode="min",
                    load_axis="x",
                    load_mode="max",
                    load_direction="z",
                    load_magnitude_n=load_magnitude_n,
                )
                properties = await client.get_properties(current_shape_id)
                volume_cubic_mm = float(properties.properties.volume_cubic_mm)
                estimated_mass_g = (volume_cubic_mm / 1000.0) * density

                iterations.append(
                    SimulationIteration(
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

                if structural.max_von_mises_mpa <= allowable_stress_mpa:
                    break

                if iteration_index >= max_iterations - 1:
                    break

                reinforce_reply = await client.execute_command_sequence(
                    [
                        {
                            "type": "field.driven.shell",
                            "params": {
                                "shape_id": current_shape_id,
                                "field_path": str(Path(structural.stress_field_path).relative_to(PROJECT_ROOT)).replace("\\", "/"),
                                "min_thickness_mm": 1.2,
                                "max_thickness_mm": 5.5,
                                "threshold": 0.58,
                                "influence_radius_mm": 8.0,
                                "sample_limit": 14,
                                "label": f"Bracket Reinforced Iter {iteration_index + 2}",
                            },
                        },
                        {
                            "type": "mesh.smooth",
                            "params": {
                                "shape_id": "$1",
                                "distance_mm": 0.8,
                                "label": f"Bracket Reinforced Smoothed Iter {iteration_index + 2}",
                            },
                        },
                    ],
                    timeout=120.0,
                )
                if not reinforce_reply.success:
                    raise RuntimeError(f"Field-driven reinforcement failed: {reinforce_reply.error}")
                current_shape_id = str(reinforce_reply.final_shape_id or reinforce_reply.steps[-1].shape.shape_id)

        improved = False
        converged = False
        if len(iterations) >= 2:
            improved = iterations[-1].max_von_mises_mpa < iterations[0].max_von_mises_mpa
        if iterations:
            converged = iterations[-1].max_von_mises_mpa <= allowable_stress_mpa

        report = OptimizationReport(
            design_name="cantilever_bracket",
            material=material_key,
            allowable_stress_mpa=allowable_stress_mpa,
            initial_shape_id=initial_shape_id,
            final_shape_id=current_shape_id,
            improved=improved,
            converged=converged,
            iterations=iterations,
        )
        if iterations:
            report.final_summary = (
                f"Bracket optimization completed in {len(iterations)} iterations. "
                f"Stress {iterations[0].max_von_mises_mpa:.3f} -> {iterations[-1].max_von_mises_mpa:.3f} MPa, "
                f"mass {iterations[0].estimated_mass_g:.3f} -> {iterations[-1].estimated_mass_g:.3f} g."
            )

        append_design_history(
            {
                "label": "cantilever_bracket",
                "intent_class": "stress_optimized",
                "material": material_key,
                "process": "fdm",
                "metrics": {
                    "allowable_stress_mpa": allowable_stress_mpa,
                    "initial_stress_mpa": iterations[0].max_von_mises_mpa if iterations else 0.0,
                    "final_stress_mpa": iterations[-1].max_von_mises_mpa if iterations else 0.0,
                    "converged": converged,
                },
                "notes": report.final_summary,
            }
        )
        return report


async def run_phase3_crosscheck(geometry_port: int = 5050, ensure_solvers: bool = False, force_solvers: bool = False) -> dict[str, Any]:
    loop = AutonomousSimulationLoop(geometry_port=geometry_port)
    manifest = None
    if ensure_solvers:
        manifest = loop.ensure_solver_stack(force=force_solvers)
    report = await loop.optimize_bracket()
    return {
        "solver_manifest_refreshed": manifest is not None,
        "report": report.to_dict(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 3 autonomous simulation loop.")
    parser.add_argument("--geometry-port", type=int, default=5050)
    parser.add_argument("--ensure-solvers", action="store_true")
    parser.add_argument("--force-solvers", action="store_true")
    args = parser.parse_args()

    payload = asyncio.run(
        run_phase3_crosscheck(
            geometry_port=args.geometry_port,
            ensure_solvers=args.ensure_solvers,
            force_solvers=args.force_solvers,
        )
    )
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
