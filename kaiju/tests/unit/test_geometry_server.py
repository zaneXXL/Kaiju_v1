from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import grpc

_HERE = Path(__file__).resolve().parent
PROJECT_ROOT = _HERE.parents[1]
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
_GENERATED = AI_BRIDGE_ROOT / "generated"
for path in (_HERE, AI_BRIDGE_ROOT, _GENERATED):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from design_auditor import audit_phase2_design
from diir import available_classes, compile_diir_ex
from performance_predictor import predict_performance

import kaiju_pb2
import kaiju_pb2_grpc


def _positive_int_env(name: str, fallback: int) -> int:
    try:
        value = int(os.getenv(name, str(fallback)))
    except (TypeError, ValueError):
        return fallback
    return value if value > 0 else fallback


GRPC_MESSAGE_LIMIT_BYTES = _positive_int_env("KAIJU_GRPC_MESSAGE_LIMIT_BYTES", 512 * 1024 * 1024)


def _sample_params_for_class(cls: str) -> dict[str, Any]:
    shared_source = {"source": "shape_001", "source_id": "shape_001"}
    sample_map: dict[str, dict[str, Any]] = {
        "component_graph": {
            "components": [
                {"id": "core", "type": "sphere", "params": {"radius_mm": 18}},
                {"id": "cap", "type": "box", "params": {"length_mm": 28, "width_mm": 22, "depth_mm": 18}},
            ],
            "relations": [{"type": "union", "a": "core", "b": "cap"}],
        },
        "assembly": {
            "components": [
                {"id": "base", "type": "box", "params": {"length_mm": 36, "width_mm": 24, "depth_mm": 10}},
                {"id": "boss", "type": "cylinder", "params": {"radius_mm": 6, "length_mm": 18}},
            ],
            "relations": [{"type": "union", "a": "base", "b": "boss"}],
        },
        "composite": {
            "components": [
                {"id": "shell", "type": "pressure_vessel", "params": {"outer_radius_mm": 26, "wall_thickness_mm": 2.5}},
                {"id": "fill", "type": "lattice_sphere", "params": {"outer_radius_mm": 23, "infill": "gyroid"}},
            ],
            "relations": [{"type": "lattice_fill", "container": "shell", "filler": "fill", "wall_thickness_mm": 2.5}],
        },
        "hybrid_assembly": {
            "components": [
                {"id": "hull", "type": "hollow_sphere", "params": {"outer_radius_mm": 28, "wall_thickness_mm": 2.5}},
                {"id": "fill", "type": "lattice_sphere", "params": {"outer_radius_mm": 25, "infill": "voronoi"}},
            ],
            "relations": [{"type": "lattice_fill", "container": "hull", "filler": "fill", "wall_thickness_mm": 2.5}],
        },
        "design": {
            "components": [
                {"id": "body", "type": "box", "params": {"length_mm": 32, "width_mm": 24, "depth_mm": 16}},
                {"id": "cut", "type": "cylinder", "params": {"radius_mm": 6, "length_mm": 20}},
            ],
            "relations": [{"type": "subtract", "base": "body", "tool": "cut"}],
        },
        "lattice_fill": {"source": "shape_001", "lattice_type": "octet", "cell_size_mm": 10.0, "beam_radius_mm": 1.8},
        "volume_lattice": {"source": "shape_001", "lattice_type": "octet", "cell_size_mm": 10.0, "beam_radius_mm": 1.8},
        "voronoi_fill": {"source": "shape_001", "cell_count": 42, "beam_radius_mm": 1.5, "wall_thickness_mm": 2.0},
        "voronoi_infill": {"source": "shape_001", "cell_count": 42, "beam_radius_mm": 1.5, "wall_thickness_mm": 2.0},
        "mesh_to_voxel": shared_source,
        "voxelize": shared_source,
        "extract_shell": {"source": "shape_001", "thickness_mm": 2.0},
        "shell_surface": {"source": "shape_001", "thickness_mm": 2.0},
        "thicken_surface": {"source": "shape_001", "thickness_mm": 2.0},
        "thicken": {"source": "shape_001", "thickness_mm": 2.0},
        "sdf_smooth_union": {"a": "shape_001", "b": "shape_002", "smooth_radius_mm": 3.0},
        "smooth_union": {"a": "shape_001", "b": "shape_002", "smooth_radius_mm": 3.0},
        "sdf_smooth_subtract": {"a": "shape_001", "b": "shape_002", "smooth_radius_mm": 3.0},
        "smooth_subtract": {"a": "shape_001", "b": "shape_002", "smooth_radius_mm": 3.0},
        "sdf_twist": {"source": "shape_001", "twist_angle_deg": 70.0, "height_mm": 40.0},
        "twist": {"source": "shape_001", "twist_angle_deg": 70.0, "height_mm": 40.0},
        "sdf_bend": {"source": "shape_001", "bend_angle_deg": 35.0},
        "bend": {"source": "shape_001", "bend_angle_deg": 35.0},
        "sdf_taper": {"source": "shape_001", "top_scale": 0.35, "bottom_scale": 1.0},
        "sdf_morph": {"a": "shape_001", "b": "shape_002", "t": 0.45},
        "morph": {"a": "shape_001", "b": "shape_002", "t": 0.45},
        "blend_shapes": {"a": "shape_001", "b": "shape_002", "t": 0.45},
        "subdivide": {"source": "shape_001", "levels": 2},
        "subdivision": {"source": "shape_001", "levels": 2},
        "subdivision_surface": {"source": "shape_001", "levels": 2},
        "smooth_mesh": {"source": "shape_001", "levels": 2},
        "external_cad_import": {"model_id": "sample/fixture.step", "target_width_mm": 50.0},
        "cad_import": {"model_id": "sample/fixture.step", "target_width_mm": 50.0},
        "import_model": {"model_id": "sample/fixture.step", "target_width_mm": 50.0},
        "ai.import.external": {"model_id": "sample/fixture.step", "target_width_mm": 50.0},
        "mandelbulb": {"power": 8.0, "iterations": 10, "scale_mm": 40.0, "shell_thickness_mm": 2.0},
        "noise_field": {"noise_type": "perlin", "box_size_mm": 60.0, "amplitude_mm": 8.0, "frequency": 0.08, "octaves": 4},
        "lsystem_branch": {"iterations": 4, "segment_length_mm": 12.0, "branch_angle_deg": 24.0, "beam_radius_mm": 1.8},
        "lsystem_scaffold": {"iterations": 4, "segment_length_mm": 12.0, "branch_angle_deg": 24.0, "beam_radius_mm": 1.8},
        "crystal_growth": {"seed_count": 6, "growth_steps": 12, "branching_factor": 1.6, "beam_radius_mm": 1.6},
        "crystal_lattice": {"seed_count": 6, "growth_steps": 12, "branching_factor": 1.6, "beam_radius_mm": 1.6},
        "supershape": {"preset": "hex", "radius_mm": 28.0, "height_mm": 20.0},
        "gielis_supershape": {"preset": "tri", "radius_mm": 28.0, "height_mm": 20.0},
    }

    if cls in sample_map:
        return sample_map[cls]
    if cls.startswith("gear_pair"):
        return {"teeth_drive": 18, "teeth_driven": 36, "module_mm": 2.0, "thickness_mm": 8.0}
    if "gear" in cls:
        return {"teeth": 24, "module_mm": 2.0, "thickness_mm": 8.0, "bore_diameter_mm": 6.0}
    if "hinge" in cls:
        return {"panel_width_mm": 40.0, "panel_length_mm": 30.0, "panel_thickness_mm": 2.0, "hinge_thickness_mm": 0.6}
    if "snap" in cls or "cantilever" in cls:
        return {"beam_length_mm": 28.0, "beam_width_mm": 10.0, "beam_thickness_mm": 1.6, "hook_height_mm": 4.0}
    return {}


