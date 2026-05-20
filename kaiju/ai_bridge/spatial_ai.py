from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class SpatialSelection:
    object_id: str
    point: dict[str, float]
    normal: dict[str, float]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def spatial_selection_from_payload(payload: dict[str, Any] | None) -> SpatialSelection:
    payload = payload or {}
    point = payload.get("point", {}) if isinstance(payload.get("point", {}), dict) else {}
    normal = payload.get("normal", {}) if isinstance(payload.get("normal", {}), dict) else {}
    return SpatialSelection(
        object_id=str(payload.get("objectId", payload.get("shapeId", "")) or ""),
        point={
            "x": float(point.get("x", 0.0) or 0.0),
            "y": float(point.get("y", 0.0) or 0.0),
            "z": float(point.get("z", 0.0) or 0.0),
        },
        normal={
            "x": float(normal.get("x", 0.0) or 0.0),
            "y": float(normal.get("y", 0.0) or 0.0),
            "z": float(normal.get("z", 1.0) or 1.0),
        },
    )


def _num(text: str, default: float) -> float:
    match = re.search(r"(\d+(?:\.\d+)?)", text)
    return float(match.group(1)) if match else default


def _offset_xy(selection: SpatialSelection, radius_mm: float, count: int) -> list[dict[str, float]]:
    points: list[dict[str, float]] = []
    for index in range(count):
        angle = (math.tau * index) / max(count, 1)
        points.append(
            {
                "x": selection.point["x"] + (radius_mm * math.cos(angle)),
                "y": selection.point["y"] + (radius_mm * math.sin(angle)),
                "z": selection.point["z"],
            }
        )
    return points


def plan_spatial_edit(
    instruction: str,
    selection: SpatialSelection,
    *,
    object_label: str = "",
) -> dict[str, Any]:
    text = instruction.strip().lower()
    if not selection.object_id:
        raise ValueError("A selected shape is required for Blue Selector edits.")

    label_root = object_label or selection.object_id
    commands: list[dict[str, Any]] = []
    summary = "Applied a targeted local edit."

    if any(token in text for token in ("cool", "channel", "duct")):
        channel_radius = max(1.5, _num(text, 2.8))
        ring_radius = max(channel_radius * 2.5, 6.0)
        for index, point in enumerate(_offset_xy(selection, ring_radius, 3), start=1):
            commands.append(
                {
                    "type": "shape.cylinder",
                    "params": {
                        "label": f"{label_root} Cooling Tool {index}",
                        "radius_mm": channel_radius,
                        "length_mm": 140.0,
                        "center": point,
                    },
                }
            )
        tool_ids = [f"${index}" for index in range(1, len(commands) + 1)]
        current_id = selection.object_id
        for index, tool_id in enumerate(tool_ids, start=1):
            commands.append(
                {
                    "type": "bool.subtract",
                    "params": {
                        "shape_a_id": current_id,
                        "shape_b_id": tool_id,
                        "label": f"{label_root} Cooling Cut {index}",
                    },
                }
            )
            current_id = f"${len(commands)}"
        summary = "Subtracted a local cooling-channel cluster through the selected zone."

    if any(token in text for token in ("hollow", "cavity", "pocket", "void")):
        cavity_radius = max(5.0, _num(text, 10.0))
        start_count = len(commands)
        commands.append(
            {
                "type": "shape.sphere",
                "params": {
                    "label": f"{label_root} Local Cavity Tool",
                    "radius_mm": cavity_radius,
                    "center": selection.point,
                },
            }
        )
        tool_id = f"${start_count + 1}"
        current_source = selection.object_id if not commands[:-1] else f"${len(commands) - 1}"
        commands.append(
            {
                "type": "bool.subtract",
                "params": {
                    "shape_a_id": current_source,
                    "shape_b_id": tool_id,
                    "label": f"{label_root} Local Hollow",
                },
            }
        )
        summary = "Carved a local cavity around the selected region."

    if any(token in text for token in ("reinforce", "thicken", "boss", "rib")):
        reinforce_radius = max(4.0, _num(text, 8.0))
        offset_point = {
            "x": selection.point["x"] + (selection.normal["x"] * reinforce_radius * 0.75),
            "y": selection.point["y"] + (selection.normal["y"] * reinforce_radius * 0.75),
            "z": selection.point["z"] + (selection.normal["z"] * reinforce_radius * 0.75),
        }
        start_count = len(commands)
        commands.append(
            {
                "type": "shape.sphere",
                "params": {
                    "label": f"{label_root} Local Reinforcement",
                    "radius_mm": reinforce_radius,
                    "center": offset_point,
                },
            }
        )
        tool_id = f"${start_count + 1}"
        current_source = selection.object_id if start_count == 0 else f"${start_count}"
        commands.append(
            {
                "type": "bool.union",
                "params": {
                    "shape_a_id": current_source,
                    "shape_b_id": tool_id,
                    "label": f"{label_root} Reinforced Region",
                },
            }
        )
        summary = "Added a local reinforcement at the selected region."

    if not commands:
        raise ValueError("No supported regional edit was inferred from the instruction.")

    return {
        "summary": summary,
        "selection": selection.to_dict(),
        "commands": commands,
    }
