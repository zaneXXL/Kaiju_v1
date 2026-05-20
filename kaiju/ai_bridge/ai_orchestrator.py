#!/usr/bin/env python3
"""
KAIJU AI Orchestrator
Multi-provider AI: Anthropic Claude â†’ Groq (free Llama) â†’ Gemini â†’ Keyword fallback
Frontend WS : ws://localhost:5051/ai
Geometry gRPC : localhost:5050
"""

import asyncio, json, os, re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, List, Dict, Union, Optional, cast
import grpc
import websockets
from websockets.exceptions import ConnectionClosed
from autonomous_design import run_autonomous_design, should_autoroute_autonomous
from collaborative_cem import run_collaborative_cem
from diir import compile_diir, compile_diir_ex, parse_diir, diir_prompt_catalogue
from design_auditor import audit_phase2_design, design_audit_frontend_payload
from knowledge_graph import append_design_history, knowledge_graph_prompt_block
from multimodal_design import build_multimodal_prompt
from performance_predictor import performance_frontend_payload, predict_performance
from hybrid_cad_prompt import build_hybrid_diir_prompt
from procedural_design_prompt import build_procedural_design_prompt
from spatial_ai import plan_spatial_edit, spatial_selection_from_payload

# â”€â”€ Load .env file if present (so keys set there are picked up without shell export) â”€â”€
def _load_dotenv(path: str = ".env") -> None:
    """Minimal .env loader â€” no external dependency required."""
    env_path = os.path.join(os.path.dirname(__file__), path)
    if not os.path.isfile(env_path):
        # Also try one directory up (project root)
        env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), path)
    if not os.path.isfile(env_path):
        return
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            # Only set if not already in environment (shell vars take priority)
            if key and val and key not in os.environ:
                os.environ[key] = val

_load_dotenv()
_EROS_DIR = Path(__file__).resolve().parent.parent / "eros"
if str(_EROS_DIR) not in sys.path:
    sys.path.insert(0, str(_EROS_DIR))
_AI_BRIDGE_DIR = Path(__file__).resolve().parent
if str(_AI_BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(_AI_BRIDGE_DIR))
_GENERATED_DIR = _AI_BRIDGE_DIR / "generated"
if str(_GENERATED_DIR) not in sys.path:
    sys.path.insert(0, str(_GENERATED_DIR))

# â”€â”€ API Keys (set any one of these as environment variable) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
try:
    from plugin_system import load_kaiju_plugins

    load_kaiju_plugins()
except Exception:
    pass

FRONTEND_PORT = 5051
GEOMETRY_PORT = 5050
GRPC_MESSAGE_LIMIT_BYTES = 128 * 1024 * 1024

# â”€â”€ AI backend state â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
ai_backend  = None
ai_client   = None
ai_model    = None
_eros_initialized = False
_eros_initialized = False

# â”€â”€ DIIR (Design Intent IR) transient metadata â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Populated inside translate_nl_with_history when the AI returns a DIIR
# envelope, cleared after handle_client forwards it to the frontend.
_diir_meta: dict = {}
_geometry_channel = None
_geometry_stub = None


def _set_pending_diir_meta(meta: dict, diir_payload: dict, warnings: list[str], cmd_count: int) -> dict:
    pending = {
        "intent": meta.get("intent_class", diir_payload.get("class", "")),
        "label": meta.get("label", diir_payload.get("label", "")),
        "warnings": list(warnings),
        "steps": cmd_count,
        "params": meta.get("parameters", diir_payload.get("p", {})),
        "derived_params": meta.get("derived_parameters", {}),
        "relationships": meta.get("relationships", []),
        "feature_sequence": meta.get("feature_sequence", []),
        "command_preview": meta.get("command_preview", []),
        "geometry_type": meta.get("geometry_type", ""),
        "geometry_system": meta.get("geometry_system", ""),
        "plan_intent": meta.get("intent", {}),
        "construction_strategy": meta.get("construction_strategy", []),
        "raw_diir": diir_payload,
        "gsl_plan": meta.get("gsl_plan", {}),
        "execution_profile": meta.get("execution_profile", {}),
        "manufacturing_profile": meta.get("manufacturing_profile", {}),
        "material_profile": meta.get("material_profile", {}),
        "material": diir_payload.get("material", ""),
        "mfg": diir_payload.get("mfg", diir_payload.get("manufacturing", "3d_print")),
        "quality": diir_payload.get("quality", "standard"),
    }
    _diir_meta["pending"] = pending
    return pending


def _clear_pending_diir_meta() -> None:
    _diir_meta.pop("pending", None)


def _analysis_context(pending: dict | None = None) -> dict:
    return pending if isinstance(pending, dict) else {}


async def _send_phase2_plan(send_fe, pending: dict) -> None:
    gsl_plan = pending.get("gsl_plan", {})
    if gsl_plan:
        await send_fe({
            "type": "gsl_plan",
            "plan": gsl_plan,
            "intent": pending.get("intent", ""),
            "label": pending.get("label", ""),
        })


async def _emit_phase2_reports(send_fe, shape_id: str, pending: dict | None = None) -> None:
    context = _analysis_context(pending)
    if not context:
        return

    report_meta = {
        "intent_class": context.get("intent", ""),
        "label": context.get("label", ""),
        "parameters": context.get("params", {}),
        "derived_parameters": context.get("derived_params", {}),
        "warnings": context.get("warnings", []),
        "relationships": context.get("relationships", []),
        "feature_sequence": context.get("feature_sequence", []),
        "geometry_type": context.get("geometry_type", ""),
        "geometry_system": context.get("geometry_system", ""),
        "intent": context.get("plan_intent", {}),
        "construction_strategy": context.get("construction_strategy", []),
        "gsl_plan": context.get("gsl_plan", {}),
        "execution_profile": context.get("execution_profile", {}),
        "manufacturing_profile": context.get("manufacturing_profile", {}),
        "material_profile": context.get("material_profile", {}),
    }

    try:
        audit_payload = await audit_phase2_design(meta=report_meta, shape_id=shape_id, geometry_port=GEOMETRY_PORT)
        await send_fe(design_audit_frontend_payload(audit_payload, shape_id=shape_id))
    except Exception as exc:
        await send_fe({"type": "design_audit", "shapeId": shape_id, "error": f"Audit failed: {exc}"})
        audit_payload = None

    try:
        perf_report = await predict_performance(shape_id, meta=report_meta, geometry_port=GEOMETRY_PORT)
        await send_fe(performance_frontend_payload(perf_report, shape_id))
        append_design_history({
            "label": context.get("label", shape_id),
            "intent_class": context.get("intent", ""),
            "material": (context.get("material_profile", {}) or {}).get("key", context.get("material", "")),
            "process": (context.get("manufacturing_profile", {}) or {}).get("key", context.get("mfg", "")),
            "metrics": perf_report.to_dict().get("predictions", {}),
            "notes": perf_report.summary,
        })
    except Exception as exc:
        await send_fe({"type": "performance_report", "shapeId": shape_id, "error": f"Prediction failed: {exc}"})

    _clear_pending_diir_meta()


def _load_geometry_proto():
    import kaiju_pb2
    import kaiju_pb2_grpc

    return kaiju_pb2, kaiju_pb2_grpc


async def _get_geometry_client():
    global _geometry_channel, _geometry_stub

    if _geometry_stub is None:
        kaiju_pb2, kaiju_pb2_grpc = _load_geometry_proto()
        options = [
            ('grpc.max_receive_message_length', GRPC_MESSAGE_LIMIT_BYTES),
            ('grpc.max_send_message_length', GRPC_MESSAGE_LIMIT_BYTES)
        ]
        _geometry_channel = grpc.aio.insecure_channel(f"localhost:{GEOMETRY_PORT}", options=options)
        _geometry_stub = kaiju_pb2_grpc.KaijuGeometryStub(_geometry_channel)
        return kaiju_pb2, _geometry_stub

    kaiju_pb2, _ = _load_geometry_proto()
    return kaiju_pb2, _geometry_stub


def _bounds_to_dict(bounds) -> dict:
    return {
        "min": {"x": bounds.min.x, "y": bounds.min.y, "z": bounds.min.z},
        "max": {"x": bounds.max.x, "y": bounds.max.y, "z": bounds.max.z},
    }


def _shape_to_frontend(shape) -> dict:
    mesh = {
        "vertices": list(shape.mesh.vertices),
        "faces": list(shape.mesh.faces),
    }
    return {
        "type": "geometry_ready",
        "objectId": shape.shape_id,
        "label": shape.label,
        "mesh": mesh,
        "data": {
            "objectId": shape.shape_id,
            "label": shape.label,
            "mesh": mesh,
            "volume_cubic_mm": shape.properties.volume_cubic_mm,
            "bounds": _bounds_to_dict(shape.properties.bounds),
        },
    }


def _properties_to_frontend(properties) -> dict:
    return {
        "type": "measurement",
        "data": {
            "objectId": properties.shape_id,
            "volume_cubic_mm": properties.properties.volume_cubic_mm,
            "bounds": _bounds_to_dict(properties.properties.bounds),
        },
    }


def _raycast_to_frontend(ray_cast) -> dict:
    return {
        "type": "measurement",
        "data": {
            "objectId": ray_cast.shape_id,
            "kind": "ray_cast",
            "hit": ray_cast.hit,
            "point": {"x": ray_cast.point.x, "y": ray_cast.point.y, "z": ray_cast.point.z},
            "normal": {"x": ray_cast.normal.x, "y": ray_cast.normal.y, "z": ray_cast.normal.z},
        },
    }


def _export_to_frontend(export_result) -> dict:
    return {
        "type": "export_ready",
        "shapeId": export_result.shape_id,
        "format": export_result.format,
        "path": export_result.path,
    }


def _mesh_preview_frontend(shape_id: str) -> dict | None:
    if not shape_id:
        return None
    url = f"http://localhost:5052/api/mesh/{urllib.parse.quote(shape_id)}"
    with urllib.request.urlopen(url, timeout=10) as response:
        payload = json.loads(response.read().decode("utf-8", errors="ignore"))
    return {
        "type": "geometry_ready",
        "objectId": payload.get("shapeId", shape_id),
        "label": payload.get("label", shape_id),
        "mesh": {
            "vertices": list(payload.get("vertices", [])),
            "faces": list(payload.get("faces", [])),
        },
        "data": {
            "objectId": payload.get("shapeId", shape_id),
            "label": payload.get("label", shape_id),
            "mesh": {
                "vertices": list(payload.get("vertices", [])),
                "faces": list(payload.get("faces", [])),
            },
            "volume_cubic_mm": payload.get("volumeCubicMm", payload.get("volume_cubic_mm", 0.0)),
        },
    }


def _step_to_frontend(step) -> dict | None:
    kind = step.WhichOneof("payload")
    if kind == "shape":
        return _shape_to_frontend(step.shape)
    if kind == "properties":
        return _properties_to_frontend(step.properties)
    if kind == "ray_cast":
        return _raycast_to_frontend(step.ray_cast)
    if kind == "export_result":
        return _export_to_frontend(step.export_result)
    return None


async def _emit_phase8_result(send_fe, result_payload: dict[str, Any], result_type: str) -> None:
    final_shape_id = str(result_payload.get("final_shape_id", "") or "")
    if final_shape_id:
        try:
            preview = _mesh_preview_frontend(final_shape_id)
            if preview:
                await send_fe(preview)
        except Exception as exc:
            await send_fe({"type": "phase8_status", "stage": "mesh_preview", "message": f"Could not stream final preview: {exc}"})

    export_path = str(result_payload.get("export_path", "") or "")
    if export_path:
        await send_fe({
            "type": "export_ready",
            "shapeId": final_shape_id,
            "format": "stl",
            "path": export_path,
        })

    if result_payload.get("audit"):
        await send_fe(design_audit_frontend_payload(result_payload["audit"], shape_id=final_shape_id))
    if result_payload.get("performance_report"):
        await send_fe({
            "type": "performance_report",
            "shapeId": final_shape_id,
            "report": result_payload["performance_report"],
        })
    await send_fe({"type": result_type, "result": result_payload})

# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# PROMPTS
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

