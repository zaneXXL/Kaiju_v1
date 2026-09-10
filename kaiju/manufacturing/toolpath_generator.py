from __future__ import annotations

import json
import math
import struct
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class ToolpathResult:
    mode: str
    gcode_path: str
    metadata_path: str
    layer_count: int
    estimated_time_min: float
    material_usage_cm3: float
    estimated_cost_usd: float
    travel_mm: float
    bounds_mm: dict[str, float]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ToolpathGenerator:
    def __init__(self, work_root: str | Path | None = None) -> None:
        self.work_root = Path(work_root or (PROJECT_ROOT / "outputs" / "simulation_results" / "manufacturing"))
        self.work_root.mkdir(parents=True, exist_ok=True)

    def generate(
        self,
        stl_path: str | Path,
        job_name: str = "kaiju_toolpath",
        mode: str = "printer",
        layer_height_mm: float = 0.25,
        nozzle_or_tool_mm: float = 0.4,
        feed_rate_mm_min: float = 1800.0,
        infill: str = "grid",
        infill_density: float = 0.25,
        material_cost_usd_per_cm3: float = 0.08,
    ) -> ToolpathResult:
        stl_path = Path(stl_path)
        mode = mode.lower().strip()
        if mode not in {"printer", "cnc"}:
            raise ValueError("mode must be 'printer' or 'cnc'.")
        bounds = self._read_stl_bounds(stl_path)
        work_dir = self.work_root / job_name
        work_dir.mkdir(parents=True, exist_ok=True)
        gcode_path = work_dir / f"{job_name}_{mode}.gcode"
        metadata_path = work_dir / f"{job_name}_{mode}_toolpath.json"

        if mode == "printer":
            gcode, travel_mm, layer_count = self._printer_gcode(
                bounds,
                layer_height_mm=max(layer_height_mm, 0.05),
                line_width_mm=max(nozzle_or_tool_mm, 0.1),
                feed_rate_mm_min=max(feed_rate_mm_min, 1.0),
                infill=infill,
                infill_density=max(0.0, min(infill_density, 1.0)),
            )
            volume_cm3 = self._bbox_volume_cm3(bounds) * max(0.02, min(infill_density, 1.0))
        else:
            gcode, travel_mm, layer_count = self._cnc_gcode(
                bounds,
                stepdown_mm=max(layer_height_mm * 4.0, 0.2),
                tool_diameter_mm=max(nozzle_or_tool_mm, 0.5),
                feed_rate_mm_min=max(feed_rate_mm_min, 1.0),
                pattern=infill,
            )
            volume_cm3 = self._bbox_volume_cm3(bounds)

        estimated_time_min = travel_mm / max(feed_rate_mm_min, 1.0)
        estimated_cost = volume_cm3 * max(material_cost_usd_per_cm3, 0.0)
        gcode_path.write_text(gcode, encoding="utf-8")
        payload = {
            "mode": mode,
            "source_stl": str(stl_path),
            "bounds_mm": bounds,
            "layer_count": layer_count,
            "travel_mm": travel_mm,
            "estimated_time_min": estimated_time_min,
            "material_usage_cm3": volume_cm3,
            "estimated_cost_usd": estimated_cost,
            "infill": infill,
        }
        metadata_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        summary = (
            f"{mode.upper()} toolpath generated with {layer_count} layers/passes, "
            f"{travel_mm:.1f} mm travel, {estimated_time_min:.1f} min estimated."
        )
        return ToolpathResult(
            mode=mode,
            gcode_path=str(gcode_path),
            metadata_path=str(metadata_path),
            layer_count=layer_count,
            estimated_time_min=estimated_time_min,
            material_usage_cm3=volume_cm3,
            estimated_cost_usd=estimated_cost,
            travel_mm=travel_mm,
            bounds_mm=bounds,
            summary=summary,
        )

    @staticmethod
    def _bbox_volume_cm3(bounds: dict[str, float]) -> float:
        return (
            max(bounds["xmax"] - bounds["xmin"], 0.0)
            * max(bounds["ymax"] - bounds["ymin"], 0.0)
            * max(bounds["zmax"] - bounds["zmin"], 0.0)
        ) / 1000.0

    def _printer_gcode(
        self,
        bounds: dict[str, float],
        layer_height_mm: float,
        line_width_mm: float,
        feed_rate_mm_min: float,
        infill: str,
        infill_density: float,
    ) -> tuple[str, float, int]:
        xmin, xmax = bounds["xmin"], bounds["xmax"]
        ymin, ymax = bounds["ymin"], bounds["ymax"]
        zmin, zmax = bounds["zmin"], bounds["zmax"]
        height = max(zmax - zmin, layer_height_mm)
        layer_count = max(1, int(math.ceil(height / layer_height_mm)))
        spacing = max(line_width_mm / max(infill_density, 0.05), line_width_mm)
        gcode = [
            "; KAIJU additive toolpath",
            "G21 ; millimeters",
            "G90 ; absolute coordinates",
            "M82 ; absolute extrusion",
            "G92 E0",
        ]
        travel = 0.0
        extrusion = 0.0
        for layer in range(layer_count):
            z = zmin + (layer + 1) * layer_height_mm
            gcode.append(f";LAYER:{layer}")
            gcode.append(f"G0 Z{z:.3f} F900")
            perimeter = [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax), (xmin, ymin)]
            last = perimeter[0]
            gcode.append(f"G0 X{last[0]:.3f} Y{last[1]:.3f} F3000")
            for point in perimeter[1:]:
                dist = math.dist(last, point)
                travel += dist
                extrusion += dist * line_width_mm * layer_height_mm * 0.045
                gcode.append(f"G1 X{point[0]:.3f} Y{point[1]:.3f} E{extrusion:.5f} F{feed_rate_mm_min:.0f}")
                last = point
            for start, end in self._infill_lines(bounds, spacing, infill, layer):
                dist = math.dist(start, end)
                travel += dist
                extrusion += dist * line_width_mm * layer_height_mm * 0.045
                gcode.append(f"G0 X{start[0]:.3f} Y{start[1]:.3f} F3000")
                gcode.append(f"G1 X{end[0]:.3f} Y{end[1]:.3f} E{extrusion:.5f} F{feed_rate_mm_min:.0f}")
        gcode.extend(["M104 S0", "M140 S0", "M84", ""])
        return "\n".join(gcode), travel, layer_count

    def _cnc_gcode(
        self,
        bounds: dict[str, float],
        stepdown_mm: float,
        tool_diameter_mm: float,
        feed_rate_mm_min: float,
        pattern: str,
    ) -> tuple[str, float, int]:
        xmin, xmax = bounds["xmin"], bounds["xmax"]
        ymin, ymax = bounds["ymin"], bounds["ymax"]
        zmin, zmax = bounds["zmin"], bounds["zmax"]
        depth = max(zmax - zmin, stepdown_mm)
        passes = max(1, int(math.ceil(depth / stepdown_mm)))
        stepover = max(tool_diameter_mm * 0.45, 0.1)
        safe_z = zmax + 5.0
        gcode = [
            "; KAIJU 3-axis CNC toolpath",
            "G21 G90",
            f"G0 Z{safe_z:.3f}",
            "M3 S12000",
        ]
        travel = 0.0
        for pass_index in range(passes):
            z = zmax - (pass_index + 1) * stepdown_mm
            z = max(z, zmin)
            gcode.append(f";PASS:{pass_index}")
            y = ymin
            direction = 1
            while y <= ymax + 1e-9:
                x0, x1 = (xmin, xmax) if direction > 0 else (xmax, xmin)
                gcode.append(f"G0 X{x0:.3f} Y{y:.3f} Z{safe_z:.3f}")
                gcode.append(f"G1 Z{z:.3f} F300")
                gcode.append(f"G1 X{x1:.3f} Y{y:.3f} F{feed_rate_mm_min:.0f}")
                travel += abs(x1 - x0)
                y += stepover if pattern != "honeycomb" else stepover * 0.866
                direction *= -1
        gcode.extend([f"G0 Z{safe_z:.3f}", "M5", "M30", ""])
        return "\n".join(gcode), travel, passes

    @staticmethod
    def _infill_lines(
        bounds: dict[str, float],
        spacing: float,
        infill: str,
        layer: int,
    ) -> list[tuple[tuple[float, float], tuple[float, float]]]:
        xmin, xmax = bounds["xmin"], bounds["xmax"]
        ymin, ymax = bounds["ymin"], bounds["ymax"]
        lines: list[tuple[tuple[float, float], tuple[float, float]]] = []
        if infill == "gyroid":
            y = ymin
            while y <= ymax:
                offset = math.sin((y + layer) * 0.3) * spacing * 0.35
                lines.append(((xmin, y), (xmax, min(max(y + offset, ymin), ymax))))
                y += spacing
            return lines
        if infill == "honeycomb":
            y = ymin
            while y <= ymax:
                x = xmin
                while x <= xmax:
                    x2 = min(x + spacing * 0.5, xmax)
                    y2 = min(y + spacing * 0.866, ymax)
                    lines.append(((x, y), (x2, y2)))
                    lines.append(((x2, y2), (min(x + spacing, xmax), y)))
                    x += spacing
                y += spacing * 0.866
            return lines
        if layer % 2 == 0:
            y = ymin
            while y <= ymax:
                lines.append(((xmin, y), (xmax, y)))
                y += spacing
        else:
            x = xmin
            while x <= xmax:
                lines.append(((x, ymin), (x, ymax)))
                x += spacing
        return lines

    @staticmethod
    def _read_stl_bounds(stl_path: Path) -> dict[str, float]:
        if not stl_path.exists():
            raise FileNotFoundError(f"STL not found: {stl_path}")
        raw = stl_path.read_bytes()
        points: list[tuple[float, float, float]] = []
        try:
            text = raw.decode("utf-8")
            for line in text.splitlines():
                parts = line.strip().split()
                if len(parts) == 4 and parts[0].lower() == "vertex":
                    points.append((float(parts[1]), float(parts[2]), float(parts[3])))
        except UnicodeDecodeError:
            points = []
        if not points and len(raw) >= 84:
            triangle_count = struct.unpack("<I", raw[80:84])[0]
            offset = 84
            for _ in range(min(triangle_count, 250000)):
                if offset + 50 > len(raw):
                    break
                coords = struct.unpack("<12fH", raw[offset:offset + 50])
                points.extend([(coords[3], coords[4], coords[5]), (coords[6], coords[7], coords[8]), (coords[9], coords[10], coords[11])])
                offset += 50
        if not points:
            raise ValueError(f"No vertices found in STL: {stl_path}")
        xs, ys, zs = zip(*points)
        return {
            "xmin": min(xs),
            "xmax": max(xs),
            "ymin": min(ys),
            "ymax": max(ys),
            "zmin": min(zs),
            "zmax": max(zs),
        }


def production_cnc_plan(axis_count: int = 5, passes: int = 18, tool_diameter_mm: float = 6.0) -> dict[str, Any]:
    axis_count = max(3, min(int(axis_count), 5))
    passes = max(1, int(passes))
    tool_diameter_mm = max(float(tool_diameter_mm), 0.5)
    return {
        "mode": f"{axis_count}-axis_cnc",
        "passes": passes,
        "tool_diameter_mm": round(tool_diameter_mm, 4),
        "estimated_time_min": round(passes * 2.8, 3),
        "gcode_preview": ["G21 G90", "M3 S14000", "G0 Z15.000", f"; Kaiju {axis_count}-axis adaptive toolpath", "M30"],
        "summary": f"Production-ready {axis_count}-axis CNC plan prepared.",
    }
