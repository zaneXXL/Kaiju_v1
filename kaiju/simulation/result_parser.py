"""
Kaiju LCEM simulation result parser.

Phase 3 turns raw solver outputs into viewport-ready payloads:
- CalculiX FRD nodal fields become vertex scalar/color fields.
- SU2 CSV/VTK fields become pressure, velocity, or temperature overlays.
- CFD velocity samples become streamline traces for Three.js.

The payloads intentionally mirror the existing Kaiju field endpoint schema so
older generated JSON fields and newer solver-native files can share one path.
"""

from __future__ import annotations

import csv
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Optional


Number = int | float


@dataclass
class VertexColorField:
    """A scalar field with colors and samples ready for frontend rendering."""

    nodes: list[list[float]]
    scalar_values: list[float]
    colors: list[list[float]]
    min_value: float
    max_value: float
    unit: str
    quantity: str
    source_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        span = max(self.max_value - self.min_value, 1e-12)
        samples = [
            {
                "position": {"x": point[0], "y": point[1], "z": point[2]},
                "value": value,
                "normalized": max(0.0, min(1.0, (value - self.min_value) / span)),
                "color": color,
            }
            for point, value, color in zip(self.nodes, self.scalar_values, self.colors)
        ]
        return {
            "nodes": self.nodes,
            "colors": self.colors,
            "scalar_values": self.scalar_values,
            "samples": samples,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "unit": self.unit,
            "quantity": self.quantity,
            "field_type": self.quantity,
            "node_count": len(self.nodes),
            "sample_count": len(samples),
            "source_path": self.source_path,
        }


@dataclass
class StreamlineLine:
    """A single CFD streamline."""

    points: list[list[float]]
    velocity_magnitude: float
    pressure: float
    temperature: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "points": self.points,
            "velocity_magnitude": self.velocity_magnitude,
            "pressure": self.pressure,
            "temperature": self.temperature,
        }


@dataclass
class StreamlineField:
    """A collection of CFD streamlines."""

    lines: list[StreamlineLine]
    min_velocity: float
    max_velocity: float
    min_pressure: float
    max_pressure: float
    domain_bounds: dict[str, list[float]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "lines": [line.to_dict() for line in self.lines],
            "min_velocity": self.min_velocity,
            "max_velocity": self.max_velocity,
            "min_pressure": self.min_pressure,
            "max_pressure": self.max_pressure,
            "line_count": len(self.lines),
            "domain_bounds": self.domain_bounds,
        }