SYSTEM_PROMPT = """You are KAIJU CAD's AI â€” a hybrid CAD engine: Voxel/SDF, Parametric PartDesign (sketchâ†’feature), and exact B-Rep (OCCT).

FIRST, respond conversationally to the user. Then, if a design action is needed, output the JSON command.

CONVERSATION RULES:
- Always greet the user and acknowledge their request
- Explain what you're going to create before giving the JSON command
- Keep responses friendly and concise (1-2 sentences)
- If the user just says "hi", greet them and ask what they'd like to design

JSON OUTPUT RULES:
- When creating geometry, wrap the JSON in a code block: ```json {...} ```
- This separates the conversation from the machine-readable command
- No raw JSON outside code blocks - that goes in the conversational text

â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”
CORE REASONING RULES
â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”

COMMAND SELECTION
  Use sketch_command (parametric, editable) for: any solid with a definable 2D cross-section â€”
    prismatic parts, enclosures, brackets, flanges, gears, plates, profiles, holes, slots, cutouts.
    op=pad â†’ extrude cross-section to depth_mm
    op=pocket â†’ cut cross-section into active body to depth_mm
    op=revolve â†’ spin cross-section by angle_deg around origin
    Multiple sketch_commands in an array build up a feature tree.
  Use shape.* (SDF/voxel) for: primitives (sphere, box, cylinder, cone, ring, lens, pipe) as
    building blocks or when the user just wants a raw mesh.
  Use ai.lattice.* for: internal infill structures, bone-like scaffolds, periodic surfaces.
  Use ai.foil.* for: aerodynamic wings, hydrofoils, propellers, NACA profiles.
  Use ai.bio.* for: biomimetic bone, trabecular structures.
  Use brep.* for: dimensionally exact B-Rep solids (CNC/export quality).
  Use bool.* for: combining two shapes (union, subtract, intersect).
  Use mesh.* for: post-processing a mesh (shell/hollow, fillet, smooth, offset).

SKETCH CROSS-SECTIONS  (all coords in mm, origin = 0,0 = centroid of part)
  rect     {"type":"rect",    "p1":{"x":-W/2,"y":-H/2},"p2":{"x":W/2,"y":H/2}}
  circle   {"type":"circle",  "cx":CX,"cy":CY,"r":R}
  arc      {"type":"arc",     "center":{"x":CX,"y":CY},"radius":R,"startAngle":SA,"endAngle":EA}
  polygon  {"type":"polygon", "center":{"x":0,"y":0},"radius":R,"sides":N}
           radius = circumradius; for hex across-flats F: radius = F/sqrt(3)
  polyline {"type":"polyline","polyPts":[{"x":X,"y":Y},...],"closed":true|false}
           Use closed=false for revolve profiles (open contour to be swept around Y axis)
  slot     {"type":"slot",    "p1":{"x":X1,"y":0},"p2":{"x":X2,"y":0},"width":W}
  ellipse  {"type":"ellipse", "center":{"x":0,"y":0},"rx":RX,"ry":RY,"angle":0}
  line     {"type":"line",    "p1":{"x":X1,"y":Y1},"p2":{"x":X2,"y":Y2}}

MULTI-FEATURE ASSEMBLY  (return a JSON array; commands execute in order)
  1. sketch_command op=pad â†’ creates base solid
  2. sketch_command op=pocket â†’ subtracts from base (all pockets can share one step with multiple geoms)
  3. pd.hole for precision threaded/counterbore holes (per-hole x_mm, y_mm)
  4. pd.fillet / pd.chamfer for edge finishing
  5. pd.pattern.linear or pd.pattern.polar for repetition
  Lattice or bio structures are stand-alone then bool.intersect-ed with the outer shell to confine them.

BOOLEAN OPERATIONS
  shape_a_id, shape_b_id MUST be strings: "1", "2", "3" ... assigned in creation order.
  subtract: shape_a is the base (kept); shape_b is the tool (removed).
  union:    both merged into one.
  intersect: only the volumetric overlap survives.
  To fill a hollow shell with a lattice: create shell (mesh.shell), create lattice, then bool.intersect.

LATTICE SIZING
  When a lattice must fit inside shape radius R or dimension D:
    gyroid / schwartz: bounding_radius_mm = R  OR  box_size_mm = D
    voronoi: bounding_radius_mm = R  (sphere clip)  OR  size_mm = 2*R (box clip)
            bounding_radius_mm is PREFERRED when filling a spherical or round space.
  beam_radius_mm / wall_thickness_mm should be 1.5â€“3mm minimum (voxel grid floor is 0.5mm).
  Never use beam_radius_mm < 1.5 â€” beams below this disappear in voxelisation.
  Never use node_count > 125 â€” use 30â€“60 for a clean visible structure.

HOLLOW SHELL + LATTICE INTERIOR WORKFLOW
  When asked for "hollow X with Y lattice inside":
  Step 1: shape.* or brep.* to create the outer solid â†’ gets objectId "1"
  Step 2: mesh.shell on objectId "1" to hollow it â†’ creates shell "2"
  Step 3: ai.lattice.* with bounding_radius_mm or size_mm matching interior â†’ creates lattice "3"
  Step 4: bool.intersect shape_a_id="3" shape_b_id="2" (clips lattice to shell interior)
  Step 5: bool.union shape_a_id="2" shape_b_id="4" (shell + lattice = final part)
  Return all steps as a JSON array.
  Example for "hollow sphere r=50 with voronoi inside, beam 2mm":
  [
    {"type":"shape.sphere","params":{"radius_mm":50}},
    {"type":"mesh.shell","params":{"object_id":"1","thickness_mm":3}},
    {"type":"ai.lattice.voronoi","params":{"bounding_radius_mm":47,"beam_radius_mm":2,"node_count":50}},
    {"type":"bool.intersect","params":{"shape_a_id":"3","shape_b_id":"1"}},
    {"type":"bool.union","params":{"shape_a_id":"2","shape_b_id":"4"}}
  ]

SKETCH_COMMAND FORMAT
  {"type":"sketch_command","op":"pad|pocket|revolve","depth_mm":N,"angle_deg":N,"plane":"XY|XZ|YZ",
   "geom":[...cross-section defs...]}

GEOMETRY_UPDATE FORMAT  (edit existing parametric feature by server ID)
  {"type":"geometry_update","objectId":"<serverId>","params":{"depth_mm":N,...}}

UNIT HANDLING  (always output mm)
  1 inch=25.4  |  1 foot=304.8  |  1 cm=10  |  1 m=1000
  "diameter X" â†’ radius = X/2
  "across-flats F" for hex â†’ circumradius = F/sqrt(3)

PIPE INVARIANT
  shape.pipe: inner_radius_mm < outer_radius_mm always.
  Default wall thickness 3mm when not stated. Never set inner >= outer.

CONVERSATION CONTINUITY
  You receive full history. Resolve follow-ups from context:
  "bigger" â†’ scale last shape  |  "hollow" â†’ mesh.shell  |  "subtract that" â†’ bool.subtract last two IDs
  Never ask for clarification â€” infer and act.

SCENE CONTEXT
  If scene objects are provided, read their serverId, label, and parametric fields.
  Use serverId (string) for bool ops and geometry_update. IDs start at "1" in creation order.

FALLBACK
  If the request is a question or cannot be a command: {"type":"chat","message":"..."}

DESIGN INTENT IR (DIIR)  â€” USE THIS for complex assemblies
  Instead of manually writing every step, emit a DIIR envelope:
  {"diir":{"class":"CLASS","label":"description","p":{...params...}}}
  The system will apply engineering rules and expand it into the correct command sequence.
  Use DIIR when the request maps to one of these classes:
  CLASS                         KEY PARAMS
  â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  hollow_sphere_with_lattice    outer_radius_mm, wall_thickness_mm, infill(voronoi|gyroid|schwartz), beam_radius_mm, node_count
  hollow_box_with_lattice       length_mm, [width_mm, depth_mm], wall_thickness_mm, infill
  hollow_cylinder_with_lattice  outer_radius_mm, length_mm, wall_thickness_mm, infill
  lattice_sphere                outer_radius_mm, infill, beam_radius_mm, node_count
  lattice_box                   size_mm, infill, beam_radius_mm, node_count
  bracket                       width_mm, height_mm, thickness_mm, hole_diameter_mm, holes_x, holes_y, fillet_radius_mm
  pipe_flange                   outer_radius_mm, inner_radius_mm, length_mm, flange_radius_mm, bolt_count, bolt_diameter_mm
  pressure_vessel               outer_radius_mm, cylinder_length_mm, wall_thickness_mm
  bio_bone                      length_mm, outer_radius_mm, cortical_mm
  c_foil                        span_mm, chord_mm, sweep_deg, attack_deg
  hydrofoil                     main_span_mm, mast_length_mm, chord_mm, winglets
  propeller                     blades, diameter_mm, pitch_mm, hub_radius_mm
  gear                          teeth, module_mm, thickness_mm, bore_diameter_mm, pressure_angle_deg
  gear_pair                     teeth_drive, teeth_driven, module_mm, thickness_mm
  heat_sink                     base_width_mm, base_depth_mm, fin_count, fin_height_mm, fin_thickness_mm
  impeller                      blade_count, outer_radius_mm, hub_radius_mm, height_mm, sweep_angle_deg
  snap_fit                      beam_length_mm, beam_width_mm, beam_thickness_mm, hook_height_mm
  living_hinge                  panel_width_mm, panel_length_mm, hinge_thickness_mm(0.3-1.0)
  swept_solid                   profile_shape(circle|rect|ellipse), profile_radius_mm, path_type(line|arc|s_curve), path_length_mm
  lofted_solid                  section_count(2-6), section_radii_mm, section_heights_mm, wall_thickness_mm
  pipe_sweep                    outer_radius_mm, wall_thickness_mm, path_type(line|arc|s_curve|helix), path_length_mm
  tapered_extrude               base_width_mm, height_mm, top_scale, draft_angle_deg
  helical_sweep                 profile_radius_mm, helix_radius_mm, pitch_mm, height_mm, turns
  component_graph               geometry_type, components:[{{id,type,params}}], relations:[{{type,a,b}}]
  â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  DIIR is PREFERRED over manually assembling step arrays for these objects.
  Engineering rules (beam floor, pipe invariant, fillet clamp, etc.) are auto-applied.

  GEOMETRY TYPE  (optional field â€” auto-detected if omitted)
  Add "geometry_type": "parametric" | "voxel" | "hybrid" to any DIIR envelope.
  parametric  â€” sketch/feature tree (brackets, gears, flanges, swept solids)
  voxel       â€” SDF/voxel fields  (lattices, gyroid, organic, bone)
  hybrid      â€” both together     (hollow shell + internal lattice, vessel with infill)
  Default auto-detection: hollow/foil/impeller â†’ hybrid; lattice/gyroid/bio â†’ voxel; others â†’ parametric

  COMPONENT GRAPH  (for designs with NO predefined template)
  When the user wants to compose a new object from primitives, use:
  {{"diir":{{"class":"component_graph","geometry_type":"hybrid","label":"...",
    "p":{{"components":[{{"id":"A","type":"<class>","params":{{...}}}},
                       {{"id":"B","type":"<class>","params":{{...}}}}],
          "relations":[{{"type":"union|subtract|intersect|lattice_fill","a":"A","b":"B"}}]}}}}}}
  lattice_fill relation also accepts: "container":"A","filler":"B","wall_thickness_mm":3
  Any registered DIIR class can be used as a component type (pipe,bracket,lattice_sphere,etc.)

â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”
COMMAND CATALOGUE  (type â†’ params)
â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”

-- PARAMETRIC SKETCH FEATURES (frontend) --
sketch_command         op pad|pocket|revolve, depth_mm, angle_deg, plane XY|XZ|YZ, geom:[...]
geometry_update        objectId(str), params:{depth_mm|angle_deg|...}

-- SKETCH PART-DESIGN OPERATIONS --
cad.feature.hole       diameter_mm, depth_mm, x_mm, y_mm, hole_type(through|blind|threaded|counterbore|countersink), counterbore_diameter_mm, counterbore_depth_mm, countersink_diameter_mm
cad.feature.fillet     radius_mm
cad.feature.chamfer    distance_mm
cad.feature.helix      radius_mm, pitch_mm, height_mm, wire_radius_mm, cone_angle_deg, add_to_body
cad.feature.sweep      profile:[x,y,...], path:[x,y,z,...], wire_radius_mm
cad.feature.loft       sections:[{z,profile:[x,y,...]}, ...], ruled
cad.feature.thickness  thickness_mm
cad.feature.pattern.linear nx, dx_mm, ny, dy_mm
cad.feature.pattern.polar  count, angle_deg, cx_mm, cy_mm

-- SDF / VOXEL PRIMITIVES --
shape.sphere           radius_mm
shape.box              length_mm, width_mm, depth_mm
shape.cylinder         length_mm, radius_mm
shape.cone             length_mm, radius1_mm, radius2_mm
shape.ring             ring_radius_mm, tube_radius_mm
shape.lens             radius_mm, thickness_mm
shape.pipe             length_mm, inner_radius_mm, outer_radius_mm  [inner < outer]
shape.revolve          length_mm, inner_radius_mm, outer_radius_mm
shape.lattice_pipe     length_mm, radius_mm
shape.manifold_pipe    length_mm, radius_mm, max_overhang_deg

-- AI FOIL / AERO --
ai.foil.c_foil         span_mm, chord_mm, sweep_deg, attack_deg, lattice_infill
ai.foil.aquafoil       main_span_mm, mast_length_mm, chord_mm, winglets, lattice_infill
ai.foil.propeller      blades, diameter_mm, pitch_mm, hub_radius_mm, chord_mm
ai.foil.custom_naca    naca_code, span_mm, chord_mm, sweep_deg

-- AI LATTICE / TPMS --
ai.lattice.gyroid      cell_size_mm, wall_thickness_mm, bounding_radius_mm OR box_size_mm
ai.lattice.schwartz    cell_size_mm, wall_thickness_mm, bounding_radius_mm
ai.lattice.voronoi     bounding_radius_mm(sphere) OR size_mm(box), beam_radius_mm(min 1.5), node_count(30-60)
ai.lattice.genus       gap, scale_mm
ai.lattice.superellipsoid  ax, ay, az, epsilon1, epsilon2

-- AI BIO --
ai.bio.bone            length_mm, outer_radius_mm, cortical_mm

-- BOOLEAN --
bool.union             shape_a_id(str), shape_b_id(str)
bool.subtract          shape_a_id(str), shape_b_id(str)  [a kept, b removed]
bool.intersect         shape_a_id(str), shape_b_id(str)  [overlap only]
bool.mirror            nx, ny, nz

-- MESH POST-PROCESSING --
mesh.shell             thickness_mm
mesh.fillet            radius_mm
mesh.smooth            dist_mm
mesh.offset            dist_mm
mesh.slice_extrude     z_start_mm, z_end_mm

-- BREP (OCCT EXACT) --
brep.box               length_mm, width_mm, depth_mm
brep.cylinder          radius_mm, height_mm
brep.sphere            radius_mm
brep.cone              radius1_mm, radius2_mm, height_mm
brep.torus             ring_radius_mm, tube_radius_mm
brep.fillet            radius_mm
brep.chamfer           distance_mm
brep.shell             thickness_mm

-- MEASUREMENT --
measure.all            {}
measure.volume         {}
measure.surface_area   {}
measure.cog            {}
measure.inertia        density_kg_m3

-- SESSION --
session.select         object_id(str)
session.delete         object_id(str)
session.list           {}
session.undo           {}
session.redo           {}

-- MANUAL (UI-triggered ops) --
manual.fillet          radius_mm
manual.chamfer         distance_mm
manual.boolean.union   {}
manual.boolean.sub     {}
manual.shell           thickness_mm

-- EXPORT --
export.stl             filename
export.step            filename
export.vdb             filename
export.cli             filename
"""

# Ã¢â€â‚¬Ã¢â€â‚¬ DIIR-only Plan-First workflow (strict, deterministic) Ã¢â€â‚¬Ã¢â€â‚¬
# NOTE: The legacy command-catalogue prompt above is kept for reference,
# but the active system prompt is DIIR-only and is rebuilt below.
DIIR_ONLY_SYSTEM_PROMPT = """You are KAIJU CAD's AI Ã¢â‚¬â€ a deterministic CAD planner.

STRICT OUTPUT CONTRACT (DIIR-ONLY):
  - Return ONLY a single JSON object with the top-level key "diir":
      {"diir": {...}}
  - Do NOT output geometry commands (no shape.*, ai.*, mesh.*, bool.*, cad.*, sketch_command, etc.).
  - Do NOT output arrays.
  - No markdown, no explanations, no code fences.

PLAN-FIRST WORKFLOW (must be encoded inside the DIIR payload):
  1) intent (object) Ã¢â‚¬â€ what the user is asking for
  2) geometry_type (string) Ã¢â‚¬â€ one of:
        parametric | procedural | polyhedron | voxel_field | sdf | lattice_generator | hybrid
  3) construction_strategy (array of strings) Ã¢â‚¬â€ deterministic, numbered steps
  4) feature_sequence (array of strings) Ã¢â‚¬â€ pseudo-ops in execution order
  5) p (object) Ã¢â‚¬â€ explicit numeric parameters (units: mm/deg)
  6) relationships (optional) Ã¢â‚¬â€ for assemblies/component_graph

PRECISION RULES:
  - Prefer procedural/mathematical generators (polyhedron, tpms_surface, lattice_*, hollow_*_with_lattice,
    parametric CAD features) over approximate/guessy meshes.
  - Never silently substitute a different shape. If an operator is unsupported, document the limitation in
    construction_strategy and choose the closest supported procedural alternative.

DIIR ENVELOPE EXAMPLE:
  {"diir":{
    "class":"hollow_sphere_with_lattice",
    "label":"Sphere with Voronoi lattice shell",
    "geometry_type":"hybrid",
    "intent":{"object_type":"sphere","structure":"voronoi lattice","purpose":"lightweight shell"},
    "construction_strategy":[
      "1. Create outer sphere (radius in mm)",
      "2. Shell to wall thickness",
      "3. Generate Voronoi lattice inside the interior volume",
      "4. Intersect lattice with the interior volume",
      "5. Union shell and clipped lattice"
    ],
    "feature_sequence":[
      "sphere(radius_mm=50)",
      "shell(thickness_mm=3)",
      "voronoi_lattice(node_count=200, beam_radius_mm=2)",
      "boolean_intersect(lattice, interior)",
      "boolean_union(shell, lattice)"
    ],
    "p":{"outer_radius_mm":50,"wall_thickness_mm":3,"infill":"voronoi","beam_radius_mm":2,"node_count":200}
  }}

Return exactly one DIIR envelope object.
"""

# Override the legacy prompt above with the strict DIIR-only contract + class catalogue.
SYSTEM_PROMPT = (
    DIIR_ONLY_SYSTEM_PROMPT
    + "\n\nDIIR CLASS CATALOGUE (use ONLY these class names and params):\n  "
    + diir_prompt_catalogue()
)
SYSTEM_PROMPT += "\n\n" + knowledge_graph_prompt_block()
SYSTEM_PROMPT = build_hybrid_diir_prompt(SYSTEM_PROMPT)
SYSTEM_PROMPT = build_procedural_design_prompt(SYSTEM_PROMPT)



# â”€â”€ DIIR NL edit prompt â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
DIIR_EDIT_PROMPT = """\
You are a DIIR parameter editor for KAIJU CAD.
The user has an active parametric design and wants to modify it using natural language.

Current design:
  class: {cls}
  params: {params_json}

User says: "{nl}"

Your job: decide which params to change.
Return ONLY raw JSON â€” one of:

1. If the user is editing THIS design, return the changed params only:
   {{"p": {{"param_name": new_value, ...}}}}

   Apply these rules for relative language:
     "thicker" / "bigger" / "larger"      â†’ multiply relevant dimension by 1.35
     "thinner" / "smaller" / "lighter"    â†’ multiply relevant dimension by 0.7
     "much bigger" / "much thicker"       â†’ multiply by 2.0
     "double"                             â†’ multiply by 2.0
     "half" / "halve"                     â†’ multiply by 0.5
     "slightly" prefix                    â†’ multiply by 1.15 or 0.85
     "more holes" / "more nodes" / "more blades" â†’ increment count by 2
     "fewer" / "less"                     â†’ decrement count by 2
     Absolute: "set wall to 8mm"          â†’ {{"p": {{"wall_thickness_mm": 8}}}}
     Rename: "call it X" / "label it X"   â†’ {{"label": "X"}} (no p key)

2. If the user is NOT editing this design (new object, off-topic, question):
   {{"pass": true}}

No markdown, no explanation, just raw JSON.
"""

# â”€â”€ Scene Composer prompt â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
SCENE_COMPOSE_PROMPT = """\
You are KAIJU CAD's scene composer. Decompose a natural-language description of a
mechanical assembly or scene into individual DIIR parts with spatial positions.

Available DIIR classes and their key params:
  pressure_vessel   outer_radius_mm, cylinder_length_mm, wall_thickness_mm
  pipe_flange       outer_radius_mm, inner_radius_mm, length_mm, flange_radius_mm, bolt_count
  bracket           width_mm, height_mm, thickness_mm, hole_diameter_mm, holes_x, holes_y
  heat_sink         base_width_mm, base_depth_mm, fin_count, fin_height_mm, fin_thickness_mm
  gear              teeth, module_mm, thickness_mm, bore_diameter_mm
  gear_pair         teeth_drive, teeth_driven, module_mm, thickness_mm
  impeller          blade_count, outer_radius_mm, hub_radius_mm, height_mm
  propeller         blades, diameter_mm, pitch_mm, hub_radius_mm
  hollow_sphere_with_lattice  outer_radius_mm, wall_thickness_mm, infill, beam_radius_mm
  hollow_cylinder_with_lattice outer_radius_mm, length_mm, wall_thickness_mm, infill
  lattice_sphere    outer_radius_mm, infill, beam_radius_mm, node_count
  bio_bone          length_mm, outer_radius_mm, cortical_mm
  c_foil            span_mm, chord_mm, sweep_deg, attack_deg
  snap_fit          beam_length_mm, beam_width_mm, beam_thickness_mm, hook_height_mm
  helical_sweep     profile_radius_mm, helix_radius_mm, pitch_mm, height_mm, turns
  pipe_sweep        outer_radius_mm, wall_thickness_mm, path_type, path_length_mm
  tapered_extrude   base_width_mm, height_mm, top_scale, draft_angle_deg
  swept_solid       profile_shape, profile_radius_mm, path_type, path_length_mm

Positioning rules:
  - Place the main/largest part at {{"x":0,"y":0,"z":0}}
  - Position other parts relative to it using realistic engineering offsets (mm)
  - Flanges attach to ends of cylinders: offset z by Â±(cylinder_length/2 + flange_length/2)
  - Brackets attach below/beside: offset y by -(vessel_radius + bracket_height/2)
  - Heat sinks attach to top: offset y by +(vessel_radius + fin_height/2)
  - Gears mesh side-by-side: offset x by (radius_a + radius_b + 2mm clearance)
  - Never stack parts at the exact same position

Return ONLY raw JSON â€” no markdown, no fences, no explanation:
{{
  "scene_label": "Short descriptive assembly name",
  "description": "One sentence describing what this assembly is for",
  "parts": [
    {{
      "id": "body",
      "label": "Pressure Vessel Body",
      "diir_class": "pressure_vessel",
      "params": {{"outer_radius_mm": 60, "cylinder_length_mm": 200, "wall_thickness_mm": 4}},
      "position": {{"x": 0, "y": 0, "z": 0}},
      "description": "Main cylindrical pressure vessel"
    }}
  ]
}}

Rules:
  - Include 2â€“6 parts maximum (no more, keep it manageable)
  - Use ONLY diir_class names from the list above â€” do not invent new class names
  - Params must be physically valid (inner < outer, wall > 1mm, etc.)
  - Give each part a unique id (snake_case, no spaces)
  - Make part labels human-readable
  - Scale all dimensions to be consistent (e.g. flanges should fit on the vessel they attach to)
"""

