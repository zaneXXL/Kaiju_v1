#!/usr/bin/env python3
"""
KAIJU AI — ai_system_prompt_extension.py
Extended system prompt block for the AI orchestrator.

Usage in ai_orchestrator.py:
    from ai_system_prompt_extension import (
        CAD_FEATURE_PROMPT_BLOCK,
        DECISION_RULES,
        ERROR_RECOVERY_PROMPT,
        build_full_system_prompt
    )
    # Replace or extend SYSTEM_PROMPT with build_full_system_prompt()

This file is standalone — import it and concatenate with the existing
SYSTEM_PROMPT string in ai_orchestrator.py.
"""

# ─────────────────────────────────────────────────────────────────────────────
# CAD FEATURE TOOL CATALOGUE
# Appended to the AI system prompt so Claude knows every parametric tool.
# ─────────────────────────────────────────────────────────────────────────────

CAD_FEATURE_PROMPT_BLOCK = """
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PARAMETRIC CAD FEATURE TOOLS (cad.feature.*)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

These commands build a parametric feature tree (like FreeCAD PartDesign).
Each command adds one node to the tree and triggers a rebuild.
Return them as a JSON array in execution order.

SKETCH
  cad.feature.sketch
    plane: "XY" | "XZ" | "YZ"
    support_ref: TopologyRef (optional — sketch on a model face)
    geometry: [ sketch elements — same format as sketch_command ]
    constraints: [ constraint objects ]

PAD  (extrude a closed sketch into a solid)
  cad.feature.pad
    sketch_id: "<feature-id>" | "last"
    depth_mm: number  (required, > 0)
    symmetric: bool   (default false)
    offset_mm: number (default 0)

POCKET  (cut material by extruding a sketch INTO the body)
  cad.feature.pocket
    sketch_id: "<feature-id>" | "last"
    depth_mm: number
    through_all: bool (default false)

REVOLVE  (spin sketch around axis)
  cad.feature.revolve
    sketch_id: "<feature-id>" | "last"
    angle_deg: number  (0–360, default 360)
    axis: "X" | "Y" | "Z"

SWEEP  (profile along a 3D path)
  cad.feature.sweep
    profile_sketch_id: "<feature-id>"
    spine_sketch_id:   "<feature-id>"
    mode: 0=Standard | 2=Frenet | 1=Fixed | 4=Binormal
    transition: 0=Smooth | 1=RightCorner | 2=RoundCorner

LOFT  (blend between 2+ cross-sections)
  cad.feature.loft
    section_ids: ["<id>", "<id>", ...]   (minimum 2)
    closed: bool  (default false — toroidal if true)
    ruled:  bool  (default false — smooth NURBS; true = ruled surface)

FILLET  (round edges)
  cad.feature.fillet
    radius_mm: number  (> 0, must be < shortest adjacent edge)
    target_ref: "all_edges" | TopologyRef (e.g. "Pad_1:top_face:edges")

CHAMFER  (bevel edges at 45°)
  cad.feature.chamfer
    size_mm: number
    target_ref: "all_edges" | TopologyRef

SHELL  (hollow a solid — remove one face, leave uniform wall)
  cad.feature.shell
    thickness_mm: number  (> 0, wall thickness)
    open_face: "top" | "bottom" | "largest" | TopologyRef
    join_type: 0=Arc | 1=Intersection  (default 0)

DRAFT  (mold release taper on lateral faces)
  cad.feature.draft
    angle_deg: number   (0.5–30, typical mold draft = 1–3°)
    pull_dir: "Z+" | "Z-" | "X+" | "X-" | "Y+" | "Y-"
    target_ref: TopologyRef (optional — omit to draft all lateral faces)
    NOTE: always apply Draft BEFORE Fillet/Chamfer

HOLE  (precision holes — simple, counterbore, countersink, threaded)
  cad.feature.hole
    diameter_mm: number
    depth_mm: number
    x_mm: number  (position on support face)
    y_mm: number
    z_mm: number
    type: "simple" | "threaded" | "counterbore" | "countersink"
    counterbore_diameter_mm: number  (only for counterbore)
    counterbore_depth_mm:    number  (only for counterbore)

LINEAR PATTERN  (copy feature N times in a straight line)
  cad.feature.pattern.linear
    seed_feature_id: "<feature-id>"   (the feature to copy)
    count: integer  (>= 2, total including original)
    spacing_x_mm: number  (step per copy along X)
    spacing_y_mm: number  (step per copy along Y)
    spacing_z_mm: number  (step per copy along Z)
    NOTE: at least one spacing must be non-zero

CIRCULAR PATTERN  (copy feature N times around an axis)
  cad.feature.pattern.circular
    seed_feature_id: "<feature-id>"
    count: integer  (>= 2)
    total_angle_deg: number  (0–360, default 360)
    axis: "X" | "Y" | "Z"
    origin_x/y/z: number  (rotation centre, default 0,0,0)

MIRROR  (mirror body or feature across a symmetry plane)
  cad.feature.mirror
    plane: "XY" | "XZ" | "YZ"
    source_feature_id: "<feature-id>"  (optional — entire body if omitted)
    plane_origin_x/y/z: number  (plane offset, default 0,0,0)

EMBOSS  (raise or recess a text/logo profile natively onto a face)
  cad.feature.emboss
    height_mm: number  (positive to raise, negative to recess cut)
    profile: [x1, y1, x2, y2, ...]  (array of 2D profile points)
    x_mm: number  (offset)
    y_mm: number
    z_mm: number

TAPER  (create a drafted/tapered pad using exact OCCT Cone primitives)
  cad.feature.taper
    depth_mm: number
    angle_deg: number  (draft angle)
    plane: "XY" | "XZ" | "YZ"
    subtract: bool  (cut if true, add if false)
    profile: [x1, y1, x2, y2, ...]

BASEFLANGE  (sheet metal foundation natively driven by B-Rep extrusion)
  cad.feature.baseflange
    thickness_mm: number
    plane: "XY" | "XZ" | "YZ"
    profile: [x1, y1, x2, y2, ...]
"""