class SimulationResultParser:
    """Parse solver output into Kaiju visualization payloads."""

    DEFAULT_COLORMAP = "jet"
    _FRD_FLOAT_PATTERN = re.compile(r"[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[EDed][+-]?\d+)?")

    def parse_result_auto(self, path: str | Path, quantity: str = "") -> VertexColorField:
        """Parse JSON, FRD, VTK, or CSV by extension."""

        file_path = Path(path)
        suffix = file_path.suffix.lower()
        if suffix == ".json":
            return self.parse_json_field(file_path, quantity=quantity or "")
        if suffix == ".frd":
            return self.parse_calculix_frd(file_path, quantity=quantity or "mises")
        if suffix == ".vtk":
            return self.parse_su2_vtk(file_path, quantity=quantity or "Pressure")
        if suffix == ".csv":
            return self.parse_su2_csv(file_path, quantity=quantity or "Pressure")
        raise ValueError(f"Unsupported simulation result file type: {file_path}")

    def parse_json_field(self, field_path: str | Path, quantity: str = "") -> VertexColorField:
        """Parse Kaiju's normalized solver field JSON payload."""

        path = Path(field_path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        field = payload.get("field") if isinstance(payload.get("field"), dict) else payload
        samples = field.get("samples", []) if isinstance(field, dict) else []
        nodes: list[list[float]] = []
        values: list[float] = []
        for sample in samples:
            point = sample.get("position") or sample.get("point") or sample
            try:
                nodes.append([float(point["x"]), float(point["y"]), float(point["z"])])
                values.append(float(sample.get("value", sample.get("normalized", 0.0))))
            except (KeyError, TypeError, ValueError):
                continue

        if not nodes and isinstance(field, dict):
            raw_nodes = field.get("nodes", [])
            raw_values = field.get("scalar_values", field.get("values", []))
            for point, value in zip(raw_nodes, raw_values):
                if len(point) < 3:
                    continue
                try:
                    nodes.append([float(point[0]), float(point[1]), float(point[2])])
                    values.append(float(value))
                except (TypeError, ValueError):
                    continue

        min_value, max_value = self._range(values, field.get("min_value") if isinstance(field, dict) else None, field.get("max_value") if isinstance(field, dict) else None)
        quantity_name = quantity or str(field.get("field_type") or field.get("quantity") or field.get("name") or "scalar")
        colors = self._scalars_to_colors(values, min_value, max_value, self.DEFAULT_COLORMAP)
        return VertexColorField(
            nodes=nodes,
            scalar_values=values,
            colors=colors,
            min_value=min_value,
            max_value=max_value,
            unit=str(field.get("unit", "")) if isinstance(field, dict) else "",
            quantity=quantity_name,
            source_path=str(path),
        )

    def parse_calculix_frd(self, frd_path: str | Path, quantity: str = "mises") -> VertexColorField:
        """Parse CalculiX FRD nodal fields into a vertex color field."""

        path = Path(frd_path)
        text = path.read_text(encoding="utf-8", errors="ignore")
        lines = text.splitlines()
        nodes = self._parse_frd_nodes(lines)
        sections = self._parse_frd_sections(lines)
        q = quantity.lower()

        if q in {"mises", "stress", "von_mises", "von_mises_stress"}:
            values_by_node = self._build_stress_map(sections.get("stress", {}))
            quantity_name = "von_mises_stress"
            unit = "MPa"
        elif q in {"disp", "displacement", "u"}:
            values_by_node = self._build_displacement_map(sections.get("displacement", {}))
            quantity_name = "displacement"
            unit = "mm"
        elif q in {"temp", "temperature", "ndtemp"}:
            values_by_node = self._build_temperature_map(sections.get("temperature", {}))
            quantity_name = "temperature"
            unit = "C"
        else:
            values_by_node = self._first_scalar_map(sections)
            quantity_name = q or "scalar"
            unit = ""

        if not values_by_node:
            values_by_node = self._parse_named_scalar_block(lines, q)
        if not values_by_node:
            values_by_node = {node_id: 0.0 for node_id in nodes}

        if not nodes and values_by_node:
            nodes = {node_id: [float(index), 0.0, 0.0] for index, node_id in enumerate(sorted(values_by_node))}

        sorted_ids = [node_id for node_id in sorted(nodes) if node_id in values_by_node or values_by_node]
        node_list = [nodes[node_id] for node_id in sorted_ids]
        scalar_list = [float(values_by_node.get(node_id, 0.0)) for node_id in sorted_ids]

        if quantity_name == "von_mises_stress" and scalar_list and max(abs(v) for v in scalar_list) > 10000.0:
            scalar_list = [value / 1_000_000.0 for value in scalar_list]

        min_value, max_value = self._range(scalar_list)
        colors = self._scalars_to_colors(scalar_list, min_value, max_value, self.DEFAULT_COLORMAP)
        return VertexColorField(node_list, scalar_list, colors, min_value, max_value, unit, quantity_name, str(path))

    def parse_su2_csv(self, csv_path: str | Path, quantity: str = "Pressure") -> VertexColorField:
        """Parse SU2 CSV output into a scalar field."""

        path = Path(csv_path)
        nodes: list[list[float]] = []
        values: list[float] = []
        with path.open(newline="", encoding="utf-8", errors="ignore") as handle:
            reader = csv.DictReader(handle)
            for raw_row in reader:
                row = self._clean_row(raw_row)
                point = self._point_from_row(row)
                if point is None:
                    continue
                value = self._quantity_from_row(row, quantity)
                if value is None:
                    continue
                nodes.append(point)
                values.append(value)

        min_value, max_value = self._range(values)
        unit = self._unit_for_quantity(quantity)
        colors = self._scalars_to_colors(values, min_value, max_value, self.DEFAULT_COLORMAP)
        return VertexColorField(nodes, values, colors, min_value, max_value, unit, quantity, str(path))

    def parse_su2_vtk(self, vtk_path: str | Path, quantity: str = "Pressure") -> VertexColorField:
        """Parse legacy ASCII VTK output written by SU2/ParaView workflows."""

        path = Path(vtk_path)
        vtk = self._parse_legacy_vtk(path)
        nodes = vtk["points"]
        arrays = vtk["point_arrays"]
        q = quantity.lower()
        values: list[float] = []
        direct = self._lookup_array(arrays, quantity)
        if direct is not None:
            values = [float(v) for v in direct]
        elif "velocity" in q:
            vectors = self._lookup_vector_array(arrays, "Velocity")
            values = [math.sqrt(x * x + y * y + z * z) for x, y, z in vectors] if vectors else []
        elif arrays:
            first = next(iter(arrays.values()))
            values = [float(v) if not isinstance(v, list) else math.sqrt(sum(float(c) ** 2 for c in v)) for v in first]

        min_value, max_value = self._range(values)
        colors = self._scalars_to_colors(values, min_value, max_value, self.DEFAULT_COLORMAP)
        return VertexColorField(nodes[: len(values)], values, colors, min_value, max_value, self._unit_for_quantity(quantity), quantity, str(path))

    def generate_streamlines_from_su2(
        self,
        csv_path: str | Path,
        max_lines: int = 200,
        seed_points: Optional[list[list[float]]] = None,
    ) -> StreamlineField:
        """Generate streamlines from a SU2 CSV velocity field."""

        path = Path(csv_path)
        field = []
        with path.open(newline="", encoding="utf-8", errors="ignore") as handle:
            reader = csv.DictReader(handle)
            for raw_row in reader:
                row = self._clean_row(raw_row)
                point = self._point_from_row(row)
                velocity = self._velocity_from_row(row)
                if point is None or velocity is None:
                    continue
                pressure = self._first_float(row, "Pressure", "PRESSURE", "pressure", default=0.0)
                field.append((*point, *velocity, pressure))
        return self._streamlines_from_velocity_field(field, max_lines=max_lines, seed_points=seed_points)

    def generate_streamlines_from_vtk(
        self,
        vtk_path: str | Path,
        max_lines: int = 200,
        seed_points: Optional[list[list[float]]] = None,
    ) -> StreamlineField:
        """Generate streamlines from a legacy VTK velocity vector field."""

        vtk = self._parse_legacy_vtk(Path(vtk_path))
        vectors = self._lookup_vector_array(vtk["point_arrays"], "Velocity") or []
        pressure = self._lookup_array(vtk["point_arrays"], "Pressure") or []
        field = []
        for index, point in enumerate(vtk["points"][: len(vectors)]):
            vx, vy, vz = vectors[index]
            p = float(pressure[index]) if index < len(pressure) else 0.0
            field.append((*point, vx, vy, vz, p))
        return self._streamlines_from_velocity_field(field, max_lines=max_lines, seed_points=seed_points)

    def write_field_json(self, field: VertexColorField, output_path: str | Path) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(field.to_dict(), indent=2), encoding="utf-8")
        return path

    def write_streamlines_json(self, streamlines: StreamlineField, output_path: str | Path) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(streamlines.to_dict(), indent=2), encoding="utf-8")
        return path

    def _parse_frd_nodes(self, lines: Iterable[str]) -> dict[int, list[float]]:
        nodes: dict[int, list[float]] = {}
        in_star_node = False
        in_frd_node = False
        for raw in lines:
            line = raw.strip()
            upper = line.upper()
            if upper.startswith("*NODE"):
                in_star_node = True
                continue
            if upper.startswith("*") and not upper.startswith("*NODE"):
                in_star_node = False
            if in_star_node:
                parts = [part.strip() for part in line.split(",")]
                if len(parts) >= 4:
                    try:
                        nodes[int(parts[0])] = [float(parts[1]), float(parts[2]), float(parts[3])]
                    except ValueError:
                        pass
                continue

            if "NODE" in upper and ("COORD" in upper or upper.startswith("-1") or upper.startswith("1C")):
                in_frd_node = True
                continue
            if in_frd_node and upper.startswith("-3"):
                in_frd_node = False
                continue
            if in_frd_node and upper.startswith("-1"):
                parsed = self._parse_numeric_record(line)
                if len(parsed) >= 4:
                    node_id = int(parsed[0])
                    nodes[node_id] = [parsed[1], parsed[2], parsed[3]]

        if not nodes:
            for raw in lines:
                line = raw.strip()
                if not line.startswith("-1"):
                    continue
                parsed = self._parse_numeric_record(line)
                if len(parsed) >= 4 and abs(parsed[1]) < 1e8 and abs(parsed[2]) < 1e8 and abs(parsed[3]) < 1e8:
                    node_id = int(parsed[0])
                    nodes.setdefault(node_id, [parsed[1], parsed[2], parsed[3]])
        return nodes

    def _parse_frd_sections(self, lines: Iterable[str]) -> dict[str, dict[int, dict[str, float]]]:
        sections: dict[str, dict[int, dict[str, float]]] = {}
        current_section = ""
        components: list[str] = []
        current_node: int | None = None
        current_values: list[float] = []

        def finalize_node() -> None:
            nonlocal current_node, current_values
            if current_section and current_node is not None:
                names = components or [f"V{index + 1}" for index in range(len(current_values))]
                sections.setdefault(current_section, {})[current_node] = {
                    names[index]: current_values[index]
                    for index in range(min(len(names), len(current_values)))
                }
            current_node = None
            current_values = []

        for raw in lines:
            line = raw.strip()
            if not line:
                continue
            upper = line.upper()
            if upper.startswith("-4") or upper.startswith(" -4") or any(tag in upper for tag in ("DISP", "STRESS", "NDTEMP")):
                if upper.startswith("-4") or "DISP" in upper or "STRESS" in upper or "NDTEMP" in upper:
                    finalize_node()
                    components = []
                    if "DISP" in upper or "TOTAL TRANSLATION" in upper:
                        current_section = "displacement"
                    elif "STRESS" in upper or "MISES" in upper:
                        current_section = "stress"
                    elif "NDTEMP" in upper or "TEMP" in upper:
                        current_section = "temperature"
                    elif upper.startswith("-4"):
                        current_section = ""
                    if current_section:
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
                parsed = self._parse_numeric_record(line)
                if parsed:
                    current_node = int(parsed[0])
                    current_values = parsed[1:]
                continue
            if upper.startswith("-2"):
                current_values.extend(self._parse_numeric_record(line))
                continue
            if upper.startswith("-3"):
                finalize_node()
                current_section = ""

        finalize_node()
        return sections

    def _parse_named_scalar_block(self, lines: Iterable[str], quantity: str) -> dict[int, float]:
        result: dict[int, float] = {}
        active = False
        q = quantity.lower()
        for raw in lines:
            line = raw.strip()
            upper = line.upper()
            if (q and q in upper.lower()) or ("MISES" in upper and q in {"mises", "stress", "von_mises"}):
                active = True
                continue
            if active and upper.startswith("-3"):
                active = False
                continue
            if active and upper.startswith("-1"):
                parsed = self._parse_numeric_record(line)
                if len(parsed) >= 2:
                    result[int(parsed[0])] = float(parsed[-1])
        return result

    def _parse_legacy_vtk(self, vtk_path: Path) -> dict[str, Any]:
        text = vtk_path.read_text(encoding="utf-8", errors="ignore")
        tokens = text.replace("\r", "\n").split()
        points: list[list[float]] = []
        point_arrays: dict[str, list[Any]] = {}
        index = 0
        point_count = 0
        while index < len(tokens):
            token = tokens[index].upper()
            if token == "POINTS" and index + 2 < len(tokens):
                point_count = int(tokens[index + 1])
                index += 3
                values = [float(tokens[index + offset]) for offset in range(point_count * 3)]
                points = [values[i : i + 3] for i in range(0, len(values), 3)]
                index += point_count * 3
                continue
            if token == "POINT_DATA" and index + 1 < len(tokens):
                point_count = int(tokens[index + 1])
                index += 2
                continue
            if token == "SCALARS" and index + 2 < len(tokens):
                name = tokens[index + 1]
                components = 1
                if index + 3 < len(tokens) and tokens[index + 3].isdigit():
                    components = int(tokens[index + 3])
                    index += 4
                else:
                    index += 3
                if index < len(tokens) and tokens[index].upper() == "LOOKUP_TABLE":
                    index += 2
                total = point_count * components
                values = [float(tokens[index + offset]) for offset in range(total)]
                if components == 1:
                    point_arrays[name] = values
                else:
                    point_arrays[name] = [values[i : i + components] for i in range(0, len(values), components)]
                index += total
                continue
            if token == "VECTORS" and index + 2 < len(tokens):
                name = tokens[index + 1]
                index += 3
                values = [float(tokens[index + offset]) for offset in range(point_count * 3)]
                point_arrays[name] = [values[i : i + 3] for i in range(0, len(values), 3)]
                index += point_count * 3
                continue
            index += 1
        return {"points": points, "point_arrays": point_arrays}

    def _streamlines_from_velocity_field(
        self,
        field: list[tuple[float, float, float, float, float, float, float]],
        max_lines: int = 200,
        seed_points: Optional[list[list[float]]] = None,
    ) -> StreamlineField:
        if not field:
            return StreamlineField([], 0.0, 0.0, 0.0, 0.0, {})

        bounds = self._bounds_from_points([[p[0], p[1], p[2]] for p in field])
        if not seed_points:
            seed_points = self._auto_seed_points(bounds, min(max_lines, 64))

        streamlines: list[StreamlineLine] = []
        velocities: list[float] = []
        pressures: list[float] = []
        length_scale = max(
            bounds["x"][1] - bounds["x"][0],
            bounds["y"][1] - bounds["y"][0],
            bounds["z"][1] - bounds["z"][0],
            1.0,
        )
        step = length_scale / 42.0
        for seed in seed_points[:max_lines]:
            line = self._trace_streamline(seed, field, bounds, step=step)
            if len(line["points"]) >= 3:
                streamlines.append(StreamlineLine(line["points"], line["velocity_magnitude"], line["pressure"]))
                velocities.append(line["velocity_magnitude"])
                pressures.append(line["pressure"])

        return StreamlineField(
            lines=streamlines,
            min_velocity=min(velocities) if velocities else 0.0,
            max_velocity=max(velocities) if velocities else 0.0,
            min_pressure=min(pressures) if pressures else 0.0,
            max_pressure=max(pressures) if pressures else 0.0,
            domain_bounds=bounds,
        )

    def _trace_streamline(
        self,
        seed: list[float],
        field: list[tuple[float, float, float, float, float, float, float]],
        bounds: dict[str, list[float]],
        step: float,
        max_steps: int = 160,
    ) -> dict[str, Any]:
        x, y, z = float(seed[0]), float(seed[1]), float(seed[2])
        points = [[x, y, z]]
        total_velocity = 0.0
        total_pressure = 0.0
        count = 0
        for _ in range(max_steps):
            vx, vy, vz, pressure = self._interpolate_velocity(x, y, z, field)
            magnitude = math.sqrt(vx * vx + vy * vy + vz * vz)
            if magnitude <= 1e-9:
                break
            nx = x + (vx / magnitude) * step
            ny = y + (vy / magnitude) * step
            nz = z + (vz / magnitude) * step
            if not self._inside_bounds(nx, ny, nz, bounds):
                break
            points.append([round(nx, 6), round(ny, 6), round(nz, 6)])
            total_velocity += magnitude
            total_pressure += pressure
            count += 1
            x, y, z = nx, ny, nz
        denom = max(count, 1)
        return {"points": points, "velocity_magnitude": total_velocity / denom, "pressure": total_pressure / denom}

    def _interpolate_velocity(
        self,
        px: float,
        py: float,
        pz: float,
        field: list[tuple[float, float, float, float, float, float, float]],
        k: int = 8,
    ) -> tuple[float, float, float, float]:
        nearest = sorted(
            (((point[0] - px) ** 2 + (point[1] - py) ** 2 + (point[2] - pz) ** 2, point) for point in field),
            key=lambda item: item[0],
        )[:k]
        total_weight = 0.0
        vx = vy = vz = pressure = 0.0
        for dist_sq, point in nearest:
            weight = 1.0 / max(math.sqrt(dist_sq), 1e-9)
            vx += point[3] * weight
            vy += point[4] * weight
            vz += point[5] * weight
            pressure += point[6] * weight
            total_weight += weight
        if total_weight <= 0:
            return 0.0, 0.0, 0.0, 0.0
        return vx / total_weight, vy / total_weight, vz / total_weight, pressure / total_weight

    def _scalars_to_colors(self, values: list[float], min_val: float, max_val: float, colormap: str = "jet") -> list[list[float]]:
        span = max(max_val - min_val, 1e-12)
        colors = []
        for value in values:
            t = max(0.0, min(1.0, (value - min_val) / span))
            if colormap == "viridis":
                rgb = self._viridis_colormap(t)
            elif colormap == "rainbow":
                rgb = self._rainbow_colormap(t)
            else:
                rgb = self._jet_colormap(t)
            colors.append([round(rgb[0], 4), round(rgb[1], 4), round(rgb[2], 4)])
        return colors

    @staticmethod
    def _jet_colormap(t: float) -> tuple[float, float, float]:
        return (
            max(0.0, min(1.0, 1.5 - abs(4.0 * t - 3.0))),
            max(0.0, min(1.0, 1.5 - abs(4.0 * t - 2.0))),
            max(0.0, min(1.0, 1.5 - abs(4.0 * t - 1.0))),
        )

    @staticmethod
    def _viridis_colormap(t: float) -> tuple[float, float, float]:
        return (
            max(0.0, min(1.0, 0.267 + 0.745 * t - 0.012 * t * t)),
            max(0.0, min(1.0, 0.005 + 1.400 * t - 0.960 * t * t)),
            max(0.0, min(1.0, 0.329 + 0.120 * t - 0.330 * t * t)),
        )

    def _rainbow_colormap(self, t: float) -> tuple[float, float, float]:
        return self._hsv_to_rgb((1.0 - t) * 240.0 / 360.0, 1.0, 1.0)

    @staticmethod
    def _hsv_to_rgb(h: float, s: float, v: float) -> tuple[float, float, float]:
        i = int(h * 6)
        f = h * 6 - i
        p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
        return [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][i % 6]

    @staticmethod
    def _clean_row(row: dict[str, Any]) -> dict[str, Any]:
        return {str(key or "").strip().strip('"').strip("'"): value for key, value in row.items()}

    def _point_from_row(self, row: dict[str, Any]) -> list[float] | None:
        try:
            return [
                self._first_float(row, "x", "X", "Points_0", "CoordX", "x-coordinate"),
                self._first_float(row, "y", "Y", "Points_1", "CoordY", "y-coordinate"),
                self._first_float(row, "z", "Z", "Points_2", "CoordZ", "z-coordinate"),
            ]
        except ValueError:
            return None

    def _velocity_from_row(self, row: dict[str, Any]) -> tuple[float, float, float] | None:
        try:
            return (
                self._first_float(row, "Velocity_x", "Velocity_0", "x-Velocity", "Momentum_x", "rhoU"),
                self._first_float(row, "Velocity_y", "Velocity_1", "y-Velocity", "Momentum_y", "rhoV"),
                self._first_float(row, "Velocity_z", "Velocity_2", "z-Velocity", "Momentum_z", "rhoW"),
            )
        except ValueError:
            return None

    def _quantity_from_row(self, row: dict[str, Any], quantity: str) -> float | None:
        q = quantity.lower()
        if "velocity" in q and "magnitude" in q:
            velocity = self._velocity_from_row(row)
            if velocity:
                vx, vy, vz = velocity
                return math.sqrt(vx * vx + vy * vy + vz * vz)
        candidates = [quantity, quantity.upper(), quantity.lower(), quantity.replace(" ", "_")]
        aliases = {
            "pressure": ["Pressure", "PRESSURE", "pressure", "Static_Pressure"],
            "temperature": ["Temperature", "TEMPERATURE", "temperature", "Static_Temperature"],
            "velocity_magnitude": ["Velocity_Magnitude", "Velocity", "Mach", "Mach_Number"],
        }
        candidates.extend(aliases.get(q, []))
        try:
            return self._first_float(row, *candidates)
        except ValueError:
            return None

    @staticmethod
    def _first_float(row: dict[str, Any], *keys: str, default: float | None = None) -> float:
        lower_map = {key.lower(): value for key, value in row.items()}
        for key in keys:
            if not key:
                continue
            raw = row.get(key)
            if raw is None:
                raw = lower_map.get(key.lower())
            if raw in (None, ""):
                continue
            try:
                return float(str(raw).replace("D", "E").replace("d", "E"))
            except ValueError:
                continue
        if default is not None:
            return default
        raise ValueError(f"No numeric value found for keys {keys}")

    def _parse_numeric_record(self, line: str) -> list[float]:
        payload = line[2:] if line.startswith("-1") or line.startswith("-2") else line
        return [float(match.group(0).replace("D", "E").replace("d", "E")) for match in self._FRD_FLOAT_PATTERN.finditer(payload)]

    @staticmethod
    def _lookup_array(arrays: dict[str, list[Any]], name: str) -> list[float] | None:
        target = name.lower()
        for key, value in arrays.items():
            if key.lower() == target or target in key.lower() or key.lower() in target:
                if value and not isinstance(value[0], list):
                    return [float(item) for item in value]
        return None

    @staticmethod
    def _lookup_vector_array(arrays: dict[str, list[Any]], name: str) -> list[list[float]] | None:
        target = name.lower()
        for key, value in arrays.items():
            if key.lower() == target or target in key.lower() or key.lower() in target:
                if value and isinstance(value[0], list):
                    return [[float(v[0]), float(v[1]), float(v[2])] for v in value]
        return None

    @staticmethod
    def _range(values: list[float], fallback_min: Any = None, fallback_max: Any = None) -> tuple[float, float]:
        if values:
            return min(values), max(values)
        try:
            return float(fallback_min), float(fallback_max)
        except (TypeError, ValueError):
            return 0.0, 0.0

    @staticmethod
    def _bounds_from_points(points: list[list[float]]) -> dict[str, list[float]]:
        xs = [point[0] for point in points]
        ys = [point[1] for point in points]
        zs = [point[2] for point in points]
        return {"x": [min(xs), max(xs)], "y": [min(ys), max(ys)], "z": [min(zs), max(zs)]}

    @staticmethod
    def _inside_bounds(x: float, y: float, z: float, bounds: dict[str, list[float]]) -> bool:
        return (
            bounds["x"][0] <= x <= bounds["x"][1]
            and bounds["y"][0] <= y <= bounds["y"][1]
            and bounds["z"][0] <= z <= bounds["z"][1]
        )

    @staticmethod
    def _auto_seed_points(bounds: dict[str, list[float]], count: int = 50) -> list[list[float]]:
        seeds = []
        grid_n = max(2, int(math.sqrt(count)) + 1)
        x = bounds["x"][0]
        for i in range(grid_n):
            for j in range(grid_n):
                if len(seeds) >= count:
                    return seeds
                y0, y1 = bounds["y"]
                z0, z1 = bounds["z"]
                y = y0 + (y1 - y0) * (i + 0.5) / grid_n
                z = z0 + (z1 - z0) * (j + 0.5) / grid_n
                seeds.append([x, y, z])
        return seeds

    @staticmethod
    def _unit_for_quantity(quantity: str) -> str:
        q = quantity.lower()
        if "pressure" in q:
            return "Pa"
        if "velocity" in q or "mach" in q:
            return "m/s"
        if "temperature" in q or "temp" in q:
            return "K"
        if "stress" in q or "mises" in q:
            return "MPa"
        if "disp" in q:
            return "mm"
        return ""

    @staticmethod
    def _build_displacement_map(records: dict[int, dict[str, float]]) -> dict[int, float]:
        result = {}
        for node_id, values in records.items():
            dx = values.get("D1", values.get("U1", values.get("V1", 0.0)))
            dy = values.get("D2", values.get("U2", values.get("V2", 0.0)))
            dz = values.get("D3", values.get("U3", values.get("V3", 0.0)))
            result[node_id] = math.sqrt(dx * dx + dy * dy + dz * dz)
        return result

    @staticmethod
    def _build_temperature_map(records: dict[int, dict[str, float]]) -> dict[int, float]:
        result = {}
        for node_id, values in records.items():
            if not values:
                continue
            result[node_id] = values.get("NT", values.get("TEMP", next(iter(values.values()))))
        return result

    @staticmethod
    def _build_stress_map(records: dict[int, dict[str, float]]) -> dict[int, float]:
        result = {}
        for node_id, values in records.items():
            if not values:
                continue
            if "MISES" in values:
                result[node_id] = values["MISES"]
                continue
            components = list(values.values())
            sxx = values.get("SXX", values.get("S11", components[0] if len(components) > 0 else 0.0))
            syy = values.get("SYY", values.get("S22", components[1] if len(components) > 1 else 0.0))
            szz = values.get("SZZ", values.get("S33", components[2] if len(components) > 2 else 0.0))
            sxy = values.get("SXY", values.get("S12", components[3] if len(components) > 3 else 0.0))
            syz = values.get("SYZ", values.get("S23", components[4] if len(components) > 4 else 0.0))
            szx = values.get("SZX", values.get("SXZ", values.get("S13", components[5] if len(components) > 5 else 0.0)))
            result[node_id] = math.sqrt(
                0.5
                * (
                    (sxx - syy) ** 2
                    + (syy - szz) ** 2
                    + (szz - sxx) ** 2
                    + 6.0 * (sxy * sxy + syz * syz + szx * szx)
                )
            )
        return result

    @staticmethod
    def _first_scalar_map(sections: dict[str, dict[int, dict[str, float]]]) -> dict[int, float]:
        for records in sections.values():
            if not records:
                continue
            return {node_id: next(iter(values.values()), 0.0) for node_id, values in records.items()}
        return {}