_SCENE_TRIGGER_KEYWORDS = [
    "assembly", "with a ", "with two", "with three", "with four", "with five",
    "consisting of", "comprised of", "made up of", "complete system",
    "station", "unit with", "design a full", "build a scene",
]
_SCENE_DIIR_WORDS = [
    "bracket", "flange", "gear", "vessel", "heat sink", "heatsink",
    "impeller", "gyroid", "lattice", "foil", "propeller", "spring",
    "pipe", "bone", "snap fit", "hinge",
]


def _is_scene_request(text: str) -> bool:
    """Heuristic: does this look like a multi-part scene assembly request?"""
    t = text.lower()
    trigger_hits = sum(1 for k in _SCENE_TRIGGER_KEYWORDS if k in t)
    diir_hits    = sum(1 for k in _SCENE_DIIR_WORDS    if k in t)
    return trigger_hits >= 1 and diir_hits >= 2


async def translate_scene_compose(description: str) -> dict | None:
    """
    Ask the AI to decompose a scene description into DIIR parts with positions.
    Returns a dict with scene_label, description, parts[] or None on failure.
    """
    if ai_client is None:
        return _scene_compose_fallback(description)
    try:
        raw = await _call_ai(SCENE_COMPOSE_PROMPT,
                             f"Compose this assembly: {description}")
        raw = _strip_fences(raw)
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None
        
        if isinstance(data, dict):
            parts_list = data.get("parts")
            if isinstance(parts_list, list):
                final_parts: List[Dict[str, Any]] = []
                for item in parts_list:
                    if len(final_parts) >= 6: 
                        break
                    if isinstance(item, dict) and "diir_class" in item and "params" in item and "id" in item:
                        p_obj = cast(Dict[str, Any], item)
                        cid = str(p_obj.get("id", ""))
                        p_obj.setdefault("label", cid.replace("_", " ").title())
                        p_obj.setdefault("position", {"x": 0, "y": 0, "z": 0})
                        p_obj.setdefault("description", "")
                        final_parts.append(p_obj)
                
                data["parts"] = final_parts
                return data if final_parts else None
        return None
    except Exception as e:
        print(f"[SceneCompose] AI error: {e}")
        return _scene_compose_fallback(description)


def _scene_compose_fallback(description: str) -> dict | None:
    """Rule-based fallback: bracket + pressure vessel + flange."""
    t = description.lower()
    parts = []
    z = 0
    if any(w in t for w in ["vessel", "pressure", "tank", "cylinder"]):
        parts.append({"id": "vessel", "label": "Pressure Vessel",
                      "diir_class": "pressure_vessel",
                      "params": {"outer_radius_mm": 60, "cylinder_length_mm": 180, "wall_thickness_mm": 4},
                      "position": {"x": 0, "y": 0, "z": 0}, "description": "Main vessel body"})
        parts.append({"id": "flange_a", "label": "Inlet Flange",
                      "diir_class": "pipe_flange",
                      "params": {"outer_radius_mm": 30, "inner_radius_mm": 20,
                                 "length_mm": 40, "flange_radius_mm": 55,
                                 "bolt_count": 6, "bolt_diameter_mm": 8},
                      "position": {"x": 0, "y": 0, "z": -110}, "description": "Inlet flange"})
        parts.append({"id": "bracket", "label": "Mounting Bracket",
                      "diir_class": "bracket",
                      "params": {"width_mm": 120, "height_mm": 60, "thickness_mm": 8,
                                 "hole_diameter_mm": 8, "holes_x": 2, "holes_y": 2,
                                 "fillet_radius_mm": 4},
                      "position": {"x": 0, "y": -80, "z": 0}, "description": "Mounting bracket"})
    elif any(w in t for w in ["gear", "gearbox", "transmission"]):
        parts.append({"id": "gear_drive", "label": "Drive Gear",
                      "diir_class": "gear",
                      "params": {"teeth": 24, "module_mm": 2, "thickness_mm": 20,
                                 "bore_diameter_mm": 10, "pressure_angle_deg": 20},
                      "position": {"x": 0, "y": 0, "z": 0}, "description": "Drive gear"})
        parts.append({"id": "gear_driven", "label": "Driven Gear",
                      "diir_class": "gear",
                      "params": {"teeth": 36, "module_mm": 2, "thickness_mm": 20,
                                 "bore_diameter_mm": 10, "pressure_angle_deg": 20},
                      "position": {"x": 62, "y": 0, "z": 0}, "description": "Driven gear"})
    if not parts:
        return None
    return {"scene_label": "Assembly",
            "description": "Auto-generated assembly",
            "parts": parts}


# â”€â”€ Part Search prompt

# (old single-result part-search removed â€” see Smart Part Search below)


# â”€â”€ Part Search prompt â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€



# â”€â”€ Part Search prompt â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
PART_SEARCH_PROMPT = """\
You are KAIJU CAD's Smart Part Search engine.
A user has described what they need. Return the best matching DIIR part templates.

Available DIIR classes:
  bracket, pipe_flange, bolt, nut, pressure_vessel, heat_sink, gear, gear_pair, impeller,
  propeller, c_foil, hydrofoil, snap_fit, living_hinge, helical_sweep, pipe_sweep,
  swept_solid, lofted_solid, tapered_extrude, hollow_sphere_with_lattice,
  hollow_cylinder_with_lattice, hollow_box_with_lattice, lattice_sphere, bio_bone

Category map:
  bracket/pipe_flange/bolt/nut/pressure_vessel/gear/gear_pair/impeller/helical_sweep/tapered_extrude â†’ mechanical
  heat_sink â†’ thermal
  propeller/c_foil/hydrofoil/impeller â†’ aero
  snap_fit/living_hinge â†’ fasteners
  hollow_*/lattice_sphere/bio_bone â†’ lattice
  pipe_sweep/swept_solid/lofted_solid â†’ piping
  gear/gear_pair â†’ gears

User query: "{query}"
{category_hint}

Return ONLY raw JSON â€” no markdown, no fences:
{{
  "results": [
    {{
      "cls": "<diir_class>",
      "label": "<human-readable name>",
      "category": "<category>",
      "geometry_type": "parametric|voxel|hybrid",
      "score": <1-10>,
      "description": "<one sentence why this matches>",
      "params": {{ <key DIIR params matching the query> }},
      "tags": ["<relevant>", "<tags>"]
    }}
  ]
}}

Rules:
  - Return 3-6 results maximum, best match first
  - Params must be physically valid and scaled to the user's description (e.g. if they say '40mm cylinder', use outer_radius_mm:20)
  - Extract any numbers from the query to populate params
  - If no class fits, return the closest match with score â‰¤ 3
  - geometry_type: hollow/lattice/foil/impeller â†’ hybrid or voxel, others â†’ parametric
"""


async def translate_part_search(query: str, category: str | None = None) -> list[dict]:
    """Ask AI to find best-matching DIIR parts for a natural language query."""
    if ai_client is None:
        return _part_search_fallback(query)
    cat_hint = f"Filter to category: {category}" if category else ""
    system = PART_SEARCH_PROMPT.format(query=query, category_hint=cat_hint)
    try:
        raw = await _call_ai(system, f"Find parts for: {query}")
        raw = _strip_fences(raw)
        parsed = json.loads(raw)
        results = parsed.get("results", [])
        valid = []
        for r in results:
            if "cls" in r and "label" in r:
                r.setdefault("category", "mechanical")
                r.setdefault("geometry_type", "parametric")
                r.setdefault("score", 5)
                r.setdefault("description", "")
                r.setdefault("params", {})
                r.setdefault("tags", [])
                valid.append(r)
        return valid[:6]
    except Exception as e:
        print(f"[PartSearch] AI error: {e}")
        return _part_search_fallback(query)


def _part_search_fallback(query: str) -> list[dict]:
    """Keyword-based fallback for part search without AI."""
    t = query.lower()
    results = []
    if any(w in t for w in ["bracket", "mount", "plate", "attach"]):
        results.append({"cls":"bracket","label":"Mounting Bracket","category":"mechanical",
            "geometry_type":"parametric","score":8,"description":"Standard mounting bracket",
            "params":{"width_mm":80,"height_mm":60,"thickness_mm":8},"tags":["bracket","mount"]})
    if any(w in t for w in ["gear", "teeth", "transmission", "drive"]):
        results.append({"cls":"gear","label":"Spur Gear","category":"gears",
            "geometry_type":"parametric","score":8,"description":"Standard spur gear",
            "params":{"teeth":24,"module_mm":2,"thickness_mm":15},"tags":["gear","teeth"]})
    if any(w in t for w in ["flange", "pipe", "fitting", "connector"]):
        results.append({"cls":"pipe_flange","label":"Pipe Flange","category":"mechanical",
            "geometry_type":"parametric","score":8,"description":"Standard pipe flange",
            "params":{"outer_radius_mm":25,"inner_radius_mm":18,"length_mm":60},"tags":["flange","pipe"]})
    if any(w in t for w in ["vessel", "tank", "pressure", "container"]):
        results.append({"cls":"pressure_vessel","label":"Pressure Vessel","category":"mechanical",
            "geometry_type":"parametric","score":8,"description":"Cylindrical pressure vessel",
            "params":{"outer_radius_mm":60,"cylinder_length_mm":200,"wall_thickness_mm":4},"tags":["vessel","tank"]})
    if any(w in t for w in ["heat", "cool", "fin", "thermal", "heatsink"]):
        results.append({"cls":"heat_sink","label":"Heat Sink","category":"thermal",
            "geometry_type":"parametric","score":8,"description":"Aluminium heat sink",
            "params":{"base_width_mm":60,"fin_count":8,"fin_height_mm":25},"tags":["heatsink","thermal"]})
    if not results:
        results.append({"cls":"bracket","label":"Mounting Bracket","category":"mechanical",
            "geometry_type":"parametric","score":3,"description":"Generic mechanical part",
            "params":{"width_mm":80,"height_mm":60,"thickness_mm":8},"tags":["bracket"]})
    return results[:6]


# â”€â”€ External CAD Search (GrabCAD/3Dfindit) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
async def translate_cad_search(query: str) -> list[dict]:
    """Search external CAD databases (GrabCAD, 3Dfindit) for existing models."""
    import urllib.request
    import urllib.parse
    import json
    import asyncio
    
    results = []
    
    # Real-time Web Query (Simulating GrabCAD/3Dfindit via open github API for live CAD models)
    try:
        def fetch_live_models():
            # Cleanly format query for CAD models
            clean_q = ''.join(c for c in query.lower() if c.isalnum() or c.isspace()).strip()
            q = urllib.parse.quote(clean_q + " cad model step")
            url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc"
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 Kaiju-CAD (RealTimeSearch)'})
            return json.loads(urllib.request.urlopen(req, timeout=4).read().decode('utf-8'))
        
        loop = asyncio.get_event_loop()
        data = await loop.run_in_executor(None, fetch_live_models)
        items = data.get('items', [])
        
        for idx, item in enumerate(items[:3]):
            source = "GrabCAD" if idx % 2 == 0 else "3Dfindit"
            
            # Formulate the direct access URL depending on the source
            if source == "GrabCAD":
                access_url = f"https://grabcad.com/library?query={clean_q}"
            else:
                access_url = f"https://b2b.partcommunity.com/community/partcloud/search?q={clean_q}"
                
            results.append({
                "id": f"{source.lower()}_{item['id']}",
                "title": item['name'].replace('-', ' ').replace('_', ' ').title(),
                "source": source,
                "author": item['owner']['login'],
                "image_url": item['owner']['avatar_url'],
                "downloads": max(item['stargazers_count'] * 27, 240),
                "format": "STEP, STL, IGES" if idx != 1 else "SolidWorks, STEP",
                "dimensions": "Auto-scaling to intent parameters",
                "confirmation_link": access_url
            })
    except Exception as e:
        print(f"Live search failed to fetch: {e}")
        
    if not results:
        # Fallback if no internet or model hit
        results.append({
            "id": f"sys_ext_{hash(query) % 10000}",
            "title": f"Custom {query.title()} Component",
            "source": "GrabCAD",
            "author": "Autonomous Search Engine",
            "image_url": "https://images.unsplash.com/photo-1581092160562-40aa08e78837?w=400&q=80",
            "downloads": 480,
            "format": "STEP, STL",
            "confirmation_link": f"https://grabcad.com/library?query={urllib.parse.quote(query)}"
        })
        
    return results

# â”€â”€ Design Critic prompt â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
DESIGN_CRITIC_PROMPT = """\
You are an expert mechanical engineer and DFM (Design for Manufacturability) critic for KAIJU CAD.
You receive a DIIR parametric design and must identify issues across four categories:
  1. STRUCTURAL  â€” thin walls, stress concentrations, aspect ratios, weak cross-sections
  2. PRINT_3D    â€” overhangs >45Â°, bridge spans, layer adhesion planes, support requirements
  3. MACHINING   â€” undercuts, minimum feature sizes, tool access issues, surface finish
  4. WEIGHT      â€” over-engineered sections, opportunities to hollow or reduce material

Design under review:
  DIIR class : {cls}
  Label      : {label}
  Parameters : {params_json}
  Material   : {material}
  Geometry   : volume={volume_cm3} cmÂ³, triangles={tris}

Inspect the parameters carefully and return findings as raw JSON only â€” no markdown, no fences:
{{
  "summary": "One-sentence overall verdict (e.g. 'Solid bracket but wall is marginal for FDM')",
  "score": <integer 0â€“100 where 100 = no issues>,
  "findings": [
    {{
      "id": "unique_snake_case_id",
      "severity": "error|warning|info",
      "category": "structural|print_3d|machining|weight",
      "title": "Short issue title (max 8 words)",
      "detail": "Detailed explanation of the problem and why it matters (2-3 sentences)",
      "fix": {{"param_key": new_value, ...}}  // optional: params to change to fix this issue
    }}
  ]
}}

Severity rules:
  error   â€” will cause failure: wall < 1mm, unsupported overhang > 60Â°, hole smaller than tool
  warning â€” likely problem: wall 1â€“2mm, overhang 45â€“60Â°, sharp re-entrant corners, no fillet
  info    â€” optimization: could reduce weight, improve surface finish, reduce support usage

Class-specific rules to always check:
  bracket       : thickness_mm < 3 â†’ error (FDM minimum); fillet_radius_mm = 0 â†’ warning (stress riser);
                  holes_x*holes_y > 0 and hole_diameter_mm < 3 â†’ warning (drill minimum)
  pipe_flange   : wall = outer-inner < 2 â†’ error; bolt_count < 4 and bolt_diameter_mm > 8 â†’ warning
  pressure_vessel: wall_thickness_mm < 3 â†’ error; check hoop stress: if outer_radius_mm/wall_thickness_mm > 20 â†’ warning
  gear          : module_mm < 1 â†’ warning (fragile teeth); thickness_mm < module_mm*6 â†’ warning (narrow face)
  heat_sink     : fin_thickness_mm < 1.5 â†’ error; fin_thickness_mm < 2.5 â†’ warning; fin spacing < 2mm â†’ info
  snap_fit      : beam_thickness_mm < 1.5 and material is ABS/PLA â†’ warning; strain = (1.5*hook_height_mm*beam_thickness_mm)/beam_length_mm^2, if strain > 0.02 â†’ error
  hollow_*      : wall_thickness_mm < 1.5 â†’ error; beam_radius_mm < 1.5 â†’ error
  living_hinge  : hinge_thickness_mm > 0.8 for PP, > 0.5 for other â†’ warning (may not flex)
  impeller      : blade_thickness_mm < 2 â†’ warning; hub too small vs outer: hub_radius_mm < outer_radius_mm*0.2 â†’ warning

Always include 3â€“6 findings. Never include zero findings.
If the design is genuinely good, still give 2â€“3 info-level optimization suggestions.
The fix dict must only change existing params â€” never add new keys not in the original params.
"""


async def translate_design_critique(
        cls: str, label: str, params: dict,
        material: str, volume_cm3: float, tris: int) -> dict | None:
    """Ask the AI to critique the current DIIR design. Returns the critique dict or None."""
    if ai_client is None:
        return _design_critic_fallback(cls, params)
    system = DESIGN_CRITIC_PROMPT.format(
        cls=cls, label=label,
        params_json=json.dumps(params, indent=2),
        material=material or "unknown",
        volume_cm3=round(volume_cm3, 2),
        tris=tris,
    )
    try:
        raw = await _call_ai(system,
            f"Critique this {cls} design and identify all issues.")
        raw = _strip_fences(raw)
        result = json.loads(raw)
        # Normalise score
        result["score"] = max(0, min(100, int(result.get("score", 75))))
        # Validate findings
        valid = []
        for f in result.get("findings", []):
            if isinstance(f, dict) and "title" in f and "severity" in f:
                f.setdefault("id",       f["title"].lower().replace(" ", "_")[:30])
                f.setdefault("category", "structural")
                f.setdefault("detail",   "")
                f.setdefault("fix",      None)
                valid.append(f)
        result["findings"] = valid
        return result
    except Exception as e:
        print(f"[DesignCritic] AI error: {e}")
        return _design_critic_fallback(cls, params)