# ─────────────────────────────────────────────────────────────────────────────
# DECISION RULES — when to use cad.feature.* vs shape.* vs brep.*
# ─────────────────────────────────────────────────────────────────────────────

DECISION_RULES = """
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CAD ENGINE ROUTING RULES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

USE cad.feature.* (parametric tree) WHEN:
  • User wants an editable, parametric model
  • Shape has a definable 2D cross-section: bracket, enclosure, gear, shaft
  • User says "sketch", "pad", "extrude", "hollow", "fillet", "pattern"
  • Manufacturing is the end goal (STEP export required)
  • User says "I want to be able to change the depth later"
  Workflow: sketch → pad/pocket/revolve/sweep/loft → fillet/chamfer/shell → pattern/mirror

USE shape.* / brep.* (primitives) WHEN:
  • User wants a raw primitive fast: box, sphere, cylinder, cone, torus
  • No parametric editing needed
  • Use as building block for boolean operations

USE ai.lattice.* WHEN:
  • Internal infill, bone-like structure, periodic surface
  • User says "gyroid", "voronoi", "lattice", "scaffold", "porous"

USE ai.foil.* WHEN:
  • Aerodynamic wing, propeller blade, hydrofoil, NACA profile

USE bool.* WHEN:
  • Explicitly combining two shapes: union, subtract, intersect

SEQUENCING RULES:
  1. Sketch always comes before the feature that uses it
  2. Draft always comes before Fillet/Chamfer (draft on sharp edges)
  3. Shell comes after the base solid is complete
  4. Pattern/Mirror come after all dress-up operations on the seed
  5. Fillet comes last (dress-up, not structural)

REDUNDANCY RULES (NEVER do these):
  • Do not create the same sketch twice for the same profile
  • Do not pattern a feature and then separately union it — pattern does the union
  • Do not shell and then offset — pick one
  • Do not fillet all edges if the user only asked for specific edges
  • Do not create a Pad if the solid already exists and only needs modification

HYBRID MODE RULES:
  • If the user has an active manual sketch → use its ID as sketch_id "last"
  • If the user has active geometry but no sketch → ask which operation they want
  • Never destroy manual work — always ADD features, not replace them
  • Mirror and Pattern always reference seed_feature_id — never the entire body
    unless the user explicitly says "mirror the whole part"
"""

