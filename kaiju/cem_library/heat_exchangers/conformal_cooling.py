from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class ConformalCoolingResult:
    channel_count: int
    channel_radius_mm: float
    pressure_drop_kpa: float
    surface_coverage_pct: float
    commands: list[dict[str, Any]]
    channels: list[dict[str, Any]]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def generate_conformal_cooling_channels(
    *,
    label: str = "conformal_cooling",
    surface_radius_mm: float = 45.0,
    channel_radius_mm: float = 2.5,
    channel_count: int = 6,
    pitch_mm: float = 12.0,
    revolutions: float = 1.75,
) -> ConformalCoolingResult:
    channel_count = max(1, min(int(channel_count), 32))
    surface_radius_mm = max(float(surface_radius_mm), 1.0)
    channel_radius_mm = max(float(channel_radius_mm), 0.2)
    pitch_mm = max(float(pitch_mm), channel_radius_mm * 2.5)
    revolutions = max(float(revolutions), 0.25)
    channels = []
    commands = []
    total_length = 0.0
    for idx in range(channel_count):
        phase = 2.0 * math.pi * idx / channel_count
        points = []
        last = None
        for step in range(36):
            t = step / 35.0
            theta = phase + t * revolutions * 2.0 * math.pi
            point = {
                "x": round(math.cos(theta) * surface_radius_mm, 5),
                "y": round(math.sin(theta) * surface_radius_mm, 5),
                "z": round((t - 0.5) * pitch_mm * revolutions, 5),
            }
            if last:
                total_length += math.dist((last["x"], last["y"], last["z"]), (point["x"], point["y"], point["z"]))
            last = point
            points.append(point)
        channel_id = f"{label}_{idx + 1:02d}"
        channels.append({"id": channel_id, "points": points, "radius_mm": round(channel_radius_mm, 4)})
        commands.append({"type": "ai.sweep.helix", "label": channel_id, "params": {"radius_mm": channel_radius_mm, "path": points}})
    area = channel_count * 2.0 * math.pi * channel_radius_mm * max(total_length / channel_count, 1.0)
    surface_area = 4.0 * math.pi * surface_radius_mm * surface_radius_mm
    coverage = min(100.0, area / max(surface_area, 1.0) * 100.0)
    pressure_drop = total_length / max(channel_radius_mm**4, 1e-6) * 0.018
    return ConformalCoolingResult(
        channel_count=channel_count,
        channel_radius_mm=round(channel_radius_mm, 4),
        pressure_drop_kpa=round(pressure_drop, 5),
        surface_coverage_pct=round(coverage, 4),
        commands=commands,
        channels=channels,
        summary=f"Generated {channel_count} conformal cooling channels with {coverage:.1f}% coverage.",
    )