def _build_diir_envelope(cls: str) -> dict[str, Any]:
    return {
        "diir": {
            "class": cls,
            "label": cls.replace("_", " "),
            "p": _sample_params_for_class(cls),
            "material": "pla",
            "mfg": "fdm",
            "quality": "standard",
        }
    }


def compile_catalogue() -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    unsupported_families: Counter[str] = Counter()

    for cls in available_classes():
        env = _build_diir_envelope(cls)
        cmds, warns, errs, gtype, meta = compile_diir_ex(env)
        unsupported = ((meta.get("execution_profile") or {}).get("unsupported_types", []))
        for item in unsupported:
            unsupported_families[item] += 1
        results.append(
            {
                "class": cls,
                "command_count": len(cmds),
                "warning_count": len(warns),
                "error_count": len(errs),
                "geometry_type": gtype,
                "execution_mode": ((meta.get("execution_profile") or {}).get("mode", "")),
                "unsupported_types": unsupported,
                "errors": errs,
            }
        )

    compile_errors = [item for item in results if item["error_count"] > 0]
    modes = Counter(item["execution_mode"] for item in results)
    return {
        "class_count": len(results),
        "compiled_ok": len(results) - len(compile_errors),
        "compile_errors": compile_errors,
        "execution_modes": dict(modes),
        "unsupported_type_families": dict(sorted(unsupported_families.items())),
    }