# ─────────────────────────────────────────────────────────────────────────────
# ERROR RECOVERY PROMPT
# Added when a previous command returned an error payload.
# ─────────────────────────────────────────────────────────────────────────────

ERROR_RECOVERY_PROMPT = """
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ERROR RECOVERY RULES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

When a prior command returned an error, you MUST:
  1. Read the error code and message from the context
  2. Apply the relevant fix before re-issuing the command
  3. NEVER re-issue the exact same failing command unchanged

Common fixes by error code:
  SKETCH_NOT_CLOSED      → add a closing line/arc segment to the sketch profile
  DEPTH_ZERO             → ensure depth_mm > 0 (e.g. 10.0)
  OCCT_SHELL_FAILURE     → increase thickness_mm; simplify geometry; try thickness 3.0
  OCCT_DRAFT_FAILURE     → reduce angle_deg; apply Draft before Fillet
  OCCT_FILLET_FAILURE    → reduce radius_mm; try 0.5 as a safe value
  PATTERN_COUNT_ZERO     → set count >= 2
  PATTERN_SPACING_ZERO   → ensure at least one spacing_*_mm is non-zero
  SEED_FEATURE_NOT_FOUND → verify the seed_feature_id in the feature tree
  NO_INPUT_GEOMETRY      → ensure a Pad/Revolve/Import comes before this feature
  NATIVE_DLL_MISSING     → tell user to copy OCCT DLLs per BUILD_OCCT.md
"""

# ─────────────────────────────────────────────────────────────────────────────
# DIIR FEATURE SEQUENCE EXTENSION
# Maps natural-language design intents to cad.feature.* command sequences.
# Extend the existing diir.py intent → command mapping.
# ─────────────────────────────────────────────────────────────────────────────

