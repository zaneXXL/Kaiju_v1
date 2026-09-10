from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class ChannelRoute:
    route_points: list[dict[str, float]]
    length_mm: float
    pressure_drop_kpa: float
    bend_count: int
    clearance_margin_mm: float
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def route_fluid_channel(
    *,
    inlet: dict[str, float] | None = None,
    outlet: dict[str, float] | None = None,
    obstacles: list[dict[str, float]] | None = None,
    bend_radius_mm: float = 8.0,
    channel_radius_mm: float = 2.0,
    steps: int = 16,
) -> ChannelRoute:
    inlet = inlet or {"x": -40.0, "y": 0.0, "z": 0.0}
    outlet = outlet or {"x": 40.0, "y": 0.0, "z": 0.0}
    obstacles = obstacles or [{"x": 0.0, "y": 0.0, "z": 0.0, "radius_mm": 16.0}]
    bend_radius_mm = max(float(bend_radius_mm), 1.0)
    channel_radius_mm = max(float(channel_radius_mm), 0.2)
    steps = max(3, min(int(steps), 128))
    points: list[dict[str, float]] = []
    min_clearance = 1.0e9
    for idx in range(steps):
        t = idx / max(steps - 1, 1)
        x = inlet["x"] + (outlet["x"] - inlet["x"]) * t
        y = inlet["y"] + (outlet["y"] - inlet["y"]) * t
        z = inlet["z"] + (outlet["z"] - inlet["z"]) * t
        detour = 0.0
        for obstacle in obstacles:
            distance = math.dist((x, y, z), (obstacle.get("x", 0.0), obstacle.get("y", 0.0), obstacle.get("z", 0.0)))
            radius = float(obstacle.get("radius_mm", 0.0))
            clearance = distance - radius - channel_radius_mm
            min_clearance = min(min_clearance, clearance)
            if clearance < bend_radius_mm:
                detour += (bend_radius_mm - clearance) * math.sin(math.pi * t)
        points.append({"x": round(x, 5), "y": round(y + detour, 5), "z": round(z + detour * 0.35, 5)})
    length = sum(
        math.dist((points[i - 1]["x"], points[i - 1]["y"], points[i - 1]["z"]), (points[i]["x"], points[i]["y"], points[i]["z"]))
        for i in range(1, len(points))
    )
    bend_count = max(0, sum(1 for i in range(1, len(points) - 1) if abs(points[i - 1]["y"] - 2 * points[i]["y"] + points[i + 1]["y"]) > 0.1))
    pressure = length / max(channel_radius_mm**4, 1e-6) * (0.022 + bend_count * 0.0015)
    return ChannelRoute(
        route_points=points,
        length_mm=round(length, 5),
        pressure_drop_kpa=round(pressure, 5),
        bend_count=bend_count,
        clearance_margin_mm=round(min_clearance, 5),
        summary=f"Fluid route length {length:.1f} mm with {bend_count} bend corrections.",
    )
