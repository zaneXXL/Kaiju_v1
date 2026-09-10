#!/usr/bin/env python3
"""
Kaiju CAD tools for the Caspian agent.

Bridges Kaiju-specific CAD, import, scheduling, and plugin capabilities into
the Caspian tool registry.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict

import grpc
from tools.registry import registry, tool_error, tool_result

logger = logging.getLogger(__name__)


def _positive_int_env(name: str, fallback: int) -> int:
    try:
        value = int(os.getenv(name, str(fallback)))
    except (TypeError, ValueError):
        return fallback
    return value if value > 0 else fallback


GRPC_MESSAGE_LIMIT_BYTES = _positive_int_env("KAIJU_GRPC_MESSAGE_LIMIT_BYTES", 512 * 1024 * 1024)

_AI_BRIDGE_DIR = Path(__file__).resolve().parent.parent.parent / "ai_bridge"
if str(_AI_BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(_AI_BRIDGE_DIR))
_GENERATED_DIR = _AI_BRIDGE_DIR / "generated"
if str(_GENERATED_DIR) not in sys.path:
    sys.path.insert(0, str(_GENERATED_DIR))

from geometry_client import GeometryGrpcClient


def _run_async(coro):
    """Run async code from a sync tool handler."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(asyncio.run, coro)
            return future.result()
    return asyncio.run(coro)


def _vector3_tuple(value: Any) -> tuple[float, float, float]:
    if isinstance(value, dict):
        return (
            float(value.get("x", 0.0) or 0.0),
            float(value.get("y", 0.0) or 0.0),
            float(value.get("z", 0.0) or 0.0),
        )
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return (float(value[0]), float(value[1]), float(value[2]))
    return (0.0, 0.0, 0.0)


def _json_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        parsed = json.loads(value)
        if isinstance(parsed, dict):
            return parsed
    return {}


def _check_kaiju() -> bool:
    """Check that the Kaiju ai_bridge modules are importable."""
    try:
        from autonomous_design import run_autonomous_design
        from collaborative_cem import run_collaborative_cem
        from diir import compile_diir_ex
        from external_import import import_mesh_source_async
        from multimodal_design import build_multimodal_prompt
        from plugin_system import load_kaiju_plugins
        from scheduler import KaijuScheduler
        from spatial_ai import plan_spatial_edit
        import kaiju_pb2
        import kaiju_pb2_grpc

        load_kaiju_plugins(caspian_registry=registry)
        return all([
            bool(run_autonomous_design),
            bool(run_collaborative_cem),
            bool(compile_diir_ex),
            bool(import_mesh_source_async),
            bool(build_multimodal_prompt),
            bool(KaijuScheduler),
            bool(plan_spatial_edit),
            bool(kaiju_pb2),
            bool(kaiju_pb2_grpc),
        ])
    except ImportError:
        return False


def kaiju_diir_compile(
    diir_class: str,
    label: str,
    params: dict,
    geometry_type: str = "auto",
) -> str:
    """Compile a DIIR envelope into geometry commands."""
    try:
        from diir import compile_diir_ex

        envelope: dict[str, Any] = {
            "diir": {
                "class": diir_class,
                "label": label,
                "p": params,
            }
        }
        if geometry_type != "auto":
            envelope["diir"]["geometry_type"] = geometry_type

        cmds, warnings_list, errors, gtype, meta = compile_diir_ex(envelope)
        if errors:
            return tool_error(f"DIIR compilation errors: {'; '.join(errors)}")
        return tool_result(
            success=True,
            commands=cmds,
            warnings=list(warnings_list),
            geometry_type=gtype,
            meta=meta,
        )
    except Exception as exc:
        return tool_error(f"DIIR compile error: {type(exc).__name__}: {exc}")


def kaiju_diir_catalogue() -> str:
    """Return the DIIR class catalogue."""
    try:
        from diir import diir_prompt_catalogue

        return tool_result(success=True, catalogue=diir_prompt_catalogue())
    except Exception as exc:
        return tool_error(f"Catalogue error: {type(exc).__name__}: {exc}")


