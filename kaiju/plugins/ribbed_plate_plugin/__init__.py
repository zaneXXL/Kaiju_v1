from __future__ import annotations

import asyncio
from pathlib import Path
import sys
from typing import Any

from tools.registry import tool_error, tool_result


PROJECT_ROOT = Path(__file__).resolve().parents[2]
AI_BRIDGE_DIR = PROJECT_ROOT / "ai_bridge"
if str(AI_BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE_DIR))

from geometry_client import GeometryGrpcClient


def _fin_centers(base_width_mm: float, fin_thickness_mm: float, fin_count: int) -> list[float]:
    if fin_count <= 1:
        return [0.0]
    usable_width = max(base_width_mm - fin_thickness_mm, fin_thickness_mm)
    start = -usable_width / 2.0
    step = usable_width / max(fin_count - 1, 1)
    return [round(start + step * index, 3) for index in range(fin_count)]


def _surface_area_estimate_mm2(
    base_width_mm: float,
    base_depth_mm: float,
    base_height_mm: float,
    fin_count: int,
    fin_height_mm: float,
    fin_thickness_mm: float,
) -> float:
    base_area = 2.0 * (
        base_width_mm * base_depth_mm
        + base_width_mm * base_height_mm
        + base_depth_mm * base_height_mm
    )
    fin_area = fin_count * 2.0 * (
        fin_thickness_mm * base_depth_mm
        + fin_thickness_mm * fin_height_mm
        + base_depth_mm * fin_height_mm
    )
    return round(base_area + fin_area, 3)


def _compile_ribbed_cooling_plate(di) -> list[dict[str, Any]]:
    base_width_mm = di.getf("base_width_mm", 80.0)
    base_depth_mm = di.getf("base_depth_mm", 50.0)
    base_height_mm = di.getf("base_height_mm", 6.0)
    fin_count = di.geti("fin_count", 6)
    fin_height_mm = di.getf("fin_height_mm", 18.0)
    fin_thickness_mm = di.getf("fin_thickness_mm", 2.2)
    label = di.label or "Ribbed Cooling Plate"

    commands: list[dict[str, Any]] = [
        {
            "type": "shape.box",
            "params": {
                "length_mm": base_width_mm,
                "width_mm": base_depth_mm,
                "depth_mm": base_height_mm,
                "center": {"x": 0.0, "y": 0.0, "z": round(base_height_mm / 2.0, 3)},
                "label": f"{label} Base",
            },
        }
    ]

    current_shape_ref = "$1"
    for fin_index, center_x in enumerate(_fin_centers(base_width_mm, fin_thickness_mm, fin_count), start=1):
        commands.append(
            {
                "type": "shape.box",
                "params": {
                    "length_mm": fin_thickness_mm,
                    "width_mm": base_depth_mm,
                    "depth_mm": fin_height_mm,
                    "center": {
                        "x": center_x,
                        "y": 0.0,
                        "z": round(base_height_mm + fin_height_mm / 2.0, 3),
                    },
                    "label": f"{label} Fin {fin_index}",
                },
            }
        )
        box_ref = f"${len(commands)}"
        commands.append(
            {
                "type": "bool.union",
                "params": {
                    "shape_a_id": current_shape_ref,
                    "shape_b_id": box_ref,
                    "label": label if fin_index == fin_count else f"{label} Merge {fin_index}",
                },
            }
        )
        current_shape_ref = f"${len(commands)}"

    return commands


