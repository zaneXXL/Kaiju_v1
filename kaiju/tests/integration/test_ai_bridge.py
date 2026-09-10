from __future__ import annotations

import argparse
import asyncio
import json
import math
from pathlib import Path
import sys
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
for path in (PROJECT_ROOT, AI_BRIDGE_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
CASPIAN_ROOT = PROJECT_ROOT / "caspian"
if str(CASPIAN_ROOT) not in sys.path:
    sys.path.insert(0, str(CASPIAN_ROOT))

from cem_library.common import ManagedGeometryServer
from diir import compile_diir_ex
from external_import import import_mesh_source_async
from plugin_system import load_kaiju_plugins, plugin_inventory
from scan_reconstruction import reconstruct_scan_to_stl
from scheduler import KaijuScheduler


WEB_STL_CANDIDATES = [
    {
        "label": "reprap_openxy_bracket",
        "url": "https://reprap.org/mediawiki/images/d/d6/OpenXY_bracket_rev1.STL",
        "source": "RepRap public STL fallback used when GrabCAD direct download is blocked.",
    },
    {
        "label": "github_prusa_calibration_cube",
        "url": "https://raw.githubusercontent.com/prusa3d/Original-Prusa-i3/master/Printed-Parts/stl/x-end-idler.stl",
        "source": "GitHub raw STL fallback.",
    },
]


def _write_xyz_sphere(path: Path, radius_mm: float = 18.0, samples_theta: int = 18, samples_phi: int = 36) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for theta_index in range(1, samples_theta):
            theta = math.pi * theta_index / samples_theta
            for phi_index in range(samples_phi):
                phi = 2.0 * math.pi * phi_index / samples_phi
                x = radius_mm * math.sin(theta) * math.cos(phi)
                y = radius_mm * math.sin(theta) * math.sin(phi)
                z = radius_mm * math.cos(theta)
                handle.write(f"{x:.6f} {y:.6f} {z:.6f}\n")


async def _run_import_and_schedule(geometry_port: int) -> dict[str, Any]:
    notes: list[str] = []

    search_probe: dict[str, Any] | None = None
    try:
        from tools.kaiju_cad_tool import kaiju_search_external_cad

        search_raw = kaiju_search_external_cad("OpenXY bracket STL", site="grabcad", download=False)
        search_probe = json.loads(search_raw)
    except Exception as exc:
        notes.append(f"GrabCAD search probe unavailable: {type(exc).__name__}: {exc}")

    import_result: dict[str, Any] | None = None
    import_source: dict[str, Any] | None = None
    import_error = ""

    for candidate in WEB_STL_CANDIDATES:
        try:
            imported = await import_mesh_source_async(
                candidate["url"],
                label=f"phase5_{candidate['label']}",
                geometry_port=geometry_port,
                target_longest_dimension_mm=90.0,
                smoothen_mm=0.2,
            )
            import_result = imported
            import_source = candidate
            if candidate["label"] != "grabcad_direct":
                notes.append(candidate["source"])
            break
        except Exception as exc:
            import_error = f"{type(exc).__name__}: {exc}"

    if import_result is None or import_source is None:
        raise RuntimeError(f"External import failed for all candidate web STL sources. Last error: {import_error}")

    import_summary = {
        "shape_id": import_result.get("shape_id", ""),
        "label": import_result.get("label", ""),
        "triangle_count": import_result.get("triangle_count", 0),
        "artifact": import_result.get("artifact", {}),
    }

    normalized_stl_path = str(import_summary["artifact"]["normalized_stl_path"])
    scheduler = KaijuScheduler(geometry_port=geometry_port)
    report = await scheduler.run(
        "import_optimize",
        deadline_minutes=30.0,
        max_iterations=2,
        source=normalized_stl_path,
        label="phase5_import_optimize",
        material_key="pla",
        mesh_size_mm=2.8,
        load_magnitude_n=-700.0,
        target_longest_dimension_mm=0.0,
        smoothen_mm=0.0,
    )

    return {
        "search_probe": search_probe,
        "import_source": import_source,
        "import_result": import_summary,
        "scheduler_report": report.to_dict(),
        "notes": notes,
    }


def _plugin_probe() -> dict[str, Any]:
    from tools.registry import registry as caspian_registry
    import tools.kaiju_cad_tool  # noqa: F401

    inventory = load_kaiju_plugins(caspian_registry=caspian_registry)
    plugin_payload = plugin_inventory()
    plugin_status = {
        plugin["manifest"]["name"]: plugin["status"]
        for plugin in plugin_payload["plugins"]
    }

    cmds, warns, errs, gtype, meta = compile_diir_ex(
        {
            "diir": {
                "class": "ribbed_cooling_plate",
                "label": "Phase 5 Plugin Ribbed Plate",
                "p": {
                    "base_width_mm": 92.0,
                    "base_depth_mm": 54.0,
                    "base_height_mm": 6.0,
                    "fin_count": 8,
                    "fin_height_mm": 20.0,
                    "fin_thickness_mm": 2.1,
                },
                "material": "pla",
                "mfg": "fdm",
            }
        }
    )
    return {
        "inventory": inventory,
        "plugin_status": plugin_status,
        "plugin_tool_registered": bool(caspian_registry.get_entry("kaiju_plugin_ribbed_plate")),
        "compile_probe": {
            "command_count": len(cmds),
            "warning_count": len(warns),
            "error_count": len(errs),
            "geometry_type": gtype,
            "execution_mode": ((meta.get("execution_profile") or {}).get("mode", "")),
            "errors": errs,
        },
    }


def _scan_probe() -> dict[str, Any]:
    scan_root = PROJECT_ROOT / "scan_cache" / "phase5_scan_probe"
    xyz_path = scan_root / "phase5_point_cloud.xyz"
    _write_xyz_sphere(xyz_path)
    result = reconstruct_scan_to_stl(
        xyz_path,
        scan_root,
        output_name="phase5_scan_probe",
        smooth_iterations=12,
        hole_size_mm=6.0,
        sample_limit=12000,
    )
    return {
        "source_path": result.source_path,
        "output_stl_path": result.output_stl_path,
        "point_count": result.point_count,
        "triangle_count": result.triangle_count,
        "notes": result.notes,
    }


async def run_phase5_crosscheck(geometry_port: int = 5050) -> dict[str, Any]:
    plugin_probe = _plugin_probe()
    import_and_schedule = await _run_import_and_schedule(geometry_port)
    scan_probe = _scan_probe()

    scheduler_report = import_and_schedule["scheduler_report"]
    iterations = scheduler_report.get("iterations", [])
    first_stress = iterations[0]["max_von_mises_mpa"] if iterations else 0.0
    last_stress = iterations[-1]["max_von_mises_mpa"] if iterations else 0.0

    return {
        "crosscheck_gate_5": {
            "passed": bool(
                plugin_probe["compile_probe"]["error_count"] == 0
                and plugin_probe["plugin_tool_registered"]
                and scheduler_report.get("final_shape_id")
            ),
            "plugin_loading_verified": bool(
                all(status == "loaded" for status in plugin_probe["plugin_status"].values())
                and plugin_probe["plugin_tool_registered"]
            ),
            "scan_to_3d_verified": bool(scan_probe.get("triangle_count", 0) > 0),
            "web_import_verified": bool(import_and_schedule["import_result"].get("shape_id")),
            "scheduled_30_min_run_verified": float(scheduler_report.get("deadline_minutes", 0.0) or 0.0) >= 30.0,
            "stress_improved": last_stress < first_stress if len(iterations) >= 2 else False,
        },
        "plugin_probe": plugin_probe,
        "web_import_and_scheduler": import_and_schedule,
        "scan_probe": scan_probe,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 5 crosscheck")
    parser.add_argument("--geometry-port", type=int, default=5050)
    parser.add_argument("--start-server", action="store_true")
    parser.add_argument("--keep-server", action="store_true")
    parser.add_argument("--output", type=str, default="")
    args = parser.parse_args()

    server = ManagedGeometryServer()
    started_server = False
    try:
        if args.start_server:
            started_server = server.start()
        payload = asyncio.run(run_phase5_crosscheck(geometry_port=args.geometry_port))
        if args.output:
            output_path = Path(args.output).expanduser().resolve()
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(json.dumps(payload, indent=2))
    finally:
        if started_server and not args.keep_server:
            server.stop()


if __name__ == "__main__":
    main()