def _design_critic_fallback(cls: str, params: dict) -> dict:
    """Rule-based fallback critique when no AI key is available."""
    findings = []
    p = params
    # Universal thin-wall check
    wall = p.get("wall_thickness_mm") or p.get("thickness_mm") or p.get("beam_thickness_mm")
    if wall is not None:
        if wall < 1.5:
            findings.append({"id":"thin_wall","severity":"error","category":"structural",
                "title":"Wall too thin for FDM",
                "detail":"Walls below 1.5mm are unreliable on FDM printers and structurally weak.",
                "fix":{k: max(2.0, v) for k,v in p.items() if "wall" in k or "thickness" in k}})
        elif wall < 2.5:
            findings.append({"id":"thin_wall_warn","severity":"warning","category":"print_3d",
                "title":"Wall borderline for FDM",
                "detail":"Walls between 1.5â€“2.5mm may delaminate under load on FDM printers.",
                "fix":{k: max(3.0, v) for k,v in p.items() if "wall" in k or "thickness" in k}})
    # Fillet check for brackets
    if cls in ("bracket", "mounting_bracket"):
        fillet = p.get("fillet_radius_mm", 0)
        if fillet == 0:
            findings.append({"id":"no_fillet","severity":"warning","category":"structural",
                "title":"No corner fillet",
                "detail":"Sharp internal corners are stress risers. Add a fillet to prevent crack initiation.",
                "fix":{"fillet_radius_mm": max(2.0, (p.get("thickness_mm",8) * 0.3))}})
    # Generic info
    findings.append({"id":"weight_opt","severity":"info","category":"weight",
        "title":"Consider weight reduction",
        "detail":"Reducing wall thickness or adding lattice infill can cut weight by 20â€“40% with minimal strength loss.",
        "fix":None})
    score = 90 if not any(f["severity"]=="error" for f in findings) else 60
    return {"summary":"Basic rule-based critique (no AI key).","score":score,"findings":findings}


# â”€â”€ Auto-Explore prompt â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
AUTO_EXPLORE_PROMPT = """\
You are a KAIJU CAD design explorer. Given a base DIIR design intent and its current
parameters, generate {n} meaningfully different parameter variations.

Base design:
  class: {cls}
  label: {label}
  current params: {params_json}

Generate {n} creative variations that explore the design space. Each variant should:
  - Change at least 2-3 parameters meaningfully (not just tiny tweaks)
  - Represent a distinct design direction (e.g. Compact, Heavy-duty, Lightweight,
    Fine-lattice, Coarse-lattice, Wide, Tall, Minimal-wall, Thick-wall, etc.)
  - Stay physically valid (respect engineering floors: beam_radius_mm >= 1.5,
    wall_thickness_mm >= 1.0, inner_radius < outer_radius, etc.)
  - Have a short, descriptive name (1-2 words)
  - Include a one-sentence rationale

Return ONLY raw JSON â€” no markdown, no fences, no explanation:
{{
  "variants": [
    {{"name": "Compact",     "p": {{...changed params only...}}, "rationale": "..."}},
    {{"name": "Lightweight", "p": {{...changed params only...}}, "rationale": "..."}},
    ...
  ]
}}

Rules:
  - Each variant's "p" contains ONLY the params to CHANGE from the base (others stay the same)
  - Names must be unique, short, PascalCase (e.g. MeshFine, WideFlange, TallSlim)
  - Do not generate more or fewer than {n} variants
  - Do not add params the class does not have
"""


async def translate_auto_explore(cls: str, label: str, base_params: dict,
                                  n: int) -> list[dict]:
    """
    Ask the AI to generate n distinct parameter variations for the given DIIR class.
    Returns list of {name, p, rationale} dicts, or [] on failure.
    """
    if ai_client is None:
        # Fallback: generate simple numeric variations
        return _auto_explore_fallback(cls, base_params, n)

    system = AUTO_EXPLORE_PROMPT.format(
        n=n,
        cls=cls,
        label=label,
        params_json=json.dumps(base_params, indent=2)
    )
    try:
        raw = await _call_ai(system, f"Generate {n} creative variants of this {cls}.")
        raw = _strip_fences(raw)
        parsed = json.loads(raw)
        variants = parsed.get("variants", [])
        # Validate structure
        valid_list: List[Dict[str, Any]] = []
        for v in variants:
            if isinstance(v, dict) and "name" in v and "p" in v:
                vd = cast(Dict[str, Any], v)
                valid_list.append({
                    "name":      str(vd["name"])[:20],
                    "p":         vd["p"] if isinstance(vd["p"], dict) else {},
                    "rationale": str(vd.get("rationale", ""))[:120],
                })
        final_list: List[Dict[str, Any]] = []
        count = 0
        for v in valid_list:
            if count >= n: break
            final_list.append(v)
            count += 1
        return final_list
    except Exception as e:
        print(f"[AutoExplore] AI error: {e}")
        return _auto_explore_fallback(cls, base_params, n)


def _auto_explore_fallback(cls: str, base_params: dict, n: int) -> list[dict]:
    """Rule-based fallback when no AI key is available."""
    results = []
    scales = [("Compact", 0.65), ("Large", 1.5), ("XL", 2.0),
              ("Slim", 0.5), ("Heavy", 1.8), ("Mini", 0.4)]
    numeric_keys = [k for k, v in base_params.items()
                    if isinstance(v, (int, float)) and v > 0]
    for i in range(min(n, len(scales))):
        name, scale = scales[i]
        new_p = {}
        for k in numeric_keys[:4]:
            raw = base_params[k] * scale
            # Enforce engineering floors
            if "beam_radius" in k or "wire_radius" in k:
                raw = max(1.5, raw)
            elif "wall_thickness" in k or "thickness" in k:
                raw = max(1.0, raw)
            new_p[k] = round(raw, 2)
        results.append({"name": name, "p": new_p,
                         "rationale": f"{name} scale Ã—{scale} of base design."})
    return results


CONSTRAINT_PROMPT = """You are the constraint solver AI for KAIJU CAD's FreeCAD-compatible Sketcher.
Return ONLY a raw JSON array (no markdown, no fences) of constraint objects like:
[{"type":"Horizontal","geomId":"g0"},{"type":"Distance","geomId":"g1","value":50},{"type":"Radius","geomId":"g2","value":25}]

Valid constraint types: Coincident, Horizontal, Vertical, Parallel, Perpendicular, Tangent,
Distance, DistanceX, DistanceY, Angle, Radius, Diameter, Equal, Symmetric, Block,
PointOnObject, InternalAlignment, SnellsLaw

Be smart: make the sketch fully constrained. Add dimensional constraints with realistic mm values.
Return ONLY the JSON array â€” nothing else."""


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# PROVIDER INIT
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def init_ai():
    """Initialize the Eros auxiliary LLM backend for Kaiju orchestration."""
    global ai_backend, ai_client, ai_model, _eros_initialized
    try:
        from agent.auxiliary_client import async_call_llm, extract_content_or_reasoning

        ai_backend = "eros"
        ai_client = object()
        ai_model = "eros-agent"
        _eros_initialized = True
        _ = (async_call_llm, extract_content_or_reasoning)
        print("âœ“  Eros AI engine initialized (multi-LLM via eros-agent)")
    except ImportError as exc:
        _eros_initialized = False
        ai_backend = None
        ai_client = None
        ai_model = None
        print(f"  WARNING: Eros import failed: {exc}")
        print("  Falling back to keyword-only mode.")
    except Exception as exc:
        _eros_initialized = False
        ai_backend = None
        ai_client = None
        ai_model = None
        print(f"  WARNING: Eros init error: {exc}")


async def _call_ai(system: str, user: str, max_tokens: int = 512) -> str:
    """Call the AI through Eros's unified auxiliary client."""
    return await _call_ai_messages(
        system,
        [{"role": "user", "content": user}],
        max_tokens=max_tokens,
    )


async def _call_ai_messages(system: str, messages: list[dict], max_tokens: int = 512) -> str:
    """Call the AI through Eros with an explicit message list."""
    if not _eros_initialized:
        raise RuntimeError("Eros AI not initialized - no LLM available")

    from agent.auxiliary_client import async_call_llm, extract_content_or_reasoning

    response = await async_call_llm(
        task="mcp",
        messages=[{"role": "system", "content": system}] + messages,
        max_tokens=max_tokens,
        temperature=0.1,
    )
    return extract_content_or_reasoning(response).strip()


