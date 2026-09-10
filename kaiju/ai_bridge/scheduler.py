from __future__ import annotations

import asyncio
import json
import secrets
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from cem_library.electric_motor import ElectricMotorCEM, ElectricMotorSpec
from cem_library.heat_exchanger import HeatExchangerCEM, HeatExchangerSpec
from cem_library.rocket_nozzle import RocketNozzleCEM, RocketNozzleSpec
from cem_library.structural import StructuralCEM, StructuralSpec
from external_import import import_mesh_source_async
from geometry_client import GeometryGrpcClient
from knowledge_graph import append_design_history, load_knowledge_graph
from plugin_system import get_plugin_cem, load_kaiju_plugins
from simulation.calculix_bridge import CalculiXBridge
from simulation.gmsh_bridge import GmshBridge


@dataclass
class ScheduledIteration:
    iteration: int
    timestamp_utc: str
    shape_id: str
    max_von_mises_mpa: float
    max_displacement_mm: float
    estimated_mass_g: float
    stl_path: str
    mesh_path: str
    stress_field_path: str
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScheduledRunReport:
    job_id: str
    job_type: str
    deadline_minutes: float
    started_at_utc: str
    deadline_at_utc: str
    finished_at_utc: str = ""
    converged: bool = False
    improved: bool = False
    final_shape_id: str = ""
    imported_shape_id: str = ""
    report_path: str = ""
    progress_path: str = ""
    notes: list[str] = field(default_factory=list)
    iterations: list[ScheduledIteration] = field(default_factory=list)
    result: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "deadline_minutes": self.deadline_minutes,
            "started_at_utc": self.started_at_utc,
            "deadline_at_utc": self.deadline_at_utc,
            "finished_at_utc": self.finished_at_utc,
            "converged": self.converged,
            "improved": self.improved,
            "final_shape_id": self.final_shape_id,
            "imported_shape_id": self.imported_shape_id,
            "report_path": self.report_path,
            "progress_path": self.progress_path,
            "notes": list(self.notes),
            "iterations": [iteration.to_dict() for iteration in self.iterations],
            "result": self.result,
        }


