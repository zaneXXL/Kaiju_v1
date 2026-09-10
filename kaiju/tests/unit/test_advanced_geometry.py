from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
for path in (PROJECT_ROOT, AI_BRIDGE_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from cem_library.common import ManagedGeometryServer, ensure_directory
from geometry_client import GeometryGrpcClient


def _write_field_probe() -> str:
    target_dir = ensure_directory(PROJECT_ROOT / "archive" / "phase7_artifacts")
    target = target_dir / "phase7_field_probe.json"
    payload = {
        "name": "phase7_field_probe",
        "field_type": "scalar_samples",
        "min_value": 0.0,
        "max_value": 1.0,
        "samples": [
            {"position": {"x": -18.0, "y": -18.0, "z": -18.0}, "value": 0.2, "normalized": 0.2},
            {"position": {"x": 0.0, "y": 0.0, "z": 0.0}, "value": 1.0, "normalized": 1.0},
            {"position": {"x": 18.0, "y": 18.0, "z": 18.0}, "value": 0.3, "normalized": 0.3},
            {"position": {"x": -18.0, "y": 18.0, "z": 0.0}, "value": 0.75, "normalized": 0.75},
        ],
    }
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target.relative_to(PROJECT_ROOT).as_posix()


def _shape_ok(reply: Any) -> bool:
    return bool(getattr(reply, "shape_id", "")) and len(getattr(reply.mesh, "vertices", [])) > 0 and len(getattr(reply.mesh, "faces", [])) > 0


def _sequence_ok(reply: Any) -> bool:
    return bool(getattr(reply, "success", False)) and bool(getattr(reply, "final_shape_id", "")) and len(getattr(reply.final_mesh, "vertices", [])) > 0


async def run_phase7_crosscheck(geometry_port: int = 5050) -> dict[str, Any]:
    field_path = _write_field_probe()
    tpms_bounds = {
        "min": {"x": -28.0, "y": -28.0, "z": -28.0},
        "max": {"x": 28.0, "y": 28.0, "z": 28.0},
    }
    tpms_kinds = [
        "gyroid",
        "schwarz_p",
        "schwarz_d",
        "diamond",
        "lidinoid",
        "neovius",
        "iwp",
        "frd",
    ]

    async with GeometryGrpcClient(port=geometry_port) as client:
        tpms_results: list[dict[str, Any]] = []
        for kind in tpms_kinds:
            reply = await client.render_implicit(
                kind,
                tpms_bounds,
                label=f"phase7_{kind}",
                unit_size_mm=14.0,
                wall_thickness_mm=1.6,
                timeout=90.0,
            )
            tpms_results.append(
                {
                    "kind": kind,
                    "shape_id": reply.shape_id,
                    "vertex_count": len(reply.mesh.vertices) // 3,
                    "face_count": len(reply.mesh.faces) // 3,
                    "ok": _shape_ok(reply),
                }
            )

        solid_variable = await client.render_implicit(
            "schwarz_d",
            tpms_bounds,
            label="phase7_solid_variable_tpms",
            unit_size_mm=12.0,
            wall_thickness_mm=0.0,
            solid=True,
            min_unit_size_mm=8.0,
            max_unit_size_mm=18.0,
            variable_cell_mode="radial",
            timeout=90.0,
        )

        geo_tpms = await client.execute_command_sequence(
            [
                {
                    "type": "geo.tpms",
                    "params": {
                        "type": "neovius",
                        "cell_size_mm": 16,
                        "thickness_mm": 1.5,
                        "box_size_mm": 54,
                        "label": "phase7_geo_tpms",
                    },
                }
            ],
            timeout=120.0,
        )

        conformal_host = await client.create_sphere(
            radius_mm=24.0,
            label="phase7_conformal_host",
            timeout=45.0,
        )
        voronoi_host = await client.create_sphere(
            radius_mm=20.0,
            label="phase7_voronoi_host",
            timeout=45.0,
        )
        modulation_host = await client.create_box(
            length_mm=30.0,
            width_mm=30.0,
            depth_mm=30.0,
            label="phase7_mod_host",
            timeout=45.0,
        )
        smooth_sphere = await client.create_sphere(
            radius_mm=18.0,
            center=(-6.0, 0.0, 0.0),
            label="phase7_smooth_sphere",
            timeout=45.0,
        )
        smooth_box = await client.create_box(
            length_mm=26.0,
            width_mm=26.0,
            depth_mm=26.0,
            center=(8.0, 0.0, 0.0),
            label="phase7_smooth_box",
            timeout=45.0,
        )

        volume_lattice = await client.execute_command_sequence(
            [
                {
                    "type": "lattice.volume",
                    "params": {
                        "label": "phase7_volume_bcc",
                        "lattice_type": "bcc",
                        "volume_type": "box",
                        "size_mm": 56,
                        "cell_size_mm": 14,
                        "beam_radius_mm": 1.2,
                    },
                }
            ],
            timeout=120.0,
        )

        conformal = await client.execute_command_sequence(
            [
                {
                    "type": "lattice.conformal",
                    "params": {
                        "object_id": conformal_host.shape_id,
                        "label": "phase7_conformal_octet",
                        "lattice_type": "octet",
                        "cell_size_mm": 12,
                        "beam_radius_mm": 0.95,
                        "layers": 1,
                        "surface_offset_mm": 0.8,
                    },
                },
            ],
            timeout=240.0,
        )

        smooth_boolean = await client.execute_command_sequence(
            [
                {
                    "type": "bool.smooth_union",
                    "params": {
                        "shape_a_id": smooth_sphere.shape_id,
                        "shape_b_id": smooth_box.shape_id,
                        "blend_radius_mm": 2.6,
                        "label": "phase7_smooth_union",
                    },
                },
            ],
            timeout=240.0,
        )

        voronoi_fill = await client.execute_command_sequence(
            [
                {
                    "type": "geo.voronoi_fill",
                    "params": {
                        "source": voronoi_host.shape_id,
                        "cell_count": 24,
                        "beam_radius": 1.0,
                        "wall_thickness": 1.8,
                        "seed": 42,
                        "label": "phase7_voronoi_fill",
                    },
                },
            ],
            timeout=240.0,
        )

        modulation_step = await client.execute_command_sequence(
            [
                {
                    "type": "mesh.modulate_volume",
                    "params": {
                        "object_id": modulation_host.shape_id,
                        "label": "phase7_field_mod",
                        "mode": "field",
                        "field_path": field_path,
                        "amplitude_mm": 1.2,
                        "wavelength_mm": 18,
                    },
                },
            ],
            timeout=240.0,
        )
        fillet_step = await client.execute_command_sequence(
            [
                {
                    "type": "mesh.variable_fillet",
                    "params": {
                        "object_id": modulation_step.final_shape_id,
                        "label": "phase7_field_fillet",
                        "mode": "field",
                        "field_path": field_path,
                        "min_radius_mm": 1.0,
                        "max_radius_mm": 2.8,
                    },
                },
            ],
            timeout=240.0,
        )

    tpms_ok = all(item["ok"] for item in tpms_results)
    solid_variable_ok = _shape_ok(solid_variable)
    geo_tpms_ok = _sequence_ok(geo_tpms)
    volume_ok = _sequence_ok(volume_lattice)
    conformal_ok = _sequence_ok(conformal)
    smooth_ok = _sequence_ok(smooth_boolean)
    voronoi_ok = _sequence_ok(voronoi_fill)
    modulation_ok = _sequence_ok(modulation_step) and _sequence_ok(fillet_step)

    return {
        "crosscheck_gate_7": {
            "passed": bool(
                tpms_ok
                and solid_variable_ok
                and geo_tpms_ok
                and volume_ok
                and conformal_ok
                and smooth_ok
                and voronoi_ok
                and modulation_ok
            ),
            "tpms_render_ok": tpms_ok,
            "solid_variable_tpms_ok": solid_variable_ok,
            "geo_tpms_command_ok": geo_tpms_ok,
            "volume_lattice_ok": volume_ok,
            "conformal_lattice_ok": conformal_ok,
            "smooth_boolean_ok": smooth_ok,
            "voronoi_fill_ok": voronoi_ok,
            "volumetric_modulation_ok": modulation_ok,
        },
        "tpms_probe": {
            "results": tpms_results,
            "solid_variable_shape_id": solid_variable.shape_id,
            "solid_variable_vertex_count": len(solid_variable.mesh.vertices) // 3,
            "solid_variable_face_count": len(solid_variable.mesh.faces) // 3,
        },
        "command_probe": {
            "geo_tpms_final_shape_id": geo_tpms.final_shape_id,
            "volume_lattice_final_shape_id": volume_lattice.final_shape_id,
            "conformal_final_shape_id": conformal.final_shape_id,
            "smooth_boolean_final_shape_id": smooth_boolean.final_shape_id,
            "voronoi_fill_final_shape_id": voronoi_fill.final_shape_id,
            "modulation_final_shape_id": modulation_step.final_shape_id,
            "variable_fillet_final_shape_id": fillet_step.final_shape_id,
            "field_path": field_path,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 7 geometry crosscheck")
    parser.add_argument("--geometry-port", type=int, default=5050)
    parser.add_argument("--start-server", action="store_true")
    parser.add_argument("--keep-processes", action="store_true")
    args = parser.parse_args()

    geometry_server = ManagedGeometryServer()
    started_geometry = False
    try:
        if args.start_server:
            started_geometry = geometry_server.start()

        payload = asyncio.run(run_phase7_crosscheck(geometry_port=args.geometry_port))
        print(json.dumps(payload, indent=2))
    finally:
        if started_geometry and not args.keep_processes:
            geometry_server.stop()


if __name__ == "__main__":
    main()