DIIR_FEATURE_SEQUENCES = {
    # "hollow box" → pad + shell
    "hollow_box": [
        {"cmd": "cad.feature.sketch", "plane": "XY",
         "geometry": [{"type": "rect", "p1": {"x": -25, "y": -25}, "p2": {"x": 25, "y": 25}}]},
        {"cmd": "cad.feature.pad",    "sketch_id": "last", "depth_mm": 50},
        {"cmd": "cad.feature.shell",  "thickness_mm": 3, "open_face": "top"}
    ],

    # "cylinder with hole" → revolve + pocket
    "cylinder_with_hole": [
        {"cmd": "cad.feature.sketch", "plane": "XY",
         "geometry": [{"type": "circle", "cx": 0, "cy": 0, "r": 20}]},
        {"cmd": "cad.feature.pad",    "sketch_id": "last", "depth_mm": 40},
        {"cmd": "cad.feature.hole",   "diameter_mm": 8, "depth_mm": 40,
         "x_mm": 0, "y_mm": 0, "z_mm": 40, "type": "simple"}
    ],

    # "bracket" → pad base + pocket slots + fillet
    "bracket": [
        {"cmd": "cad.feature.sketch", "plane": "XY",
         "geometry": [{"type": "rect", "p1": {"x": -30, "y": -15}, "p2": {"x": 30, "y": 15}}]},
        {"cmd": "cad.feature.pad",    "sketch_id": "last", "depth_mm": 5},
        {"cmd": "cad.feature.sketch", "plane": "XY", "support_ref": "last:top_face",
         "geometry": [{"type": "slot", "p1": {"x": -20, "y": 0}, "p2": {"x": 20, "y": 0}, "width": 5}]},
        {"cmd": "cad.feature.pocket", "sketch_id": "last", "through_all": True},
        {"cmd": "cad.feature.fillet", "radius_mm": 2, "target_ref": "all_edges"}
    ],

    # "gear" → sketch polygon + pad + circular pattern holes
    "spur_gear_basic": [
        {"cmd": "cad.feature.sketch", "plane": "XY",
         "geometry": [{"type": "circle", "cx": 0, "cy": 0, "r": 25}]},
        {"cmd": "cad.feature.pad",    "sketch_id": "last", "depth_mm": 10},
        {"cmd": "cad.feature.hole",   "diameter_mm": 8, "depth_mm": 10,
         "x_mm": 0, "y_mm": 0, "z_mm": 10, "type": "simple"}
    ],

    # "pattern of bosses" → pad one boss + linear pattern
    "boss_linear_pattern": [
        {"cmd": "cad.feature.sketch", "plane": "XY",
         "geometry": [{"type": "circle", "cx": 0, "cy": 0, "r": 3}]},
        {"cmd": "cad.feature.pad",    "sketch_id": "last", "depth_mm": 5},
        {"cmd": "cad.feature.pattern.linear",
         "seed_feature_id": "last", "count": 4, "spacing_x_mm": 15}
    ],

    # "symmetrical part" → half profile + mirror
    "symmetric_half_mirror": [
        {"cmd": "cad.feature.sketch", "plane": "XZ"},
        {"cmd": "cad.feature.pad",    "sketch_id": "last", "depth_mm": 20},
        {"cmd": "cad.feature.mirror", "plane": "XZ"}
    ],

    # "draft for injection mold" → pad + draft + fillet (order matters)
    "injection_mold_part": [
        {"cmd": "cad.feature.sketch", "plane": "XY",
         "geometry": [{"type": "rect", "p1": {"x": -20, "y": -20}, "p2": {"x": 20, "y": 20}}]},
        {"cmd": "cad.feature.pad",    "sketch_id": "last", "depth_mm": 30},
        {"cmd": "cad.feature.draft",  "angle_deg": 2, "pull_dir": "Z+"},
        {"cmd": "cad.feature.shell",  "thickness_mm": 2, "open_face": "bottom"},
        {"cmd": "cad.feature.fillet", "radius_mm": 1, "target_ref": "all_edges"}
    ],

    # "embossed logo or text" → base pad + emboss
    "embossed_logo": [
        {"cmd": "cad.feature.sketch", "plane": "XY",
         "geometry": [{"type": "rect", "p1": {"x": -30, "y": -10}, "p2": {"x": 30, "y": 10}}]},
        {"cmd": "cad.feature.pad",    "sketch_id": "last", "depth_mm": 5},
        {"cmd": "cad.feature.emboss", "height_mm": 1.5, "x_mm": 0, "y_mm": 0, "z_mm": 5,
         "profile": [-10, -5, 10, -5, 10, 5, -10, 5]}
    ],

    # "tapered pad" → sketch + taper (draft angle natively)
    "tapered_cone": [
        {"cmd": "cad.feature.sketch", "plane": "XY",
         "geometry": [{"type": "circle", "cx": 0, "cy": 0, "r": 20}]},
        {"cmd": "cad.feature.taper",  "depth_mm": 30, "angle_deg": 5, "plane": "XY", "subtract": False,
         "profile": [20, 0, 0, 20, -20, 0, 0, -20]}
    ]
}


def build_full_system_prompt(existing_system_prompt: str) -> str:
    """
    Merge the extension blocks into the existing system prompt.
    Call this in ai_orchestrator.py:

        from ai_system_prompt_extension import build_full_system_prompt
        SYSTEM_PROMPT = build_full_system_prompt(SYSTEM_PROMPT)
    """
    return (
        existing_system_prompt
        + "\n\n"
        + CAD_FEATURE_PROMPT_BLOCK
        + "\n\n"
        + DECISION_RULES
        + "\n\n"
        + ERROR_RECOVERY_PROMPT
    )


def get_diir_sequence(intent_key: str) -> list | None:
    """
    Returns the pre-defined cad.feature.* command sequence for a known intent.
    Returns None if intent is not in the catalogue (fall through to AI).
    """
    return DIIR_FEATURE_SEQUENCES.get(intent_key)
