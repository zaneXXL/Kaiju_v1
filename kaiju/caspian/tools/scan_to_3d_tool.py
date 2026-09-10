#!/usr/bin/env python3
"""
Scan-to-3D tool bridge for the Caspian agent.

Reconstructs point clouds or depth scans into STL, then optionally voxelizes
the result through the Kaiju geometry server.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import sys
from pathlib import Path
from typing import Any, Dict

from tools.registry import registry, tool_error, tool_result

logger = logging.getLogger(__name__)

_AI_BRIDGE_DIR = Path(__file__).resolve().parent.parent.parent / "ai_bridge"
if str(_AI_BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(_AI_BRIDGE_DIR))


def _run_async(coro):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(asyncio.run, coro)
            return future.result()
    return asyncio.run(coro)


def _check_scan_to_3d() -> bool:
    try:
        from scan_reconstruction import reconstruct_scan_to_stl
        from external_import import import_mesh_source_async

        return bool(reconstruct_scan_to_stl) and bool(import_mesh_source_async)
    except ImportError:
        return False


def kaiju_scan_to_3d(
    source_path: str,
    *,
    label: str = "",
    import_to_geometry: bool = True,
    geometry_port: int = 5050,
    target_longest_dimension_mm: float = 0.0,
    smoothen_mm: float = 0.0,
    hole_size_mm: float = 8.0,
    smooth_iterations: int = 20,
    sample_limit: int = 50000,
    camera_intrinsics: dict[str, Any] | None = None,
) -> str:
    try:
        from external_import import import_mesh_source_async
        from scan_reconstruction import reconstruct_scan_to_stl

        output_root = _AI_BRIDGE_DIR.parent / "scan_cache" / (label or Path(source_path).stem or "scan")
        result = reconstruct_scan_to_stl(
            source_path,
            output_root,
            output_name=label or f"{Path(source_path).stem}_reconstructed",
            camera_intrinsics=camera_intrinsics or {},
            smooth_iterations=smooth_iterations,
            hole_size_mm=hole_size_mm,
            sample_limit=sample_limit,
        )

        payload: dict[str, Any] = {
            "success": True,
            "reconstruction": result.to_dict(),
        }
        if import_to_geometry:
            imported = _run_async(
                import_mesh_source_async(
                    result.output_stl_path,
                    label=label or Path(result.output_stl_path).stem,
                    geometry_port=geometry_port,
                    target_longest_dimension_mm=target_longest_dimension_mm,
                    smoothen_mm=smoothen_mm,
                )
            )
            payload["import"] = imported

        return tool_result(payload)
    except Exception as exc:
        logger.exception("Scan-to-3D failed: %s", exc)
        return tool_error(f"Scan-to-3D error: {type(exc).__name__}: {exc}")


KAIJU_SCAN_TO_3D_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_scan_to_3d",
    "description": (
        "Reconstruct a point cloud or depth scan into STL, then optionally import "
        "the mesh into Kaiju as voxels."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "source_path": {"type": "string", "description": "PLY, XYZ, PNG, TIFF, or TIF scan input"},
            "label": {"type": "string", "default": ""},
            "import_to_geometry": {"type": "boolean", "default": True},
            "geometry_port": {"type": "integer", "default": 5050},
            "target_longest_dimension_mm": {"type": "number", "default": 0.0},
            "smoothen_mm": {"type": "number", "default": 0.0},
            "hole_size_mm": {"type": "number", "default": 8.0},
            "smooth_iterations": {"type": "integer", "default": 20},
            "sample_limit": {"type": "integer", "default": 50000},
            "camera_intrinsics": {"type": "object", "default": {}},
        },
        "required": ["source_path"],
    },
}


registry.register(
    name="kaiju_scan_to_3d",
    toolset="kaiju-cad",
    schema=KAIJU_SCAN_TO_3D_SCHEMA,
    handler=lambda args, **kw: kaiju_scan_to_3d(
        source_path=args.get("source_path", ""),
        label=args.get("label", ""),
        import_to_geometry=bool(args.get("import_to_geometry", True)),
        geometry_port=int(args.get("geometry_port", 5050) or 5050),
        target_longest_dimension_mm=float(args.get("target_longest_dimension_mm", 0.0) or 0.0),
        smoothen_mm=float(args.get("smoothen_mm", 0.0) or 0.0),
        hole_size_mm=float(args.get("hole_size_mm", 8.0) or 8.0),
        smooth_iterations=int(args.get("smooth_iterations", 20) or 20),
        sample_limit=int(args.get("sample_limit", 50000) or 50000),
        camera_intrinsics=args.get("camera_intrinsics", {}),
    ),
    check_fn=_check_scan_to_3d,
    emoji="CAD",
)