def kaiju_knowledge_graph(component: str = "") -> str:
    """Query the Kaiju mechanical component knowledge graph."""
    try:
        from knowledge_graph import load_knowledge_graph

        kg = load_knowledge_graph()
        if component:
            comps, edges = kg.expand_requires(component, depth=3)
            return tool_result(
                success=True,
                component=component,
                requires=sorted(comps - {component.lower()}),
                edges=[
                    {"src": e.src, "rel": e.rel, "dst": e.dst, "note": e.note}
                    for e in edges
                ],
            )
        return tool_result(success=True, prompt_block=kg.to_prompt_block())
    except Exception as exc:
        return tool_error(f"Knowledge graph error: {type(exc).__name__}: {exc}")


def kaiju_geometry_send(command: dict, geometry_port: int = 5050) -> str:
    """Send a geometry command to the Kaiju geometry gRPC server."""
    try:
        import kaiju_pb2
        import kaiju_pb2_grpc
    except ImportError as exc:
        return tool_error(f"gRPC stubs unavailable: {type(exc).__name__}: {exc}")

    try:
        options = [
            ("grpc.max_receive_message_length", GRPC_MESSAGE_LIMIT_BYTES),
            ("grpc.max_send_message_length", GRPC_MESSAGE_LIMIT_BYTES),
        ]
        with grpc.insecure_channel(f"localhost:{geometry_port}", options=options) as channel:
            stub = kaiju_pb2_grpc.KaijuGeometryStub(channel)
            request = kaiju_pb2.ExecuteCommandSequenceRequest(
                commands=[
                    kaiju_pb2.Command(
                        type=command.get("type", ""),
                        params_json=json.dumps(command.get("params", {})),
                    )
                ]
            )
            reply = stub.ExecuteCommandSequence(request, timeout=30.0)
            result = {
                "success": reply.success,
                "error": reply.error,
                "final_shape_id": reply.final_shape_id,
                "final_mesh": {
                    "vertices": list(reply.final_mesh.vertices),
                    "faces": list(reply.final_mesh.faces),
                },
                "steps": [],
            }
            for step in reply.steps:
                step_dict: Dict[str, Any] = {
                    "step": step.step,
                    "command_type": step.command_type,
                    "resolved_params_json": step.resolved_params_json,
                }
                kind = step.WhichOneof("payload")
                if kind == "shape":
                    step_dict["shape"] = {
                        "shape_id": step.shape.shape_id,
                        "label": step.shape.label,
                        "mesh": {
                            "vertices": list(step.shape.mesh.vertices),
                            "faces": list(step.shape.mesh.faces),
                        },
                    }
                elif kind == "properties":
                    step_dict["properties"] = {
                        "shape_id": step.properties.shape_id,
                        "volume_cubic_mm": step.properties.properties.volume_cubic_mm,
                    }
                elif kind == "export_result":
                    step_dict["export_result"] = {
                        "shape_id": step.export_result.shape_id,
                        "format": step.export_result.format,
                        "path": step.export_result.path,
                    }
                elif kind == "ray_cast":
                    step_dict["ray_cast"] = {
                        "shape_id": step.ray_cast.shape_id,
                        "hit": step.ray_cast.hit,
                    }
                result["steps"].append(step_dict)
        return tool_result(success=True, response=result)
    except Exception as exc:
        return tool_error(f"Geometry server error: {type(exc).__name__}: {exc}")


def kaiju_import_external_model(
    source: str,
    *,
    label: str = "",
    geometry_port: int = 5050,
    auto_scale_to_standards: bool = True,
    target_longest_dimension_mm: float = 0.0,
    center_on_origin: bool = True,
    translation_mm: Any = None,
    smoothen_mm: float = 0.0,
) -> str:
    """Import STL/OBJ/3MF/STEP from disk or URL into the Kaiju geometry server."""
    try:
        from external_import import import_mesh_source_async

        result = _run_async(
            import_mesh_source_async(
                source,
                label=label,
                geometry_port=geometry_port,
                auto_scale_to_standards=auto_scale_to_standards,
                target_longest_dimension_mm=target_longest_dimension_mm,
                center_on_origin=center_on_origin,
                translation_mm=_vector3_tuple(translation_mm),
                smoothen_mm=smoothen_mm,
            )
        )
        return tool_result(result)
    except Exception as exc:
        return tool_error(f"External import error: {type(exc).__name__}: {exc}")