def _rule_ribbed_cooling_plate(di) -> None:
    fin_count = di.geti("fin_count", 6)
    clamped = max(2, min(fin_count, 12))
    if clamped != fin_count:
        di.derived["fin_count"] = clamped
        di.warn(f"fin_count clamped {fin_count}->{clamped} for server-safe ribbed plate generation")

    fin_thickness_mm = di.getf("fin_thickness_mm", 2.2)
    if 0 < fin_thickness_mm < 1.5:
        di.derived["fin_thickness_mm"] = 1.5
        di.warn(f"fin_thickness_mm raised {fin_thickness_mm:.2f}->1.50mm for voxel fidelity")

    base_width_mm = di.getf("base_width_mm", 80.0)
    effective_count = di.geti("fin_count", di.derived.get("fin_count", clamped))
    effective_thickness = di.getf("fin_thickness_mm", di.derived.get("fin_thickness_mm", fin_thickness_mm))
    if effective_count * effective_thickness > base_width_mm:
        revised_count = max(2, int(base_width_mm // max(effective_thickness * 1.4, 1.0)))
        di.derived["fin_count"] = revised_count
        di.warn(f"fin_count reduced to {revised_count} so fins fit inside base_width_mm={base_width_mm:.1f}")


async def _build_plate_async(label: str, params: dict[str, Any], geometry_port: int) -> dict[str, Any]:
    class _Intent:
        def __init__(self, label_value: str, payload: dict[str, Any]) -> None:
            self.label = label_value
            self._payload = payload

        def getf(self, key: str, default: float = 0.0) -> float:
            return float(self._payload.get(key, default) or default)

        def geti(self, key: str, default: int = 0) -> int:
            return int(self._payload.get(key, default) or default)

    commands = _compile_ribbed_cooling_plate(_Intent(label, params))
    async with GeometryGrpcClient(port=geometry_port) as client:
        reply = await client.execute_command_sequence(commands, timeout=120.0)
        if not reply.success:
            raise RuntimeError(reply.error or "Plugin ribbed plate build failed.")
        return {
            "success": True,
            "final_shape_id": reply.final_shape_id,
            "mesh": {
                "vertices": list(reply.final_mesh.vertices),
                "faces": list(reply.final_mesh.faces),
            },
            "command_count": len(commands),
        }


async def _run_plugin_cem(
    *,
    geometry_port: int = 5050,
    label: str = "plugin_ribbed_plate_job",
    base_width_mm: float = 90.0,
    base_depth_mm: float = 55.0,
    base_height_mm: float = 6.0,
    fin_count: int = 7,
    fin_height_mm: float = 20.0,
    fin_thickness_mm: float = 2.4,
    **kwargs: Any,
) -> dict[str, Any]:
    del kwargs
    params = {
        "base_width_mm": base_width_mm,
        "base_depth_mm": base_depth_mm,
        "base_height_mm": base_height_mm,
        "fin_count": fin_count,
        "fin_height_mm": fin_height_mm,
        "fin_thickness_mm": fin_thickness_mm,
    }
    built = await _build_plate_async(label, params, geometry_port)
    built.update(
        {
            "status": "pass",
            "converged": True,
            "improved": False,
            "surface_area_mm2": _surface_area_estimate_mm2(**params),
        }
    )
    return built


def _ribbed_plate_simulation_bridge(payload: dict[str, Any]) -> dict[str, Any]:
    params = payload if isinstance(payload, dict) else {}
    base_width_mm = float(params.get("base_width_mm", 90.0) or 90.0)
    base_depth_mm = float(params.get("base_depth_mm", 55.0) or 55.0)
    base_height_mm = float(params.get("base_height_mm", 6.0) or 6.0)
    fin_count = int(params.get("fin_count", 7) or 7)
    fin_height_mm = float(params.get("fin_height_mm", 20.0) or 20.0)
    fin_thickness_mm = float(params.get("fin_thickness_mm", 2.4) or 2.4)
    return {
        "surface_area_mm2": _surface_area_estimate_mm2(
            base_width_mm=base_width_mm,
            base_depth_mm=base_depth_mm,
            base_height_mm=base_height_mm,
            fin_count=fin_count,
            fin_height_mm=fin_height_mm,
            fin_thickness_mm=fin_thickness_mm,
        ),
        "bridge": "ribbed_plate_estimator",
    }


async def _tool_handler_async(args: dict[str, Any], **kwargs: Any) -> str:
    del kwargs
    try:
        payload = await _build_plate_async(
            label=str(args.get("label", "plugin_ribbed_plate")),
            params={
                "base_width_mm": float(args.get("base_width_mm", 90.0) or 90.0),
                "base_depth_mm": float(args.get("base_depth_mm", 55.0) or 55.0),
                "base_height_mm": float(args.get("base_height_mm", 6.0) or 6.0),
                "fin_count": int(args.get("fin_count", 7) or 7),
                "fin_height_mm": float(args.get("fin_height_mm", 20.0) or 20.0),
                "fin_thickness_mm": float(args.get("fin_thickness_mm", 2.4) or 2.4),
            },
            geometry_port=int(args.get("geometry_port", 5050) or 5050),
        )
        return tool_result(payload)
    except Exception as exc:
        return tool_error(f"Plugin ribbed plate error: {type(exc).__name__}: {exc}")


KAIJU_PLUGIN_RIBBED_PLATE_SCHEMA: dict[str, Any] = {
    "name": "kaiju_plugin_ribbed_plate",
    "description": "Build a plugin-provided ribbed cooling plate using server-safe box/union operations.",
    "parameters": {
        "type": "object",
        "properties": {
            "label": {"type": "string", "default": "plugin_ribbed_plate"},
            "geometry_port": {"type": "integer", "default": 5050},
            "base_width_mm": {"type": "number", "default": 90.0},
            "base_depth_mm": {"type": "number", "default": 55.0},
            "base_height_mm": {"type": "number", "default": 6.0},
            "fin_count": {"type": "integer", "default": 7},
            "fin_height_mm": {"type": "number", "default": 20.0},
            "fin_thickness_mm": {"type": "number", "default": 2.4},
        },
    },
}


def register(ctx) -> None:
    ctx.register_rule("ribbed_cooling_plate*", _rule_ribbed_cooling_plate)
    ctx.register_diir_compiler(
        "ribbed_cooling_plate",
        _compile_ribbed_cooling_plate,
        aliases=["ribbed_plate", "plugin_ribbed_cooling_plate"],
        description="ribbed_cooling_plate        base_width_mm, base_depth_mm, base_height_mm, fin_count, fin_height_mm, fin_thickness_mm",
    )
    ctx.register_tpms_type(
        "ribbed_slots",
        description="Plugin pseudo-TPMS family based on repeated straight cooling ribs.",
    )
    ctx.register_cem(
        "ribbed_plate_cem",
        _run_plugin_cem,
        description="Plugin CEM that generates a ribbed cooling plate and reports exposed fin area.",
    )
    ctx.register_simulation_bridge(
        "ribbed_plate_estimator",
        _ribbed_plate_simulation_bridge,
        description="Plugin bridge that estimates exposed cooling surface area for ribbed plates.",
    )
    ctx.register_caspian_tool(
        name="kaiju_plugin_ribbed_plate",
        schema=KAIJU_PLUGIN_RIBBED_PLATE_SCHEMA,
        handler=_tool_handler_async,
        is_async=True,
        description=KAIJU_PLUGIN_RIBBED_PLATE_SCHEMA["description"],
        emoji="CAD",
    )
