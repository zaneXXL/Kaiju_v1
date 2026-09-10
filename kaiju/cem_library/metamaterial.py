from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


PHI = (1.0 + math.sqrt(5.0)) * 0.5


@dataclass
class MetamaterialSpec:
    label: str = "penrose_metamaterial"
    pattern: str = "penrose"
    generations: int = 4
    radius_mm: float = 48.0
    beam_radius_mm: float = 0.9
    layer_count: int = 2
    thickness_mm: float = 6.0
    frequency_target_hz: float = 420.0

    @classmethod
    def from_dict(cls, payload: dict[str, Any] | None) -> "MetamaterialSpec":
        payload = dict(payload or {})
        fields = {field: payload.get(field) for field in cls.__dataclass_fields__ if field in payload}
        spec = cls(**fields)
        spec.generations = max(1, min(7, int(spec.generations)))
        spec.radius_mm = float(spec.radius_mm)
        spec.beam_radius_mm = float(spec.beam_radius_mm)
        spec.layer_count = max(1, min(8, int(spec.layer_count)))
        spec.thickness_mm = float(spec.thickness_mm)
        spec.frequency_target_hz = float(spec.frequency_target_hz)
        return spec

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _rotate(point: tuple[float, float], angle: float) -> tuple[float, float]:
    x, y = point
    return (x * math.cos(angle) - y * math.sin(angle), x * math.sin(angle) + y * math.cos(angle))


def penrose_wireframe(spec: MetamaterialSpec) -> dict[str, Any]:
    radial_levels = [spec.radius_mm / (PHI ** i) for i in range(spec.generations + 1)]
    points: list[tuple[float, float]] = [(0.0, 0.0)]
    beams: list[dict[str, Any]] = []
    index_by_key: dict[tuple[int, int], int] = {}

    for level, radius in enumerate(radial_levels):
        count = 5 * (level + 1)
        phase = (level % 2) * math.pi / count
        for i in range(count):
            angle = 2.0 * math.pi * i / count + phase
            point = (radius * math.cos(angle), radius * math.sin(angle))
            index_by_key[(level, i)] = len(points)
            points.append(point)
            beams.append({"a": 0, "b": len(points) - 1, "type": "spoke" if level == 0 else "quasi_spoke"})
            if i > 0:
                beams.append({"a": index_by_key[(level, i - 1)], "b": index_by_key[(level, i)], "type": "ring"})
        if count > 1:
            beams.append({"a": index_by_key[(level, count - 1)], "b": index_by_key[(level, 0)], "type": "ring"})

    for level in range(1, len(radial_levels)):
        prev_count = 5 * level
        count = 5 * (level + 1)
        for i in range(count):
            prev_index = round(i * prev_count / count) % prev_count
            beams.append({"a": index_by_key[(level, i)], "b": index_by_key[(level - 1, prev_index)], "type": "inflation"})

    return {
        "points": [{"x": round(x, 3), "y": round(y, 3)} for x, y in points],
        "beams": beams,
        "tile_count_estimate": max(5, len(beams) - len(points)),
    }


def design_metamaterial(spec: MetamaterialSpec | dict[str, Any] | None = None) -> dict[str, Any]:
    spec = spec if isinstance(spec, MetamaterialSpec) else MetamaterialSpec.from_dict(spec)
    wireframe = penrose_wireframe(spec)
    beam_count = len(wireframe["beams"])
    point_count = len(wireframe["points"])
    aperiodic_factor = min(1.0, math.log(max(beam_count, 2), PHI) / 18.0)
    band_gap_center = spec.frequency_target_hz * (0.82 + 0.36 * aperiodic_factor)
    band_gap_width = band_gap_center * (0.06 + 0.08 * aperiodic_factor)

    commands = [
        {
            "type": "lattice.cell_array",
            "params": {
                "label": f"{spec.label} quasicrystal lattice",
                "cell_array": {
                    "mode": "aperiodic_penrose",
                    "volume_type": "cylinder",
                    "radius_mm": spec.radius_mm,
                    "height_mm": spec.thickness_mm * spec.layer_count,
                    "cell_size_mm": max(spec.radius_mm / (spec.generations * 2.5), 4.0),
                },
                "lattice_type_spec": {"topology": "diamond", "connection_logic": "inflation_wireframe"},
                "beam_thickness": {"mode": "constant", "radius_mm": spec.beam_radius_mm},
                "lattice_type": "diamond",
                "volume_type": "cylinder",
                "radius_mm": spec.radius_mm,
                "height_mm": spec.thickness_mm * spec.layer_count,
                "beam_radius_mm": spec.beam_radius_mm,
                "cell_size_mm": max(spec.radius_mm / (spec.generations * 2.5), 4.0),
            },
        }
    ]

    return {
        "module": "QuasiCrystals",
        "kind": "metamaterial",
        "spec": spec.to_dict(),
        "summary": f"{spec.pattern} metamaterial with {beam_count:,} aperiodic beam links targeting {band_gap_center:.0f} Hz.",
        "wireframe": wireframe,
        "acoustic_prediction": {
            "band_gap_center_hz": round(band_gap_center, 2),
            "band_gap_width_hz": round(band_gap_width, 2),
            "aperiodic_factor": round(aperiodic_factor, 4),
            "point_count": point_count,
            "beam_count": beam_count,
        },
        "commands": commands,
        "reference_sources": ["reference_libraries/QuasiCrystals"],
    }