def kaiju_search_external_cad(query: str, site: str = "grabcad", download: bool = False) -> str:
    """Search a CAD site with the browser harness and return the search result page metadata."""
    try:
        from tools.browser_harness_tool import CAD_SEARCH_SITES, harness_search_cad

        if site in CAD_SEARCH_SITES:
            result = harness_search_cad(query=query, site=site, download=download)
            try:
                parsed = json.loads(result)
            except Exception:
                parsed = {}
            if isinstance(parsed, dict) and not parsed.get("error"):
                return result
    except Exception as exc:
        logger.warning("Browser harness CAD search fallback engaged: %s", exc)

    search_sites = {
        "grabcad": "https://grabcad.com/library?query={query}",
        "thingiverse": "https://www.thingiverse.com/search?q={query}",
        "3dfindit": "https://www.3dfindit.com/en/search/?q={query}",
        "tracepartsonline": "https://www.traceparts.com/en/search/traceparts?s={query}",
    }
    if site not in search_sites:
        return tool_error(f"Unknown site '{site}'.")
    url = search_sites[site].format(query=query.replace(" ", "+"))
    return tool_result(
        success=True,
        site=site,
        query=query,
        url=url,
        note="Browser harness search was unavailable, so a direct search URL was returned.",
    )


def kaiju_schedule_optimization(
    job_type: str,
    *,
    deadline_minutes: float = 30.0,
    max_iterations: int = 2,
    geometry_port: int = 5050,
    job_args: dict[str, Any] | None = None,
) -> str:
    """Run a Phase 5 scheduled optimization loop."""
    try:
        from scheduler import KaijuScheduler

        report = _run_async(
            KaijuScheduler(geometry_port=geometry_port).run(
                job_type,
                deadline_minutes=deadline_minutes,
                max_iterations=max_iterations,
                **(job_args or {}),
            )
        )
        return tool_result(success=True, report=report.to_dict())
    except Exception as exc:
        return tool_error(f"Scheduler error: {type(exc).__name__}: {exc}")


def kaiju_plugin_inventory() -> str:
    """Return discovered Kaiju plugins and their registered extensions."""
    try:
        from plugin_system import load_kaiju_plugins

        return tool_result(load_kaiju_plugins(caspian_registry=registry))
    except Exception as exc:
        return tool_error(f"Plugin inventory error: {type(exc).__name__}: {exc}")


def kaiju_autonomous_design(prompt: str, geometry_port: int = 5050) -> str:
    """Run the Phase 8 autonomous design pipeline from a natural-language prompt."""
    try:
        from autonomous_design import run_autonomous_design

        result = _run_async(run_autonomous_design(prompt, geometry_port=geometry_port))
        return tool_result(success=True, result=result.to_dict())
    except Exception as exc:
        return tool_error(f"Autonomous design error: {type(exc).__name__}: {exc}")


def kaiju_multimodal_design(prompt: str = "", asset_paths: Any = None, geometry_port: int = 5050) -> str:
    """Run the multimodal design pipeline from text plus image/audio/text assets."""
    try:
        from autonomous_design import run_autonomous_design
        from multimodal_design import build_multimodal_prompt

        paths: list[str] = []
        if isinstance(asset_paths, str) and asset_paths.strip():
            paths = [asset_paths.strip()]
        elif isinstance(asset_paths, list):
            paths = [str(item).strip() for item in asset_paths if str(item).strip()]

        bundle = build_multimodal_prompt(prompt, paths)
        result = _run_async(
            run_autonomous_design(
                bundle.combined_prompt,
                geometry_port=geometry_port,
                multimodal=bundle.to_dict(),
            )
        )
        return tool_result(success=True, bundle=bundle.to_dict(), result=result.to_dict())
    except Exception as exc:
        return tool_error(f"Multimodal design error: {type(exc).__name__}: {exc}")


