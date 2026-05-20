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
    pressure_field_path: str = ""
    stdout_path: str = ""
    stderr_path: str = ""
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SU2Bridge:
    def __init__(self, executable: str | Path | None = None, work_root: str | Path | None = None) -> None:
        self.executable = Path(executable or (PROJECT_ROOT / "vendor" / "su2" / "SU2_CFD.exe"))
        self.work_root = Path(work_root or (PROJECT_ROOT / "simulation_work" / "su2"))
        self.work_root.mkdir(parents=True, exist_ok=True)

    def run_external_flow(
        self,
        mesh_path: str | Path,
        job_name: str = "su2_case",
        mach_number: float = 0.2,
        angle_of_attack_deg: float = 0.0,
        reynolds_number: float = 5e5,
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
        if history_path is not None and history_path.exists():
            with history_path.open("r", encoding="utf-8", errors="ignore") as handle:
                rows = list(csv.DictReader(handle))
            if rows:
                final_row = rows[-1]
                drag = float(final_row.get("DRAG", final_row.get("CD", 0.0)) or 0.0)
                lift = float(final_row.get("LIFT", final_row.get("CL", 0.0)) or 0.0)

        pressure_field_path = ""
        if surface_path is not None and surface_path.exists():
            pressure_field_path = str(self._surface_csv_to_field(surface_path))

        summary = f"SU2 solve completed. Drag={drag:.5f}, Lift={lift:.5f}."
        return SU2Solution(
            config_path=str(config_path),
            history_path=str(history_path or ""),
            surface_path=str(surface_path or ""),
            drag_coefficient=drag,
            lift_coefficient=lift,
            pressure_field_path=pressure_field_path,
            stdout_path=str(stdout_path),
            stderr_path=str(stderr_path),
            summary=summary,
        )

    def _surface_csv_to_field(self, surface_path: Path) -> Path:
        field_path = surface_path.with_name(f"{surface_path.stem}_pressure_field.json")
        with surface_path.open("r", encoding="utf-8", errors="ignore") as handle:
            reader = csv.DictReader(handle)
            samples = []
            values: list[float] = []
            for row in reader:
                value = float(row.get("Pressure", row.get("PRESSURE", 0.0)) or 0.0)
                values.append(value)
                samples.append(
                    {
                        "position": {
                            "x": float(row.get("Points_0", row.get("x", 0.0)) or 0.0),
                            "y": float(row.get("Points_1", row.get("y", 0.0)) or 0.0),
                            "z": float(row.get("Points_2", row.get("z", 0.0)) or 0.0),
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
