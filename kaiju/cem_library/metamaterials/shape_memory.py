from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class ShapeMemoryPlan:
    pattern: str
    activation_temperature_c: float
    strain_energy_mj: float
    frames: list[dict[str, Any]]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def simulate_shape_memory(
    *,
    pattern: str = "four_panel_flower",
    panel_count: int = 4,
    flat_radius_mm: float = 60.0,
    target_height_mm: float = 42.0,
    activation_temperature_c: float = 62.0,
    frames: int = 18,
) -> ShapeMemoryPlan:
    panel_count = max(2, min(int(panel_count), 24))
    flat_radius_mm = max(float(flat_radius_mm), 1.0)
    target_height_mm = max(float(target_height_mm), 0.1)
    frame_count = max(2, min(int(frames), 120))
    sequence = []
    for frame in range(frame_count):
        t = frame / max(frame_count - 1, 1)
        ease = 0.5 - 0.5 * math.cos(math.pi * t)
        panels = []
        for idx in range(panel_count):
            angle = 2.0 * math.pi * idx / panel_count
            panels.append(
                {
                    "id": f"panel_{idx + 1:02d}",
                    "hinge_angle_deg": round(92.0 * ease * (0.85 + 0.15 * math.sin(angle + t)), 4),
                    "tip": {
                        "x": round(math.cos(angle) * flat_radius_mm * (1.0 - ease * 0.18), 5),
                        "y": round(math.sin(angle) * flat_radius_mm * (1.0 - ease * 0.18), 5),
                        "z": round(target_height_mm * ease, 5),
                    },
                }
            )
        sequence.append({"time_normalized": round(t, 5), "temperature_c": round(25.0 + (activation_temperature_c - 25.0) * ease, 3), "panels": panels})

    energy = panel_count * flat_radius_mm * target_height_mm * 0.00042
    return ShapeMemoryPlan(
        pattern=pattern,
        activation_temperature_c=round(float(activation_temperature_c), 3),
        strain_energy_mj=round(energy, 5),
        frames=sequence,
        summary=f"4D shape-memory {pattern} folds through {frame_count} animation frames.",
    )