def kaiju_spatial_edit(instruction: str, selection: dict[str, Any], geometry_port: int = 5050) -> str:
    """Apply a Blue Selector regional edit to a selected shape."""
    try:
        from spatial_ai import plan_spatial_edit, spatial_selection_from_payload

        planned = plan_spatial_edit(instruction, spatial_selection_from_payload(selection))
        response = _run_async(
            GeometryGrpcClient(port=geometry_port).__aenter__()
        )
        try:
            reply = _run_async(response.execute_command_sequence(planned["commands"], timeout=120.0))
            payload = {
                "summary": planned["summary"],
                "selection": planned["selection"],
                "commands": planned["commands"],
                "success": bool(getattr(reply, "success", False)),
                "final_shape_id": getattr(reply, "final_shape_id", ""),
            }
            return tool_result(success=True, result=payload)
        finally:
            _run_async(response.close())
    except Exception as exc:
        return tool_error(f"Spatial edit error: {type(exc).__name__}: {exc}")


def kaiju_collaborative_cem(prompt: str, geometry_port: int = 5050) -> str:
    """Run the collaborative multi-CEM chain for propulsion, cooling, and structural validation."""
    try:
        from collaborative_cem import run_collaborative_cem

        report = _run_async(run_collaborative_cem(prompt, geometry_port=geometry_port))
        return tool_result(success=True, report=report.to_dict())
    except Exception as exc:
        return tool_error(f"Collaborative CEM error: {type(exc).__name__}: {exc}")


KAIJU_DIIR_COMPILE_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_diir_compile",
    "description": (
        "Compile a DIIR (Design Intent IR) envelope into executable geometry commands. "
        "Provide the DIIR class name, a label, and the numeric parameters."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "diir_class": {"type": "string", "description": "DIIR class name"},
            "label": {"type": "string", "description": "Human-readable label"},
            "params": {"type": "object", "description": "Numeric parameters"},
            "geometry_type": {
                "type": "string",
                "enum": ["auto", "parametric", "voxel", "hybrid"],
                "default": "auto",
            },
        },
        "required": ["diir_class", "label", "params"],
    },
}

KAIJU_DIIR_CATALOGUE_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_diir_catalogue",
    "description": "Return the full catalogue of available DIIR design templates and their parameters.",
    "parameters": {"type": "object", "properties": {}},
}

KAIJU_KNOWLEDGE_GRAPH_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_knowledge_graph",
    "description": (
        "Query the mechanical component knowledge graph. Pass a component name "
        "to expand its dependencies, or call with no arguments for the full graph prompt block."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "component": {"type": "string", "description": "Component to expand", "default": ""},
        },
    },
}

KAIJU_GEOMETRY_SEND_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_geometry_send",
    "description": (
        "Send a geometry command to the Kaiju C#/C++ geometry server. "
        "The command is a JSON object with 'type' and 'params' fields."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "command": {"type": "object", "description": "Geometry command JSON"},
            "geometry_port": {"type": "integer", "default": 5050},
        },
        "required": ["command"],
    },
}

KAIJU_IMPORT_EXTERNAL_MODEL_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_import_external_model",
    "description": (
        "Import an external STL, OBJ, 3MF, or STEP model from a local path or URL, "
        "auto-normalize it to binary STL, and voxelize it through the Kaiju geometry server."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "source": {"type": "string", "description": "Local file path or direct URL to the external model"},
            "label": {"type": "string", "default": ""},
            "geometry_port": {"type": "integer", "default": 5050},
            "auto_scale_to_standards": {"type": "boolean", "default": True},
            "target_longest_dimension_mm": {"type": "number", "default": 0.0},
            "center_on_origin": {"type": "boolean", "default": True},
            "translation_mm": {
                "type": "object",
                "description": "Optional translation after centering",
                "properties": {
                    "x": {"type": "number"},
                    "y": {"type": "number"},
                    "z": {"type": "number"},
                },
            },
            "smoothen_mm": {"type": "number", "default": 0.0},
        },
        "required": ["source"],
    },
}

KAIJU_SEARCH_EXTERNAL_CAD_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_search_external_cad",
    "description": "Search GrabCAD, Thingiverse, or similar CAD catalogues with the browser harness.",
    "parameters": {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "site": {
                "type": "string",
                "enum": ["grabcad", "thingiverse", "3dfindit", "tracepartsonline"],
                "default": "grabcad",
            },
            "download": {"type": "boolean", "default": False},
        },
        "required": ["query"],
    },
}