def audit_plan_probe() -> dict[str, Any]:
    probe = {
        "intent_class": "bracket",
        "material": "pla",
        "mfg": "fdm",
        "parameters": {
            "width_mm": 28.0,
            "height_mm": 18.0,
            "thickness_mm": 2.0,
            "wall_thickness_mm": 1.0,
            "hole_diameter_mm": 8.0,
            "support_required": True,
        },
        "warnings": [
            "wall_thickness_mm raised 1.00→1.6mm (process floor)",
            "overhang_angle_deg=62 exceeds 45deg for process=fdm; supports or reorientation recommended",
        ],
        "gsl_plan": {
            "constraints": [{"kind": "min_wall"}, {"kind": "support_strategy"}],
            "execution_profile": {"mode": "server", "unsupported_types": []},
        },
        "manufacturing_profile": {
            "key": "fdm",
            "min_wall_mm": 1.6,
            "min_feature_mm": 0.8,
            "max_overhang_deg": 45.0,
            "nozzle_mm": 0.4,
            "layer_height_mm": 0.2,
        },
        "material_profile": {
            "key": "pla",
            "family": "polymer",
            "yield_strength_mpa": 55.0,
            "youngs_modulus_gpa": 3.5,
            "max_service_temp_c": 55.0,
        },
    }
    report = asyncio.run(audit_phase2_design(meta=probe))
    plan = report["plan"]
    categories = Counter(finding["category"] for finding in plan.get("findings", []))
    return {
        "status": plan.get("status", ""),
        "finding_count": len(plan.get("findings", [])),
        "categories": dict(categories),
    }


async def live_probe(geometry_port: int) -> dict[str, Any]:
    options = [
        ("grpc.max_receive_message_length", GRPC_MESSAGE_LIMIT_BYTES),
        ("grpc.max_send_message_length", GRPC_MESSAGE_LIMIT_BYTES),
    ]
    channel = grpc.aio.insecure_channel(f"localhost:{geometry_port}", options=options)
    try:
        stub = kaiju_pb2_grpc.KaijuGeometryStub(channel)
        sphere = await stub.CreateSphere(
            kaiju_pb2.CreateSphereRequest(
                radius_mm=18.0,
                label="phase2_probe_sphere",
            )
        )
        meta = {
            "intent_class": "sphere",
            "parameters": {"radius_mm": 18.0},
            "manufacturing_profile": {"key": "fdm", "min_feature_mm": 0.8},
            "material_profile": {"key": "pla", "family": "polymer"},
        }
        audit = await audit_phase2_design(meta=meta, shape_id=sphere.shape_id, geometry_port=geometry_port)
        perf = await predict_performance(sphere.shape_id, meta=meta, geometry_port=geometry_port)
        return {
            "reachable": True,
            "shape_id": sphere.shape_id,
            "geometry_status": (audit.get("geometry") or {}).get("status", ""),
            "plan_status": (audit.get("plan") or {}).get("status", ""),
            "performance_status": perf.status,
            "mass_g": perf.predictions.get("mass_g"),
        }
    except Exception as exc:
        return {"reachable": False, "error": str(exc)}
    finally:
        await channel.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Crosscheck Gate 2 harness for Kaiju Phase 2.")
    parser.add_argument("--geometry-port", type=int, default=5050)
    parser.add_argument("--live", action="store_true", help="Run a live gRPC geometry probe.")
    args = parser.parse_args()

    summary = {
        "catalogue": compile_catalogue(),
        "plan_audit_probe": audit_plan_probe(),
    }
    if args.live:
        summary["live_probe"] = asyncio.run(live_probe(args.geometry_port))

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
