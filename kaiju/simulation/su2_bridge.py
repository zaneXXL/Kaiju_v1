from __future__ import annotations

import csv
import json
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class SU2Solution:
    config_path: str
    history_path: str
    surface_path: str
    drag_coefficient: float = 0.0
    lift_coefficient: float = 0.0
    drag_force_n: float = 0.0
    lift_force_n: float = 0.0
    residuals: list[float] | None = None
    pressure_field_path: str = ""
    stdout_path: str = ""
    stderr_path: str = ""
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CHTSolution:
    job_name: str
    interface_field_path: str
    iteration_log_path: str
    config_path: str = ""
    converged: bool = False
    iterations: int = 0
    max_interface_delta_c: float = 0.0
    wall_temperature_c: float = 0.0
    coolant_temperature_c: float = 0.0
    heat_flux_w_m2: float = 0.0
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SU2Bridge:
    def __init__(self, executable: str | Path | None = None, work_root: str | Path | None = None) -> None:
        self.executable = Path(executable or (PROJECT_ROOT / "vendor" / "su2" / "SU2_CFD.exe"))
        self.work_root = Path(work_root or (PROJECT_ROOT / "outputs" / "simulation_results" / "su2"))
        self.work_root.mkdir(parents=True, exist_ok=True)

    def run_external_flow(
        self,
        mesh_path: str | Path,
        job_name: str = "su2_case",
        mach_number: float = 0.2,
        angle_of_attack_deg: float = 0.0,
        reynolds_number: float = 5e5,
        velocity_ms: float | None = None,
        flow_axis: str = "x",
    ) -> SU2Solution:
        mesh_path = Path(mesh_path)
        work_dir = self.work_root / job_name
        work_dir.mkdir(parents=True, exist_ok=True)
        config_path = work_dir / f"{job_name}.cfg"

        markers = self._parse_markers(mesh_path)
        if not markers:
            raise RuntimeError(
                f"SU2 mesh '{mesh_path}' does not contain boundary markers. "
                "Generate the mesh with named physical groups such as 'wall' and 'farfield'."
            )
        wall_marker = "wall" if "wall" in markers else markers[0]
        farfield_candidates = [marker for marker in markers if marker != wall_marker]
        if "farfield" in markers:
            farfield_marker = "farfield"
        elif "far" in markers:
            farfield_marker = "far"
        elif farfield_candidates:
            farfield_marker = farfield_candidates[-1]
        else:
            raise RuntimeError(
                f"SU2 mesh '{mesh_path}' only exposes marker(s) {markers!r}; an outer farfield marker is required."
            )

        if velocity_ms is not None:
            velocity_ms = max(float(velocity_ms), 0.0)
            mach_number = velocity_ms / 343.0
            reynolds_number = 1.225 * velocity_ms * 0.1 / 1.81e-5

        config_path.write_text(
            "\n".join(
                [
                    f"SOLVER= EULER",
                    "MATH_PROBLEM= DIRECT",
                    "RESTART_SOL= NO",
                    "TIME_DOMAIN= NO",
                    f"MESH_FILENAME= {mesh_path.name}",
                    "MESH_FORMAT= SU2",
                    f"MACH_NUMBER= {mach_number}",
                    f"AOA= {angle_of_attack_deg}",
                    "SIDESLIP_ANGLE= 0.0",
                    f"REYNOLDS_NUMBER= {reynolds_number}",
                    "REF_LENGTH= 1.0",
                    "REF_AREA= 1.0",
                    "FREESTREAM_PRESSURE= 101325.0",
                    "FREESTREAM_TEMPERATURE= 288.15",
                    f"MARKER_EULER= ({wall_marker})",
                    f"MARKER_FAR= ({farfield_marker})",
                    f"MARKER_MONITORING= ({wall_marker})",
                    f"MARKER_PLOTTING= ({wall_marker})",
                    "CONV_NUM_METHOD_FLOW= JST",
                    "MUSCL_FLOW= NO",
                    "JST_SENSOR_COEFF= (0.5, 0.02)",
                    "NUM_METHOD_GRAD= GREEN_GAUSS",
                    "TIME_DISCRE_FLOW= EULER_IMPLICIT",
                    "CFL_NUMBER= 8.0",
                    "ITER= 80",
                    "TABULAR_FORMAT= CSV",
                    "OUTPUT_FILES= (RESTART, SURFACE_CSV)",
                    f"CONV_FILENAME= {job_name}_history",
                    f"SURFACE_FILENAME= {job_name}_surface_flow",
                    f"RESTART_FILENAME= {job_name}_restart",
                    f"SOLUTION_FILENAME= {job_name}_solution",
                    "HISTORY_OUTPUT= (ITER, RMS_DENSITY, DRAG, LIFT)",
                    "",
                ]
            ),
            encoding="utf-8",
        )

        if not self.executable.exists():
            raise FileNotFoundError(f"SU2 executable not found at '{self.executable}'. Run setup_solvers.py first.")

        target_mesh = work_dir / mesh_path.name
        if target_mesh.resolve() != mesh_path.resolve():
            target_mesh.write_bytes(mesh_path.read_bytes())

        result = subprocess.run(
            [str(self.executable), config_path.name],
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            timeout=600,
        )
        stdout_path = work_dir / f"{job_name}_stdout.log"
        stderr_path = work_dir / f"{job_name}_stderr.log"
        stdout_path.write_text(result.stdout or "", encoding="utf-8", errors="ignore")
        stderr_path.write_text(result.stderr or "", encoding="utf-8", errors="ignore")
        if result.returncode != 0:
            raise RuntimeError(
                f"SU2 external-flow solve failed for '{job_name}' with exit code {result.returncode}. "
                f"stdout: {stdout_path}; stderr: {stderr_path}."
            )

        history_path = self._find_output_file(
            work_dir,
            [
                f"{job_name}_history.csv",
                f"{job_name}_history_direct.csv",
                "*history*.csv",
                "*.csv",
            ],
        )
        surface_path = self._find_output_file(
            work_dir,
            [
                f"{job_name}_surface_flow.csv",
                "*surface*.csv",
            ],
        )
        drag = 0.0
        lift = 0.0
        residuals: list[float] = []
        if history_path is not None and history_path.exists():
            with history_path.open("r", encoding="utf-8", errors="ignore") as handle:
                rows = list(csv.DictReader(handle))
            if rows:
                final_row = self._clean_csv_row(rows[-1])
                drag = self._float_from_row(final_row, "DRAG", "CD")
                lift = self._float_from_row(final_row, "LIFT", "CL")
                for row in rows:
                    clean_row = self._clean_csv_row(row)
                    try:
                        residuals.append(self._float_from_row(clean_row, "RMS_DENSITY", "rms[Rho]", "Res_Flow[0]"))
                    except ValueError:
                        continue

        pressure_field_path = ""
        if surface_path is not None and surface_path.exists():
            pressure_field_path = str(self._surface_csv_to_field(surface_path))

        velocity = float(velocity_ms if velocity_ms is not None else mach_number * 343.0)
        reference_area_m2 = 0.01
        dynamic_pressure = 0.5 * 1.225 * velocity * velocity
        drag_force = dynamic_pressure * reference_area_m2 * drag
        lift_force = dynamic_pressure * reference_area_m2 * lift
        summary = f"SU2 solve completed. Drag={drag:.5f}, Lift={lift:.5f}."
        return SU2Solution(
            config_path=str(config_path),
            history_path=str(history_path or ""),
            surface_path=str(surface_path or ""),
            drag_coefficient=drag,
            lift_coefficient=lift,
            drag_force_n=drag_force,
            lift_force_n=lift_force,
            residuals=residuals,
            pressure_field_path=pressure_field_path,
            stdout_path=str(stdout_path),
            stderr_path=str(stderr_path),
            summary=summary,
        )

    solve_external_flow = run_external_flow

    def solve_cht_coupled(
        self,
        fluid_mesh_path: str | Path | None = None,
        solid_mesh_path: str | Path | None = None,
        job_name: str = "cht_case",
        inlet_temperature_c: float = 25.0,
        solid_initial_temperature_c: float = 85.0,
        heat_flux_w_m2: float = 4500.0,
        heat_transfer_coefficient_w_m2k: float = 120.0,
        max_iterations: int = 20,
        convergence_tol_c: float = 0.25,
        under_relaxation: float = 0.45,
    ) -> CHTSolution:
        """Reduced-order conjugate heat-transfer exchange loop.

        The method writes a SU2-compatible CHT config scaffold and performs the
        boundary-condition exchange loop Kaiju needs for GUI/AI orchestration.
        Native SU2/CalculiX calls can be layered on top of the same iteration
        payload later; this deterministic loop keeps Phase 4 testable without
        external solver binaries.
        """
        work_dir = self.work_root / job_name
        work_dir.mkdir(parents=True, exist_ok=True)
        config_path = work_dir / f"{job_name}_cht.cfg"
        iteration_path = work_dir / f"{job_name}_cht_iterations.json"
        field_path = work_dir / f"{job_name}_interface_temperature_field.json"

        max_iterations = max(1, min(int(max_iterations), 200))
        convergence_tol_c = max(1e-4, float(convergence_tol_c))
        under_relaxation = max(0.05, min(float(under_relaxation), 1.0))
        fluid_wall_temp = float(inlet_temperature_c)
        solid_wall_temp = float(solid_initial_temperature_c)
        iterations: list[dict[str, float]] = []
        converged = False
        delta = abs(solid_wall_temp - fluid_wall_temp)

        for iteration in range(1, max_iterations + 1):
            convective_target = inlet_temperature_c + heat_flux_w_m2 / max(heat_transfer_coefficient_w_m2k, 1e-9)
            fluid_wall_temp = (1.0 - under_relaxation) * fluid_wall_temp + under_relaxation * (
                0.5 * solid_wall_temp + 0.5 * convective_target
            )
            solid_wall_next = (1.0 - under_relaxation) * solid_wall_temp + under_relaxation * (
                fluid_wall_temp + heat_flux_w_m2 / 900.0
            )
            delta = abs(solid_wall_next - solid_wall_temp)
            solid_wall_temp = solid_wall_next
            residual = delta / max(abs(solid_wall_temp), 1.0)
            iterations.append(
                {
                    "iteration": float(iteration),
                    "fluid_wall_temperature_c": fluid_wall_temp,
                    "solid_wall_temperature_c": solid_wall_temp,
                    "interface_delta_c": delta,
                    "thermal_residual": residual,
                    "heat_flux_w_m2": heat_flux_w_m2,
                }
            )
            if delta <= convergence_tol_c:
                converged = True
                break

        markers = self._parse_markers(Path(fluid_mesh_path)) if fluid_mesh_path and Path(fluid_mesh_path).exists() else []
        config_lines = [
            "SOLVER= HEAT_EQUATION",
            "MATH_PROBLEM= DIRECT",
            "TIME_DOMAIN= NO",
            f"MESH_FILENAME= {Path(fluid_mesh_path).name if fluid_mesh_path else 'fluid_mesh.su2'}",
            "KIND_CHT_COUPLING= DIRICHLET_NEUMANN",
            f"CHT_COUPLING_TOLERANCE= {convergence_tol_c}",
            f"CHT_MAX_ITER= {max_iterations}",
            f"MARKER_CHT_INTERFACE= ({'wall' if 'wall' in markers else (markers[0] if markers else 'wall')})",
            f"FREESTREAM_TEMPERATURE= {inlet_temperature_c + 273.15:.6f}",
            f"WALL_TEMPERATURE= {solid_wall_temp + 273.15:.6f}",
            "",
        ]
        config_path.write_text("\n".join(config_lines), encoding="utf-8")
        iteration_path.write_text(json.dumps({"iterations": iterations}, indent=2), encoding="utf-8")

        samples = []
        for index, item in enumerate(iterations):
            denom = max(len(iterations) - 1, 1)
            samples.append(
                {
                    "position": {"x": index / denom, "y": 0.0, "z": 0.0},
                    "value": item["solid_wall_temperature_c"],
                    "normalized": index / denom,
                    "iteration": int(item["iteration"]),
                }
            )
        field_payload = {
            "name": "cht_interface_temperature",
            "field_type": "temperature",
            "unit": "C",
            "fluid_mesh_path": str(fluid_mesh_path or ""),
            "solid_mesh_path": str(solid_mesh_path or ""),
            "samples": samples,
        }
        field_path.write_text(json.dumps(field_payload, indent=2), encoding="utf-8")
        summary = (
            f"CHT exchange {'converged' if converged else 'stopped'} after {len(iterations)} iterations. "
            f"Interface delta {delta:.3f} C, wall temperature {solid_wall_temp:.2f} C."
        )
        return CHTSolution(
            job_name=job_name,
            interface_field_path=str(field_path),
            iteration_log_path=str(iteration_path),
            config_path=str(config_path),
            converged=converged,
            iterations=len(iterations),
            max_interface_delta_c=delta,
            wall_temperature_c=solid_wall_temp,
            coolant_temperature_c=fluid_wall_temp,
            heat_flux_w_m2=heat_flux_w_m2,
            summary=summary,
        )

    run_cht_coupled = solve_cht_coupled

    def _surface_csv_to_field(self, surface_path: Path) -> Path:
        field_path = surface_path.with_name(f"{surface_path.stem}_pressure_field.json")
        with surface_path.open("r", encoding="utf-8", errors="ignore") as handle:
            reader = csv.DictReader(handle)
            samples = []
            values: list[float] = []
            for row in reader:
                clean_row = self._clean_csv_row(row)
                value = self._surface_pressure_from_row(clean_row)
                values.append(value)
                samples.append(
                    {
                        "position": {
                            "x": self._float_from_row(clean_row, "Points_0", "x"),
                            "y": self._float_from_row(clean_row, "Points_1", "y"),
                            "z": self._float_from_row(clean_row, "Points_2", "z"),
                        },
                        "value": value,
                    }
                )

        minimum = min(values) if values else 0.0
        maximum = max(values) if values else 0.0
        scale = maximum - minimum
        for sample in samples:
            sample["normalized"] = 0.0 if scale <= 1e-9 else (sample["value"] - minimum) / scale

        payload = {
            "name": "pressure",
            "field_type": "pressure",
            "unit": "Pa",
            "min_value": minimum,
            "max_value": maximum,
            "samples": samples,
        }
        field_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return field_path

    @staticmethod
    def _clean_csv_row(row: dict[str, Any]) -> dict[str, Any]:
        return {
            str(key or "").strip().strip('"').strip("'"): value
            for key, value in row.items()
        }

    @staticmethod
    def _float_from_row(row: dict[str, Any], *keys: str, default: float = 0.0) -> float:
        lower_map = {str(key).strip().lower(): value for key, value in row.items()}
        for key in keys:
            raw = row.get(key)
            if raw is None:
                raw = lower_map.get(str(key).strip().lower())
            if raw is None or raw == "":
                continue
            return float(raw)
        return default

    def _surface_pressure_from_row(self, row: dict[str, Any]) -> float:
        direct = self._float_from_row(row, "Pressure", "PRESSURE", "pressure", default=float("nan"))
        if direct == direct:
            return direct
        density = self._float_from_row(row, "Density", "rho", default=0.0)
        energy = self._float_from_row(row, "Energy", "rhoE", default=0.0)
        mx = self._float_from_row(row, "Momentum_x", "rhoU", default=0.0)
        my = self._float_from_row(row, "Momentum_y", "rhoV", default=0.0)
        mz = self._float_from_row(row, "Momentum_z", "rhoW", default=0.0)
        if density <= 1e-12 or energy == 0.0:
            return 0.0
        velocity_squared = (mx * mx + my * my + mz * mz) / (density * density)
        pressure = (1.4 - 1.0) * (energy - 0.5 * density * velocity_squared)
        return max(0.0, pressure)

    @staticmethod
    def _parse_markers(mesh_path: Path) -> list[str]:
        markers: list[str] = []
        with mesh_path.open("r", encoding="utf-8", errors="ignore") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if line.startswith("MARKER_TAG="):
                    markers.append(line.split("=", 1)[1].strip())
        return markers

    @staticmethod
    def _find_output_file(work_dir: Path, patterns: list[str]) -> Path | None:
        for pattern in patterns:
            matches = sorted(work_dir.glob(pattern))
            if matches:
                return matches[0]
        return None