KAIJU_SCHEDULE_OPTIMIZATION_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_schedule_optimization",
    "description": (
        "Run a scheduled Kaiju optimization job that iterates until convergence or a deadline. "
        "Supports built-in job types plus plugin-provided CEM jobs."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "job_type": {"type": "string"},
            "deadline_minutes": {"type": "number", "default": 30.0},
            "max_iterations": {"type": "integer", "default": 2},
            "geometry_port": {"type": "integer", "default": 5050},
            "job_args": {"type": "object", "default": {}},
        },
        "required": ["job_type"],
    },
}

KAIJU_PLUGIN_INVENTORY_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_plugin_inventory",
    "description": "List all auto-discovered Kaiju plugins, manifests, DIIR extensions, tools, and simulation bridges.",
    "parameters": {"type": "object", "properties": {}},
}

KAIJU_AUTONOMOUS_DESIGN_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_autonomous_design",
    "description": "Run Kaiju's autonomous engineering pipeline from a natural-language prompt.",
    "parameters": {
        "type": "object",
        "properties": {
            "prompt": {"type": "string"},
            "geometry_port": {"type": "integer", "default": 5050},
        },
        "required": ["prompt"],
    },
}

KAIJU_MULTIMODAL_DESIGN_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_multimodal_design",
    "description": "Run Kaiju's multimodal design pipeline from text plus sketch/image/audio assets.",
    "parameters": {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "default": ""},
            "asset_paths": {
                "type": "array",
                "items": {"type": "string"},
                "default": [],
            },
            "geometry_port": {"type": "integer", "default": 5050},
        },
    },
}

KAIJU_SPATIAL_EDIT_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_spatial_edit",
    "description": "Apply a Blue Selector regional edit to a selected Kaiju shape.",
    "parameters": {
        "type": "object",
        "properties": {
            "instruction": {"type": "string"},
            "selection": {"type": "object"},
            "geometry_port": {"type": "integer", "default": 5050},
        },
        "required": ["instruction", "selection"],
    },
}

KAIJU_COLLABORATIVE_CEM_SCHEMA: Dict[str, Any] = {
    "name": "kaiju_collaborative_cem",
    "description": "Chain Kaiju Rocket Nozzle, Heat Exchanger, and Structural CEMs autonomously.",
    "parameters": {
        "type": "object",
        "properties": {
            "prompt": {"type": "string"},
            "geometry_port": {"type": "integer", "default": 5050},
        },
        "required": ["prompt"],
    },
}


registry.register(
    name="kaiju_diir_compile",
    toolset="kaiju-cad",
    schema=KAIJU_DIIR_COMPILE_SCHEMA,
    handler=lambda args, **kw: kaiju_diir_compile(
        diir_class=args.get("diir_class", ""),
        label=args.get("label", ""),
        params=args.get("params", {}),
        geometry_type=args.get("geometry_type", "auto"),
    ),
    check_fn=_check_kaiju,
    emoji="CAD",
)

registry.register(
    name="kaiju_diir_catalogue",
    toolset="kaiju-cad",
    schema=KAIJU_DIIR_CATALOGUE_SCHEMA,
    handler=lambda args, **kw: kaiju_diir_catalogue(),
    check_fn=_check_kaiju,
    emoji="CAD",
)

registry.register(
    name="kaiju_knowledge_graph",
    toolset="kaiju-cad",
    schema=KAIJU_KNOWLEDGE_GRAPH_SCHEMA,
    handler=lambda args, **kw: kaiju_knowledge_graph(component=args.get("component", "")),
    check_fn=_check_kaiju,
    emoji="CAD",
)

registry.register(
    name="kaiju_geometry_send",
    toolset="kaiju-cad",
    schema=KAIJU_GEOMETRY_SEND_SCHEMA,
    handler=lambda args, **kw: kaiju_geometry_send(
        command=args.get("command", {}),
        geometry_port=args.get("geometry_port", 5050),
    ),
    check_fn=_check_kaiju,
    emoji="CAD",
)