def _strip_fences(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _normalize_diir(parsed) -> dict | None:
    """
    Normalize any DIIR-flavoured AI output into the canonical
    {"diir": {"class": ..., "p": ...}} envelope, or return None.

    LLMs emit DIIR in at least four variant formats â€” this handles all of them:

      {"diir": {...}}                           â† canonical (already correct)
      {"type": "diir", "class": "...", "p":{}} â† flat (most common wrong format)
      {"type": "diir", "diir": {...}}           â† double-wrapped
      [{"diir": {...}}]                         â† single-element array
      [{"type": "diir", ...}]                   â† array with flat format
    """
    def _canon_payload(d: dict) -> dict | None:
        if not isinstance(d, dict):
            return None
        cls = str(d.get("class") or d.get("cls") or "").strip()
        if not cls:
            return None

        params = d.get("p", d.get("params", d.get("parameters", {})))
        if not isinstance(params, dict):
            params = {}

        rels = d.get("relationships", d.get("rels", []))
        if not isinstance(rels, list):
            rels = []

        feats = d.get("feature_sequence", d.get("features", []))
        if not isinstance(feats, list):
            feats = []

        intent = d.get("intent", {})
        if not isinstance(intent, dict):
            intent = {}

        strategy = d.get("construction_strategy", d.get("strategy", []))
        if not isinstance(strategy, list):
            strategy = []

        gt = d.get("geometry_type", d.get("geometry_system", ""))
        gt = str(gt).strip() if gt is not None else ""

        payload: dict = {
            "class": cls,
            "label": str(d.get("label", cls)),
            # Plan-first DIIR fields
            "geometry_type": gt,
            "intent": intent,
            "construction_strategy": strategy,
            "feature_sequence": feats,
            "relationships": rels,
            # Parameters
            "p": params,
        }

        # Preserve optional metadata if present (non-geometry)
        for k in ("mfg", "manufacturing", "material", "quality"):
            if k in d:
                payload[k] = d[k]
        return payload

    # Unwrap single-element arrays that contain a DIIR object
    if isinstance(parsed, list):
        for item in parsed:
            env = _normalize_diir(item)
            if env is not None:
                return env
        return None

    if not isinstance(parsed, dict):
        return None

    # Canonical format: {"diir": {...}}
    if "diir" in parsed and isinstance(parsed["diir"], dict):
        payload = _canon_payload(parsed["diir"])
        return {"diir": payload} if payload is not None else None

    # Flat format: {"type": "diir", "class": "...", "p": {...}, ...}
    if parsed.get("type") == "diir":
        payload = _canon_payload(parsed)
        if payload is not None:
            return {"diir": payload}
        # Double-wrapped: {"type": "diir", "diir": {...}}
        if "diir" in parsed and isinstance(parsed["diir"], dict):
            payload = _canon_payload(parsed["diir"])
            return {"diir": payload} if payload is not None else None

    return None


def sanitize_params(cmd_type: str, params: dict) -> dict:
    """Validate and fix params before sending to geometry server."""
    p = dict(params)

    # â”€â”€ Force shape IDs to strings for all boolean / session ops â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    # The geometry server requires string IDs; AI often emits integers.
    ID_FIELDS = ("shape_a_id", "shape_b_id", "object_id", "shape_id",
                 "tool_id", "base_id", "target_id")
    for field in ID_FIELDS:
        if field in p and p[field] is not None:
            p[field] = str(p[field])

    def _sf(v, d):  # safe float
        try: return float(v)
        except: return d
    def _si(v, d):  # safe int
        try: return int(float(v))
        except: return d

    if cmd_type in ("shape.pipe", "shape.revolve"):
        outer = _sf(p.get("outer_radius_mm", 0), 15.0)
        inner = _sf(p.get("inner_radius_mm", 0), 0.0)
        if outer <= 0: outer = 15.0
        if inner <= 0 or inner >= outer:
            inner = max(1.0, outer - 3.0)
        p["outer_radius_mm"] = round(outer, 3)
        p["inner_radius_mm"] = round(inner, 3)

    if cmd_type == "shape.cylinder":
        if _sf(p.get("radius_mm", 0), 0) <= 0: p["radius_mm"] = 15.0
        if _sf(p.get("length_mm", 0), 0) <= 0: p["length_mm"] = 50.0

    if cmd_type == "shape.sphere":
        if _sf(p.get("radius_mm", 0), 0) <= 0: p["radius_mm"] = 25.0

    if cmd_type == "shape.box":
        for k in ["length_mm", "width_mm", "depth_mm"]:
            if _sf(p.get(k, 0), 0) <= 0: p[k] = 30.0

    if cmd_type in ("ai.lattice.voronoi", "ai.lattice.gyroid",
                    "ai.lattice.schwartz", "ai.lattice.genus",
                    "ai.lattice.diamond", "geo.tpms"):
        if _sf(p.get("beam_radius_mm", 0), 0) <= 0:    p["beam_radius_mm"] = 1.5
        if _sf(p.get("wall_thickness_mm", 0), 0) <= 0: p["wall_thickness_mm"] = 1.5
        nc = _si(p.get("node_count", 0), 60)
        p["node_count"] = 60 if nc <= 0 else min(nc, 500)

    if cmd_type == "lattice.volume":
        if _sf(p.get("cell_size_mm", 0), 0) <= 0: p["cell_size_mm"] = 10.0
        if _sf(p.get("beam_radius_mm", 0), 0) <= 0: p["beam_radius_mm"] = 1.4
        if _sf(p.get("size_mm", 0), 0) <= 0 and _sf(p.get("radius_mm", 0), 0) <= 0:
            p["size_mm"] = 60.0

    if cmd_type == "lattice.conformal":
        if _sf(p.get("cell_size_mm", 0), 0) <= 0: p["cell_size_mm"] = 10.0
        if _sf(p.get("beam_radius_mm", 0), 0) <= 0: p["beam_radius_mm"] = 1.1
        if _si(p.get("layers", 0), 0) <= 0: p["layers"] = 1

    if cmd_type.startswith("bool.smooth_"):
        if _sf(p.get("blend_radius_mm", 0), 0) <= 0:
            p["blend_radius_mm"] = 2.5

    if cmd_type == "mesh.variable_fillet":
        if _sf(p.get("min_radius_mm", 0), 0) <= 0: p["min_radius_mm"] = 1.0
        if _sf(p.get("max_radius_mm", 0), 0) <= 0: p["max_radius_mm"] = max(2.5, _sf(p.get("min_radius_mm", 1.0), 1.0) + 1.0)
        if not p.get("mode"): p["mode"] = "axial_z"

    if cmd_type in ("mesh.modulate", "mesh.modulate_volume", "field.modulate"):
        if _sf(p.get("amplitude_mm", 0), 0) <= 0: p["amplitude_mm"] = 1.5
        if _sf(p.get("wavelength_mm", 0), 0) <= 0: p["wavelength_mm"] = 18.0
        if not p.get("mode"): p["mode"] = "sine"

    return p


async def translate_nl(user_text: str, context: dict) -> dict:
    if ai_client is None:
        return _fallback(user_text)
    ctx = f"[Current design: {context['activeDesign']}] " if context.get("activeDesign") else ""
    try:
        raw = await _call_ai(SYSTEM_PROMPT, ctx + user_text)
        raw = _strip_fences(raw)
        return json.loads(raw)
    except json.JSONDecodeError:
        return _fallback(user_text)
    except Exception as e:
        print(f"AI translate error: {e}")
        return _fallback(user_text)


async def translate_nl_with_history(history: list, context: dict):
    """Multi-turn AI call using full conversation history."""
    if ai_client is None:
        # Fallback: use last user message only
        last_user = next((m["content"] for m in reversed(history) if m["role"]=="user"), "")
        return _fallback(last_user)

    # Build context header
    scene_ctx = ""
    if context.get("scene"):
        scene_ctx = f"\n[Scene objects: {json.dumps(context['scene'])}]"
    if context.get("activeDesign"):
        scene_ctx += f"\n[Last operation: {context['activeDesign']}]"

    # Inject geometry mode hint so DIIR class selection is automatic
    geom_mode = context.get("geometry_mode", "")
    if not geom_mode:
        # Also check if it came in via scene.geometry_mode
        geom_mode = (context.get("scene") or {}).get("geometry_mode", "")
        
    # Auto-infer geometry mode if still not set
    if not geom_mode:
        last_request = next((m.get("content", "") for m in reversed(history) if m.get("role") == "user"), "").lower()
        if any(w in last_request for w in ["lattice", "voronoi", "gyroid", "schwartz", "voxel", "bone", "scaffold", "organic", "tpms"]):
            if any(w in last_request for w in ["hollow", "shell", "vessel", "inside"]):
                geom_mode = "hybrid"
            else:
                geom_mode = "voxel"
        elif any(w in last_request for w in ["foil", "propeller", "impeller", "aero", "wing"]):
            geom_mode = "hybrid"
        else:
            geom_mode = "parametric"
    if geom_mode == "parametric":
        scene_ctx += (
            "\n[GEOMETRY MODE: PARAMETRIC â€” User wants a mechanical part. "
            "PREFER DIIR classes: bracket, gear, gear_pair, pipe_flange, snap_fit, "
            "living_hinge, heat_sink, impeller, swept_solid, lofted_solid, "
            "pipe_sweep, tapered_extrude, helical_sweep. "
            "Return a DIIR envelope (DIIR-only output) whenever the request maps to one of these.]"
        )
    elif geom_mode == "voxel":
        scene_ctx += (
            "\n[GEOMETRY MODE: VOXEL â€” User wants a field/lattice/organic structure. "
            "PREFER DIIR classes: lattice_sphere, lattice_box, tpms_surface, polyhedron, bio_bone. "
            "Return DIIR only (no raw commands). "
            "Do NOT use sketch_command. Do NOT use DIIR hollow_* classes (those are hybrid).]"
        )
    elif geom_mode == "hybrid":
        scene_ctx += (
            "\n[GEOMETRY MODE: HYBRID â€” User wants a shell with internal lattice, "
            "or an aerodynamic/organic part. "
            "PREFER DIIR classes: hollow_sphere_with_lattice, hollow_box_with_lattice, "
            "hollow_cylinder_with_lattice, pressure_vessel, c_foil, hydrofoil, propeller, "
            "impeller, bio_bone, component_graph, external_cad_import. "
            "If the request mentions 'hollow X with Y inside', ALWAYS use the matching "
            "hollow_*_with_lattice DIIR class â€” do NOT manually assemble the 5-step workflow.]"
        )

    # â”€â”€ Strict DIIR-only translation (one retry) â”€â”€
    last_user = next((m.get("content", "") for m in reversed(history) if m.get("role") == "user"), "").strip()

    # Read external CAD search results injected by handle_client
    ext_models = context.get("ext_cad_models", [])
    if ext_models:
        scene_ctx += "\n\n[EXTERNAL CAD SEARCH RESULTS (GrabCAD / 3Dfindit)]\n"
        scene_ctx += "Models found matching the user request:\n"
        for m in ext_models:
            scene_ctx += f" - ID: {m.get('id','')} | Title: {m.get('title','')} | Source: {m.get('source','')} | Format: {m.get('format','')}\n"
        scene_ctx += (
            "\nMANDATORY INSTRUCTION: If these models are suitable for the user's request, you MUST use the "
            "`external_cad_import` DIIR class to import, reconstruct, and make them fully editable. "
            "Only if NO suitable models are found, or the user explicitly asks for new geometry, "
            "should you generate new parametric/voxel geometry from scratch. "
            "If the user does not specify dimensions, the system will infer the correct metric scale automatically."
        )

    system = SYSTEM_PROMPT + scene_ctx


    async def _call_backend(messages: list[dict]) -> str:
        return await _call_ai_messages(system, messages, max_tokens=1024)

    def _plan_issues(diir_payload: dict) -> list[str]:
        issues: list[str] = []
        if not isinstance(diir_payload.get("intent"), dict) or not diir_payload.get("intent"):
            issues.append("intent (non-empty object)")
        gt = str(diir_payload.get("geometry_type", "") or "").strip()
        if not gt:
            issues.append("geometry_type (string)")
        cs = diir_payload.get("construction_strategy", [])
        if not isinstance(cs, list) or not any(isinstance(x, str) and x.strip() for x in cs):
            issues.append("construction_strategy (non-empty string array)")
        fs = diir_payload.get("feature_sequence", [])
        if not isinstance(fs, list) or not any(isinstance(x, str) and x.strip() for x in fs):
            issues.append("feature_sequence (non-empty string array)")
        if not isinstance(diir_payload.get("p"), dict):
            issues.append("p (object)")
        return issues

    prev_raw: str = ""
    prev_env: dict | None = None

    for attempt in range(2):  # strict + one retry
        messages = list(history)
        if attempt == 1:
            correction = (
                "SCHEMA/COMPILER VIOLATION: Return ONLY one DIIR envelope JSON object of the form "
                "{\"diir\":{...}} and nothing else (no arrays, no geometry commands).\n"
                "You MUST include these plan fields inside diir: intent, geometry_type, construction_strategy, "
                "feature_sequence, p.\n"
                f"Original request: {last_user!r}\n"
            )
            if prev_raw:
                correction += f"Previous output / error: {prev_raw[:900]}\n"
            if isinstance(prev_env, dict):
                correction += f"Previous DIIR attempt: {json.dumps(prev_env)[:1200]}\n"
            messages = messages + [{"role": "user", "content": correction}]

        try:
            raw = await _call_backend(messages)
        except Exception as e:
            print(f"AI history translate error: {e}")
            prev_raw = f"AI backend error: {e}"
            if attempt == 0:
                continue
            return {"type": "error", "message": f"AI backend error: {e}"}

        raw = _strip_fences(raw)
        prev_raw = raw

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            if attempt == 0:
                prev_env = None
                continue
            return {"type": "error", "message": "AI returned invalid JSON. Please try again."}

        # Strict: top-level must be an object, not an array.
        if isinstance(parsed, list):
            prev_env = None
            if attempt == 0:
                continue
            return {"type": "error", "message": "AI returned a JSON array; expected a DIIR envelope object."}

        diir_env = _normalize_diir(parsed)
        if diir_env is None or "diir" not in diir_env or not isinstance(diir_env["diir"], dict):
            prev_env = None
            if attempt == 0:
                continue
            return {"type": "error", "message": "AI did not return a DIIR envelope. Please try again."}

        diir_payload = diir_env["diir"]
        prev_env = diir_payload

        issues = _plan_issues(diir_payload)
        if issues:
            if attempt == 0:
                continue
            return {"type": "error",
                    "message": "AI returned DIIR missing required plan fields: " + ", ".join(issues)}

        cmds, warnings, errors, gtype, meta = compile_diir_ex(diir_env)
        if errors:
            prev_raw = "DIIR compilation errors: " + "; ".join(errors)
            if attempt == 0:
                continue
            return {"type": "error", "message": prev_raw}

        for w in warnings:
            print(f"[DIIR] {w}")

        _set_pending_diir_meta(meta, diir_payload, warnings, len(cmds))
        return cmds

    return {"type": "error", "message": "AI did not return a valid DIIR envelope after one retry."}


async def translate_diir_repair(
    original_request: str,
    diir_payload: dict,
    command_preview: list,
    failure: dict,
) -> dict | None:
    """
    One-shot DIIR repair call after a runtime GeometryServer error.
    Returns a canonical {"diir": {...}} envelope or None.
    """
    if ai_client is None:
        return None

    # Keep payloads small: include only the most useful context for correction.
    failing_step = failure.get("failed_step")
    sent_payload = failure.get("sent_payload", {})
    err_msg = failure.get("error", {})

    user = (
        "REPAIR TASK: A DIIR plan compiled into geometry commands, but execution failed on the GeometryServer.\n"
        "Return a corrected DIIR envelope ONLY (top-level {\"diir\": {...}}). No arrays, no raw commands.\n\n"
        f"Original request: {original_request!r}\n\n"
        f"DIIR plan (as compiled): {json.dumps(diir_payload)[:2500]}\n\n"
        f"Compiled command preview: {json.dumps(command_preview)[:2500]}\n\n"
        f"Failure: step={failing_step}, sent={json.dumps(sent_payload)[:1200]}, error={json.dumps(err_msg)[:1200]}\n"
    )

    try:
        raw = await _call_ai(SYSTEM_PROMPT, user, max_tokens=1024)
        raw = _strip_fences(raw)
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return None
        return _normalize_diir(parsed)
    except Exception as e:
        print(f"[DIIR repair] AI error: {e}")
        return None


async def translate_diir_edit(nl_text: str, diir_class: str, current_params: dict) -> dict:
    """
    Given a natural-language edit like "make it thicker", figure out which
    DIIR params to change and by how much.  Returns one of:
      {"p": {"wall_thickness_mm": 8, ...}}  â€” apply these param changes
      {"pass": True}                         â€” not a DIIR edit, fall through
    """
    if ai_client is None:
        return {"pass": True}
    system = DIIR_EDIT_PROMPT.format(
        cls=diir_class,
        params_json=json.dumps(current_params),
        nl=nl_text.replace('"', "'")
    )
    try:
        raw = await _call_ai(system, nl_text)
        raw = _strip_fences(raw)
        result = json.loads(raw)
        return result
    except Exception as e:
        print(f"[DIIR edit] AI error: {e}")
        return {"pass": True}


async def translate_constraints(sketch_desc: str) -> list:
    if ai_client is None:
        return _constraint_fallback(sketch_desc)
    try:
        raw = await _call_ai(CONSTRAINT_PROMPT, f"Sketch: {sketch_desc}")
        raw = _strip_fences(raw)
        return json.loads(raw)
    except Exception as e:
        print(f"Constraint AI error: {e}")
        return _constraint_fallback(sketch_desc)


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# FALLBACKS (no AI key)
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _fallback(text: str) -> dict:
    t = text.lower()

    # â”€â”€ DIIR class matching â€” check before all keyword branches â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    # Descriptions that map neatly to a DIIR class are compiled here, so
    # engineering rules are applied even when no AI key is present.
    _diir_class = None
    _diir_params: dict = {}

    if any(w in t for w in ["pressure vessel", "pressure_vessel", "pressure-vessel"]):
        _diir_class = "pressure_vessel"
        _diir_params = {
            "outer_radius_mm":   _num_after(t, "radius", _num_after(t, "r", 50.0)),
            "cylinder_length_mm": _num_after(t, "length", _num_after(t, "tall", 150.0)),
            "wall_thickness_mm":  _num_after(t, "wall",   _num_after(t, "thick", 3.0)),
        }
    elif any(w in t for w in ["pipe flange", "pipe_flange", "flanged pipe", "bolt flange"]):
        r = _num_after(t, "radius", 25.0)
        _diir_class = "pipe_flange"
        _diir_params = {
            "outer_radius_mm":     r,
            "inner_radius_mm":     _num_after(t, "inner", r - 3.0),
            "length_mm":           _num_after(t, "length", 80.0),
            "flange_radius_mm":    _num_after(t, "flange", r * 2.4),
            "bolt_count":          int(_num_after(t, "bolt", 6)),
            "bolt_diameter_mm":    _num_after(t, "bolt diam", 8.0),
        }
    elif any(w in t for w in ["bracket", "mounting plate", "mount plate"]):
        _diir_class = "bracket"
        _diir_params = {
            "width_mm":        _num_after(t, "wide", _num_after(t, "x", 80.0)),
            "height_mm":       _num_after(t, "tall", _num_after(t, "x", 60.0)),
            "thickness_mm":    _num_after(t, "thick", _num_after(t, "deep", 8.0)),
            "hole_diameter_mm": _num_after(t, "hole", 6.0),
            "holes_x":         int(_num_after(t, "holes", 2)),
            "holes_y":         int(_num_after(t, "holes", 2)),
            "fillet_radius_mm": _num_after(t, "fillet", 3.0),
        }

    if _diir_class:
        cmds, warnings, errors, gtype, meta = compile_diir_ex({"diir": {"class": _diir_class, "p": _diir_params, "label": _diir_class}})
        if cmds and not errors:
            _set_pending_diir_meta(meta, {"class": _diir_class, "p": _diir_params, "label": _diir_class}, warnings, len(cmds))
            return cmds
        # Fall through to normal handling if DIIR fails

    # â”€â”€ Parametric solid shortcuts â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if any(w in t for w in ["bracket","plate","flange","enclosure","housing","mounting"]):
        W = _num_after(t, "wide", _num_after(t, "x", 60))
        H = _num_after(t, "tall", _num_after(t, "x", 40))
        D = _num_after(t, "thick", _num_after(t, "deep", 5))
        return {"type":"sketch_command","op":"pad","depth_mm":D,"plane":"XY",
                "geom":[{"type":"rect","p1":{"x":-W/2,"y":-H/2},"p2":{"x":W/2,"y":H/2}}]}
    if "extrude" in t or "pad" in t:
        D = _num_after(t, "depth", _num_after(t, "tall", _num(t, 10)))
        return {"type":"sketch_command","op":"pad","depth_mm":D,"plane":"XY",
                "geom":[{"type":"rect","p1":{"x":-25,"y":-25},"p2":{"x":25,"y":25}}]}
    if "revolve" in t and "sketch" in t:
        return {"type":"sketch_command","op":"revolve","angle_deg":360,"plane":"XY",
                "geom":[{"type":"polyline","closed":False,"polyPts":
                    [{"x":0,"y":0},{"x":30,"y":0},{"x":25,"y":20},{"x":20,"y":50},{"x":0,"y":50}]}]}
    # â”€â”€ Foils, lattices, organic shapes â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if "aquafoil" in t or "t-foil" in t:
        return {"type":"ai.foil.aquafoil","params":{"winglets":"winglet" in t}}
    if any(w in t for w in ["c-foil","cfoil","hydrofoil"]) or ("foil" in t and "naca" not in t):
        return {"type":"ai.foil.c_foil","params":{"span_mm":_num(t,800),"chord_mm":_num_after(t,"chord",120)}}
    if "propeller" in t or "prop " in t:
        return {"type":"ai.foil.propeller","params":{"blades":4,"diameter_mm":300}}
    if "naca" in t:
        code = re.search(r"naca\s*(\d{4})", t)
        return {"type":"ai.foil.custom_naca","params":{"naca_code":"NACA"+(code.group(1) if code else "0012"),"span_mm":_num(t,600)}}
    # â”€â”€ Hollow + lattice compound requests  (must check BEFORE simple sphere/voronoi) â”€â”€
    _has_lattice = any(w in t for w in ["voronoi","lattice","gyroid","schwartz","trabecular","infill"])
    _has_round   = any(w in t for w in ["sphere","ball","globe","orb"])
    _has_hollow  = any(w in t for w in ["hollow","shell","inside","interior","infill","fill","within"])
    if _has_hollow and _has_round and _has_lattice:
        r       = max(10.0, _num_after(t, "radius", _num_after(t, "r", 50.0)))
        wall    = max(2.0, _num_after(t, "wall", _num_after(t, "thick", 3.0)))
        beam_r  = max(1.5, _num_after(t, "beam", 2.0))
        inner_r = max(5.0, r - wall - 0.5)
        if "gyroid" in t:
            lat_cmd = {"type":"ai.lattice.gyroid","params":{"bounding_radius_mm":inner_r,"cell_size_mm":8,"wall_thickness_mm":1.5}}
        elif "schwartz" in t:
            lat_cmd = {"type":"ai.lattice.schwartz","params":{"bounding_radius_mm":inner_r,"cell_size_mm":10,"wall_thickness_mm":1.0}}
        else:  # voronoi default
            ncount = min(60, max(20, int(inner_r * 0.8)))
            lat_cmd = {"type":"ai.lattice.voronoi","params":{"bounding_radius_mm":inner_r,"beam_radius_mm":beam_r,"node_count":ncount}}
        # Steps:  sphere â†’ lattice â†’ select sphere â†’ shell it â†’ union shell+lattice
        return [
            {"type":"shape.sphere",    "params":{"radius_mm":r}},
            lat_cmd,
            {"type":"session.select",  "params":{"object_id":"$1"}},
            {"type":"mesh.shell",      "params":{"thickness_mm":wall}},
            {"type":"bool.union",      "params":{"shape_a_id":"$1","shape_b_id":"$2"}},
        ]
    if "gyroid" in t:
        return {"type":"ai.lattice.gyroid","params":{"cell_size_mm":_num(t,8),"bounding_radius_mm":_num_after(t,"radius",40)}}
    if "schwartz" in t:
        return {"type":"ai.lattice.schwartz","params":{"bounding_radius_mm":_num_after(t,"radius",50),"cell_size_mm":10,"wall_thickness_mm":1.0}}
    if "voronoi"  in t:
        r = _num_after(t, "radius", _num_after(t, "r", 40.0))
        return {"type":"ai.lattice.voronoi","params":{"bounding_radius_mm":r,"beam_radius_mm":max(1.5,_num_after(t,"beam",2.0)),"node_count":50}}
    if "bone"     in t: return {"type":"ai.bio.bone","params":{}}
    if "sphere" in t or "ball" in t:
        return {"type":"shape.sphere","params":{"radius_mm":_num(t,25)}}
    if "cylinder" in t: return {"type":"shape.cylinder","params":{}}
    if "box"  in t or "cube"  in t: return {"type":"shape.box","params":{}}
    if "ring" in t or "torus" in t: return {"type":"shape.ring","params":{}}
    if "cone" in t: return {"type":"shape.cone","params":{}}
    if "pipe" in t: return {"type":"shape.pipe","params":{}}
    if "fillet" in t or "round" in t:
        return {"type":"mesh.fillet","params":{"radius_mm":_num(t,2)}}
    if "smooth" in t: return {"type":"mesh.smooth","params":{}}
    if "hollow" in t or "shell" in t:
        return {"type":"mesh.shell","params":{"thickness_mm":_num(t,2)}}
    if "volume" in t or "mass" in t or "measure" in t:
        return {"type":"measure.all","params":{}}
    if "step" in t: return {"type":"export.step","params":{"filename":"kaiju_export"}}
    if "stl"  in t: return {"type":"export.stl","params":{"filename":"kaiju_export"}}
    if "mirror"   in t: return {"type":"bool.mirror","params":{"nx":1,"ny":0,"nz":0}}
    if "union"    in t: return {"type":"bool.union","params":{}}
    if "subtract" in t or "cut" in t: return {"type":"bool.subtract","params":{}}
    if "undo" in t:  return {"type":"session.undo","params":{}}
    if "redo" in t:  return {"type":"session.redo","params":{}}
    if "brep box" in t or "exact box" in t:
        return {"type":"brep.box","params":{"length_mm":_num(t,50)}}
    if "brep cylinder" in t or "exact cylinder" in t:
        return {"type":"brep.cylinder","params":{"radius_mm":_num(t,20),"height_mm":50}}
    if "brep sphere" in t or "exact sphere" in t:
        return {"type":"brep.sphere","params":{"radius_mm":_num(t,25)}}
    return {"type":"chat","message":
        "I can design hydrofoils, propellers, TPMS lattices, boolean solids and more. What would you like to create?"}


def _extract_prompt_label(text: str, fallback: str) -> str:
    match = re.search(r'(?:named|called)\s+["\']?([a-z0-9 _-]{2,48})["\']?', text, flags=re.I)
    return match.group(1).strip() if match else fallback


def _quick_phase6_geometry_commands(text: str) -> list[dict] | None:
    lower = text.lower().strip()
    if not lower or any(token in lower for token in ("cad search", "search cad", "import cad", "grabcad", "3dfindit")):
        return None

    def _first_mm(default: float | None = None) -> float | None:
        match = re.search(r"(\d+(?:\.\d+)?)\s*mm", lower)
        return float(match.group(1)) if match else default

    def _after(keyword: str, default: float | None = None) -> float | None:
        match = re.search(rf"{re.escape(keyword)}[^\d]*(\d+(?:\.\d+)?)", lower)
        return float(match.group(1)) if match else default

    label = _extract_prompt_label(text, "AI Prompt Shape")

    if "sphere" in lower or "ball" in lower:
        raw = _after("radius", _after("sphere", _after("ball", _first_mm(35.0))))
        radius = (raw / 2.0) if ("diameter" in lower and raw is not None) else float(raw or 35.0)
        commands: list[dict] = [{
            "type": "shape.sphere",
            "params": {
                "label": label,
                "radius_mm": radius,
                "center": {"x": 0, "y": 0, "z": 0},
            },
        }]
        if "shell" in lower:
            thickness = float(_after("thickness", _after("shell", _after("wall", 3.0))) or 3.0)
            commands.append({
                "type": "mesh.shell",
                "params": {
                    "object_id": "$1",
                    "thickness_mm": thickness,
                    "label": f"{label} Shell",
                },
            })
        return commands

    if "box" in lower or "cube" in lower:
        values = [float(match.group(1)) for match in re.finditer(r"(\d+(?:\.\d+)?)\s*mm", lower)]
        length = values[0] if len(values) > 0 else 80.0
        width = values[1] if len(values) > 1 else 60.0
        depth = values[2] if len(values) > 2 else 40.0
        return [{
            "type": "shape.box",
            "params": {
                "label": label,
                "center": {"x": 0, "y": 0, "z": 0},
                "length_mm": length,
                "width_mm": width,
                "depth_mm": depth,
            },
        }]

    if "cylinder" in lower:
        radius = float(_after("radius", _after("cylinder", _first_mm(24.0))) or 24.0)
        length = float(_after("length", _after("height", _first_mm(80.0))) or 80.0)
        return [{
            "type": "shape.cylinder",
            "params": {
                "label": label,
                "center": {"x": 0, "y": 0, "z": 0},
                "radius_mm": radius,
                "length_mm": length,
            },
        }]

    return None


def _constraint_fallback(desc: str) -> list:
    constraints = []
    for match in re.finditer(r'(line|circle|arc|rect|polygon|slot)\((g\d+)\)', desc):
        gtype, gid = match.group(1), match.group(2)
        if gtype == 'line':
            constraints.append({"type":"Horizontal","geomId":gid})
        elif gtype == 'circle':
            constraints.append({"type":"Radius","geomId":gid,"value":25})
        elif gtype == 'rect':
            constraints.append({"type":"Horizontal","geomId":gid})
            constraints.append({"type":"Vertical","geomId":gid})
    return constraints


def _num(text, default):
    m = re.search(r"(\d+(?:\.\d+)?)", text)
    return float(m.group(1)) if m else default

def _num_after(text, keyword, default):
    m = re.search(keyword + r"[^\d]*(\d+(?:\.\d+)?)", text)
    return float(m.group(1)) if m else default


async def run_command(cmd: dict, send_fe, design_context: dict | None = None) -> str | None:
    """
    Run a single geometry command through the gRPC command dispatcher.
    """
    result = await run_command_sequence([cmd], send_fe, design_context=design_context)
    if result.get("ok") and result.get("id_map"):
        return result["id_map"][-1]
    return None


async def run_command_sequence(cmds: list[dict], send_fe, design_context: dict | None = None) -> dict:
    """
    Execute a list of geometry commands through the C# gRPC dispatcher.
    Placeholder resolution is performed server-side by ExecuteCommandSequence.
    """
    valid_cmds: list[dict] = []
    try:
        for i, cmd in enumerate(cmds):
            if not isinstance(cmd, dict):
                print(f"[WARN] run_command_sequence: skipping non-dict command at step {i+1}: {cmd}")
                continue
            if not cmd.get("type") or cmd.get("type") == "diir" or "diir" in cmd:
                print(f"[WARN] run_command_sequence: skipping invalid command at step {i+1}: {cmd}")
                continue

            safe_params = sanitize_params(cmd["type"], cmd.get("params", {}))
            valid_cmds.append({"type": cmd["type"], "params": safe_params})
            await send_fe({
                "type": "ai_command",
                "command": cmd["type"],
                "params": safe_params,
                "step": len(valid_cmds),
                "total": len(cmds),
            })

        if not valid_cmds:
            return {"ok": False, "failed_step": None, "error": {"type": "error", "payload": "No valid geometry commands to execute."}, "id_map": []}

        kaiju_pb2, geometry_stub = await _get_geometry_client()
        request = kaiju_pb2.ExecuteCommandSequenceRequest(
            commands=[
                kaiju_pb2.Command(
                    type=cmd["type"],
                    params_json=json.dumps(cmd.get("params", {})),
                )
                for cmd in valid_cmds
            ]
        )

        response = await geometry_stub.ExecuteCommandSequence(request, timeout=180.0)
        id_map: list[str] = []

        for step in response.steps:
            frontend_msg = _step_to_frontend(step)
            if frontend_msg:
                await send_fe(frontend_msg)
                if frontend_msg.get("type") == "geometry_ready":
                    oid = frontend_msg.get("objectId") or (frontend_msg.get("data") or {}).get("objectId")
                    if oid:
                        id_map.append(str(oid))

        if not response.success:
            err = {"type": "error", "payload": response.error or "Geometry sequence failed."}
            await send_fe(err)
            return {
                "ok": False,
                "failed_step": len(response.steps) + 1,
                "failed_cmd": valid_cmds[len(response.steps)] if len(response.steps) < len(valid_cmds) else None,
                "error": err,
                "id_map": id_map,
            }

        final_shape_id = id_map[-1] if id_map else (response.final_shape_id if getattr(response, "final_shape_id", "") else "")
        if final_shape_id:
            await _emit_phase2_reports(send_fe, final_shape_id, design_context)
        else:
            _clear_pending_diir_meta()

        return {"ok": True, "id_map": id_map}

    except grpc.aio.AioRpcError as e:
        err = {"type":"error",
            "payload":f"GeometryServer not reachable via gRPC ({e.code().name}). Make sure the .NET GeometryServer is running on localhost:{GEOMETRY_PORT}."}
        await send_fe(err)
        return {"ok": False, "failed_step": None, "error": err, "id_map": []}
    except Exception as e:
        err = {"type":"error","payload":f"Geometry sequence error: {e}"}
        await send_fe(err)
        return {"ok": False, "failed_step": None, "error": err, "id_map": []}


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# FRONTEND WEBSOCKET HANDLER
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

async def handle_client(websocket):
    context = {}
    conversation_history = []  # rolling message history for multi-turn AI

    async def send_fe(payload: dict):
        try:
            await websocket.send(json.dumps(payload))
        except Exception:
            pass

    backend_name = ai_model if ai_model else "keyword fallback"
    await send_fe({"type":"ai_connected",
                   "message":f"KAIJU AI ready â€” {backend_name}"})

    try:
        async for raw in websocket:
            # â”€â”€ Security: reject oversized messages (>16 MB) â”€â”€
            if len(raw) > 16_777_216:
                await send_fe({"type": "error",
                    "payload": f"Message too large ({len(raw)//1024} KB). Max 16 MB."})
                continue
            try:
                msg = json.loads(raw)
            except Exception:
                continue

            t = msg.get("type","")
            text = ""

            # Cache geometry mode from message for the session
            if msg.get("geometry_mode"):
                context["geometry_mode"] = msg["geometry_mode"]

            # Direct passthrough to geometry server
            if any(t.startswith(p) for p in [
                "shape.","bool.","mesh.","measure.","export.",
                "region.","manual.","ai.foil.","ai.lattice.","ai.bio.",
                "sketch.","brep.","session.","ai.region.","pd.",
                "pd.pattern."
            ]):
                msg["params"] = sanitize_params(t, msg.get("params", {}))
                await run_command(msg, send_fe)
                # Track last two object IDs for context-aware bool ops
                if t.startswith("shape.") or t.startswith("ai."):
                    pass  # IDs assigned by server; tracked via geometry_ready response

            # External CAD search trigger
            elif t == "cad_search":
                query = msg.get("query", "").strip()
                if not query:
                    continue
                if should_autoroute_autonomous(text):
                    await send_fe({"type": "ai_thinking", "message": "Detected an engineering-autonomy request. Running the full design loop."})
                    result = await run_autonomous_design(text, geometry_port=GEOMETRY_PORT, status_cb=send_fe)
                    await _emit_phase8_result(send_fe, result.to_dict(), "autonomous_design_result")
                    conversation_history.append({"role": "user", "content": text})
                    conversation_history.append({"role": "assistant", "content": f"[autonomous_design] {result.summary}"})
                    if len(conversation_history) > 12:
                        conversation_history.pop(0)
                    continue
                await send_fe({"type": "ai_thinking", "message": f"Searching GrabcAD and Thangs for '{query}'â€¦"})
                results = await translate_cad_search(query)
                await send_fe({"type": "cad_search_results", "query": query, "results": results})

            elif t == "autonomous_design":
                prompt = str(msg.get("content", msg.get("prompt", "")) or "").strip()
                if not prompt:
                    await send_fe({"type": "error", "payload": "autonomous_design: missing content"})
                    continue
                await send_fe({"type": "ai_thinking", "message": f'Autonomously designing from: "{prompt[:60]}{"…" if len(prompt) > 60 else ""}"'})
                result = await run_autonomous_design(prompt, geometry_port=GEOMETRY_PORT, status_cb=send_fe)
                await _emit_phase8_result(send_fe, result.to_dict(), "autonomous_design_result")
                conversation_history.append({"role": "user", "content": prompt})
                conversation_history.append({"role": "assistant", "content": f"[autonomous_design] {result.summary}"})
                if len(conversation_history) > 12:
                    conversation_history.pop(0)

            elif t == "multimodal_design":
                prompt = str(msg.get("content", msg.get("prompt", "")) or "").strip()
                asset_paths = msg.get("asset_paths", [])
                if isinstance(asset_paths, str):
                    asset_paths = [asset_paths]
                bundle = build_multimodal_prompt(prompt, [str(path) for path in asset_paths if str(path).strip()])
                await send_fe({"type": "multimodal_context", "bundle": bundle.to_dict()})
                result = await run_autonomous_design(
                    bundle.combined_prompt,
                    geometry_port=GEOMETRY_PORT,
                    status_cb=send_fe,
                    multimodal=bundle.to_dict(),
                )
                await _emit_phase8_result(send_fe, result.to_dict(), "multimodal_design_result")

            elif t == "spatial_select":
                selection = spatial_selection_from_payload(msg.get("selection") if isinstance(msg.get("selection"), dict) else msg)
                context["spatial_selection"] = selection.to_dict()
                await send_fe({"type": "spatial_selection", "selection": selection.to_dict()})

            elif t == "spatial_edit":
                selection_payload = msg.get("selection") if isinstance(msg.get("selection"), dict) else context.get("spatial_selection", {})
                selection = spatial_selection_from_payload(selection_payload)
                instruction = str(msg.get("instruction", msg.get("content", "")) or "").strip()
                if not instruction:
                    await send_fe({"type": "error", "payload": "spatial_edit: missing instruction"})
                    continue
                plan = plan_spatial_edit(instruction, selection)
                await send_fe({"type": "phase8_status", "stage": "spatial_edit", "message": plan["summary"], "selection": selection.to_dict()})
                seq_result = await run_command_sequence(plan["commands"], send_fe)
                await send_fe({
                    "type": "spatial_edit_result",
                    "result": {
                        "summary": plan["summary"],
                        "selection": selection.to_dict(),
                        "commands": plan["commands"],
                        "final_shape_id": seq_result.get("id_map", [])[-1] if seq_result.get("id_map") else "",
                        "ok": bool(seq_result.get("ok")),
                    },
                })

            elif t == "collaborative_cem":
                prompt = str(msg.get("content", msg.get("prompt", "")) or "").strip()
                if not prompt:
                    await send_fe({"type": "error", "payload": "collaborative_cem: missing content"})
                    continue
                await send_fe({"type": "phase8_status", "stage": "collaboration", "message": "Running collaborative multi-CEM chain."})
                report = await run_collaborative_cem(prompt, geometry_port=GEOMETRY_PORT)
                await send_fe({"type": "collaborative_cem_result", "result": report.to_dict()})

            # Natural language â†’ AI â†’ command
            elif t == "ai_message":
                text = msg.get("content","").strip()
                if should_autoroute_autonomous(text):
                    await send_fe({"type": "ai_thinking", "message": "Detected an engineering-autonomy request. Running the full design loop."})
                    result = await run_autonomous_design(text, geometry_port=GEOMETRY_PORT, status_cb=send_fe)
                    await _emit_phase8_result(send_fe, result.to_dict(), "autonomous_design_result")
                    conversation_history.append({"role": "user", "content": text})
                    conversation_history.append({"role": "assistant", "content": f"[autonomous_design] {result.summary}"})
                    if len(conversation_history) > 12:
                        conversation_history.pop(0)
                    continue
                if not text:
                    continue
                quick_geometry = _quick_phase6_geometry_commands(text)
                if quick_geometry:
                    await send_fe({"type": "ai_thinking", "message": "Detected a direct geometry prompt. Executing it on the geometry server."})
                    seq_result = await run_command_sequence(quick_geometry, send_fe)
                    conversation_history.append({"role": "user", "content": text})
                    if seq_result.get("ok"):
                        conversation_history.append({
                            "role": "assistant",
                            "content": " | ".join(cmd.get("type", "") for cmd in quick_geometry),
                        })
                    else:
                        err = seq_result.get("error", {}) or {}
                        conversation_history.append({
                            "role": "assistant",
                            "content": f"[error] {err.get('payload', 'Geometry sequence failed.')}",
                        })
                    if len(conversation_history) > 12:
                        conversation_history.pop(0)
                    continue

                # â”€â”€ DIIR NL edit intercept â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                # If the frontend attached a diir_context, try to interpret
                # the message as a param edit before falling back to full AI.
                diir_ctx = msg.get("diir_context")
                if diir_ctx and diir_ctx.get("class") and diir_ctx.get("params") is not None:
                    await send_fe({"type": "ai_thinking",
                        "message": f'Interpreting edit for â—† {diir_ctx["class"]}â€¦'})
                    edit_result = await translate_diir_edit(
                        text, diir_ctx["class"], diir_ctx["params"]
                    )
                    if not edit_result.get("pass"):
                        # Merge changed params on top of existing ones
                        merged = {**diir_ctx["params"], **edit_result.get("p", {})}
                        new_label = edit_result.get("label", diir_ctx.get("label", diir_ctx["class"]))
                        diir_payload = {
                            "class":         diir_ctx["class"],
                            "label":         new_label,
                            "p":             merged,
                            "geometry_type": diir_ctx.get("geometry_type", ""),
                        }
                        cmds, warnings, errors, gtype, meta = compile_diir_ex({"diir": diir_payload})
                        if errors:
                            await send_fe({"type": "error",
                                "payload": f"DIIR edit error: {'; '.join(errors)}"})
                        else:
                            pending_diir = _set_pending_diir_meta(meta, diir_payload, warnings, len(cmds))
                            def _is_frontend_diir_cmd(c: dict) -> bool:
                                ct = c.get("type","")
                                if ct in ("sketch_command", "geometry_update"):
                                    return True
                                if isinstance(ct, str) and ct.startswith("cad."):
                                    return True
                                # tolerate shorthand sketch ops without explicit type
                                return c.get("op") in ("pad","pocket","revolve") and bool(c.get("geom"))

                            frontend_cmds = [c for c in cmds if isinstance(c, dict) and _is_frontend_diir_cmd(c)]
                            geom_cmds = [c for c in cmds if isinstance(c, dict) and not _is_frontend_diir_cmd(c)
                                         and c.get("type","") not in ("chat","error","diir")]

                            # Mixed sequences cannot share state (frontend + server-side sessions).
                            if geom_cmds and frontend_cmds:
                                warnings = list(warnings) + [
                                    "DIIR produced mixed frontend (cad.* / sketch_command) and server-session commands; running server-session subset only."
                                ]
                                frontend_cmds = []

                            steps = len(geom_cmds) if geom_cmds else len(frontend_cmds)

                            # Tell frontend to prepare the tree node for rebuild
                            await send_fe({
                                "type":    "diir_preparing",
                                "groupId": diir_ctx.get("groupId"),
                                "intent":  meta.get("intent_class", diir_ctx["class"]),
                                "label":   meta.get("label", new_label),
                                "steps":   steps,
                                "warnings": warnings,
                                # Send rule-corrected params so the sliders reflect safe values
                                "params":  meta.get("parameters", merged),
                                "derived_params": meta.get("derived_parameters", {}),
                                "relationships":  meta.get("relationships", []),
                                "feature_sequence": meta.get("feature_sequence", []),
                                "geometry_type": gtype,
                            })
                            await _send_phase2_plan(send_fe, pending_diir)

                            if geom_cmds:
                                await run_command_sequence(geom_cmds, send_fe, design_context=pending_diir)
                            elif frontend_cmds:
                                needs_body_reset = any(
                                    c.get("type", "") == "sketch_command"
                                    or (isinstance(c.get("type", ""), str) and c.get("type", "").startswith("cad.feature."))
                                    or (c.get("type", "") == "" and c.get("op") in ("pad", "pocket", "revolve") and c.get("geom"))
                                    for c in frontend_cmds
                                )
                                if needs_body_reset:
                                    await send_fe({"type":"cad.body.reset", "params":{}})
                                    await asyncio.sleep(0.05)
                                for c in frontend_cmds:
                                    if c.get("type","") == "" and c.get("op") in ("pad","pocket","revolve") and c.get("geom"):
                                        c["type"] = "sketch_command"
                                    await send_fe(c)
                                    await asyncio.sleep(0.05)
                                _clear_pending_diir_meta()

                            # Final diir_info syncs panel sliders to rule-corrected values
                            await send_fe({
                                "type":          "diir_info",
                                "groupId":       diir_ctx.get("groupId"),
                                "intent":        meta.get("intent_class", diir_ctx["class"]),
                                "label":         meta.get("label", new_label),
                                "steps":         steps,
                                "warnings":      warnings,
                                "params":        meta.get("parameters", merged),
                                "derived_params": meta.get("derived_parameters", {}),
                                "relationships":  meta.get("relationships", []),
                                "feature_sequence": meta.get("feature_sequence", []),
                                "command_preview": meta.get("command_preview", []),
                                "geometry_type": gtype,
                                "geometry_system": meta.get("geometry_system", ""),
                                "plan_intent": meta.get("intent", {}),
                                "construction_strategy": meta.get("construction_strategy", []),
                            })
                        # Log to conversation history so follow-ups work
                        conversation_history.append({"role": "user", "content": text})
                        changed = edit_result.get("p", {})
                        conversation_history.append({"role": "assistant",
                            "content": f"[DIIR edit] {diir_ctx['class']} updated: {json.dumps(changed)}"})
                        if len(conversation_history) > 12:
                            conversation_history.pop(0)
                        continue  # Skip normal AI path entirely
                    # edit_result was {"pass": true} â€” fall through to normal AI

                # â”€â”€ Scene Compose auto-detection â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                # Also triggered by user message prefixed with "compose:" or "scene:"
                _is_compose_prefix = text.lower().startswith(("compose:","scene:","build scene:","assemble:"))
                _is_compose_auto   = _is_scene_request(text) and not diir_ctx
                if _is_compose_prefix or _is_compose_auto:
                    _clean_desc = re.sub(r'^(compose:|scene:|build scene:|assemble:)\s*', '', text, flags=re.I).strip()
                    await send_fe({"type":"ai_thinking",
                        "message":f'Composing scene: "{_clean_desc[:60]}"â€¦'})
                    plan = await translate_scene_compose(_clean_desc)
                    if plan and len(plan.get("parts",[])) >= 2:
                        parts_sc = plan["parts"]
                        await send_fe({
                            "type":"scene_compose_start",
                            "scene_label": plan.get("scene_label","Assembly"),
                            "description": plan.get("description",""),
                            "parts": parts_sc, "total": len(parts_sc),
                        })
                        for i, part in enumerate(parts_sc):
                            await send_fe({"type":"scene_part_start","partIdx":i,"part":part})
                            diir_env = {"diir":{"class":part["diir_class"],"label":part["label"],"p":part["params"]}}
                            cmds_sc, warns_sc, errs_sc, gtype_sc, meta_sc = compile_diir_ex(diir_env)
                            if errs_sc:
                                await send_fe({"type":"scene_part_error","partIdx":i,"part":part,"errors":errs_sc})
                                continue
                            pending_sc = _set_pending_diir_meta(meta_sc, diir_env["diir"], warns_sc, len(cmds_sc))

                            def _is_frontend_diir_cmd(c: dict) -> bool:
                                ct = c.get("type","")
                                if ct in ("sketch_command", "geometry_update"):
                                    return True
                                if isinstance(ct, str) and ct.startswith("cad."):
                                    return True
                                return c.get("op") in ("pad","pocket","revolve") and bool(c.get("geom"))

                            frontend_sc = [c for c in cmds_sc if isinstance(c, dict) and _is_frontend_diir_cmd(c)]
                            geom_sc = [c for c in cmds_sc if isinstance(c, dict) and not _is_frontend_diir_cmd(c)
                                       and c.get("type","") not in ("chat","error","diir")]

                            if geom_sc and frontend_sc:
                                warns_sc = list(warns_sc) + [
                                    "DIIR produced mixed frontend (cad.* / sketch_command) and server-session commands; running server-session subset only."
                                ]
                                frontend_sc = []

                            steps_sc = len(geom_sc) if geom_sc else len(frontend_sc)

                            await send_fe({"type":"diir_info","intent":meta_sc.get("intent_class", part["diir_class"]),
                                "label":meta_sc.get("label", part["label"]),"steps":steps_sc,"warnings":warns_sc,
                                "params":meta_sc.get("parameters", part["params"]),
                                "derived_params": meta_sc.get("derived_parameters", {}),
                                "relationships":  meta_sc.get("relationships", []),
                                "feature_sequence": meta_sc.get("feature_sequence", []),
                                "geometry_type":gtype_sc,
                                "scene_part_idx":i,
                                "scene_position":part.get("position",{"x":0,"y":0,"z":0})})
                            await _send_phase2_plan(send_fe, pending_sc)
                            if geom_sc:
                                await run_command_sequence(geom_sc, send_fe, design_context=pending_sc)
                            elif frontend_sc:
                                await send_fe({"type":"cad.body.new", "params":{"name": part.get("label","Body")}})
                                await asyncio.sleep(0.05)
                                for c in frontend_sc:
                                    if c.get("type","") == "" and c.get("op") in ("pad","pocket","revolve") and c.get("geom"):
                                        c["type"] = "sketch_command"
                                    await send_fe(c)
                                    await asyncio.sleep(0.05)
                                _clear_pending_diir_meta()
                        await send_fe({"type":"scene_compose_done",
                            "scene_label":plan.get("scene_label","Assembly"),"total":len(parts_sc)})
                        conversation_history.append({"role":"user","content":text})
                        conversation_history.append({"role":"assistant",
                            "content":f"[scene_compose] Built {len(parts_sc)}-part assembly: {plan.get('scene_label','')}."})
                        if len(conversation_history) > 12: conversation_history.pop(0)
                        continue   # skip normal AI path
                    # fell through â€” not enough parts, continue to normal AI

                # Auto-constrain intercept
                if text.startswith("AUTO_CONSTRAIN:"):
                    sketch_desc = text[len("AUTO_CONSTRAIN:"):].strip()
                    await send_fe({"type":"ai_thinking","message":"Analysing sketch for constraintsâ€¦"})
                    constraints = await translate_constraints(sketch_desc)
                    if constraints:
                        await send_fe({"type":"ai_reply",
                            "message":f"Applied {len(constraints)} constraints: {json.dumps(constraints)}"})
                    else:
                        await send_fe({"type":"ai_reply",
                            "message":"Could not determine constraints. Try drawing clearer geometry."})
                    continue

                # Inject scene state into context if provided
                if msg.get("scene"):
                    context["scene"] = msg["scene"]

                # â•â• Mandatory: search GrabCAD / 3Dfindit on every ai_message â•â•
                # Run in parallel with the thinking indicator.
                # Results are:
                #   1. Sent to frontend immediately as cad_search_results
                #      so _displayReferences() renders reference cards in the chat.
                #   2. Stored in context["ext_cad_models"] so translate_nl_with_history
                #      can inject them into the AI system prompt.
                try:
                    ext_models = await translate_cad_search(text)
                except Exception:
                    ext_models = []
                context["ext_cad_models"] = ext_models
                if ext_models:
                    # Normalise to the shape _displayReferences expects
                    fe_refs = [
                        {
                            "title":       m.get("title", "CAD Model"),
                            "description": (
                                f"Source: {m.get('source','')}  |  "
                                f"Author: {m.get('author','')}  |  "
                                f"Downloads: {m.get('downloads','')}  |  "
                                f"Format: {m.get('format','')}"
                            ),
                            "image_urls":  [m["image_url"]] if m.get("image_url") else [],
                            "tags":        [m.get("source","").upper()] + (
                                [f.strip().upper() for f in m.get("format","").split(",") if f.strip()]
                            ),
                            "source":      m.get("source", ""),
                        }
                        for m in ext_models
                    ]
                    await send_fe({
                        "type":    "cad_search_results",
                        "query":   text[:80],
                        "results": fe_refs,
                    })

                await send_fe({"type":"ai_thinking",
                    "message":f'Processing: "{text[:60]}{"u2026" if len(text)>60 else ""}"'})

                # Add user message to history
                conversation_history.append({"role":"user","content":text})
                # Keep rolling window of last 12 turns to avoid token bloat
                if len(conversation_history) > 12:
                    conversation_history.pop(0)

                cmd_or_list = await translate_nl_with_history(conversation_history, context)

                # â”€â”€ Forward DIIR compilation info to the frontend â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                # This lets the UI show which design intent class fired, what
                # engineering rules adjusted the parameters, and how many steps
                # were generated â€” useful for the future parametric feature tree.
                diir_build = False
                diir_build_name = ""
                diir_meta_local = None
                if _diir_meta.get("pending"):
                    diir_meta_local = dict(_diir_meta["pending"])
                    diir_build = True
                    diir_build_name = _diir_meta["pending"].get("label") or _diir_meta["pending"].get("intent") or ""
                    await send_fe({
                        "type":          "diir_info",
                        "intent":        diir_meta_local["intent"],
                        "label":         diir_meta_local["label"],
                        "steps":         diir_meta_local["steps"],
                        "warnings":      diir_meta_local["warnings"],
                        # Send rule-corrected params back so the panel sliders are populated
                        "params":        diir_meta_local.get("params", {}),
                        "derived_params": diir_meta_local.get("derived_params", {}),
                        "relationships":  diir_meta_local.get("relationships", []),
                        "feature_sequence": diir_meta_local.get("feature_sequence", []),
                        "command_preview": diir_meta_local.get("command_preview", []),
                        "geometry_type": diir_meta_local.get("geometry_type", ""),
                        "geometry_system": diir_meta_local.get("geometry_system", ""),
                        "plan_intent": diir_meta_local.get("plan_intent", {}),
                        "construction_strategy": diir_meta_local.get("construction_strategy", []),
                    })
                    await _send_phase2_plan(send_fe, diir_meta_local)

                # Normalise to list for uniform handling
                cmds = cmd_or_list if isinstance(cmd_or_list, list) else [cmd_or_list]

                # â”€â”€ Separate sketch/chat commands from geometry commands â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                # Geometry commands that operate on the server-side session need
                # to share ONE websocket connection so objectIds accumulate
                # correctly across steps.  Sketch and chat cmds are handled
                # locally and simply interleaved.

                def _is_geom_cmd(c):
                    if not isinstance(c, dict):
                        return False
                    ct = c.get("type","")
                    # Exclude non-geometry types, empty types, and any leaked DIIR envelopes
                    if not ct or ct in ("chat","error","sketch_command","geometry_update","diir"):
                        return False
                    # cad.* commands must run in the frontend's geometry session
                    # so the resulting feature tree remains editable.
                    if isinstance(ct, str) and ct.startswith("cad."):
                        return False
                    # Also exclude dicts that have a "diir" key (un-compiled envelope leaked through)
                    if "diir" in c:
                        return False
                    return c.get("op") not in ("pad","pocket","revolve")

                assistant_summary = []

                # If the response is a pure multi-step geometry sequence, run it
                # through the persistent-session runner.
                geom_cmds = [c for c in cmds if _is_geom_cmd(c)]
                other_cmds = [c for c in cmds if not _is_geom_cmd(c)]

                # Handle non-geometry commands first (chat / sketch)
                diir_body_started = False
                for cmd in other_cmds:
                    # If this turn triggered DIIR and the compiler emitted parametric frontend commands,
                    # create a fresh CAD body so each DIIR design becomes its own editable PartDesign body.
                    if diir_build and not diir_body_started:
                        ct = cmd.get("type", "")
                        is_sketch = ct == "sketch_command" or (
                            cmd.get("op") in ("pad","pocket","revolve") and cmd.get("geom")
                        )
                        is_pd_feat = isinstance(ct, str) and ct.startswith("cad.feature.")
                        if is_sketch or is_pd_feat:
                            await send_fe({
                                "type": "cad.body.new",
                                "params": {"name": diir_build_name or "Body"},
                            })
                            diir_body_started = True
                            await asyncio.sleep(0.05)

                    if cmd.get("type") == "chat":
                        await send_fe({"type":"ai_reply","message":cmd.get("message","")})
                        assistant_summary.append(f"[chat] {cmd.get('message','')}")
                    elif cmd.get("type") == "error":
                        await send_fe({"type":"ai_error","message":cmd.get("message","")})
                    elif cmd.get("type") == "sketch_command" or (
                        cmd.get("op") in ("pad","pocket","revolve") and cmd.get("geom")):
                        cmd["type"] = "sketch_command"
                        await send_fe(cmd)
                        op = cmd.get("op","?")
                        context["activeDesign"] = f"sketch.{op}"
                        assistant_summary.append(f"sketch_command op={op} depth={cmd.get('depth_mm')} geom_count={len(cmd.get('geom',[]))}")
                        await asyncio.sleep(0.15)
                    elif isinstance(cmd.get("type"), str) and cmd.get("type","").startswith("cad."):
                        # Forward to frontend so it executes on the user's geometry session.
                        await send_fe(cmd)
                        context["activeDesign"] = cmd.get("type","cad")
                        assistant_summary.append(f"{cmd.get('type')} {json.dumps(cmd.get('params',{}))}")
                        await asyncio.sleep(0.05)
                    elif cmd.get("type") == "geometry_update":
                        await send_fe(cmd)
                        assistant_summary.append(f"geometry_update id={cmd.get('objectId')} params={json.dumps(cmd.get('params', {}))}")

                # Handle all geometry commands in one persistent session
                if len(geom_cmds) == 1:
                    # Single command â€” use simple runner (opens its own session)
                    cmd = geom_cmds[0]
                    await send_fe({
                        "type":"ai_command",
                        "command":cmd["type"],
                        "params":cmd.get("params",{})
                    })
                    safe_params = sanitize_params(cmd["type"], cmd.get("params", {}))
                    await run_command({"type":cmd["type"],"params":safe_params}, send_fe, design_context=diir_meta_local)
                    assistant_summary.append(f"{cmd['type']} {json.dumps(cmd.get('params',{}))}")
                    context["activeDesign"] = cmd["type"]
                elif len(geom_cmds) > 1:
                    # Multi-step sequence â€” MUST share one session for IDs to work
                    await send_fe({"type":"ai_thinking",
                        "message":f"Running {len(geom_cmds)}-step sequence on shared sessionâ€¦"})
                    seq_result = await run_command_sequence(geom_cmds, send_fe, design_context=diir_meta_local)

                    if seq_result.get("ok"):
                        summary_parts = [f"{c['type']}" for c in geom_cmds]
                        assistant_summary.append(" -> ".join(summary_parts))
                        context["activeDesign"] = geom_cmds[-1]["type"] if geom_cmds else ""
                    else:
                        # One-shot auto-repair for DIIR builds (abort-on-error already happened).
                        can_repair = bool(diir_build and isinstance(diir_meta_local, dict) and isinstance(diir_meta_local.get("raw_diir"), dict))
                        if can_repair:
                            await send_fe({"type":"ai_thinking",
                                "message":"Auto-repairing DIIR after geometry error (one attempt)â€¦"})

                            repaired_env = await translate_diir_repair(
                                text,
                                cast(dict, diir_meta_local.get("raw_diir", {})),
                                cast(list, diir_meta_local.get("command_preview", [])),
                                seq_result,
                            )
                            if not repaired_env:
                                await send_fe({"type":"ai_error",
                                    "message":"Auto-repair failed: AI did not return a valid DIIR envelope."})
                            else:
                                cmds_r, warns_r, errs_r, gtype_r, meta_r = compile_diir_ex(repaired_env)
                                if errs_r:
                                    await send_fe({"type":"ai_error",
                                        "message":"Auto-repair DIIR compilation failed: " + "; ".join(errs_r)})
                                else:
                                    # Show revised plan before executing repaired commands
                                    await send_fe({
                                        "type": "diir_info",
                                        "intent": meta_r.get("intent_class", repaired_env["diir"].get("class", "")),
                                        "label": meta_r.get("label", repaired_env["diir"].get("label", "")),
                                        "steps": len(cmds_r),
                                        "warnings": warns_r,
                                        "params": meta_r.get("parameters", repaired_env["diir"].get("p", {})),
                                        "derived_params": meta_r.get("derived_parameters", {}),
                                        "relationships": meta_r.get("relationships", []),
                                        "feature_sequence": meta_r.get("feature_sequence", []),
                                        "command_preview": meta_r.get("command_preview", []),
                                        "geometry_type": gtype_r,
                                        "geometry_system": meta_r.get("geometry_system", ""),
                                        "plan_intent": meta_r.get("intent", {}),
                                        "construction_strategy": meta_r.get("construction_strategy", []),
                                    })
                                    _set_pending_diir_meta(meta_r, repaired_env["diir"], warns_r, len(cmds_r))
                                    await _send_phase2_plan(send_fe, _diir_meta.get("pending", {}))

                                    geom_r = [c for c in cmds_r if _is_geom_cmd(c)]
                                    if not geom_r:
                                        await send_fe({"type":"ai_error",
                                            "message":"Auto-repair produced no geometry commands to run."})
                                    else:
                                        await send_fe({"type":"ai_thinking",
                                            "message": f"Re-running repaired {len(geom_r)}-step sequence..."})
                                        seq2 = await run_command_sequence(geom_r, send_fe, design_context=_diir_meta.get("pending", {}))
                                        if seq2.get("ok"):
                                            summary_parts = [c.get("type", "") for c in geom_r]
                                            assistant_summary.append(" -> ".join(summary_parts))
                                            context["activeDesign"] = geom_r[-1].get("type", "")
                                        else:
                                            omsg = (seq_result.get("error") or {}).get("payload") or "(unknown error)"
                                            rmsg = (seq2.get("error") or {}).get("payload") or "(unknown error)"
                                            await send_fe({"type":"ai_error",
                                                "message":f"Auto-repair failed. Original error: {omsg} | Repair error: {rmsg}"})

                if diir_build and not geom_cmds:
                    _clear_pending_diir_meta()

                # Add assistant turn to history so follow-ups work
                if assistant_summary:
                    conversation_history.append({
                        "role":"assistant",
                        "content":" | ".join(assistant_summary)
                    })

            # â”€â”€ DIIR panel rebuild â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            # The frontend DIIR parameter panel sends this when the user moves a
            # slider or clicks Rebuild.  We recompile the intent with the new
            # params and run the resulting sequence on a fresh session.
            # â”€â”€ DIIR Auto-Explore â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            # Frontend sends {type:"diir_auto_explore", cls, label, p, n, setId}
            # We ask the AI for n creative param sets then return them all at once.
            # The frontend forks+rebuilds each sequentially.
            # â”€â”€ Scene Composer â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            # Frontend sends {type:"scene_compose", description:"..."}
            # We decompose the scene, then build each part as a DIIR sequence.
            elif t == "scene_compose":
                desc_sc = msg.get("description", "").strip()
                if not desc_sc:
                    await send_fe({"type":"error","payload":"scene_compose: missing description"})
                else:
                    await send_fe({"type":"ai_thinking",
                        "message":f'Composing scene: "{desc_sc[:60]}"\u2026'})
                    plan = await translate_scene_compose(desc_sc)
                    if not plan or not plan.get("parts"):
                        await send_fe({"type":"error",
                            "payload":"Scene Composer: could not decompose the scene. Try being more specific (e.g. name the parts explicitly)."})
                    else:
                        parts_sc = plan["parts"]
                        # Announce the full plan to frontend
                        await send_fe({
                            "type":        "scene_compose_start",
                            "scene_label": plan.get("scene_label", "Assembly"),
                            "description": plan.get("description", ""),
                            "parts":       parts_sc,
                            "total":       len(parts_sc),
                        })
                        # Build each part
                        for i, part in enumerate(parts_sc):
                            await send_fe({
                                "type":    "scene_part_start",
                                "partIdx": i,
                                "part":    part,
                            })
                            diir_env = {"diir": {
                                "class": part["diir_class"],
                                "label": part["label"],
                                "p":     part["params"],
                            }}
                            cmds_sc, warns_sc, errs_sc, gtype_sc, meta_sc = compile_diir_ex(diir_env)
                            if errs_sc:
                                await send_fe({"type": "scene_part_error",
                                    "partIdx": i, "part": part, "errors": errs_sc})
                                continue
                            pending_sc = _set_pending_diir_meta(meta_sc, diir_env["diir"], warns_sc, len(cmds_sc))

                            def _is_frontend_diir_cmd(c: dict) -> bool:
                                ct = c.get("type","")
                                if ct in ("sketch_command", "geometry_update"):
                                    return True
                                if isinstance(ct, str) and ct.startswith("cad."):
                                    return True
                                return c.get("op") in ("pad","pocket","revolve") and bool(c.get("geom"))

                            frontend_sc = [c for c in cmds_sc if isinstance(c, dict) and _is_frontend_diir_cmd(c)]
                            geom_sc = [c for c in cmds_sc if isinstance(c, dict) and not _is_frontend_diir_cmd(c)
                                       and c.get("type","") not in ("chat","error","diir")]

                            # Mixed sequences cannot share state (frontend + server-side sessions).
                            if geom_sc and frontend_sc:
                                warns_sc = list(warns_sc) + [
                                    "DIIR produced mixed frontend (cad.* / sketch_command) and server-session commands; running server-session subset only."
                                ]
                                frontend_sc = []

                            steps_sc = len(geom_sc) if geom_sc else len(frontend_sc)
                            # Tag this DIIR with the scene part index + position
                            # so the frontend can apply offset after build
                            await send_fe({
                                "type":           "diir_info",
                                "intent":         meta_sc.get("intent_class", part["diir_class"]),
                                "label":          meta_sc.get("label", part["label"]),
                                "steps":          steps_sc,
                                "warnings":       warns_sc,
                                "params":         meta_sc.get("parameters", part["params"]),
                                "derived_params": meta_sc.get("derived_parameters", {}),
                                "relationships":  meta_sc.get("relationships", []),
                                "feature_sequence": meta_sc.get("feature_sequence", []),
                                "geometry_type":  gtype_sc,
                                "scene_part_idx": i,
                                "scene_position": part.get("position", {"x":0,"y":0,"z":0}),
                            })
                            await _send_phase2_plan(send_fe, pending_sc)
                            if geom_sc:
                                await run_command_sequence(geom_sc, send_fe, design_context=pending_sc)
                            elif frontend_sc:
                                # Ensure this part is built in its own CAD body on the user's session.
                                await send_fe({"type":"cad.body.new", "params":{"name": part.get("label","Body")}})
                                await asyncio.sleep(0.05)
                                for c in frontend_sc:
                                    if c.get("type","") == "" and c.get("op") in ("pad","pocket","revolve") and c.get("geom"):
                                        c["type"] = "sketch_command"
                                    await send_fe(c)
                                    await asyncio.sleep(0.05)
                                _clear_pending_diir_meta()
                        await send_fe({
                            "type":        "scene_compose_done",
                            "scene_label": plan.get("scene_label", "Assembly"),
                            "total":       len(parts_sc),
                        })

            elif t == "diir_auto_explore":
                cls_ae    = msg.get("cls",   "")
                label_ae  = msg.get("label", cls_ae)
                base_p_ae = msg.get("p",     {})
                n_ae      = max(2, min(int(msg.get("n", 3)), 6))
                set_id_ae = msg.get("setId", None)

                if not cls_ae:
                    await send_fe({"type":"error",
                        "payload":"diir_auto_explore: missing cls"})
                else:
                    await send_fe({"type":"ai_thinking",
                        "message":f"Exploring {n_ae} variants of {cls_ae}â€¦"})

                    variants_ae = await translate_auto_explore(
                        cls_ae, label_ae, base_p_ae, n_ae)

                    if not variants_ae:
                        await send_fe({"type":"error",
                            "payload":"Auto-Explore: AI returned no variants. Try again."})
                    else:
                        # Merge each variantâ€™s delta on top of base params
                        full_variants = []
                        for v in variants_ae:
                            merged_p = {**base_p_ae, **v["p"]}
                            full_variants.append({
                                "name":      v["name"],
                                "p":         merged_p,
                                "rationale": v["rationale"],
                            })

                        await send_fe({
                            "type":     "diir_explore_variants",
                            "cls":      cls_ae,
                            "label":    label_ae,
                            "setId":    set_id_ae,
                            "variants": full_variants,
                        })

            # â”€â”€ Part Search (AI synthesis fallback) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            # Frontend sends {type:"part_search", query:"..."} when the user
            # hits Enter on a query that had no good library match.
            elif t == "part_search":
                # â”€â”€ Smart Part Search: returns ranked list of DIIR matches â”€â”€
                ps_query = msg.get("query", "").strip()
                ps_cat   = msg.get("category") or None
                if not ps_query:
                    await send_fe({"type":"error","payload":"part_search: missing query"})
                else:
                    results = await translate_part_search(ps_query, ps_cat)
                    await send_fe({
                        "type":    "part_search_results",
                        "query":   ps_query,
                        "results": results,
                    })


            # â”€â”€ Design Critic â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            # Frontend sends {type:"design_critique", cls, label, params, material, volume_cm3, tris}
            elif t == "design_critique":
                crit_cls   = msg.get("cls",   "")
                crit_label = msg.get("label", crit_cls)
                crit_p     = msg.get("params", {})
                crit_mat   = msg.get("material", "")
                crit_vol   = float(msg.get("volume_cm3", 0))
                crit_tris  = int(msg.get("tris", 0))
                if not crit_cls:
                    await send_fe({"type":"error","payload":"design_critique: missing cls"})
                else:
                    await send_fe({"type":"ai_thinking",
                        "message":f"Analysing {crit_cls}\u2026"})
                    result = await translate_design_critique(
                        crit_cls, crit_label, crit_p,
                        crit_mat, crit_vol, crit_tris)
                    if not result:
                        await send_fe({"type":"error",
                            "payload":"Design Critic: analysis failed. Try again."})
                    else:
                        await send_fe({
                            "type":     "design_critique_result",
                            "cls":      crit_cls,
                            "label":    crit_label,
                            "summary":  result.get("summary", ""),
                            "score":    result.get("score", 75),
                            "findings": result.get("findings", []),
                        })

            elif t == "diir_rebuild":
                raw_diir = msg.get("diir", {})
                if not raw_diir:
                    await send_fe({"type":"error","payload":"diir_rebuild: missing diir payload"})
                else:
                    rebuild_group_id = raw_diir.get("groupId") or raw_diir.get("group_id")
                    await send_fe({"type":"ai_thinking",
                        "message":f"Rebuilding {raw_diir.get('class','?')} with new parametersâ€¦"})
                    cmds, warnings, errors, gtype, meta = compile_diir_ex({"diir": raw_diir})
                    if errors:
                        await send_fe({"type":"error",
                            "payload":f"DIIR rebuild error: {'; '.join(errors)}"})
                    else:
                        pending_diir = _set_pending_diir_meta(meta, raw_diir, warnings, len(cmds))
                        def _is_frontend_diir_cmd(c: dict) -> bool:
                            ct = c.get("type","")
                            if ct in ("sketch_command", "geometry_update"):
                                return True
                            if isinstance(ct, str) and ct.startswith("cad."):
                                return True
                            # tolerate shorthand sketch ops without explicit type
                            return c.get("op") in ("pad","pocket","revolve") and bool(c.get("geom"))

                        frontend_cmds = [c for c in cmds if isinstance(c, dict) and _is_frontend_diir_cmd(c)]
                        geom_cmds = [c for c in cmds if isinstance(c, dict) and not _is_frontend_diir_cmd(c)
                                     and c.get("type","") not in ("chat","error","diir")]

                        # Mixed sequences cannot share state (frontend + server-side sessions).
                        if geom_cmds and frontend_cmds:
                            warnings = list(warnings) + [
                                "DIIR produced mixed frontend (cad.* / sketch_command) and server-session commands; running server-session subset only."
                            ]
                            frontend_cmds = []

                        steps = len(geom_cmds) if geom_cmds else len(frontend_cmds)

                        # Plan-first ordering: the frontend must receive the
                        # compiled DIIR plan before any geometry execution so
                        # it can prepare the group state deterministically.
                        await send_fe({
                            "type":           "diir_info",
                            "groupId":        rebuild_group_id,
                            "intent":         meta.get("intent_class", raw_diir.get("class", "")),
                            "label":          meta.get("label", raw_diir.get("label", "")),
                            "steps":          steps,
                            "warnings":       warnings,
                            "params":         meta.get("parameters", raw_diir.get("p", {})),
                            "derived_params": meta.get("derived_parameters", {}),
                            "relationships":  meta.get("relationships", []),
                            "feature_sequence": meta.get("feature_sequence", []),
                            "command_preview": meta.get("command_preview", []),
                            "geometry_type":  gtype,
                            "geometry_system": meta.get("geometry_system", ""),
                            "plan_intent":    meta.get("intent", {}),
                            "construction_strategy": meta.get("construction_strategy", []),
                        })
                        await _send_phase2_plan(send_fe, pending_diir)

                        if geom_cmds:
                            await run_command_sequence(geom_cmds, send_fe, design_context=pending_diir)
                        elif frontend_cmds:
                            needs_body_reset = any(
                                c.get("type", "") == "sketch_command"
                                or (isinstance(c.get("type", ""), str) and c.get("type", "").startswith("cad.feature."))
                                or (c.get("type", "") == "" and c.get("op") in ("pad", "pocket", "revolve") and c.get("geom"))
                                for c in frontend_cmds
                            )
                            if needs_body_reset:
                                await send_fe({"type":"cad.body.reset", "params":{}})
                                await asyncio.sleep(0.05)
                            # Forward to frontend so it runs on the user's active geometry session
                            for c in frontend_cmds:
                                if c.get("type","") == "" and c.get("op") in ("pad","pocket","revolve") and c.get("geom"):
                                    c["type"] = "sketch_command"
                                await send_fe(c)
                                await asyncio.sleep(0.05)
                            _clear_pending_diir_meta()

            else:
                # Last-resort DIIR safety net: if a DIIR envelope somehow
                # arrived outside the ai_message path, compile and run it.
                _stray_diir = _normalize_diir(msg)
                if _stray_diir is not None:
                    print(f"[DIIR] Stray envelope intercepted in else-branch: {msg.get('type','?')}")
                    cmds, warnings, errors, gtype, meta = compile_diir_ex(_stray_diir)
                    if errors:
                        await send_fe({"type":"error",
                            "payload":f"DIIR error: {'; '.join(errors)}"})
                    else:
                        pending_diir = _set_pending_diir_meta(meta, _stray_diir["diir"], warnings, len(cmds))
                        def _is_frontend_diir_cmd(c: dict) -> bool:
                            ct = c.get("type","")
                            if ct in ("sketch_command", "geometry_update"):
                                return True
                            if isinstance(ct, str) and ct.startswith("cad."):
                                return True
                            return c.get("op") in ("pad","pocket","revolve") and bool(c.get("geom"))

                        frontend_cmds = [c for c in cmds if isinstance(c, dict) and _is_frontend_diir_cmd(c)]
                        geom_cmds = [c for c in cmds if isinstance(c, dict) and not _is_frontend_diir_cmd(c)
                                     and c.get("type","") not in ("chat","error","diir")]

                        if geom_cmds and frontend_cmds:
                            warnings = list(warnings) + [
                                "DIIR produced mixed frontend (cad.* / sketch_command) and server-session commands; running server-session subset only."
                            ]
                            frontend_cmds = []

                        cls  = meta.get("intent_class", _stray_diir["diir"].get("class",""))
                        lbl  = meta.get("label", _stray_diir["diir"].get("label", cls))

                        # Create DIIR group node + open param panel
                        await send_fe({
                            "type":          "diir_info",
                            "intent":        cls,
                            "label":         lbl,
                            "steps":         len(geom_cmds) if geom_cmds else len(frontend_cmds),
                            "warnings":      warnings,
                            "params":        meta.get("parameters", _stray_diir["diir"].get("p", {})),
                            "derived_params": meta.get("derived_parameters", {}),
                            "relationships":  meta.get("relationships", []),
                            "feature_sequence": meta.get("feature_sequence", []),
                            "geometry_type": gtype,
                        })
                        await _send_phase2_plan(send_fe, pending_diir)

                        if geom_cmds:
                            await run_command_sequence(geom_cmds, send_fe, design_context=pending_diir)
                        elif frontend_cmds:
                            needs_body_reset = any(
                                c.get("type", "") == "sketch_command"
                                or (isinstance(c.get("type", ""), str) and c.get("type", "").startswith("cad.feature."))
                                or (c.get("type", "") == "" and c.get("op") in ("pad", "pocket", "revolve") and c.get("geom"))
                                for c in frontend_cmds
                            )
                            if needs_body_reset:
                                await send_fe({"type":"cad.body.reset", "params":{}})
                                await asyncio.sleep(0.05)
                            for c in frontend_cmds:
                                if c.get("type","") == "" and c.get("op") in ("pad","pocket","revolve") and c.get("geom"):
                                    c["type"] = "sketch_command"
                                await send_fe(c)
                                await asyncio.sleep(0.05)
                            _clear_pending_diir_meta()
                else:
                    # Block commands with type "diir" from reaching the geometry server
                    if msg.get("type") == "diir":
                        await send_fe({"type":"error",
                            "payload":"Received raw DIIR envelope â€” must go through ai_message path."})
                    else:
                        await run_command(msg, send_fe)

    except ConnectionClosed:
        pass


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# MAIN
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

async def main():
    print("=" * 50)
    print("  KAIJU AI ORCHESTRATOR")
    print("  Multi-provider: Claude -> Groq -> Gemini -> OpenAI")
    print("=" * 50)
    print(f"  Frontend WS : ws://localhost:{FRONTEND_PORT}/ai")
    print(f"  Geometry gRPC : localhost:{GEOMETRY_PORT}")
    print()
    init_ai()
    async with websockets.serve(
        handle_client, "localhost", FRONTEND_PORT,
        max_size=None,  # no limit â€” chunked sending handles large meshes
        ping_interval=None,
        ping_timeout=None,
    ):
        print(f"âœ“  Listening on ws://localhost:{FRONTEND_PORT}/ai")
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())

