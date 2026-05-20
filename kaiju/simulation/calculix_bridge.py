from __future__ import annotations

import json
import math
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE_DIR = PROJECT_ROOT / "ai_bridge"
if str(AI_BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from knowledge_graph import load_knowledge_graph
from simulation.gmsh_bridge import GmshBridge, MeshDataset


@dataclass
class CalculiXSolution:
    job_name: str
    inp_path: str
    frd_path: str
    dat_path: str
    max_von_mises_mpa: float = 0.0
    max_displacement_mm: float = 0.0
    max_temperature_c: float = 0.0
    stress_field_path: str = ""
    displacement_field_path: str = ""
    temperature_field_path: str = ""
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class CalculiXBridge:
    _FRD_FLOAT_PATTERN = re.compile(r"[+-]?\d\.\d+(?:E|D)[+-]\d{3}")

    def __init__(self, executable: str | Path | None = None, work_root: str | Path | None = None) -> None:
        self.executable = Path(executable or (PROJECT_ROOT / "vendor" / "calculix" / "ccx.exe"))
        self.work_root = Path(work_root or (PROJECT_ROOT / "simulation_work" / "calculix"))
        self.work_root.mkdir(parents=True, exist_ok=True)
        self._mesher = GmshBridge(self.work_root.parent)

    def solve_structural(
        self,
        mesh_path: str | Path,
        job_name: str = "structural_case",
        material_key: str = "pla",
        fixed_axis: str = "x",
        fixed_mode: str = "min",
        load_axis: str = "x",
        load_mode: str = "max",
        load_direction: str = "z",
        load_magnitude_n: float = -1200.0,
        poisson_ratio: float = 0.35,
        selection_fraction: float = 0.08,
    ) -> CalculiXSolution:
        dataset = self._mesher.load_mesh_dataset(mesh_path)
        material = self._material_properties(material_key)
        work_dir = self.work_root / job_name
        work_dir.mkdir(parents=True, exist_ok=True)

        fixed_nodes = self._select_extreme_nodes(dataset.nodes, fixed_axis, fixed_mode, selection_fraction)
        loaded_nodes = self._select_extreme_nodes(dataset.nodes, load_axis, load_mode, selection_fraction)
        if not fixed_nodes:
            raise RuntimeError("No fixed nodes were selected for the CalculiX structural solve.")
        if not loaded_nodes:
            raise RuntimeError("No loaded nodes were selected for the CalculiX structural solve.")

        job_root = work_dir / job_name
        inp_path = job_root.with_suffix(".inp")
        self._write_structural_inp(
            inp_path,
            dataset,
            fixed_nodes,
            loaded_nodes,
            material,
            load_direction=load_direction,
            load_magnitude_n=load_magnitude_n,
            poisson_ratio=poisson_ratio,
        )
        self._run_ccx(job_root)

        frd_path = job_root.with_suffix(".frd")
        dat_path = job_root.with_suffix(".dat")
        sections = self._parse_frd_sections(frd_path)

        displacement_map = self._build_displacement_map(sections.get("displacement", {}))
        stress_map = self._build_stress_map(sections.get("stress", {}))

        displacement_field_path = ""
        if displacement_map:
            displacement_field_path = str(
                self._write_scalar_field(
                    work_dir / f"{job_name}_displacement_field.json",
                    "displacement",
                    "mm",
                    dataset.nodes,
                    displacement_map,
                )
            )

        stress_field_path = ""
        if stress_map:
            stress_field_path = str(
                self._write_scalar_field(
                    work_dir / f"{job_name}_stress_field.json",
                    "stress",
                    "MPa",
                    dataset.nodes,
                    stress_map,
                )
            )

        max_vm = max(stress_map.values()) if stress_map else 0.0
        max_disp = max(displacement_map.values()) if displacement_map else 0.0
        summary = (
            f"CalculiX structural solve completed. Max von Mises {max_vm:.3f} MPa, "
            f"max displacement {max_disp:.5f} mm."
        )
        return CalculiXSolution(
            job_name=job_name,
            inp_path=str(inp_path),
            frd_path=str(frd_path),
            dat_path=str(dat_path),
            max_von_mises_mpa=max_vm,
            max_displacement_mm=max_disp,
            stress_field_path=stress_field_path,
            displacement_field_path=displacement_field_path,
            summary=summary,
        )

    def solve_thermal(
        self,
        mesh_path: str | Path,
        job_name: str = "thermal_case",
        material_key: str = "aluminum_6061",
        cold_face_axis: str = "x",
        hot_face_axis: str = "x",
        cold_temperature_c: float = 20.0,
        hot_temperature_c: float = 80.0,
        selection_fraction: float = 0.08,
    ) -> CalculiXSolution:
        dataset = self._mesher.load_mesh_dataset(mesh_path)
        material = self._material_properties(material_key)
        work_dir = self.work_root / job_name
        work_dir.mkdir(parents=True, exist_ok=True)

        cold_nodes = self._select_extreme_nodes(dataset.nodes, cold_face_axis, "min", selection_fraction)
        hot_nodes = self._select_extreme_nodes(dataset.nodes, hot_face_axis, "max", selection_fraction)
        if not cold_nodes or not hot_nodes:
            raise RuntimeError("Thermal solve could not identify hot/cold boundary node sets.")

        job_root = work_dir / job_name
        inp_path = job_root.with_suffix(".inp")
        self._write_thermal_inp(
            inp_path,
            dataset,
            cold_nodes,
            hot_nodes,
            material,
            cold_temperature_c=cold_temperature_c,
            hot_temperature_c=hot_temperature_c,
        )
        self._run_ccx(job_root)

        frd_path = job_root.with_suffix(".frd")
        dat_path = job_root.with_suffix(".dat")
        sections = self._parse_frd_sections(frd_path)
        temperature_map = self._build_temperature_map(sections.get("temperature", {}))
        temperature_field_path = ""
        if temperature_map:
            temperature_field_path = str(
                self._write_scalar_field(
                    work_dir / f"{job_name}_temperature_field.json",
                    "temperature",
                    "C",
                    dataset.nodes,
                    temperature_map,
                )
            )

        max_temp = max(temperature_map.values()) if temperature_map else 0.0
        summary = f"CalculiX thermal solve completed. Max temperature {max_temp:.3f} C."
        return CalculiXSolution(
            job_name=job_name,
            inp_path=str(inp_path),
            frd_path=str(frd_path),
            dat_path=str(dat_path),
            max_temperature_c=max_temp,
            temperature_field_path=temperature_field_path,
            summary=summary,
        )

    def _run_ccx(self, job_root: Path) -> None:
        if not self.executable.exists():
            raise FileNotFoundError(f"CalculiX executable not found at '{self.executable}'. Run setup_solvers.py first.")
        subprocess.run(
            [str(self.executable), "-i", job_root.stem],
            cwd=str(job_root.parent),
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )

    def _material_properties(self, material_key: str) -> dict[str, float]:
        kg = load_knowledge_graph()
        profile = kg.get_material(material_key)
        if profile is None:
            profile = kg.get_material("pla")
        assert profile is not None
        payload = profile.to_dict()
        return {
            "youngs_modulus_mpa": float(payload.get("youngs_modulus_gpa", 3.5)) * 1000.0,
            "density_g_cm3": float(payload.get("density_g_cm3", 1.24)),
            "conductivity_w_mk": float(payload.get("thermal_conductivity_w_mk", 0.2)),
        }

    def _select_extreme_nodes(
        self,
        nodes: dict[int, tuple[float, float, float]],
        axis: str,
        mode: str,
        selection_fraction: float,
    ) -> list[int]:
        axis_index = {"x": 0, "y": 1, "z": 2}[axis.lower()]
        values = [coords[axis_index] for coords in nodes.values()]
        minimum = min(values)
        maximum = max(values)
        span = max(maximum - minimum, 1e-6)
        target = minimum if mode.lower() == "min" else maximum
        tolerance = max(span * selection_fraction, 0.25)
        selected = [
            node_id
            for node_id, coords in nodes.items()
            if abs(coords[axis_index] - target) <= tolerance
        ]
        return sorted(selected)

    def _write_structural_inp(
        self,
        inp_path: Path,
        dataset: MeshDataset,
        fixed_nodes: list[int],
        loaded_nodes: list[int],
        material: dict[str, float],
        load_direction: str,
        load_magnitude_n: float,
        poisson_ratio: float,
    ) -> None:
        dof = {"x": 1, "y": 2, "z": 3}[load_direction.lower()]
        per_node_load = load_magnitude_n / max(len(loaded_nodes), 1)
        lines: list[str] = [
            "*HEADING",
            "Kaiju Phase 3 structural solve",
            "*NODE",
        ]

        for node_id, coords in sorted(dataset.nodes.items()):
            lines.append(f"{node_id}, {coords[0]:.6f}, {coords[1]:.6f}, {coords[2]:.6f}")

        lines.extend(["*ELEMENT, TYPE=C3D4, ELSET=EALL"])
        for element_id, n1, n2, n3, n4 in dataset.tetrahedra:
            lines.append(f"{element_id}, {n1}, {n2}, {n3}, {n4}")

        lines.extend(
            [
                "*NSET, NSET=NFIX",
                self._wrap_ids(fixed_nodes),
                "*NSET, NSET=NLOAD",
                self._wrap_ids(loaded_nodes),
                "*SOLID SECTION, ELSET=EALL, MATERIAL=MAT1",
                "",
                "*MATERIAL, NAME=MAT1",
                "*ELASTIC",
                f"{material['youngs_modulus_mpa']:.6f}, {poisson_ratio:.6f}",
                "*STEP",
                "*STATIC",
                "*BOUNDARY",
                "NFIX, 1, 3, 0.0",
                "*CLOAD",
            ]
        )

        for node_id in loaded_nodes:
            lines.append(f"{node_id}, {dof}, {per_node_load:.6f}")

        lines.extend(
            [
                "*NODE FILE",
                "U",
                "*EL FILE",
                "S",
                "*END STEP",
            ]
        )
        inp_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _write_thermal_inp(
        self,
        inp_path: Path,
        dataset: MeshDataset,
        cold_nodes: list[int],
        hot_nodes: list[int],
        material: dict[str, float],
        cold_temperature_c: float,
        hot_temperature_c: float,
    ) -> None:
        lines: list[str] = [
            "*HEADING",
            "Kaiju Phase 3 thermal solve",
            "*NODE",
        ]
        for node_id, coords in sorted(dataset.nodes.items()):
            lines.append(f"{node_id}, {coords[0]:.6f}, {coords[1]:.6f}, {coords[2]:.6f}")

        lines.extend(["*ELEMENT, TYPE=C3D4, ELSET=EALL"])
        for element_id, n1, n2, n3, n4 in dataset.tetrahedra:
            lines.append(f"{element_id}, {n1}, {n2}, {n3}, {n4}")

        lines.extend(
            [
                "*NSET, NSET=NCOLD",
                self._wrap_ids(cold_nodes),
                "*NSET, NSET=NHOT",
                self._wrap_ids(hot_nodes),
                "*SOLID SECTION, ELSET=EALL, MATERIAL=MAT1",
                "",
                "*MATERIAL, NAME=MAT1",
                "*CONDUCTIVITY",
                f"{material['conductivity_w_mk'] / 1000.0:.8f}",
                "*STEP",
                "*HEAT TRANSFER, STEADY STATE",
                "*BOUNDARY",
                f"NCOLD, 11, 11, {cold_temperature_c:.6f}",
                f"NHOT, 11, 11, {hot_temperature_c:.6f}",
                "*NODE FILE",
                "NT",
                "*END STEP",
            ]
        )
        inp_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _parse_frd_sections(self, frd_path: Path) -> dict[str, dict[int, dict[str, float]]]:
        if not frd_path.exists():
            raise FileNotFoundError(f"Expected CalculiX FRD output at '{frd_path}'.")

        sections: dict[str, dict[int, dict[str, float]]] = {}
        current_section = ""
        components: list[str] = []
        current_node: int | None = None
        current_values: list[float] = []

        def finalize_node() -> None:
            nonlocal current_node, current_values
            if current_section and current_node is not None and components:
                mapping = {
                    components[index]: current_values[index]
                    for index in range(min(len(components), len(current_values)))
                }
                sections.setdefault(current_section, {})[current_node] = mapping
            current_node = None
            current_values = []

        with frd_path.open("r", encoding="utf-8", errors="ignore") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if not line:
                    continue
                upper = line.upper()

                if upper.startswith("-4"):
                    finalize_node()
                    components = []
                    if "DISP" in upper:
                        current_section = "displacement"
                    elif "STRESS" in upper:
                        current_section = "stress"
                    elif "NDTEMP" in upper or upper.endswith(" TEMP") or " TEMP " in upper:
                        current_section = "temperature"
                    else:
                        current_section = ""
                    continue

                if not current_section:
                    continue

                if upper.startswith("-5"):
                    tokens = line.split()
                    if len(tokens) >= 2:
                        components.append(tokens[1].upper())
                    continue

                if upper.startswith("-1"):
                    finalize_node()
                    current_node, current_values = self._parse_frd_node_line(line)
                    continue

                if upper.startswith("-2"):
                    current_values.extend(self._parse_frd_value_line(line))
                    continue

                if upper.startswith("-3"):
                    finalize_node()
                    continue

        finalize_node()
        return sections

    @staticmethod
    def _is_number(token: str) -> bool:
        try:
            float(token)
            return True
        except ValueError:
            return False

    def _parse_frd_node_line(self, line: str) -> tuple[int | None, list[float]]:
        payload = line[3:]
        matches = list(self._FRD_FLOAT_PATTERN.finditer(payload))
        if not matches:
            tokens = line.split()
            if len(tokens) >= 2 and tokens[1].lstrip("+-").isdigit():
                return int(tokens[1]), [float(token) for token in tokens[2:] if self._is_number(token)]
            return None, []

        node_token = payload[:matches[0].start()].strip()
        if not node_token or not node_token.lstrip("+-").isdigit():
            return None, []

        values = [float(match.group(0).replace("D", "E")) for match in matches]
        return int(node_token), values

    def _parse_frd_value_line(self, line: str) -> list[float]:
        payload = line[3:]
        matches = list(self._FRD_FLOAT_PATTERN.finditer(payload))
        if matches:
            return [float(match.group(0).replace("D", "E")) for match in matches]
        return [float(token) for token in line.split()[1:] if self._is_number(token)]

    def _build_displacement_map(self, records: dict[int, dict[str, float]]) -> dict[int, float]:
        result: dict[int, float] = {}
        for node_id, values in records.items():
            dx = values.get("D1", values.get("U1", 0.0))
            dy = values.get("D2", values.get("U2", 0.0))
            dz = values.get("D3", values.get("U3", 0.0))
            result[node_id] = math.sqrt(dx * dx + dy * dy + dz * dz)
        return result

    def _build_temperature_map(self, records: dict[int, dict[str, float]]) -> dict[int, float]:
        result: dict[int, float] = {}
        for node_id, values in records.items():
            if "NT" in values:
                result[node_id] = values["NT"]
            elif values:
                result[node_id] = next(iter(values.values()))
        return result

    def _build_stress_map(self, records: dict[int, dict[str, float]]) -> dict[int, float]:
        result: dict[int, float] = {}
        for node_id, values in records.items():
            sxx = values.get("SXX", values.get("S11", 0.0))
            syy = values.get("SYY", values.get("S22", 0.0))
            szz = values.get("SZZ", values.get("S33", 0.0))
            sxy = values.get("SXY", values.get("S12", 0.0))
            syz = values.get("SYZ", values.get("S23", 0.0))
            szx = values.get("SZX", values.get("S13", values.get("SXZ", 0.0)))
            von_mises = math.sqrt(
                0.5
                * (
                    (sxx - syy) ** 2
                    + (syy - szz) ** 2
                    + (szz - sxx) ** 2
                    + 6.0 * (sxy * sxy + syz * syz + szx * szx)
                )
            )
            result[node_id] = von_mises
        return result

    def _write_scalar_field(
        self,
        path: Path,
        field_type: str,
        unit: str,
        nodes: dict[int, tuple[float, float, float]],
        values: dict[int, float],
    ) -> Path:
        non_empty = [value for value in values.values()]
        minimum = min(non_empty) if non_empty else 0.0
        maximum = max(non_empty) if non_empty else 0.0
        scale = maximum - minimum
        samples = []
        for node_id, value in values.items():
            coords = nodes.get(node_id)
            if coords is None:
                continue
            normalized = 0.0 if scale <= 1e-9 else (value - minimum) / scale
            samples.append(
                {
                    "node_id": node_id,
                    "position": {"x": coords[0], "y": coords[1], "z": coords[2]},
                    "value": value,
                    "normalized": normalized,
                }
            )

        payload = {
            "name": field_type,
            "field_type": field_type,
            "unit": unit,
            "min_value": minimum,
            "max_value": maximum,
            "samples": samples,
        }
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return path

    @staticmethod
    def _wrap_ids(ids: list[int], line_limit: int = 16) -> str:
        lines = []
        for index in range(0, len(ids), line_limit):
            chunk = ids[index:index + line_limit]
            lines.append(", ".join(str(item) for item in chunk))
        return "\n".join(lines)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Run a CalculiX structural or thermal solve on a Gmsh mesh.")
    parser.add_argument("mesh_path")
    parser.add_argument("--job-name", default="phase3_case")
    parser.add_argument("--analysis", choices=("structural", "thermal"), default="structural")
    parser.add_argument("--material", default="pla")
    args = parser.parse_args()

    bridge = CalculiXBridge()
    if args.analysis == "thermal":
        result = bridge.solve_thermal(args.mesh_path, job_name=args.job_name, material_key=args.material)
    else:
        result = bridge.solve_structural(args.mesh_path, job_name=args.job_name, material_key=args.material)
    print(json.dumps(result.to_dict(), indent=2))


if __name__ == "__main__":
    main()