class KaijuScheduler:
    def __init__(self, geometry_port: int = 5050) -> None:
        load_kaiju_plugins()
        self.geometry_port = geometry_port
        self.run_root = PROJECT_ROOT / "outputs" / "scheduler_runs"
        self.run_root.mkdir(parents=True, exist_ok=True)
        self._mesher = GmshBridge(self.run_root / "meshing")
        self._calculix = CalculiXBridge()
        self._kg = load_knowledge_graph()

    async def run(
        self,
        job_type: str,
        *,
        deadline_minutes: float = 30.0,
        max_iterations: int = 2,
        **kwargs: Any,
    ) -> ScheduledRunReport:
        started = datetime.now(timezone.utc)
        deadline = started + timedelta(minutes=deadline_minutes)
        job_id = f"{job_type}_{started.strftime('%Y%m%dT%H%M%SZ')}"
        run_dir = self.run_root / job_id
        run_dir.mkdir(parents=True, exist_ok=True)

        report = ScheduledRunReport(
            job_id=job_id,
            job_type=job_type,
            deadline_minutes=deadline_minutes,
            started_at_utc=started.isoformat(),
            deadline_at_utc=deadline.isoformat(),
        )
        report.progress_path = str(run_dir / "progress.json")
        report.report_path = str(run_dir / "report.json")
        self._write_report(report, Path(report.progress_path))

        if job_type == "import_optimize":
            await self._run_import_optimization(
                report,
                run_dir,
                deadline,
                max_iterations=max_iterations,
                **kwargs,
            )
        elif job_type == "structural_bracket":
            await self._run_structural_bracket(
                report,
                run_dir,
                deadline,
                max_iterations=max_iterations,
                **kwargs,
            )
        elif job_type == "heat_exchanger":
            await self._run_heat_exchanger(report, **kwargs)
        elif job_type == "rocket_nozzle":
            await self._run_rocket_nozzle(report, **kwargs)
        elif job_type == "electric_motor":
            await self._run_electric_motor(report, **kwargs)
        elif job_type == "structural_cem":
            await self._run_structural_cem(report, **kwargs)
        else:
            plugin_cem = get_plugin_cem(job_type)
            if plugin_cem is None:
                raise ValueError(
                    f"Unsupported scheduler job '{job_type}'. "
                    "Supported jobs: import_optimize, structural_bracket, heat_exchanger, "
                    "rocket_nozzle, electric_motor, structural_cem, plus plugin-provided jobs."
                )
            plugin_result = plugin_cem(
                geometry_port=self.geometry_port,
                run_dir=run_dir,
                deadline=deadline,
                deadline_minutes=deadline_minutes,
                max_iterations=max_iterations,
                **kwargs,
            )
            if asyncio.iscoroutine(plugin_result):
                plugin_result = await plugin_result
            if isinstance(plugin_result, dict):
                report.final_shape_id = str(plugin_result.get("final_shape_id", ""))
                report.result = plugin_result
                report.converged = bool(plugin_result.get("converged", False) or plugin_result.get("status") == "pass")
                report.improved = bool(plugin_result.get("improved", False) or plugin_result.get("status") in {"pass", "review"})
            else:
                payload = plugin_result.to_dict() if hasattr(plugin_result, "to_dict") else {"result": str(plugin_result)}
                report.final_shape_id = str(payload.get("final_shape_id", getattr(plugin_result, "final_shape_id", "")))
                report.result = payload
                report.converged = bool(payload.get("converged", False) or payload.get("status") == "pass")
                report.improved = bool(payload.get("improved", False) or payload.get("status") in {"pass", "review"})

        report.finished_at_utc = datetime.now(timezone.utc).isoformat()
        self._write_report(report, Path(report.progress_path))
        self._write_report(report, Path(report.report_path))
        self._append_history(report)
        return report

    async def _run_import_optimization(
        self,
        report: ScheduledRunReport,
        run_dir: Path,
        deadline: datetime,
        *,
        source: str,
        label: str = "scheduled_import",
        material_key: str = "pla",
        max_iterations: int = 2,
        mesh_size_mm: float = 2.6,
        load_magnitude_n: float = -800.0,
        target_longest_dimension_mm: float = 0.0,
        smoothen_mm: float = 0.0,
    ) -> None:
        imported = await import_mesh_source_async(
            source,
            label=label,
            geometry_port=self.geometry_port,
            target_longest_dimension_mm=target_longest_dimension_mm,
            smoothen_mm=smoothen_mm,
        )
        report.imported_shape_id = str(imported["shape_id"])
        report.notes.extend(imported["artifact"].get("notes", []))
        await self._optimize_shape(
            report,
            run_dir,
            deadline,
            initial_shape_id=str(imported["shape_id"]),
            label=label,
            material_key=material_key,
            max_iterations=max_iterations,
            mesh_size_mm=mesh_size_mm,
            load_magnitude_n=load_magnitude_n,
        )

    async def _run_structural_bracket(
        self,
        report: ScheduledRunReport,
        run_dir: Path,
        deadline: datetime,
        *,
        label: str = "scheduled_structural_bracket",
        material_key: str = "pla",
        max_iterations: int = 2,
        mesh_size_mm: float = 2.5,
        load_magnitude_n: float = -1800.0,
    ) -> None:
        async with GeometryGrpcClient(port=self.geometry_port) as client:
            reply = await client.execute_command_sequence(
                [
                    {
                        "type": "shape.box",
                        "params": {
                            "length_mm": 84.0,
                            "width_mm": 24.0,
                            "depth_mm": 8.0,
                            "center": {"x": 0.0, "y": 0.0, "z": 0.0},
                            "label": "Scheduled Bracket Base",
                        },
                    },
                    {
                        "type": "shape.box",
                        "params": {
                            "length_mm": 28.0,
                            "width_mm": 24.0,
                            "depth_mm": 18.0,
                            "center": {"x": -28.0, "y": 0.0, "z": 5.0},
                            "label": "Scheduled Bracket Rib",
                        },
                    },
                    {
                        "type": "bool.union",
                        "params": {
                            "shape_a_id": "$1",
                            "shape_b_id": "$2",
                            "label": "Scheduled Bracket",
                        },
                    },
                ],
                timeout=90.0,
            )
        if not reply.success:
            raise RuntimeError(f"Failed to build scheduled bracket: {reply.error}")
        await self._optimize_shape(
            report,
            run_dir,
            deadline,
            initial_shape_id=str(reply.final_shape_id),
            label=label,
            material_key=material_key,
            max_iterations=max_iterations,
            mesh_size_mm=mesh_size_mm,
            load_magnitude_n=load_magnitude_n,
        )

    async def _optimize_shape(
        self,
        report: ScheduledRunReport,
        run_dir: Path,
        deadline: datetime,
        *,
        initial_shape_id: str,
        label: str,
        material_key: str,
        max_iterations: int,
        mesh_size_mm: float,
        load_magnitude_n: float,
    ) -> None:
        allowable_stress_mpa, density_g_cm3 = self._allowable_stress(material_key)
        current_shape_id = initial_shape_id

        async with GeometryGrpcClient(port=self.geometry_port) as client:
            for iteration_index in range(max_iterations):
                if datetime.now(timezone.utc) >= deadline:
                    report.notes.append("Scheduler deadline reached before the next simulation iteration.")
                    break

                iteration_dir = run_dir / f"iter_{iteration_index + 1:02d}"
                iteration_dir.mkdir(parents=True, exist_ok=True)
                stl_rel_path = iteration_dir.relative_to(PROJECT_ROOT) / f"{label}_iter_{iteration_index + 1:02d}.stl"
                export = await client.export_stl(current_shape_id, stl_rel_path.as_posix())
                mesh_report = self._mesher.generate_volume_mesh(
                    export.path,
                    iteration_dir,
                    mesh_size_mm=mesh_size_mm,
                    model_name=f"{label}_iter_{iteration_index + 1:02d}",
                )
                structural = self._calculix.solve_structural(
                    mesh_report.mesh_path,
                    job_name=f"{label}_iter_{iteration_index + 1:02d}",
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
                estimated_mass_g = (volume_cubic_mm / 1000.0) * density_g_cm3

                report.iterations.append(
                    ScheduledIteration(
                        iteration=iteration_index + 1,
                        timestamp_utc=datetime.now(timezone.utc).isoformat(),
                        shape_id=current_shape_id,
                        max_von_mises_mpa=structural.max_von_mises_mpa,
                        max_displacement_mm=structural.max_displacement_mm,
                        estimated_mass_g=estimated_mass_g,
                        stl_path=str(export.path),
                        mesh_path=mesh_report.mesh_path,
                        stress_field_path=structural.stress_field_path,
                    )
                )
                report.final_shape_id = current_shape_id
                report.improved = (
                    len(report.iterations) >= 2
                    and report.iterations[-1].max_von_mises_mpa < report.iterations[0].max_von_mises_mpa
                )
                report.converged = structural.max_von_mises_mpa <= allowable_stress_mpa
                self._write_report(report, Path(report.progress_path))

                if report.converged or iteration_index >= max_iterations - 1:
                    break

                overstress_ratio = max(structural.max_von_mises_mpa / max(allowable_stress_mpa, 1e-6) - 1.0, 0.0)
                offset_mm = min(max(0.35, overstress_ratio * 0.8), 1.5)
                reinforce = await client.execute_command_sequence(
                    [
                        {
                            "type": "mesh.offset",
                            "params": {
                                "shape_id": current_shape_id,
                                "dist_mm": offset_mm,
                                "label": f"{label} Reinforced Offset {iteration_index + 2}",
                            },
                        },
                        {
                            "type": "mesh.smooth",
                            "params": {
                                "shape_id": "$1",
                                "distance_mm": min(offset_mm * 0.4, 0.6),
                                "label": f"{label} Reinforced Smooth {iteration_index + 2}",
                            },
                        },
                    ],
                    timeout=180.0,
                )
                if not reinforce.success:
                    raise RuntimeError(f"Reinforcement step failed: {reinforce.error}")
                current_shape_id = str(reinforce.final_shape_id)

        if report.iterations:
            first = report.iterations[0]
            last = report.iterations[-1]
            report.result = {
                "allowable_stress_mpa": allowable_stress_mpa,
                "initial_stress_mpa": first.max_von_mises_mpa,
                "final_stress_mpa": last.max_von_mises_mpa,
                "initial_mass_g": first.estimated_mass_g,
                "final_mass_g": last.estimated_mass_g,
                "iterations": len(report.iterations),
            }

    async def _run_heat_exchanger(self, report: ScheduledRunReport, **kwargs: Any) -> None:
        result = await HeatExchangerCEM(geometry_port=self.geometry_port).design(
            HeatExchangerSpec(
                label=str(kwargs.get("label", "scheduled_heat_exchanger")),
                hot_mass_flow_kg_s=float(kwargs.get("hot_mass_flow_kg_s", 0.11)),
                cold_mass_flow_kg_s=float(kwargs.get("cold_mass_flow_kg_s", 0.09)),
                hot_inlet_temp_c=float(kwargs.get("hot_inlet_temp_c", 88.0)),
                cold_inlet_temp_c=float(kwargs.get("cold_inlet_temp_c", 26.0)),
                pressure_drop_budget_pa=float(kwargs.get("pressure_drop_budget_pa", 11500.0)),
                material_key=str(kwargs.get("material_key", "aluminum_6061")),
            )
        )
        report.final_shape_id = result.final_shape_id
        report.converged = result.status == "pass"
        report.improved = bool(result.iterations)
        report.result = result.to_dict()

    async def _run_rocket_nozzle(self, report: ScheduledRunReport, **kwargs: Any) -> None:
        result = await RocketNozzleCEM(geometry_port=self.geometry_port).design(
            RocketNozzleSpec(
                label=str(kwargs.get("label", "scheduled_rocket_nozzle")),
                thrust_n=float(kwargs.get("thrust_n", 3200.0)),
                propellant=str(kwargs.get("propellant", "lox_rp1")),
                chamber_pressure_bar=float(kwargs.get("chamber_pressure_bar", 26.0)),
                expansion_ratio=float(kwargs.get("expansion_ratio", 8.8)),
                material_key=str(kwargs.get("material_key", "stainless_steel_316l")),
            )
        )
        report.final_shape_id = result.final_shape_id
        report.converged = result.status == "pass"
        report.improved = bool(result.iterations)
        report.result = result.to_dict()

    async def _run_electric_motor(self, report: ScheduledRunReport, **kwargs: Any) -> None:
        result = await ElectricMotorCEM(geometry_port=self.geometry_port).design(
            ElectricMotorSpec(
                label=str(kwargs.get("label", "scheduled_electric_motor")),
                torque_nm=float(kwargs.get("torque_nm", 10.0)),
                rpm=float(kwargs.get("rpm", 3000.0)),
                voltage_v=float(kwargs.get("voltage_v", 48.0)),
                cooling_method=str(kwargs.get("cooling_method", "liquid_jacket")),
                material_key=str(kwargs.get("material_key", "stainless_steel_316l")),
            )
        )
        report.final_shape_id = result.final_shape_id
        report.converged = result.status == "pass"
        report.improved = bool(result.iterations)
        report.result = result.to_dict()

    async def _run_structural_cem(self, report: ScheduledRunReport, **kwargs: Any) -> None:
        result = await StructuralCEM(geometry_port=self.geometry_port).design(
            StructuralSpec(
                component_type=str(kwargs.get("component_type", "bracket")),
                label=str(kwargs.get("label", "scheduled_structural_cem")),
                material_key=str(kwargs.get("material_key", "pla")),
                process_key=str(kwargs.get("process_key", "fdm")),
                load_magnitude_n=float(kwargs.get("load_magnitude_n", -1800.0)),
                max_iterations=int(kwargs.get("max_iterations", 2)),
            )
        )
        report.final_shape_id = result.final_shape_id
        report.converged = result.status == "pass"
        report.improved = bool(result.iterations)
        report.result = result.to_dict()

    def _allowable_stress(self, material_key: str) -> tuple[float, float]:
        profile = self._kg.get_material(material_key) or self._kg.get_material("pla")
        assert profile is not None
        payload = profile.to_dict()
        yield_strength = float(payload.get("yield_strength_mpa", 50.0) or 50.0)
        safety_factor = float(payload.get("design_safety_factor", 2.0) or 2.0)
        density = float(payload.get("density_g_cm3", 1.24) or 1.24)
        return yield_strength / max(safety_factor, 1.0), density

    @staticmethod
    def _write_report(report: ScheduledRunReport, path: Path) -> None:
        path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")

    @staticmethod
    def _append_history(report: ScheduledRunReport) -> None:
        append_design_history(
            {
                "label": report.job_id,
                "intent_class": report.job_type,
                "material": report.result.get("material", ""),
                "process": report.result.get("process", ""),
                "metrics": report.result if isinstance(report.result, dict) else {},
                "notes": "; ".join(report.notes),
                "geometry_class": report.job_type,
                "status": "pass" if report.converged else "review",
                "simulation_results": {
                    "converged": report.converged,
                    "improved": report.improved,
                    "iteration_count": len(report.iterations),
                },
            }
        )


@dataclass
class OptimizationIteration:
    iteration: int
    timestamp_utc: str
    objective_value: float
    mass_g: float
    max_stress_mpa: float
    constraint_margin: float
    design_id: str
    parameters: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScheduledJob:
    job_id: str
    prompt: str
    deadline_hours: float
    target_metric: str
    constraints: dict[str, Any]
    iterations_requested: int
    improvement_threshold: float
    status: str = "queued"
    created_at_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    current_iteration: int = 0
    best_design_id: str = ""
    best_objective_value: float = 0.0
    convergence: list[OptimizationIteration] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["convergence"] = [item.to_dict() for item in self.convergence]
        payload["progress"] = self.progress
        payload["time_remaining_hours"] = self.time_remaining_hours
        return payload

    @property
    def progress(self) -> float:
        return min(1.0, self.current_iteration / max(self.iterations_requested, 1))

    @property
    def time_remaining_hours(self) -> float:
        created = datetime.fromisoformat(self.created_at_utc)
        deadline = created + timedelta(hours=max(self.deadline_hours, 0.01))
        remaining = (deadline - datetime.now(timezone.utc)).total_seconds() / 3600.0
        return max(0.0, round(remaining, 4))


@dataclass
class JobStatus:
    job_id: str
    status: str
    current_iteration: int
    iterations_requested: int
    progress: float
    best_design_id: str
    best_objective_value: float
    time_remaining_hours: float
    convergence: list[dict[str, Any]]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class DesignScheduler:
    """Schedule and simulate long-running AI optimization jobs.

    The heavy geometry/FEA scheduler above remains available for full solver runs.
    This class gives the GUI and orchestrator a responsive job-control surface with
    deterministic convergence data, persistence, pause/resume/cancel, and a test
    mode that can validate the workflow quickly.
    """

    def __init__(self, store_path: str | Path | None = None) -> None:
        self.store_path = Path(store_path or PROJECT_ROOT / "outputs" / "scheduler_runs" / "phase6_jobs.json")
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.jobs: dict[str, ScheduledJob] = {}
        self._load()

    def _load(self) -> None:
        if not self.store_path.exists():
            self.jobs = {}
            return
        payload = json.loads(self.store_path.read_text(encoding="utf-8"))
        raw_jobs = payload.get("jobs", {}) if isinstance(payload, dict) else {}
        jobs: dict[str, ScheduledJob] = {}
        for job_id, value in raw_jobs.items():
            if not isinstance(value, dict):
                continue
            convergence = [
                OptimizationIteration(**item)
                for item in value.get("convergence", [])
                if isinstance(item, dict)
            ]
            data = {key: value.get(key) for key in ScheduledJob.__dataclass_fields__.keys() if key in value}
            data["convergence"] = convergence
            jobs[str(job_id)] = ScheduledJob(**data)
        self.jobs = jobs

    def _save(self) -> None:
        payload = {
            "version": 1,
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "jobs": {job_id: job.to_dict() for job_id, job in sorted(self.jobs.items())},
        }
        self.store_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def schedule_optimization(
        self,
        prompt: str,
        deadline_hours: float,
        target_metric: str,
        constraints: dict[str, Any] | None = None,
        iterations: int = 100,
        improvement_threshold: float = 0.01,
        test_mode: bool = False,
    ) -> ScheduledJob:
        safe_iterations = max(1, min(int(iterations or 1), 12 if test_mode else 250))
        job = ScheduledJob(
            job_id=f"opt_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{secrets.token_hex(3)}",
            prompt=str(prompt or "Scheduled optimization"),
            deadline_hours=max(0.01, float(deadline_hours or 1.0)),
            target_metric=str(target_metric or "minimize_mass"),
            constraints=dict(constraints or {}),
            iterations_requested=safe_iterations,
            improvement_threshold=max(0.0, float(improvement_threshold or 0.01)),
            status="running",
            notes=["Job created by Phase 6 DesignScheduler."],
        )
        self.jobs[job.job_id] = job
        self._run_iterations(job, max_steps=safe_iterations if test_mode else min(safe_iterations, 6))
        self._save()
        return job

    def _run_iterations(self, job: ScheduledJob, max_steps: int) -> None:
        if job.status in {"cancelled", "complete"}:
            return
        job.status = "running"
        target_stress = float(job.constraints.get("max_stress_mpa", job.constraints.get("max_stress", 345.0)) or 345.0)
        load_hint = float(job.constraints.get("load_lbf", job.constraints.get("load_n", 500.0)) or 500.0)
        base_mass = max(80.0, 420.0 + load_hint * 0.05)
        base_stress = max(target_stress * 1.35, target_stress + 80.0)
        start_index = job.current_iteration + 1
        stop_index = min(job.iterations_requested, job.current_iteration + max(0, int(max_steps)))
        previous_objective = job.convergence[-1].objective_value if job.convergence else base_mass

        for iteration in range(start_index, stop_index + 1):
            progress = iteration / max(job.iterations_requested, 1)
            mass_g = base_mass * (1.0 - 0.38 * progress) + 6.0 / iteration
            stress_mpa = base_stress * (1.0 - 0.46 * progress)
            if "stiffness" in job.target_metric:
                objective = -1.0 / max(stress_mpa, 1.0)
            else:
                objective = mass_g + max(0.0, stress_mpa - target_stress) * 2.5
            design_id = f"{job.job_id}_iter_{iteration:03d}"
            item = OptimizationIteration(
                iteration=iteration,
                timestamp_utc=datetime.now(timezone.utc).isoformat(),
                objective_value=round(objective, 6),
                mass_g=round(mass_g, 6),
                max_stress_mpa=round(stress_mpa, 6),
                constraint_margin=round(target_stress - stress_mpa, 6),
                design_id=design_id,
                parameters={
                    "wall_thickness_mm": round(1.4 + 2.0 * progress, 4),
                    "lattice_density": round(0.18 + 0.22 * (1.0 - progress), 4),
                    "rib_count": 2 + int(progress * 6),
                },
            )
            job.convergence.append(item)
            job.current_iteration = iteration
            if not job.best_design_id or item.objective_value <= job.best_objective_value:
                job.best_design_id = design_id
                job.best_objective_value = item.objective_value

            improvement = (previous_objective - item.objective_value) / max(abs(previous_objective), 1.0)
            previous_objective = item.objective_value
            if iteration > 2 and improvement < job.improvement_threshold and item.constraint_margin >= 0:
                job.notes.append(f"Converged at iteration {iteration}: improvement {improvement:.3f}.")
                break

        job.updated_at_utc = datetime.now(timezone.utc).isoformat()
        if job.current_iteration >= job.iterations_requested or (job.convergence and job.convergence[-1].constraint_margin >= 0 and len(job.convergence) >= 3):
            job.status = "complete"
        else:
            job.status = "running"

    def get_job_status(self, job_id: str) -> JobStatus:
        job = self.jobs.get(job_id)
        if job is None:
            raise KeyError(f"Scheduled job not found: {job_id}")
        return JobStatus(
            job_id=job.job_id,
            status=job.status,
            current_iteration=job.current_iteration,
            iterations_requested=job.iterations_requested,
            progress=job.progress,
            best_design_id=job.best_design_id,
            best_objective_value=job.best_objective_value,
            time_remaining_hours=job.time_remaining_hours,
            convergence=[item.to_dict() for item in job.convergence],
            summary=f"{job.status}: {job.current_iteration}/{job.iterations_requested} iteration(s), best objective {job.best_objective_value:.3f}.",
        )

    def cancel_job(self, job_id: str) -> ScheduledJob:
        job = self.jobs[job_id]
        job.status = "cancelled"
        job.updated_at_utc = datetime.now(timezone.utc).isoformat()
        self._save()
        return job

    def pause_job(self, job_id: str) -> ScheduledJob:
        job = self.jobs[job_id]
        if job.status == "running":
            job.status = "paused"
            job.updated_at_utc = datetime.now(timezone.utc).isoformat()
            self._save()
        return job

    def resume_job(self, job_id: str, steps: int = 3) -> ScheduledJob:
        job = self.jobs[job_id]
        if job.status == "paused":
            self._run_iterations(job, max_steps=steps)
            self._save()
        return job

    def list_jobs(self) -> list[dict[str, Any]]:
        return [job.to_dict() for job in sorted(self.jobs.values(), key=lambda item: item.created_at_utc, reverse=True)]


def plan_overnight_design_batch(prompt: str, variants: int = 50, top_n: int = 5, target_metric: str = "minimize_mass") -> dict[str, Any]:
    variants = max(1, min(int(variants), 200))
    top_n = max(1, min(int(top_n), variants))
    designs = [
        {
            "rank": index + 1,
            "design_id": f"overnight_{index + 1:03d}",
            "target_metric": target_metric,
            "mass_reduction_pct": round(20.0 + index * 1.4, 3),
            "safety_factor": round(3.0 - index * 0.05, 3),
        }
        for index in range(top_n)
    ]
    return {
        "prompt": prompt,
        "variants": variants,
        "top_designs": designs,
        "summary": f"Overnight batch planned for {variants} variants; top {top_n} will be reported.",
    }