registry.register(
    name="kaiju_import_external_model",
    toolset="kaiju-cad",
    schema=KAIJU_IMPORT_EXTERNAL_MODEL_SCHEMA,
    handler=lambda args, **kw: kaiju_import_external_model(
        source=args.get("source", ""),
        label=args.get("label", ""),
        geometry_port=args.get("geometry_port", 5050),
        auto_scale_to_standards=bool(args.get("auto_scale_to_standards", True)),
        target_longest_dimension_mm=float(args.get("target_longest_dimension_mm", 0.0) or 0.0),
        center_on_origin=bool(args.get("center_on_origin", True)),
        translation_mm=args.get("translation_mm"),
        smoothen_mm=float(args.get("smoothen_mm", 0.0) or 0.0),
    ),
    check_fn=_check_kaiju,
    emoji="CAD",
)

registry.register(
    name="kaiju_search_external_cad",
    toolset="kaiju-cad",
    schema=KAIJU_SEARCH_EXTERNAL_CAD_SCHEMA,
    handler=lambda args, **kw: kaiju_search_external_cad(
        query=args.get("query", ""),
        site=args.get("site", "grabcad"),
        download=bool(args.get("download", False)),
    ),
    check_fn=_check_kaiju,
    emoji="CAD",
)

registry.register(
    name="kaiju_schedule_optimization",
    toolset="kaiju-cad",
    schema=KAIJU_SCHEDULE_OPTIMIZATION_SCHEMA,
    handler=lambda args, **kw: kaiju_schedule_optimization(
        job_type=args.get("job_type", ""),
        deadline_minutes=float(args.get("deadline_minutes", 30.0) or 30.0),
        max_iterations=int(args.get("max_iterations", 2) or 2),
        geometry_port=int(args.get("geometry_port", 5050) or 5050),
        job_args=_json_dict(args.get("job_args", {})),
    ),
    check_fn=_check_kaiju,
    emoji="CAD",
)

registry.register(
    name="kaiju_plugin_inventory",
    toolset="kaiju-cad",
    schema=KAIJU_PLUGIN_INVENTORY_SCHEMA,
    handler=lambda args, **kw: kaiju_plugin_inventory(),
    check_fn=_check_kaiju,
    emoji="CAD",
)

registry.register(
    name="kaiju_autonomous_design",
    toolset="kaiju-cad",
    schema=KAIJU_AUTONOMOUS_DESIGN_SCHEMA,
    handler=lambda args, **kw: kaiju_autonomous_design(
        prompt=args.get("prompt", ""),
        geometry_port=int(args.get("geometry_port", 5050) or 5050),
    ),
    check_fn=_check_kaiju,
    emoji="CAD",
)

registry.register(
    name="kaiju_multimodal_design",
    toolset="kaiju-cad",
    schema=KAIJU_MULTIMODAL_DESIGN_SCHEMA,
    handler=lambda args, **kw: kaiju_multimodal_design(
        prompt=args.get("prompt", ""),
        asset_paths=args.get("asset_paths", []),
        geometry_port=int(args.get("geometry_port", 5050) or 5050),
    ),
    check_fn=_check_kaiju,
    emoji="CAD",
)

registry.register(
    name="kaiju_spatial_edit",
    toolset="kaiju-cad",
    schema=KAIJU_SPATIAL_EDIT_SCHEMA,
    handler=lambda args, **kw: kaiju_spatial_edit(
        instruction=args.get("instruction", ""),
        selection=_json_dict(args.get("selection", {})),
        geometry_port=int(args.get("geometry_port", 5050) or 5050),
    ),
    check_fn=_check_kaiju,
    emoji="CAD",
)

registry.register(
    name="kaiju_collaborative_cem",
    toolset="kaiju-cad",
    schema=KAIJU_COLLABORATIVE_CEM_SCHEMA,
    handler=lambda args, **kw: kaiju_collaborative_cem(
        prompt=args.get("prompt", ""),
        geometry_port=int(args.get("geometry_port", 5050) or 5050),
    ),
    check_fn=_check_kaiju,
    emoji="CAD",
)


try:
    from plugin_system import load_kaiju_plugins

    load_kaiju_plugins(caspian_registry=registry)
except Exception as exc:
    logger.warning("Kaiju plugin load failed during tool initialization: %s", exc)