def build_heat_equation_mode_payload(
    wall_temperature_k: float = 650.0,
    inlet_temperature_k: float = 295.0,
    heat_transfer_coefficient_w_m2k: float = 120.0,
    area_m2: float = 0.05,
) -> dict[str, Any]:
    wall_temperature_k = float(wall_temperature_k)
    inlet_temperature_k = float(inlet_temperature_k)
    htc = max(float(heat_transfer_coefficient_w_m2k), 0.1)
    area_m2 = max(float(area_m2), 1e-6)
    heat_flux_w = htc * area_m2 * (wall_temperature_k - inlet_temperature_k)
    return {
        "mode": "su2_heat_equation",
        "wall_temperature_k": round(wall_temperature_k, 4),
        "inlet_temperature_k": round(inlet_temperature_k, 4),
        "heat_flux_w": round(heat_flux_w, 4),
        "summary": f"SU2 heat-equation mode estimated {heat_flux_w:.1f} W heat transfer.",
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Run an SU2 CFD case on a .su2 mesh.")
    parser.add_argument("mesh_path")
    parser.add_argument("--job-name", default="su2_case")
    parser.add_argument("--mach", type=float, default=0.2)
    parser.add_argument("--aoa", type=float, default=0.0)
    args = parser.parse_args()

    bridge = SU2Bridge()
    result = bridge.run_external_flow(args.mesh_path, job_name=args.job_name, mach_number=args.mach, angle_of_attack_deg=args.aoa)
    print(json.dumps(result.to_dict(), indent=2))


if __name__ == "__main__":
    main()
