"""
KAIJU CAD — Design Intent Intermediate Representation (DIIR)
============================================================

Pipeline:
    User Prompt → AI → DIIR JSON → diir_compiler() → CAD Commands → Geometry Engine

The DIIR layer decouples *what to build* from *how to build it*.
Benefits:
  • Engineering rules enforced before geometry is generated
  • Complex multi-step workflows encoded once, reused everywhere
  • AI reasons at intention level, not geometry-command level
  • Parameters auto-corrected with auditable warnings (not silent failures)
  • New object classes added without touching the AI prompt

Architecture:
  DesignIntent   — dataclass holding raw + derived params, warnings, errors
  Rule Engine    — validates/corrects params (beam floors, pipe invariant, etc.)
  Compiler Registry — maps object class → command generator function
  Public API     — parse_diir(), compile_diir(), available_classes()
"""

from __future__ import annotations
import fnmatch
import math
from functools import lru_cache
from dataclasses import dataclass, field
from typing import Any, Callable, List, Dict


# ═══════════════════════════════════════════════════════════════════════════════
#  DESIGN INTENT DATACLASS
# ═══════════════════════════════════════════════════════════════════════════════

# Geometry type constants
GEOM_PARAMETRIC = "parametric"
GEOM_VOXEL      = "voxel"
GEOM_HYBRID     = "hybrid"

# Class-name patterns that imply each geometry type
_VOXEL_PATTERNS      = ("lattice", "gyroid", "voronoi", "schwartz", "bio", "bone",
                        "organic", "scaffold", "tpms", "field", "polyhedron",
                        "geodesic", "fractal", "noise", "sdf", "convert",
                        "lsystem", "crystal", "supershape", "mandelbulb",
                        "universal_geometry", "ug_")
_PARAMETRIC_PATTERNS = ("bracket", "gear", "flange", "snap_fit", "living_hinge",
                        "heat_sink", "cantilever", "pipe_sweep", "tapered",
                        "helical", "swept", "loft", "taper", "coil", "spring")
_HYBRID_PATTERNS     = ("hollow", "c_foil",
                        "hydrofoil", "propeller", "impeller", "bio_bone")

# Plan-level geometry system labels that map into the internal geometry mode.
# DIIR payload uses `geometry_type`; we preserve the original string as
# `geometry_system` and map it to one of: parametric | voxel | hybrid.
_GEOM_SYSTEM_TO_MODE: dict[str, str] = {
    GEOM_PARAMETRIC: GEOM_PARAMETRIC,
    GEOM_VOXEL:      GEOM_VOXEL,
    GEOM_HYBRID:     GEOM_HYBRID,
    # Extended plan labels
    "procedural":        GEOM_VOXEL,
    "polyhedron":        GEOM_VOXEL,
    "voxel_field":       GEOM_VOXEL,
    "sdf":               GEOM_VOXEL,
    "lattice_generator": GEOM_VOXEL,
}

_SERVER_COMMAND_TYPES = {
    "shape.sphere",
    "shape.box",
    "shape.cylinder",
    "ai.sweep.helix",
    "shape.helical_sweep",
    "cad.feature.helix",
    "eng.helix_solid",
    "import.mesh",
    "convert.mesh_to_voxel",
    "bool.union",
    "bool.subtract",
    "bool.intersect",
    "mesh.offset",
    "mesh.shell",
    "mesh.fillet",
    "mesh.smooth",
    "ai.lattice.gyroid",
    "ai.lattice.schwartz",
    "ai.lattice.schwarz_p",
    "ai.lattice.diamond",
    "geo.tpms",
    "ai.lattice.voronoi",
    "geo.voronoi_sphere",
    "geo.voronoi_box",
    "geo.voronoi_fill",
    "lattice.volume",
    "lattice.conformal",
    "lattice.cell_array",
    "lattice.advanced",
    "lattice.conformal_array",
    "bool.smooth_union",
    "bool.smooth_subtract",
    "bool.smooth_intersect",
    "mesh.variable_fillet",
    "mesh.modulate",
    "mesh.modulate_volume",
    "field.modulate",
    "field.driven.shell",
    "field.driven.lattice",
    "session.select",
    "measure.all",
    "export.stl",
    "export.vdb",
    "export.openvdb",
}

_FRONTEND_COMMAND_PREFIXES = (
    "cad.",
    "pd.",
    "pd.pattern.",
    "geometry_update",
)


def detect_geometry_type(cls: str) -> str:
    """Infer the geometry type from a DIIR class name."""
    c = cls.lower()
    if any(p in c for p in _HYBRID_PATTERNS):
        return GEOM_HYBRID
    if any(p in c for p in _VOXEL_PATTERNS):
        return GEOM_VOXEL
    if any(p in c for p in _PARAMETRIC_PATTERNS):
        return GEOM_PARAMETRIC
    # Fallback: all-voxel primitives are voxel; sketch-compilers are parametric
    if c in ("sphere", "box", "cylinder", "ring", "torus"):
        return GEOM_VOXEL
    if c == "pipe":
        return GEOM_PARAMETRIC
    return GEOM_PARAMETRIC


@lru_cache(maxsize=1)
def _knowledge_graph():
    try:
        from knowledge_graph import load_knowledge_graph

        return load_knowledge_graph()
    except Exception:
        return None


def _material_profile(di: "DesignIntent") -> dict[str, Any]:
    kg = _knowledge_graph()
    if kg is None:
        return {}
    profile = kg.get_material(di.material) if hasattr(kg, "get_material") else None
    return profile.to_dict() if hasattr(profile, "to_dict") else {}


def _process_profile(di: "DesignIntent") -> dict[str, Any]:
    kg = _knowledge_graph()
    if kg is None:
        return {}
    process_key = getattr(di, "mfg", "") or "3d_print"
    profile = kg.get_process(process_key) if hasattr(kg, "get_process") else None
    return profile.to_dict() if hasattr(profile, "to_dict") else {}


def _compatible_process_keys(material_key: str) -> list[str]:
    kg = _knowledge_graph()
    if kg is None or not material_key:
        return []
    compatible = kg.compatible_processes(material_key) if hasattr(kg, "compatible_processes") else []
    return [str(process.key) for process in compatible if hasattr(process, "key")]


@dataclass
class DesignIntent:
    """
    Structured representation of what the user wants to build.

    Attributes
    ----------
    cls           : Object class key  e.g. "hollow_sphere_with_lattice"
    label         : Human-readable description from the AI
    p             : Raw parameters as supplied by the AI
    derived       : Parameters computed/corrected by the rule engine
    warnings      : Non-blocking rule notes (auto-corrections, clamps)
    errors        : Blocking issues — compilation aborts if non-empty
    mfg           : Manufacturing intent: "3d_print" | "cnc" | "cast" | "display"
    material      : Optional material hint (not used for geometry, metadata only)
    quality       : "preview" | "standard" | "high"
    geometry_type : Internal mode: "parametric" | "voxel" | "hybrid"
    geometry_system : Plan-level label: "parametric|procedural|polyhedron|voxel_field|sdf|lattice_generator|hybrid"
    intent        : Structured intent block (object_type, structure, purpose, ...)
    construction_strategy : Ordered list of deterministic build steps
    """
    cls:           str
    label:         str
    p:             dict
    derived:       dict  = field(default_factory=dict)
    warnings:      list  = field(default_factory=list)
    errors:        list  = field(default_factory=list)
    mfg:           str   = "3d_print"
    material:      str   = ""
    quality:       str   = "standard"
    geometry_type: str   = ""   # set during parse; defaults to auto-detect
    geometry_system: str = ""   # original plan-level label (optional)
    intent:        dict  = field(default_factory=dict)
    construction_strategy: list = field(default_factory=list)
    relationships: list  = field(default_factory=list)
    feature_sequence: list = field(default_factory=list)

    # ── Accessors ─────────────────────────────────────────────────────────────

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def get(self, key: str, default=None):
        """Resolve: derived params take priority over raw params."""
        return self.derived.get(key, self.p.get(key, default))

    def getf(self, key: str, default: float = 0.0) -> float:
        v = self.get(key, default)
        try:
            return float(v)
        except (TypeError, ValueError):
            return default

    def geti(self, key: str, default: int = 0) -> int:
        v = self.get(key, default)
        try:
            return int(round(float(v)))
        except (TypeError, ValueError):
            return default

    def gets(self, key: str, default: str = "") -> str:
        return str(self.get(key, default))

    def getb(self, key: str, default: bool = False) -> bool:
        v = self.get(key, default)
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            return v.lower() in ("true", "yes", "1")
        return bool(v)

    def to_dict(self) -> dict:
        return {
            "class":         self.cls,
            "label":         self.label,
            "params":        self.p,
            "derived":       self.derived,
            "warnings":      self.warnings,
            "errors":        self.errors,
            "mfg":           self.mfg,
            "material":      self.material,
            "quality":       self.quality,
            "geometry_type": self.geometry_type or detect_geometry_type(self.cls),
            "geometry_system": self.geometry_system or (self.geometry_type or detect_geometry_type(self.cls)),
            "intent":        self.intent,
            "construction_strategy": self.construction_strategy,
            "relationships": self.relationships,
            "feature_sequence": self.feature_sequence,
        }


# ═══════════════════════════════════════════════════════════════════════════════
#  ENGINEERING RULE ENGINE
#  Rules are functions: (DesignIntent) -> None
#  They read di.p / di.derived and write to di.derived, di.warnings, di.errors.
# ═══════════════════════════════════════════════════════════════════════════════

def _rule_voxel_beam_floor(di: DesignIntent) -> None:
    """
    Beam/strut radius must be ≥ 1.5mm (3× PicoGK voxel resolution of 0.5mm).
    Beams below this threshold disappear after voxelisation.
    """
    for key in ("beam_radius_mm", "strut_radius_mm", "wire_radius_mm"):
        v = di.getf(key, 0)
        if 0 < v < 1.5:
            di.derived[key] = 1.5
            di.warn(f"{key} raised {v:.2f}→1.5mm (PicoGK voxel floor)")


def _rule_wall_floor(di: DesignIntent) -> None:
    """Wall thickness >= 1.5mm for printability."""
    v = di.getf("wall_thickness_mm", 0)
    if 0 < v < 1.5:
        di.derived["wall_thickness_mm"] = 1.5
        di.warn(f"wall_thickness_mm raised {v:.2f}→1.5mm (print floor)")


def _rule_hole_diameter_floor(di: DesignIntent) -> None:
    """
    Hole diameters must be >= nozzle_size_mm for 3D printing.
    This avoids features that are unprintable or vanish after voxelisation.
    """
    # Only apply to print-like workflows; keep CNC/cast flexible.
    mfg = (di.mfg or "").strip().lower()
    if mfg not in ("3d_print", "3dprint", "print"):
        return

    nozzle = di.getf("nozzle_size_mm", di.getf("nozzle_diameter_mm", 0.4))
    if nozzle <= 0:
        nozzle = 0.4

    for key in (
        "hole_diameter_mm",
        "bolt_hole_diameter_mm",
        "bore_diameter_mm",
        "nozzle_diameter_mm",
    ):
        v = di.getf(key, 0)
        if 0 < v < nozzle:
            di.derived[key] = nozzle
            di.warn(f"{key} raised {v:.2f}→{nozzle:.2f}mm (>= nozzle_size_mm)")


def _rule_pipe_invariant(di: DesignIntent) -> None:
    """
    Pipe rule: inner_radius < outer_radius always.
    If wall is given but inner isn't, derive inner = outer - wall.
    """
    outer = di.getf("outer_radius_mm", 0)
    inner = di.getf("inner_radius_mm", 0)
    wall  = di.getf("wall_thickness_mm", 3.0)

    if outer > 0:
        if inner == 0 and wall > 0:
            # Derive from wall
            di.derived["inner_radius_mm"] = max(0.5, outer - wall)
        elif inner >= outer:
            corrected = max(0.5, outer - 2.0)
            di.derived["inner_radius_mm"] = corrected
            di.warn(f"inner_radius ({inner:.1f}) ≥ outer ({outer:.1f}); clamped to {corrected:.1f}mm")


def _rule_lattice_interior_radius(di: DesignIntent) -> None:
    """
    For hollow + lattice objects: auto-compute the safe interior radius
    for the lattice = outer_radius - wall_thickness - 0.5mm clearance.
    """
    outer = di.getf("outer_radius_mm", 0)
    wall  = di.getf("wall_thickness_mm", 3.0)
    if outer > 0 and "lattice_radius_mm" not in di.p and "lattice_radius_mm" not in di.derived:
        lr = max(1.0, outer - wall - 0.5)
        di.derived["lattice_radius_mm"] = lr


def _rule_node_count_cap(di: DesignIntent) -> None:
    """Voronoi node count: 8–60 for visually clean output."""
    n = di.geti("node_count", 50)
    clamped = max(8, min(n, 60))
    if clamped != n:
        di.derived["node_count"] = clamped
        di.warn(f"node_count clamped {n}→{clamped}")


def _rule_fillet_vs_wall(di: DesignIntent) -> None:
    """Fillet radius ≤ wall_thickness / 2 to avoid geometry inversion."""
    fillet = di.getf("fillet_radius_mm", 0)
    wall   = di.getf("wall_thickness_mm", 0)
    if fillet > 0 and wall > 0 and fillet > wall / 2:
        clamped = wall / 2
        di.derived["fillet_radius_mm"] = clamped
        di.warn(f"fillet_radius_mm clamped to wall/2={clamped:.1f}mm")


def _rule_hole_spacing(di: DesignIntent) -> None:
    """Hole spacing ≥ 2× hole diameter (minimum edge distance rule)."""
    diam    = di.getf("hole_diameter_mm", 0)
    spacing = di.getf("hole_spacing_mm", 0)
    if diam > 0 and spacing > 0 and spacing < 2 * diam:
        di.derived["hole_spacing_mm"] = 2 * diam
        di.warn(f"hole_spacing raised to 2× diameter = {2*diam:.1f}mm")


def _rule_voronoi_defaults(di: DesignIntent) -> None:
    """Ensure voronoi always has valid defaults."""
    if di.getf("beam_radius_mm", 0) == 0:
        di.derived.setdefault("beam_radius_mm", 2.0)
    if di.geti("node_count", 0) == 0:
        di.derived.setdefault("node_count", 50)


def _rule_gyroid_defaults(di: DesignIntent) -> None:
    """Ensure gyroid always has valid defaults."""
    if di.getf("cell_size_mm", 0) == 0:
        di.derived.setdefault("cell_size_mm", 8.0)
    if di.getf("wall_thickness_mm", 0) == 0:
        di.derived.setdefault("wall_thickness_mm", 1.5)


def _rule_bracket_holes(di: DesignIntent) -> None:
    """Bracket: default hole inset = 2× hole_diameter from edge."""
    hole_d  = di.getf("hole_diameter_mm", 6.0)
    w       = di.getf("width_mm",  80.0)
    h       = di.getf("height_mm", 60.0)
    inset   = hole_d * 2
    if inset * 2 >= w or inset * 2 >= h:
        di.error(f"Bracket too small for holes: width={w}, height={h}, inset={inset}")


def _rule_gear_floor(di: DesignIntent) -> None:
    """Gear module ≥ 0.5mm (manufacturing floor). Teeth clamped 6–200."""
    mod = di.getf("module_mm", 2.0)
    if mod < 0.5:
        di.derived["module_mm"] = 0.5
        di.warn(f"module_mm raised {mod:.2f}→0.5mm (manufacturing floor)")
    n = di.geti("teeth", 20)
    clamped = max(6, min(n, 200))
    if clamped != n:
        di.derived["teeth"] = clamped
        di.warn(f"teeth clamped {n}→{clamped}")


def _rule_heat_sink_fins(di: DesignIntent) -> None:
    """Fin count × (fin_thickness + min_gap) must fit inside base width."""
    bw    = di.getf("base_width_mm", 60.0)
    fins  = di.geti("fin_count", 8)
    fin_t = di.getf("fin_thickness_mm", 2.0)
    min_gap   = 1.5  # minimum airflow gap between fins
    max_fins  = max(1, int(bw / (fin_t + min_gap)))
    if fins > max_fins:
        di.derived["fin_count"] = max_fins
        di.warn(f"fin_count reduced {fins}→{max_fins} to fit base_width_mm={bw:.0f}mm")


def _rule_snap_fit_flex(di: DesignIntent) -> None:
    """Snap-fit beam must be thin enough to flex: thickness ≤ length/5."""
    bl = di.getf("beam_length_mm", 30.0)
    bt = di.getf("beam_thickness_mm", 2.0)
    if bt < 0.5:
        di.derived["beam_thickness_mm"] = 0.5
        di.warn("beam_thickness_mm raised to 0.5mm minimum")
    max_t = bl / 5.0
    if bt > max_t:
        di.derived["beam_thickness_mm"] = round(max_t, 2)
        di.warn(f"beam_thickness_mm reduced {bt:.1f}→{max_t:.1f}mm for snap-fit flex")


def _rule_gear_pair(di: DesignIntent) -> None:
    """
    Gear pair rules:
      - Both gears must share the same module_mm (mesh compatibility)
      - Both gear tooth counts must satisfy z >= 6
      - Ratio = z2 / z1  (informational, stored in derived)
      - Centre distance auto-computed: C = module * (z1 + z2) / 2
    """
    mod = di.getf("module_mm", 2.0)
    if mod < 0.5:
        di.derived["module_mm"] = 0.5
        di.warn(f"module_mm raised {mod:.2f}→0.5mm (manufacturing floor)")
        mod = 0.5

    z1 = di.geti("teeth_drive", 20)
    z2 = di.geti("teeth_driven", 40)
    z1 = max(6, min(z1, 200))
    z2 = max(6, min(z2, 200))
    if z1 != di.geti("teeth_drive", z1):  di.warn(f"teeth_drive clamped to {z1}")
    if z2 != di.geti("teeth_driven", z2): di.warn(f"teeth_driven clamped to {z2}")
    di.derived["teeth_drive"]  = z1
    di.derived["teeth_driven"] = z2

    # Centre distance
    C = mod * (z1 + z2) / 2.0
    di.derived["centre_distance_mm"] = round(C, 3)

    # Phase offset for driven gear (mesh alignment)
    # A tooth gap of gear 2 must face gear 1's tooth at the mesh line.
    # phase = 180° (face gear1) + 180°/z2 (half-pitch to land in gap)
    phase = 180.0 + 180.0 / z2
    di.derived["driven_phase_deg"] = round(phase, 4)

    # Gear ratio (informational)
    di.derived["gear_ratio"] = round(z2 / z1, 4)


def _rule_living_hinge_thickness(di: DesignIntent) -> None:
    """Living hinge must be 0.3–1.0mm thick to flex without breaking."""
    ht = di.getf("hinge_thickness_mm", 0.5)
    if ht < 0.3:
        di.derived["hinge_thickness_mm"] = 0.3
        di.warn(f"hinge_thickness_mm raised {ht:.2f}→0.3mm (flex floor)")
    elif ht > 1.0:
        di.derived["hinge_thickness_mm"] = 1.0
        di.warn(f"hinge_thickness_mm reduced {ht:.2f}→1.0mm (needs flex)")


def _rule_sweep_wall_floor(di: DesignIntent) -> None:
    """Swept hollow profiles: wall_thickness_mm ≥ 1.0mm for printability."""
    w = di.getf("wall_thickness_mm", 0)
    if 0 < w < 1.0:
        di.derived["wall_thickness_mm"] = 1.0
        di.warn(f"wall_thickness_mm raised {w:.2f}→1.0mm (print floor)")


def _rule_loft_section_order(di: DesignIntent) -> None:
    """Loft section heights must be strictly increasing."""
    heights = di.get("section_heights_mm", None)
    if not isinstance(heights, list) or len(heights) < 2:
        return
    for i in range(1, len(heights)):
        if heights[i] <= heights[i - 1]:
            fixed = [float(heights[0])]
            step = max(5.0, (heights[-1] - heights[0]) / max(1, len(heights) - 1))
            for j in range(1, len(heights)):
                fixed.append(round(fixed[-1] + step, 3))
            di.derived["section_heights_mm"] = fixed
            di.warn(f"section_heights_mm reordered to strictly increasing: {fixed}")
            break


def _rule_helix_geometry(di: DesignIntent) -> None:
    """Helix pitch ≥ 2× profile_radius to prevent coil self-intersection."""
    pr = di.getf("profile_radius_mm", 3.0)
    pitch = di.getf("pitch_mm", 0)
    if pitch > 0 and pitch < 2 * pr:
        di.derived["pitch_mm"] = round(2 * pr, 2)
        di.warn(f"pitch_mm raised {pitch:.2f}→{2*pr:.2f}mm (coil self-intersection floor)")


def _rule_taper_draft(di: DesignIntent) -> None:
    """Draft angle clamped 0–45°; top_scale ≥ 0.05 (no knife edge)."""
    angle = di.getf("draft_angle_deg", 5.0)
    if angle < 0:
        di.derived["draft_angle_deg"] = 0.0
        di.warn("draft_angle_deg clamped to 0° (minimum)")
    elif angle > 45:
        di.derived["draft_angle_deg"] = 45.0
        di.warn(f"draft_angle_deg clamped {angle:.1f}→45° (maximum)")
    top_scale = di.getf("top_scale", 1.0)
    if top_scale < 0.05:
        di.derived["top_scale"] = 0.05
        di.warn(f"top_scale raised {top_scale:.3f}→0.05 (knife-edge floor)")


def _rule_pipe_bend(di: DesignIntent) -> None:
    """Pipe bend: bend_radius_mm ≥ 1.5× outer_radius_mm (clearance rule)."""
    outer = di.getf("outer_radius_mm", 0)
    bend  = di.getf("bend_radius_mm", 0)
    if outer > 0 and 0 < bend < 1.5 * outer:
        fixed = round(1.5 * outer, 2)
        di.derived["bend_radius_mm"] = fixed
        di.warn(f"bend_radius_mm raised {bend:.2f}→{fixed:.2f}mm (1.5× outer_radius clearance)")


# ── Rule registry: patterns mapped to rule lists ──────────────────────────────
#    "*" applies to all classes first, then class-specific patterns.
#    NOTE: gear_pair deliberately excluded from _rule_gear_floor (different param names)
def _rule_process_material_floors(di: DesignIntent) -> None:
    """
    Apply process- and material-aware manufacturing floors before geometry
    commands are emitted.
    """
    process = _process_profile(di)
    material = _material_profile(di)
    min_wall = float(process.get("min_wall_mm", 0.0) or 0.0)
    min_feature = float(process.get("min_feature_mm", 0.0) or 0.0)
    nozzle = float(process.get("nozzle_mm", 0.0) or 0.0)

    if material.get("family") == "polymer":
        min_wall = max(min_wall, 1.8)
    elif material.get("family") == "metal":
        min_wall = max(min_wall, 1.0)

    wall = di.getf("wall_thickness_mm", 0.0)
    if wall > 0 and min_wall > 0 and wall < min_wall:
        di.derived["wall_thickness_mm"] = round(min_wall, 3)
        di.warn(
            f"wall_thickness_mm raised {wall:.2f}->{min_wall:.2f}mm "
            f"for process={process.get('key', di.mfg)} material={material.get('key', di.material or 'default')}"
        )

    for key in ("beam_radius_mm", "fillet_radius_mm", "hole_diameter_mm", "slot_width_mm"):
        value = di.getf(key, 0.0)
        floor = min_feature
        if key == "hole_diameter_mm" and nozzle > 0:
            floor = max(floor, nozzle)
        if value > 0 and floor > 0 and value < floor:
            di.derived[key] = round(floor, 3)
            di.warn(f"{key} raised {value:.2f}->{floor:.2f}mm for process floor")


def _rule_process_overhang(di: DesignIntent) -> None:
    process = _process_profile(di)
    max_overhang = float(process.get("max_overhang_deg", 0.0) or 0.0)
    if max_overhang <= 0:
        return

    angle = di.getf("overhang_angle_deg", 0.0)
    if angle > max_overhang:
        di.derived["support_required"] = True
        di.warn(
            f"overhang_angle_deg={angle:.1f} exceeds {max_overhang:.1f}deg "
            f"for process={process.get('key', di.mfg)}; supports or reorientation recommended"
        )


def _rule_process_access(di: DesignIntent) -> None:
    process = _process_profile(di)
    key = str(process.get("key", di.mfg)).lower()
    if key.startswith("cnc"):
        cavity_depth = di.getf("cavity_depth_mm", 0.0)
        tool_floor = float(process.get("tool_diameter_mm", 0.0) or 0.0)
        tool_diameter = di.getf("tool_diameter_mm", di.getf("hole_diameter_mm", tool_floor))
        if cavity_depth > 0 and tool_diameter > 0 and cavity_depth / max(tool_diameter, 0.1) > 4.0:
            di.warn("CNC accessibility risk: cavity depth exceeds 4x tool diameter")
        if di.getb("internal_undercut", False):
            di.error("CNC process cannot access internal undercut without special tooling")
        slot_width = di.getf("slot_width_mm", 0.0)
        if slot_width > 0 and tool_diameter > 0 and slot_width < tool_diameter:
            di.warn("CNC slot width is narrower than the specified tool diameter")

    if key.startswith("cast"):
        shrink = float(process.get("shrinkage_factor", 1.0) or 1.0)
        draft_floor = float(process.get("draft_angle_deg", 0.0) or 0.0)
        if shrink > 1.0:
            di.derived.setdefault("scale_compensation", round(shrink, 5))
        if draft_floor > 0 and di.getf("draft_angle_deg", draft_floor) < draft_floor:
            di.derived["draft_angle_deg"] = draft_floor
            di.warn(f"draft_angle_deg raised to {draft_floor:.1f}deg for casting release")


def _rule_material_behavior(di: DesignIntent) -> None:
    material = _material_profile(di)
    family = str(material.get("family", "")).lower()
    if family == "polymer":
        if di.getf("fillet_radius_mm", 0.0) <= 0 and di.cls.startswith(("bracket", "pressure_vessel", "snap_fit")):
            di.warn("Polymer design should include fillets to reduce stress concentration")
        if di.getf("wall_thickness_mm", 0.0) < 2.0 and di.cls.startswith(("pressure_vessel", "bracket")):
            di.warn("Polymer structural component may need thicker walls for stiffness")
    elif family == "metal":
        if di.getf("wall_thickness_mm", 0.0) > 0 and di.getf("wall_thickness_mm", 0.0) < 1.0:
            di.warn("Thin metal wall may distort in manufacturing; validate support strategy")

    max_service = float(material.get("max_service_temp_c", 0.0) or 0.0)
    operating_temp = di.getf("operating_temp_c", 0.0)
    if max_service > 0 and operating_temp > max_service:
        di.warn(
            f"operating_temp_c={operating_temp:.1f} exceeds material service limit "
            f"{max_service:.1f}C for {material.get('key', di.material)}"
        )


def _rule_process_profile_defaults(di: DesignIntent) -> None:
    process = _process_profile(di)
    if not process:
        return

    defaults = {
        "nozzle_size_mm": process.get("nozzle_mm", 0.0),
        "layer_height_mm": process.get("layer_height_mm", 0.0),
        "powder_size_um": process.get("powder_size_um", 0.0),
        "tool_diameter_mm": process.get("tool_diameter_mm", 0.0),
    }
    for key, value in defaults.items():
        numeric = float(value or 0.0)
        if numeric > 0 and di.getf(key, 0.0) <= 0.0:
            di.derived.setdefault(key, numeric)


def _rule_process_feature_floor(di: DesignIntent) -> None:
    process = _process_profile(di)
    min_feature = float(process.get("min_feature_mm", 0.0) or 0.0)
    if min_feature <= 0:
        return

    for key in (
        "fin_thickness_mm",
        "hinge_thickness_mm",
        "beam_thickness_mm",
        "hook_depth_mm",
        "slot_width_mm",
        "rib_thickness_mm",
    ):
        value = di.getf(key, 0.0)
        if 0 < value < min_feature:
            di.derived[key] = min_feature
            di.warn(f"{key} raised {value:.2f}→{min_feature:.2f}mm (process feature floor)")


def _rule_material_process_compatibility(di: DesignIntent) -> None:
    material = di.material or ""
    process = _process_profile(di)
    process_key = str(process.get("key", di.mfg)).strip().lower()
    if not material or not process_key:
        return

    compatible = _compatible_process_keys(material)
    if compatible and process_key not in compatible:
        di.warn(
            f"material '{material}' is atypical for process '{process_key}'; "
            f"preferred processes: {', '.join(compatible[:4])}"
        )


def _rule_supershape_defaults(di: DesignIntent) -> None:
    if di.getf("radius_mm", 0.0) <= 0:
        di.derived.setdefault("radius_mm", 30.0)
    if di.getf("thickness_mm", 0.0) <= 0:
        di.derived.setdefault("thickness_mm", 3.0)
    preset = di.gets("preset", di.gets("shape", "round")).lower()
    presets = {
        "round": (4.0, 20.0, 20.0, 20.0),
        "hex": (6.0, 2.0, 1.2, 1.2),
        "quad": (4.0, 20.0, 15.0, 15.0),
        "tri": (3.0, 3.0, 4.0, 4.0),
    }
    if preset in presets:
        m, n1, n2, n3 = presets[preset]
        di.derived.setdefault("symmetry_m", m)
        di.derived.setdefault("n1", n1)
        di.derived.setdefault("n2", n2)
        di.derived.setdefault("n3", n3)


def _rule_branching_defaults(di: DesignIntent) -> None:
    if di.getf("beam_radius_mm", 0.0) <= 0:
        di.derived.setdefault("beam_radius_mm", 1.8)
    if di.getf("segment_length_mm", 0.0) <= 0:
        di.derived.setdefault("segment_length_mm", 12.0)
    if di.geti("iterations", 0) <= 0:
        di.derived.setdefault("iterations", 4)


_RULE_REGISTRY: list[tuple[str, list[Callable]]] = [
    ("*",                       [
        _rule_voxel_beam_floor,
        _rule_wall_floor,
        _rule_hole_diameter_floor,
        _rule_process_material_floors,
        _rule_process_overhang,
        _rule_process_access,
        _rule_material_behavior,
        _rule_process_profile_defaults,
        _rule_process_feature_floor,
        _rule_material_process_compatibility,
    ]),
    ("hollow_*",                [_rule_pipe_invariant, _rule_lattice_interior_radius,
                                 _rule_fillet_vs_wall]),
    ("hollow_sphere_*",         [_rule_node_count_cap]),
    ("hollow_cylinder_*",       [_rule_node_count_cap]),
    ("hollow_box_*",            []),
    ("lattice_*",               [_rule_voronoi_defaults, _rule_gyroid_defaults,
                                 _rule_node_count_cap]),
    ("pipe_*",                  [_rule_pipe_invariant]),
    ("bracket*",                [_rule_hole_spacing, _rule_fillet_vs_wall,
                                 _rule_bracket_holes]),
    ("pressure_vessel*",        [_rule_pipe_invariant]),
    ("bio_bone*",               []),
    ("c_foil*",                 []),
    ("hydrofoil*",              []),
    ("propeller*",              []),
    ("gear*",                   [_rule_gear_floor]),
    ("spur_gear*",              [_rule_gear_floor]),
    ("heat_sink*",              [_rule_heat_sink_fins]),
    ("heatsink*",               [_rule_heat_sink_fins]),
    ("snap_fit*",               [_rule_snap_fit_flex]),
    ("cantilever*",             [_rule_snap_fit_flex]),
    ("living_hinge*",           [_rule_living_hinge_thickness]),
    ("flex_hinge*",             [_rule_living_hinge_thickness]),
    ("impeller*",               []),
    ("gear_pair*",              [_rule_gear_pair]),
    ("swept_solid*",            [_rule_sweep_wall_floor]),
    ("lofted_solid*",           [_rule_loft_section_order]),
    ("pipe_sweep*",             [_rule_pipe_bend, _rule_sweep_wall_floor]),
    ("tapered_extrude*",        [_rule_taper_draft]),
    ("helical_sweep*",          [_rule_helix_geometry]),
    ("supershape*",             [_rule_supershape_defaults]),
    ("gielis*",                 [_rule_supershape_defaults]),
    ("lsystem*",                [_rule_branching_defaults]),
    ("crystal*",                [_rule_branching_defaults]),
    ("mandelbulb*",             []),
    ("noise_field*",            []),
]

_PLUGIN_DIIR_CATALOGUE_LINES: dict[str, str] = {}


def _apply_rules(di: DesignIntent) -> None:
    """Apply all matching rules from the registry to a DesignIntent."""
    for pattern, rules in _RULE_REGISTRY:
        if pattern == "*" or fnmatch.fnmatch(di.cls, pattern):
            for rule in rules:
                try:
                    rule(di)
                except Exception as exc:
                    di.warn(f"Rule {rule.__name__} raised: {exc}")


def register_plugin_rule(pattern: str, rule: Callable[[DesignIntent], None]) -> None:
    """Register an additional DIIR rule from a Phase 5 plugin."""
    normalized = str(pattern or "").strip() or "*"
    for index, (existing_pattern, rules) in enumerate(_RULE_REGISTRY):
        if existing_pattern == normalized:
            if rule not in rules:
                rules.append(rule)
            return
    _RULE_REGISTRY.append((normalized, [rule]))


# ═══════════════════════════════════════════════════════════════════════════════
#  LATTICE COMMAND HELPER
# ═══════════════════════════════════════════════════════════════════════════════

def _make_lattice_cmd(infill: str, radius: float, beam_r: float,
                      nodes: int, cell: float, wall: float,
                      box_size: float = 0.0) -> dict:
    """
    Build the correct ai.lattice.* command dict for the given infill type.
    Handles bounding shape selection (sphere vs box).
    """
    infill = (infill or "gyroid").lower()

    # ── Voronoi / beam scaffolds ──────────────────────────────────────────────
    if infill in ("voronoi", "beam", "scaffold", "organic"):
        params: dict = {
            "beam_radius_mm": max(beam_r, 1.5),
            "node_count":     max(8, min(int(nodes), 60)),
        }
        if box_size > 0:
            params["size_mm"] = box_size
        else:
            params["bounding_radius_mm"] = radius
        return {"type": "ai.lattice.voronoi", "params": params}

    # ── Schwartz P ────────────────────────────────────────────────────────────
    if infill in ("schwartz", "schwartz_p", "schwartz-p"):
        params = {
            "cell_size_mm":       max(cell, 4.0),
            "wall_thickness_mm":  max(wall, 1.0),
        }
        if box_size > 0:
            params["bounding_box_mm"] = box_size
        else:
            params["bounding_radius_mm"] = radius
        return {"type": "ai.lattice.schwartz", "params": params}

    # ── Gyroid (default) ──────────────────────────────────────────────────────
    params = {
        "cell_size_mm":       max(cell, 4.0),
        "wall_thickness_mm":  max(wall, 1.0),
    }
    if box_size > 0:
        params["box_size_mm"] = box_size
    else:
        params["bounding_radius_mm"] = radius
    return {"type": "ai.lattice.gyroid", "params": params}


# ═══════════════════════════════════════════════════════════════════════════════
#  DIIR COMPILERS
#  Each function: (DesignIntent) -> list[dict]  (list of CAD commands)
#  $N placeholders are resolved by run_command_sequence() at execution time.
# ═══════════════════════════════════════════════════════════════════════════════

# ── Hollow shell + lattice interior ──────────────────────────────────────────

def _compile_hollow_sphere_with_lattice(di: DesignIntent) -> list[dict]:
    """
    hollow sphere r=R, wall=W, with INFILL lattice inside.
    Step 1 → sphere (id $1)
    Step 2 → shell $1 (id $2 — the shell)
    Step 3 → lattice confined to interior (id $3)
    Step 4 → intersect $3 ∩ $1  (clip lattice to sphere volume) (id $4)
    Step 5 → union $2 ∪ $4  (shell + clipped lattice = final part)
    """
    outer_r = di.getf("outer_radius_mm", 50.0)
    wall    = di.getf("wall_thickness_mm", 3.0)
    lat_r   = di.getf("lattice_radius_mm", outer_r - wall - 0.5)
    infill  = di.gets("infill", "voronoi")
    beam_r  = di.getf("beam_radius_mm", 2.0)
    nodes   = di.geti("node_count", 50)
    cell    = di.getf("cell_size_mm", 8.0)
    lwall   = di.getf("lattice_wall_thickness_mm", 1.5)

    lat = _make_lattice_cmd(infill, lat_r, beam_r, nodes, cell, lwall)
    return [
        {"type": "shape.sphere",  "params": {"radius_mm": outer_r}},
        {"type": "mesh.shell",    "params": {"source_id": "$1", "thickness_mm": wall}},
        {"type": lat["type"],     "params": lat["params"]},
        {"type": "bool.intersect","params": {"shape_a_id": "$3", "shape_b_id": "$1"}},
        {"type": "bool.union",    "params": {"shape_a_id": "$2", "shape_b_id": "$4"}},
    ]


def _compile_hollow_box_with_lattice(di: DesignIntent) -> list[dict]:
    L    = di.getf("length_mm",  80.0)
    W    = di.getf("width_mm",   L)
    H    = di.getf("depth_mm",   L)
    wall = di.getf("wall_thickness_mm", 3.0)
    infill  = di.gets("infill", "gyroid")
    beam_r  = di.getf("beam_radius_mm", 2.0)
    nodes   = di.geti("node_count", 50)
    cell    = di.getf("cell_size_mm", 8.0)
    lwall   = di.getf("lattice_wall_thickness_mm", 1.5)
    box_inner = max(4.0, min(L, W, H) - 2 * wall)

    lat = _make_lattice_cmd(infill, 0, beam_r, nodes, cell, lwall, box_size=box_inner)
    return [
        {"type": "shape.box",     "params": {"length_mm": L, "width_mm": W, "depth_mm": H}},
        {"type": "mesh.shell",    "params": {"source_id": "$1", "thickness_mm": wall}},
        {"type": lat["type"],     "params": lat["params"]},
        {"type": "bool.intersect","params": {"shape_a_id": "$3", "shape_b_id": "$1"}},
        {"type": "bool.union",    "params": {"shape_a_id": "$2", "shape_b_id": "$4"}},
    ]


def _compile_hollow_cylinder_with_lattice(di: DesignIntent) -> list[dict]:
    r    = di.getf("outer_radius_mm", 30.0)
    h    = di.getf("length_mm",       60.0)
    wall = di.getf("wall_thickness_mm", 3.0)
    lat_r    = di.getf("lattice_radius_mm", r - wall - 0.5)
    infill   = di.gets("infill", "gyroid")
    beam_r   = di.getf("beam_radius_mm", 2.0)
    nodes    = di.geti("node_count", 50)
    cell     = di.getf("cell_size_mm", 8.0)
    lwall    = di.getf("lattice_wall_thickness_mm", 1.5)

    lat = _make_lattice_cmd(infill, lat_r, beam_r, nodes, cell, lwall)
    return [
        {"type": "shape.cylinder","params": {"radius_mm": r, "length_mm": h}},
        {"type": "mesh.shell",    "params": {"source_id": "$1", "thickness_mm": wall}},
        {"type": lat["type"],     "params": lat["params"]},
        {"type": "bool.intersect","params": {"shape_a_id": "$3", "shape_b_id": "$1"}},
        {"type": "bool.union",    "params": {"shape_a_id": "$2", "shape_b_id": "$4"}},
    ]


# ── Standalone lattice bodies ─────────────────────────────────────────────────

def _compile_lattice_sphere(di: DesignIntent) -> list[dict]:
    r      = di.getf("outer_radius_mm", 40.0)
    infill = di.gets("infill", "voronoi")
    beam_r = di.getf("beam_radius_mm", 2.0)
    nodes  = di.geti("node_count", 50)
    cell   = di.getf("cell_size_mm", 8.0)
    lwall  = di.getf("lattice_wall_thickness_mm", 1.5)
    lat = _make_lattice_cmd(infill, r, beam_r, nodes, cell, lwall)
    return [lat]


def _compile_lattice_box(di: DesignIntent) -> list[dict]:
    size   = di.getf("size_mm", di.getf("outer_radius_mm", 40.0) * 2)
    infill = di.gets("infill", "gyroid")
    beam_r = di.getf("beam_radius_mm", 2.0)
    nodes  = di.geti("node_count", 50)
    cell   = di.getf("cell_size_mm", 8.0)
    lwall  = di.getf("lattice_wall_thickness_mm", 1.5)
    lat = _make_lattice_cmd(infill, 0, beam_r, nodes, cell, lwall, box_size=size)
    return [lat]


# ── Mechanical assemblies ─────────────────────────────────────────────────────

def _compile_bolt(di: DesignIntent) -> list[dict]:
    """Pass-through to engineering shape library 'eng.bolt'."""
    return [{"type": "eng.bolt", "params": di.p}]


def _compile_nut(di: DesignIntent) -> list[dict]:
    """Pass-through to engineering shape library 'eng.nut'."""
    return [{"type": "eng.nut", "params": di.p}]


def _compile_bracket(di: DesignIntent) -> list[dict]:
    """
    Flat mounting bracket: base plate + through-holes + optional fillet.
    Layout: rectangular pad, 4 corner holes (or custom count), edge fillets.
    """
    W      = di.getf("width_mm",      80.0)
    H      = di.getf("height_mm",     60.0)
    thick  = di.getf("thickness_mm",  10.0)
    hole_d = di.getf("hole_diameter_mm", 6.0)
    nx     = di.geti("holes_x", 2)
    ny     = di.geti("holes_y", 2)
    fillet = di.getf("fillet_radius_mm", min(3.0, thick / 2))
    rib_h  = di.getf("rib_height_mm",   0.0)   # optional back rib
    inset  = hole_d * 2.0

    # Base pad
    cmds: list[dict] = [{
        "type": "sketch_command", "op": "pad", "depth_mm": thick,
        "geom": [{"type": "rect",
                  "p1": {"x": -W / 2, "y": -H / 2},
                  "p2": {"x":  W / 2, "y":  H / 2}}]
    }]

    # Hole grid
    xs = _linspace(-(W / 2 - inset), W / 2 - inset, nx)
    ys = _linspace(-(H / 2 - inset), H / 2 - inset, ny)
    hole_geoms = [{"type": "circle", "cx": x, "cy": y, "r": hole_d / 2}
                  for x in xs for y in ys]
    if hole_geoms:
        cmds.append({
            "type": "sketch_command", "op": "pocket",
            "depth_mm": thick, "geom": hole_geoms
        })

    # Optional back rib for stiffness
    if rib_h > 1.0:
        rib_t = di.getf("rib_thickness_mm", thick * 0.6)
        cmds.append({
            "type": "sketch_command", "op": "pad", "depth_mm": rib_h,
            "geom": [{"type": "rect",
                      "p1": {"x": -rib_t / 2, "y": -H / 2},
                      "p2": {"x":  rib_t / 2, "y":  H / 2}}]
        })

    # Edge fillet
    if fillet > 0.5:
        cmds.append({"type": "cad.feature.fillet", "params": {"radius_mm": fillet}})

    return cmds


def _compile_pipe_flange(di: DesignIntent) -> list[dict]:
    """
    Pipe + circular flange + bolt hole pattern as a single parametric body.

    IMPORTANT:
      This compiler produces ONLY frontend-run parametric commands
      (sketch_command / cad.feature.*). Do NOT mix server-session commands
      like shape.* / mesh.* here, or rebuilds will split across sessions.
    """
    pipe_r    = di.getf("outer_radius_mm",        25.0)
    pipe_i    = di.getf("inner_radius_mm",         pipe_r - 3.0)
    pipe_len  = di.getf("length_mm",               80.0)
    fl_r      = di.getf("flange_radius_mm",        pipe_r * 2.4)
    fl_thick  = di.getf("flange_thickness_mm",      8.0)
    bolt_n    = di.geti("bolt_count",               6)
    bolt_d    = di.getf("bolt_diameter_mm",          8.0)
    bolt_pcd  = di.getf("bolt_pcd_mm",              fl_r * 0.75)

    cmds: list[dict] = []

    # Pipe body: outer pad then inner pocket
    cmds.append({
        "type": "sketch_command", "op": "pad", "depth_mm": pipe_len, "plane": "XY",
        "geom": [{"type": "circle", "cx": 0.0, "cy": 0.0, "r": pipe_r}],
    })
    if pipe_i > 0:
        cmds.append({
            "type": "sketch_command", "op": "pocket", "depth_mm": pipe_len, "plane": "XY",
            "geom": [{"type": "circle", "cx": 0.0, "cy": 0.0, "r": pipe_i}],
        })

    # Flange disc at the pipe base (same sketch plane): add material, then clear the bore.
    cmds.append({
        "type": "sketch_command", "op": "pad", "depth_mm": fl_thick, "plane": "XY",
        "geom": [{"type": "circle", "cx": 0.0, "cy": 0.0, "r": fl_r}],
    })
    if pipe_i > 0:
        cmds.append({
            "type": "sketch_command", "op": "pocket", "depth_mm": fl_thick, "plane": "XY",
            "geom": [{"type": "circle", "cx": 0.0, "cy": 0.0, "r": pipe_i}],
        })

    # Bolt holes on PCD
    if bolt_n > 0:
        bolt_geoms = []
        for i in range(bolt_n):
            angle = 2 * math.pi * i / bolt_n
            bolt_geoms.append({
                "type": "circle",
                "cx": round(bolt_pcd * math.cos(angle), 3),
                "cy": round(bolt_pcd * math.sin(angle), 3),
                "r":  bolt_d / 2
            })
        cmds.append({
            "type": "sketch_command", "op": "pocket",
            "depth_mm": fl_thick, "plane": "XY",
            "geom": bolt_geoms
        })

    return cmds


def _compile_pressure_vessel(di: DesignIntent) -> list[dict]:
    """
    Cylindrical pressure vessel: revolved solid + shelled wall + optional nozzle.
    """
    r     = di.getf("outer_radius_mm",     50.0)
    h     = di.getf("cylinder_length_mm", 150.0)
    wall  = di.getf("wall_thickness_mm",    3.0)
    cap   = di.gets("cap_type", "hemisphere")

    cap_h = r if cap == "hemisphere" else r * 0.5

    # Open revolve profile: outer half-cross-section (Y = axis of revolution)
    # Hemisphere caps approximated as dome at each end.
    npts = 12  # hemisphere arc resolution
    left_cap  = _hemisphere_arc(r, cap_h, npts, x_center=0.0, y_start=0.0,     clockwise=True)
    right_cap = _hemisphere_arc(r, cap_h, npts, x_center=0.0, y_start=h,       clockwise=False)
    profile_pts = left_cap + [{"x": r, "y": v} for v in _linspace(0.0, h, 4)[1:-1]] + right_cap

    return [
        {"type": "sketch_command", "op": "revolve", "angle_deg": 360.0,
         "plane": "XY",
         "geom": [{"type": "polyline", "polyPts": profile_pts, "closed": False}]},
        {"type": "cad.feature.shell", "params": {"thickness_mm": wall}},
    ]


# ── Bio / aero ────────────────────────────────────────────────────────────────

def _compile_bio_bone(di: DesignIntent) -> list[dict]:
    return [{"type": "ai.bio.bone", "params": {
        "length_mm":       di.getf("length_mm",       100.0),
        "outer_radius_mm": di.getf("outer_radius_mm",  18.0),
        "cortical_mm":     di.getf("cortical_mm",       2.5),
    }}]


def _compile_c_foil(di: DesignIntent) -> list[dict]:
    return [{"type": "ai.foil.c_foil", "params": {
        "span_mm":        di.getf("span_mm",        800.0),
        "chord_mm":       di.getf("chord_mm",       120.0),
        "sweep_deg":      di.getf("sweep_deg",       35.0),
        "attack_deg":     di.getf("attack_deg",       8.0),
        "lattice_infill": di.getb("lattice_infill", False),
    }}]


def _compile_hydrofoil(di: DesignIntent) -> list[dict]:
    return [{"type": "ai.foil.aquafoil", "params": {
        "main_span_mm":   di.getf("main_span_mm",   1200.0),
        "mast_length_mm": di.getf("mast_length_mm",  900.0),
        "chord_mm":       di.getf("chord_mm",         160.0),
        "winglets":       di.getb("winglets", True),
        "lattice_infill": di.getb("lattice_infill", False),
    }}]


def _compile_propeller(di: DesignIntent) -> list[dict]:
    return [{"type": "ai.foil.propeller", "params": {
        "blades":        di.geti("blades",         4),
        "diameter_mm":   di.getf("diameter_mm",  300.0),
        "pitch_mm":      di.getf("pitch_mm",      200.0),
        "hub_radius_mm": di.getf("hub_radius_mm",  30.0),
        "chord_mm":      di.getf("chord_mm",        40.0),
    }}]


# ── Primitive passthroughs ────────────────────────────────────────────────────

def _compile_sphere(di: DesignIntent) -> list[dict]:
    return [{"type": "shape.sphere",
             "params": {"radius_mm": di.getf("outer_radius_mm", di.getf("radius_mm", 25.0))}}]


def _compile_box(di: DesignIntent) -> list[dict]:
    L = di.getf("length_mm", 50.0)
    return [{"type": "shape.box", "params": {
        "length_mm": L,
        "width_mm":  di.getf("width_mm",  L),
        "depth_mm":  di.getf("depth_mm",  L),
    }}]


def _compile_cylinder(di: DesignIntent) -> list[dict]:
    return [{"type": "shape.cylinder", "params": {
        "radius_mm": di.getf("outer_radius_mm", di.getf("radius_mm", 20.0)),
        "length_mm": di.getf("length_mm", 60.0),
    }}]


def _compile_pipe(di: DesignIntent) -> list[dict]:
    outer = di.getf("outer_radius_mm", 20.0)
    inner = di.getf("inner_radius_mm", outer - 3.0)
    length = di.getf("length_mm", 80.0)
    cmds: list[dict] = [{
        "type": "sketch_command", "op": "pad", "depth_mm": length, "plane": "XY",
        "geom": [{"type": "circle", "cx": 0.0, "cy": 0.0, "r": outer}],
    }]
    if inner > 0:
        cmds.append({
            "type": "sketch_command", "op": "pocket", "depth_mm": length, "plane": "XY",
            "geom": [{"type": "circle", "cx": 0.0, "cy": 0.0, "r": inner}],
        })
    return cmds


def _compile_ring(di: DesignIntent) -> list[dict]:
    return [{"type": "shape.ring", "params": {
        "ring_radius_mm": di.getf("ring_radius_mm", di.getf("outer_radius_mm", 40.0)),
        "tube_radius_mm": di.getf("tube_radius_mm", di.getf("inner_radius_mm",  8.0)),
    }}]


# ── Mathematical / Procedural generators ──────────────────────────────────────

def _compile_polyhedron(di: DesignIntent) -> list[dict]:
    """
    Polyhedra generator (platonic + star polyhedra).
    Maps to GeometryServer poly.* commands (DispatcherExtension).

    DIIR params:
      type: tetrahedron|cube|octahedron|dodecahedron|icosahedron|
            star_tetrahedron|star_octahedron|star_dodecahedron|star_icosahedron|
            great_stellated_dodecahedron|small_stellated_dodecahedron|
            great_dodecahedron|great_icosahedron
      radius_mm (or scale): maps to poly.* `scale`
      x_mm,y_mm,z_mm (or x,y,z): position (mm)
      shell, shell_thickness_mm
    """
    kind = di.gets("type", di.gets("subtype", "icosahedron")).strip().lower()
    kind = kind.replace(" ", "_").replace("-", "_")
    aliases = {
        "great_stellated_dodecahedron": "great_stellated",
        "great_stellated": "great_stellated",
        "star_dodeca": "star_dodecahedron",
        "star_icosa": "star_icosahedron",
    }
    kind = aliases.get(kind, kind)

    scale = di.getf("radius_mm",
                    di.getf("radius",
                            di.getf("scale", 30.0)))
    x = di.getf("x_mm", di.getf("x", 0.0))
    y = di.getf("y_mm", di.getf("y", 0.0))
    z = di.getf("z_mm", di.getf("z", 0.0))

    shell = di.getb("shell", False)
    shell_t = di.getf("shell_thickness_mm", di.getf("shell_thickness", 2.0))

    platonic = {"tetrahedron", "cube", "octahedron", "dodecahedron", "icosahedron"}
    star = {
        "star_tetrahedron", "star_octahedron", "star_dodecahedron", "star_icosahedron",
        "great_stellated", "small_stellated_dodecahedron",
        "great_dodecahedron", "great_icosahedron",
    }

    params: dict = {"scale": scale, "x": x, "y": y, "z": z}
    if shell:
        params["shell"] = True
        params["shell_thickness"] = shell_t

    if kind in platonic:
        return [{"type": f"poly.{kind}", "params": params}]
    if kind in star:
        params["subtype"] = kind
        return [{"type": "poly.star", "params": params}]

    di.error(f"polyhedron: unknown type '{kind}'. Supported: "
             f"{', '.join(sorted(platonic | star))}")
    return []


def _compile_tpms_surface(di: DesignIntent) -> list[dict]:
    """
    TPMS surface generator wrapper.
    Maps to GeometryServer ai.lattice.* commands.

    DIIR params:
      type: gyroid|schwarz_p|schwarz_d|diamond
      cell_size_mm, thickness_mm (or wall_thickness_mm)
      bounding_radius_mm OR box_size_mm
    """
    stype = di.gets("type", "gyroid").strip().lower()
    stype = stype.replace(" ", "_").replace("-", "_")
    aliases = {
        "schwarzp": "schwarz_p",
        "schwartz_p": "schwarz_p",
        "schwartz": "schwarz_p",
        "schwarz_d": "schwarz_d",
        "schwartz_d": "schwarz_d",
        "diamond": "schwarz_d",
        "diamond_surface": "schwarz_d",
    }
    stype = aliases.get(stype, stype)

    cell = di.getf("cell_size_mm", di.getf("cell_size", 20.0))
    thick = di.getf("thickness_mm",
                    di.getf("wall_thickness_mm", di.getf("thickness", 2.0)))
    rad = di.getf("bounding_radius_mm", di.getf("radius_mm", 50.0))
    box = di.getf("box_size_mm", di.getf("size_mm", di.getf("bounding_box_mm", 0.0)))

    params: dict = {
        "cell_size_mm": max(cell, 1.0),
        "wall_thickness_mm": max(thick, 0.25),
    }
    if box and box > 0:
        params["box_size_mm"] = box
    else:
        params["bounding_radius_mm"] = rad

    cmd = {
        "gyroid": "ai.lattice.gyroid",
        "schwarz_p": "ai.lattice.schwartz",
        "schwarz_d": "ai.lattice.diamond",
    }.get(stype)
    if not cmd:
        di.error("tpms_surface: type must be one of gyroid|schwarz_p|schwarz_d|diamond")
        return []

    return [{"type": cmd, "params": params}]


# ── Geodesic Sphere ───────────────────────────────────────────────────

def _compile_geodesic_sphere(di: DesignIntent) -> list[dict]:
    """
    Geodesic sphere — subdivided icosphere.
    Maps to: geo.geodesic_sphere

    DIIR params:
      radius_mm, frequency (1-6), shell, shell_thickness_mm
    """
    return [{"type": "geo.geodesic_sphere", "params": {
        "radius":           di.getf("radius_mm", di.getf("radius", 30.0)),
        "frequency":        di.geti("frequency", 2),
        "shell":            di.getb("shell", False),
        "shell_thickness":  di.getf("shell_thickness_mm", 2.0),
        "x":                di.getf("x_mm", di.getf("x", 0.0)),
        "y":                di.getf("y_mm", di.getf("y", 0.0)),
        "z":                di.getf("z_mm", di.getf("z", 0.0)),
    }}]


# ── Advanced Lattice ──────────────────────────────────────────────────

def _compile_advanced_lattice(di: DesignIntent) -> list[dict]:
    """
    Advanced lattice fill: grid, octet, tetrahedral, bcc, fcc, diamond.
    Maps to: geo.lattice

    DIIR params:
      lattice_type (grid|octet|tetrahedral|bcc|fcc|diamond)
      cell_size_mm, beam_radius_mm
      size_mm (or size_x_mm / size_y_mm / size_z_mm)
    """
    ltype = di.gets("lattice_type", di.gets("type", "octet")).lower()
    size  = di.getf("size_mm", di.getf("outer_radius_mm", 60.0))
    return [{"type": "geo.lattice", "params": {
        "lattice_type": ltype,
        "cell_size":    di.getf("cell_size_mm", 10.0),
        "beam_radius":  max(di.getf("beam_radius_mm", 1.5), 0.8),
        "size_x":       di.getf("size_x_mm", size),
        "size_y":       di.getf("size_y_mm", size),
        "size_z":       di.getf("size_z_mm", size),
        "x":            di.getf("x_mm", di.getf("x", 0.0)),
        "y":            di.getf("y_mm", di.getf("y", 0.0)),
        "z":            di.getf("z_mm", di.getf("z", 0.0)),
    }}]


# ── Lattice Fill ──────────────────────────────────────────────────────

def _compile_lattice_fill(di: DesignIntent) -> list[dict]:
    """
    Fill any host volume with a lattice and clip to the host shape.
    Maps to: geo.lattice_fill

    DIIR params:
      source (id of host shape in session)
      lattice_type, cell_size_mm, beam_radius_mm, wall_thickness_mm
    """
    return [{"type": "geo.lattice_fill", "params": {
        "source":         di.gets("source", di.gets("volume", "")),
        "lattice_type":   di.gets("lattice_type", di.gets("type", "octet")),
        "cell_size":      di.getf("cell_size_mm", 10.0),
        "beam_radius":    max(di.getf("beam_radius_mm", 1.5), 0.8),
        "wall_thickness": di.getf("wall_thickness_mm", 2.0),
    }}]


# ── SDF Operations ────────────────────────────────────────────────────

def _compile_sdf_smooth_union(di: DesignIntent) -> list[dict]:
    """
    Smooth SDF union: blend two named shapes.
    Maps to: sdf.smooth_union

    DIIR params:
      a (shape id), b (shape id), smooth_radius_mm
    """
    return [{"type": "sdf.smooth_union", "params": {
        "a":             di.gets("a", ""),
        "b":             di.gets("b", ""),
        "smooth_radius": di.getf("smooth_radius_mm", di.getf("k", 3.0)),
    }}]


def _compile_sdf_smooth_subtract(di: DesignIntent) -> list[dict]:
    """
    Smooth SDF subtract: cut b from a with smooth blend.
    Maps to: sdf.smooth_subtract
    """
    return [{"type": "sdf.smooth_subtract", "params": {
        "a":             di.gets("a", ""),
        "b":             di.gets("b", ""),
        "smooth_radius": di.getf("smooth_radius_mm", di.getf("k", 3.0)),
    }}]


# ── Fractals ──────────────────────────────────────────────────────────

def _compile_fractal(di: DesignIntent) -> list[dict]:
    """
    Fractal geometry generator.
    Maps to: geo.fractal

    DIIR params:
      fractal_type (menger|sierpinski)
      size_mm, depth (1-3 for menger, 1-4 for sierpinski)
      beam_radius_mm (sierpinski only)
    """
    ftype = di.gets("fractal_type", di.gets("type", "menger")).lower()
    return [{"type": "geo.fractal", "params": {
        "fractal_type": ftype,
        "size":         di.getf("size_mm", di.getf("size", 60.0)),
        "depth":        di.geti("depth", 2),
        "beam_radius":  di.getf("beam_radius_mm", 1.5),
        "x":            di.getf("x_mm", di.getf("x", 0.0)),
        "y":            di.getf("y_mm", di.getf("y", 0.0)),
        "z":            di.getf("z_mm", di.getf("z", 0.0)),
    }}]


def _compile_mandelbulb(di: DesignIntent) -> list[dict]:
    """
    Mandelbulb / high-complexity fractal shell intent.
    Maps to: proc.mandelbulb
    """
    return [{"type": "proc.mandelbulb", "params": {
        "power":        di.getf("power", 8.0),
        "iterations":   di.geti("iterations", di.geti("depth", 10)),
        "scale_mm":     di.getf("scale_mm", di.getf("size_mm", 45.0)),
        "bailout":      di.getf("bailout", 2.0),
        "shell_mm":     di.getf("shell_thickness_mm", di.getf("thickness_mm", 2.0)),
        "x":            di.getf("x_mm", di.getf("x", 0.0)),
        "y":            di.getf("y_mm", di.getf("y", 0.0)),
        "z":            di.getf("z_mm", di.getf("z", 0.0)),
    }}]


# ── Procedural Noise Sphere ───────────────────────────────────────────

def _compile_noise_sphere(di: DesignIntent) -> list[dict]:
    """
    Organic noise-displaced sphere.
    Maps to: geo.noise_sphere

    DIIR params:
      radius_mm, amplitude_mm, frequency, u_segments, v_segments
    """
    return [{"type": "geo.noise_sphere", "params": {
        "radius":     di.getf("radius_mm", di.getf("radius", 30.0)),
        "amplitude":  di.getf("amplitude_mm", di.getf("amplitude", 6.0)),
        "frequency":  di.getf("frequency", 0.15),
        "u_segments": di.geti("u_segments", 64),
        "v_segments": di.geti("v_segments", 32),
        "x":          di.getf("x_mm", di.getf("x", 0.0)),
        "y":          di.getf("y_mm", di.getf("y", 0.0)),
        "z":          di.getf("z_mm", di.getf("z", 0.0)),
    }}]


def _compile_noise_field(di: DesignIntent) -> list[dict]:
    """
    Volumetric noise field for organic surfaces or scalar-thresholded solids.
    Maps to: proc.noise_field
    """
    return [{"type": "proc.noise_field", "params": {
        "noise_type":  di.gets("noise_type", di.gets("type", "perlin")).lower(),
        "box_size_mm": di.getf("box_size_mm", di.getf("size_mm", 60.0)),
        "frequency":   di.getf("frequency", 0.08),
        "amplitude":   di.getf("amplitude_mm", di.getf("amplitude", 8.0)),
        "octaves":     di.geti("octaves", 4),
        "gain":        di.getf("gain", 0.5),
        "lacunarity":  di.getf("lacunarity", 2.0),
        "threshold":   di.getf("threshold", 0.0),
        "x":           di.getf("x_mm", di.getf("x", 0.0)),
        "y":           di.getf("y_mm", di.getf("y", 0.0)),
        "z":           di.getf("z_mm", di.getf("z", 0.0)),
    }}]


# ── Voronoi Sphere ────────────────────────────────────────────────────

def _compile_voronoi_sphere(di: DesignIntent) -> list[dict]:
    """
    Fibonacci-distributed Voronoi sphere lattice.
    Maps to: geo.voronoi_sphere

    DIIR params:
      radius_mm, cell_count (8-300), beam_radius_mm, seed
    """
    return [{"type": "geo.voronoi_sphere", "params": {
        "radius":     di.getf("radius_mm", di.getf("outer_radius_mm", 40.0)),
        "cell_count": di.geti("cell_count", di.geti("node_count", 80)),
        "beam_radius": max(di.getf("beam_radius_mm", 1.5), 0.8),
        "seed":       di.geti("seed", 42),
        "x":          di.getf("x_mm", di.getf("x", 0.0)),
        "y":          di.getf("y_mm", di.getf("y", 0.0)),
        "z":          di.getf("z_mm", di.getf("z", 0.0)),
    }}]


def _compile_lsystem_branch(di: DesignIntent) -> list[dict]:
    """
    L-system branching scaffold for biomimetic support structures.
    Maps to: proc.lsystem_branch
    """
    return [{"type": "proc.lsystem_branch", "params": {
        "axiom":             di.gets("axiom", "F"),
        "rule_forward":      di.gets("rule_forward", di.gets("production_rule", "F[+F]F[-F]F")),
        "iterations":        di.geti("iterations", 4),
        "segment_length_mm": di.getf("segment_length_mm", 12.0),
        "branch_angle_deg":  di.getf("branch_angle_deg", 24.0),
        "beam_radius_mm":    di.getf("beam_radius_mm", 1.8),
        "radius_decay":      di.getf("radius_decay", 0.82),
        "step_scale":        di.getf("step_scale", 0.9),
        "bounding_radius_mm": di.getf("bounding_radius_mm", di.getf("radius_mm", 40.0)),
        "x":                 di.getf("x_mm", di.getf("x", 0.0)),
        "y":                 di.getf("y_mm", di.getf("y", 0.0)),
        "z":                 di.getf("z_mm", di.getf("z", 0.0)),
    }}]


def _compile_crystal_growth(di: DesignIntent) -> list[dict]:
    """
    Crystal-growth scaffold with branching anisotropy.
    Maps to: proc.crystal_growth
    """
    return [{"type": "proc.crystal_growth", "params": {
        "seed_count":        di.geti("seed_count", 6),
        "growth_steps":      di.geti("growth_steps", di.geti("iterations", 12)),
        "growth_bias_axis":  di.gets("growth_bias_axis", "z"),
        "branching_factor":  di.getf("branching_factor", 1.6),
        "facet_bias":        di.getf("facet_bias", 0.7),
        "beam_radius_mm":    di.getf("beam_radius_mm", 1.6),
        "bounding_radius_mm": di.getf("bounding_radius_mm", di.getf("radius_mm", 35.0)),
        "x":                 di.getf("x_mm", di.getf("x", 0.0)),
        "y":                 di.getf("y_mm", di.getf("y", 0.0)),
        "z":                 di.getf("z_mm", di.getf("z", 0.0)),
    }}]


def _compile_supershape(di: DesignIntent) -> list[dict]:
    """
    Gielis supershape intent for high-variety organic profiles.
    Maps to: proc.supershape
    """
    return [{"type": "proc.supershape", "params": {
        "preset":        di.gets("preset", di.gets("shape", "round")).lower(),
        "radius_mm":     di.getf("radius_mm", 30.0),
        "thickness_mm":  di.getf("thickness_mm", 3.0),
        "height_mm":     di.getf("height_mm", di.getf("length_mm", 25.0)),
        "symmetry_m":    di.getf("symmetry_m", 4.0),
        "n1":            di.getf("n1", 20.0),
        "n2":            di.getf("n2", 20.0),
        "n3":            di.getf("n3", 20.0),
        "twist_deg":     di.getf("twist_deg", 0.0),
        "x":             di.getf("x_mm", di.getf("x", 0.0)),
        "y":             di.getf("y_mm", di.getf("y", 0.0)),
        "z":             di.getf("z_mm", di.getf("z", 0.0)),
    }}]


# ── Geometry Conversion ───────────────────────────────────────────────

def _compile_convert_mesh_to_voxel(di: DesignIntent) -> list[dict]:
    return [{"type": "convert.mesh_to_voxel", "params": {
        "source": di.gets("source", di.gets("source_id", "")),
        "smooth": di.getf("smooth", 0.0),
    }}]


def _compile_convert_extract_shell(di: DesignIntent) -> list[dict]:
    return [{"type": "convert.extract_shell", "params": {
        "source":    di.gets("source", di.gets("source_id", "")),
        "thickness": di.getf("thickness_mm", di.getf("wall_thickness_mm", 2.0)),
    }}]


def _compile_convert_thicken(di: DesignIntent) -> list[dict]:
    return [{"type": "convert.thicken_surface", "params": {
        "source":    di.gets("source", di.gets("source_id", "")),
        "thickness": di.getf("thickness_mm", 2.0),
    }}]


# ── Expanded TPMS ─────────────────────────────────────────────────────

def _compile_expanded_tpms(di: DesignIntent) -> list[dict]:
    """
    Expanded TPMS surface with more variants.
    Maps to: geo.tpms

    DIIR params:
      type (gyroid|schwarz_p|schwarz_d|neovius|iwp|lidinoid|fischer_koch)
      cell_size_mm, thickness_mm, box_size_mm, iso_level, resolution
    """
    return [{"type": "geo.tpms", "params": {
        "type":       di.gets("type", "gyroid").lower(),
        "cell_size":  di.getf("cell_size_mm", di.getf("cell_size", 20.0)),
        "thickness":  di.getf("thickness_mm", 2.0),
        "box_size":   di.getf("box_size_mm", di.getf("bounding_radius_mm", 60.0)),
        "iso_level":  di.getf("iso_level", 0.0),
        "resolution": di.geti("resolution", 80),
        "x":          di.getf("x_mm", di.getf("x", 0.0)),
        "y":          di.getf("y_mm", di.getf("y", 0.0)),
        "z":          di.getf("z_mm", di.getf("z", 0.0)),
    }}]


# ── 3D Voronoi Box ────────────────────────────────────────────────────

def _compile_voronoi_box(di: DesignIntent) -> list[dict]:
    """
    3D Voronoi network filling a bounding box.
    Maps to: geo.voronoi_box

    DIIR params:
      size_mm (or size_x_mm / size_y_mm / size_z_mm)
      cell_count (8–400), beam_radius_mm, seed
    """
    size = di.getf("size_mm", di.getf("outer_radius_mm", 60.0))
    return [{"type": "geo.voronoi_box", "params": {
        "size_x":     di.getf("size_x_mm", size),
        "size_y":     di.getf("size_y_mm", size),
        "size_z":     di.getf("size_z_mm", size),
        "cell_count": di.geti("cell_count", di.geti("node_count", 80)),
        "beam_radius": max(di.getf("beam_radius_mm", 1.2), 0.5),
        "seed":       di.geti("seed", 42),
        "x":          di.getf("x_mm", di.getf("x", 0.0)),
        "y":          di.getf("y_mm", di.getf("y", 0.0)),
        "z":          di.getf("z_mm", di.getf("z", 0.0)),
    }}]


def _compile_voronoi_fill(di: DesignIntent) -> list[dict]:
    """
    Fill any host volume with a 3D Voronoi lattice + outer shell.
    Maps to: geo.voronoi_fill

    DIIR params:
      source (shape_id), cell_count, beam_radius_mm, wall_thickness_mm, seed
    """
    return [{"type": "geo.voronoi_fill", "params": {
        "source":         di.gets("source", di.gets("volume", "")),
        "cell_count":     di.geti("cell_count", 80),
        "beam_radius":    max(di.getf("beam_radius_mm", 1.2), 0.5),
        "wall_thickness": di.getf("wall_thickness_mm", 2.0),
        "seed":           di.geti("seed", 42),
    }}]


# ── SDF Deformations ──────────────────────────────────────────────────

def _compile_sdf_twist(di: DesignIntent) -> list[dict]:
    """Twist a shape around Z axis. Maps to: sdf.twist"""
    return [{"type": "sdf.twist", "params": {
        "source":    di.gets("source", di.gets("source_id", "")),
        "angle_deg": di.getf("angle_deg", di.getf("twist_angle_deg", 90.0)),
        "height":    di.getf("height_mm", 0.0),
    }}]


def _compile_sdf_bend(di: DesignIntent) -> list[dict]:
    """Bend a shape around the Y axis. Maps to: sdf.bend"""
    return [{"type": "sdf.bend", "params": {
        "source":    di.gets("source", di.gets("source_id", "")),
        "angle_deg": di.getf("angle_deg", di.getf("bend_angle_deg", 45.0)),
    }}]


def _compile_sdf_taper(di: DesignIntent) -> list[dict]:
    """Scale XY linearly from base to tip. Maps to: sdf.taper"""
    return [{"type": "sdf.taper", "params": {
        "source":       di.gets("source", di.gets("source_id", "")),
        "top_scale":    di.getf("top_scale", 0.1),
        "bottom_scale": di.getf("bottom_scale", 1.0),
    }}]


def _compile_sdf_morph(di: DesignIntent) -> list[dict]:
    """Interpolate between two shapes. Maps to: sdf.morph"""
    return [{"type": "sdf.morph", "params": {
        "a": di.gets("a", ""),
        "b": di.gets("b", ""),
        "t": di.getf("t", di.getf("blend", 0.5)),
    }}]


# ── Subdivision Surface ───────────────────────────────────────────────

def _compile_subdivide(di: DesignIntent) -> list[dict]:
    """
    Loop subdivision surface smoothing.
    Maps to: geo.subdivide

    DIIR params:
      source (shape_id), levels (1–4)
    """
    return [{"type": "geo.subdivide", "params": {
        "source": di.gets("source", di.gets("source_id", "")),
        "levels": di.geti("levels", di.geti("subdivisions", 2)),
    }}]


# ── Parametric Surfaces ───────────────────────────────────────────────

def _compile_parametric_surface(di: DesignIntent) -> list[dict]:
    """
    Mathematical parametric surface.
    Maps to: geo.parametric

    DIIR params:
      type (torus_knot|klein_bottle|enneper|boy_surface)
      scale_mm, thickness_mm, u_segments, v_segments
    """
    return [{"type": "geo.parametric", "params": {
        "type":       di.gets("type", "torus_knot").lower(),
        "scale":      di.getf("scale_mm", di.getf("scale", 30.0)),
        "thickness":  di.getf("thickness_mm", 3.0),
        "u_segments": di.geti("u_segments", 80),
        "v_segments": di.geti("v_segments", 20),
        "x":          di.getf("x_mm", di.getf("x", 0.0)),
        "y":          di.getf("y_mm", di.getf("y", 0.0)),
        "z":          di.getf("z_mm", di.getf("z", 0.0)),
    }}]


# ── Gyroid Field ──────────────────────────────────────────────────────

def _compile_gyroid_field(di: DesignIntent) -> list[dict]:
    """
    Explicit gyroid field with threshold-surface extraction.
    Maps to: geo.gyroid_field

    DIIR params:
      cell_size_mm, box_size_mm, iso_level, thickness_mm, resolution
    """
    return [{"type": "geo.gyroid_field", "params": {
        "cell_size":  di.getf("cell_size_mm", 15.0),
        "box_size":   di.getf("box_size_mm", 60.0),
        "iso_level":  di.getf("iso_level", 0.0),
        "thickness":  di.getf("thickness_mm", 2.0),
        "resolution": di.geti("resolution", 80),
        "x":          di.getf("x_mm", di.getf("x", 0.0)),
        "y":          di.getf("y_mm", di.getf("y", 0.0)),
        "z":          di.getf("z_mm", di.getf("z", 0.0)),
    }}]


def _compile_field_driven_shell(di: DesignIntent) -> list[dict]:
    return [{"type": "field.driven.shell", "params": {
        "shape_id":            di.gets("shape_id", di.gets("source", di.gets("source_id", ""))),
        "field_path":          di.gets("field_path", di.gets("scalar_field_path", "")),
        "min_thickness_mm":    di.getf("min_thickness_mm", 1.0),
        "max_thickness_mm":    di.getf("max_thickness_mm", 4.0),
        "threshold":           di.getf("threshold", 0.65),
        "influence_radius_mm": di.getf("influence_radius_mm", di.getf("cell_size_mm", 8.0)),
        "sample_limit":        di.geti("sample_limit", 10),
        "label":               di.gets("label", "Field Driven Shell"),
    }}]


def _compile_field_driven_lattice(di: DesignIntent) -> list[dict]:
    return [{"type": "field.driven.lattice", "params": {
        "shape_id":           di.gets("shape_id", di.gets("source", di.gets("source_id", ""))),
        "field_path":         di.gets("field_path", di.gets("scalar_field_path", "")),
        "min_beam_radius_mm": di.getf("min_beam_radius_mm", 0.8),
        "max_beam_radius_mm": di.getf("max_beam_radius_mm", 2.0),
        "cell_size_mm":       di.getf("cell_size_mm", 8.0),
        "threshold":          di.getf("threshold", 0.65),
        "sample_limit":       di.geti("sample_limit", 12),
        "label":              di.gets("label", "Field Driven Lattice"),
    }}]


def _compile_stress_optimized(di: DesignIntent) -> list[dict]:
    return _compile_field_driven_shell(di)


def _compile_thermal_optimized(di: DesignIntent) -> list[dict]:
    return _compile_field_driven_lattice(di)


# ── Gear ─────────────────────────────────────────────────────────────

def _compile_gear(di: DesignIntent) -> list[dict]:
    """
    Native C# spur gear via ai.part.gear.
    True involute profile (8 pts/flank), bore subtraction, 0.12mm voxel smoothing.
    """
    return [{
        "type": "ai.part.gear",
        "params": {
            "module_mm":          di.getf("module_mm",           2.0),
            "teeth":              di.geti("teeth",              20),
            "width_mm":           di.getf("thickness_mm",        10.0),
            "bore_diameter_mm":   di.getf("bore_diameter_mm",    0.0),
            "pressure_angle_deg": di.getf("pressure_angle_deg", 20.0),
        }
    }]


# ── Heat sink ─────────────────────────────────────────────────────

def _compile_heat_sink(di: DesignIntent) -> list[dict]:
    """
    Native C# heat sink via ai.part.heat_sink.
    Rule-checked fin count, BaseBox base + N BaseBox fins, unioned in one voxel pass.
    """
    return [{
        "type": "ai.part.heat_sink",
        "params": {
            "base_width_mm":    di.getf("base_width_mm",    60.0),
            "base_depth_mm":    di.getf("base_depth_mm",    di.getf("base_width_mm", 60.0)),
            "base_height_mm":   di.getf("base_height_mm",    5.0),
            "fin_height_mm":    di.getf("fin_height_mm",    25.0),
            "fin_thickness_mm": di.getf("fin_thickness_mm",  2.0),
            "fin_count":        di.geti("fin_count",          8),
        }
    }]


# ── Impeller ───────────────────────────────────────────────────────

def _compile_impeller(di: DesignIntent) -> list[dict]:
    """
    Native C# impeller via ai.part.impeller.
    BaseCylinder hub + N BasePipe swept blades (MIN_ROTATION Frames),
    trimmed to outer radius, smoothed in one voxel pass.
    """
    r_outer = di.getf("outer_radius_mm", di.getf("outer_diameter_mm", 80.0) / 2)
    r_hub   = di.getf("hub_radius_mm",   di.getf("hub_diameter_mm",   20.0) / 2)
    return [{
        "type": "ai.part.impeller",
        "params": {
            "outer_diameter_mm":  r_outer * 2,
            "hub_diameter_mm":    r_hub   * 2,
            "hub_height_mm":      di.getf("hub_height_mm",      di.getf("height_mm", 15.0)),
            "blade_count":        di.geti("blade_count",         6),
            "blade_height_mm":    di.getf("blade_height_mm",     di.getf("height_mm", 20.0)),
            "blade_thickness_mm": di.getf("blade_thickness_mm",  3.0),
            "sweep_angle_deg":    di.getf("sweep_angle_deg",     di.getf("blade_angle_deg", 30.0)),
            "rake_angle_deg":     di.getf("rake_angle_deg",       5.0),
        }
    }]


# ── Snap fit ──────────────────────────────────────────────────────

def _compile_snap_fit(di: DesignIntent) -> list[dict]:
    """
    Cantilever snap-fit clip: mount base + flexible beam + barb hook.
    Classic single-material living-hinge style used in injection moulding.
    """
    beam_l  = di.getf("beam_length_mm",    30.0)
    beam_w  = di.getf("beam_width_mm",      8.0)
    beam_t  = di.getf("beam_thickness_mm",  2.0)
    hook_h  = di.getf("hook_height_mm",     2.5)
    hook_d  = di.getf("hook_depth_mm",      2.0)
    base_t  = di.getf("base_thickness_mm",  4.0)
    inset   = beam_w * 1.2

    # Base mount block
    cmds: list[dict] = [{
        "type": "sketch_command", "op": "pad", "depth_mm": base_t,
        "geom": [{"type": "rect",
                  "p1": {"x": -beam_w / 2, "y": 0.0},
                  "p2": {"x":  beam_w / 2, "y": inset}}]
    }]

    # Cantilever beam extending in -Y direction
    cmds.append({
        "type": "sketch_command", "op": "pad", "depth_mm": beam_t,
        "geom": [{"type": "rect",
                  "p1": {"x": -beam_w / 2, "y": -beam_l},
                  "p2": {"x":  beam_w / 2, "y": 0.0}}]
    })

    # Barb hook at tip (tapered profile for lead-in)
    hook_pts = [
        {"x": round(-beam_w / 2,          3), "y": round(-beam_l,           3)},
        {"x": round( beam_w / 2,          3), "y": round(-beam_l,           3)},
        {"x": round( beam_w / 2 + hook_d, 3), "y": round(-beam_l + hook_h / 2, 3)},
        {"x": round( beam_w / 2,          3), "y": round(-beam_l + hook_h,   3)},
        {"x": round(-beam_w / 2,          3), "y": round(-beam_l + hook_h,   3)},
        {"x": round(-beam_w / 2 - hook_d, 3), "y": round(-beam_l + hook_h / 2, 3)},
    ]
    cmds.append({
        "type": "sketch_command", "op": "pad", "depth_mm": beam_t,
        "geom": [{"type": "polyline", "polyPts": hook_pts, "closed": True}]
    })

    return cmds


# ── Living hinge ────────────────────────────────────────────────────

def _compile_living_hinge(di: DesignIntent) -> list[dict]:
    """
    Two rigid panels connected by an ultra-thin flexible strip.
    Hinge zone thickness 0.3–1.0mm allows repeated bending.
    Classic polypropylene-style living hinge geometry.
    """
    pw  = di.getf("panel_width_mm",      60.0)
    pl  = di.getf("panel_length_mm",     80.0)
    pt  = di.getf("panel_thickness_mm",   3.0)
    hw  = di.getf("hinge_width_mm",       pw)    # defaults to full panel width
    ht  = di.getf("hinge_thickness_mm",   0.5)
    hl  = di.getf("hinge_length_mm",     10.0)
    half_h = hl / 2

    return [
        # Panel A (positive Y side)
        {"type": "sketch_command", "op": "pad", "depth_mm": pt,
         "geom": [{"type": "rect",
                   "p1": {"x": round(-pw / 2, 3), "y": round(half_h, 3)},
                   "p2": {"x": round( pw / 2, 3), "y": round(half_h + pl, 3)}}]},
        # Panel B (negative Y side)
        {"type": "sketch_command", "op": "pad", "depth_mm": pt,
         "geom": [{"type": "rect",
                   "p1": {"x": round(-pw / 2, 3), "y": round(-(half_h + pl), 3)},
                   "p2": {"x": round( pw / 2, 3), "y": round(-half_h, 3)}}]},
        # Thin hinge strip
        {"type": "sketch_command", "op": "pad", "depth_mm": ht,
         "geom": [{"type": "rect",
                   "p1": {"x": round(-hw / 2, 3), "y": round(-half_h, 3)},
                   "p2": {"x": round( hw / 2, 3), "y": round( half_h, 3)}}]},
    ]


# ── Sweep / Loft generators ────────────────────────────────────────────────

def _compile_swept_solid(di: DesignIntent) -> list[dict]:
    """
    Generic swept solid: user-chosen profile swept along a parametric path.
    profile_shape: circle | rect | ellipse
    path_type:     line | arc | s_curve
    Outputs a single ai.sweep.along_path command.
    """
    profile_shape = di.gets("profile_shape", "circle")
    profile_r     = di.getf("profile_radius_mm",  8.0)
    profile_w     = di.getf("profile_width_mm",   profile_r * 2)
    profile_h     = di.getf("profile_height_mm",  profile_r * 2)
    wall          = di.getf("wall_thickness_mm",   0.0)  # 0 = solid
    path_type     = di.gets("path_type", "line")
    path_len      = di.getf("path_length_mm",    100.0)
    bend_r        = di.getf("path_bend_radius_mm", path_len * 0.6)
    bend_angle    = di.getf("path_bend_angle_deg",  90.0)
    amplitude     = di.getf("path_amplitude_mm",     0.0)

    # Build path points
    if path_type == "arc":
        path_pts = _make_arc_path(path_len, bend_r, bend_angle)
    elif path_type == "s_curve":
        path_pts = _make_s_curve_path(path_len, amplitude)
    else:  # line
        path_pts = _make_line_path(path_len)

    # Build profile (2D flat array)
    if profile_shape == "rect":
        profile = _rect_profile(profile_w, profile_h)
    elif profile_shape == "ellipse":
        # Approximate ellipse with 24 points
        profile = []
        for i in range(24):
            a = 2 * math.pi * i / 24
            profile.extend([round(profile_w / 2 * math.cos(a), 3),
                             round(profile_h / 2 * math.sin(a), 3)])
    else:  # circle
        profile = _circle_profile(profile_r)

    return [{
        "type": "ai.sweep.along_path",
        "params": {
            "path_points":      _path_to_flat(path_pts),
            "profile":          profile,
            "profile_shape":    profile_shape,
            "profile_radius_mm": profile_r,
            "profile_width_mm": profile_w,
            "profile_height_mm": profile_h,
            "wall_thickness_mm": wall,
            "path_type":        path_type,
        }
    }]


def _compile_lofted_solid(di: DesignIntent) -> list[dict]:
    """
    Lofted solid: smooth blend between 2–6 cross-sections at different Z heights.
    Outputs a single ai.sweep.loft command.
    """
    count   = di.geti("section_count", 2)
    count   = max(2, min(count, 6))
    shapes  = di.get("section_shapes", None)
    radii   = di.get("section_radii_mm", None)
    heights = di.get("section_heights_mm", None)
    wall    = di.getf("wall_thickness_mm", 0.0)
    closed  = di.getb("closed", False)

    # Defaults if not specified
    if not isinstance(radii, list) or len(radii) < 2:
        radii = [max(5.0, 20.0 - i * 4.0) for i in range(count)]
    if not isinstance(heights, list) or len(heights) < 2:
        step = di.getf("section_spacing_mm", 30.0)
        heights = [round(i * step, 3) for i in range(count)]
    if not isinstance(shapes, list):
        shapes = ["circle"] * count

    # Ensure counts match
    radii   = (radii   + [radii[-1]]   * count)[:count]
    heights = (heights + [heights[-1] + 30.0] * count)[:count]
    shapes  = (shapes  + [shapes[-1]]  * count)[:count]

    # Build sections array
    sections = []
    for i in range(count):
        sh  = shapes[i] if i < len(shapes) else "circle"
        r   = float(radii[i]) if i < len(radii) else 10.0
        z   = float(heights[i]) if i < len(heights) else i * 30.0
        if sh == "rect":
            profile = _rect_profile(r * 2, r * 2)
        else:
            profile = _circle_profile(r)
        sections.append({"z": z, "radius": r, "shape": sh, "profile": profile})

    return [{
        "type": "ai.sweep.loft",
        "params": {
            "sections":          sections,
            "wall_thickness_mm": wall,
            "closed":            closed,
            "section_count":     count,
        }
    }]


def _compile_pipe_sweep(di: DesignIntent) -> list[dict]:
    """
    Hollow pipe swept along a parametric path.
    Thin wrapper around ai.sweep.pipe — always hollow, smooth exterior.
    """
    outer_r    = di.getf("outer_radius_mm",   12.0)
    wall       = di.getf("wall_thickness_mm",   2.0)
    inner_r    = max(0.5, outer_r - wall)
    path_type  = di.gets("path_type", "line")
    path_len   = di.getf("path_length_mm",   120.0)
    bend_r     = di.getf("bend_radius_mm",    max(outer_r * 1.5, path_len * 0.5))
    bend_angle = di.getf("bend_angle_deg",     90.0)
    turns      = di.getf("turns",               0.0)  # for helix type
    helix_r    = di.getf("helix_radius_mm",    outer_r * 3)

    # Build path
    if path_type == "arc":
        path_pts = _make_arc_path(path_len, bend_r, bend_angle)
    elif path_type == "s_curve":
        path_pts = _make_s_curve_path(path_len)
    elif path_type == "helix":
        helix_pitch = di.getf("pitch_mm", outer_r * 3)
        path_pts = _make_helix_path(helix_r, helix_pitch, path_len, turns)
    else:  # line
        path_pts = _make_line_path(path_len)

    return [{
        "type": "ai.sweep.pipe",
        "params": {
            "path_points":      _path_to_flat(path_pts),
            "outer_radius_mm":  outer_r,
            "inner_radius_mm":  inner_r,
            "wall_thickness_mm": wall,
            "path_type":        path_type,
        }
    }]


def _compile_tapered_extrude(di: DesignIntent) -> list[dict]:
    """
    Tapered extrusion with draft angle and optional top-scale factor.
    Outputs a single ai.sweep.taper command.
    """
    base_w    = di.getf("base_width_mm",   40.0)
    base_d    = di.getf("base_depth_mm",   base_w)
    height    = di.getf("height_mm",       60.0)
    draft     = di.getf("draft_angle_deg",  5.0)
    top_scale = di.getf("top_scale",        1.0)  # 1.0 = no taper (unless draft_angle set)
    profile   = di.gets("profile_shape", "rect")

    # If draft angle given but top_scale is default, compute top_scale from draft
    if draft > 0 and di.getf("top_scale", -1.0) == -1.0:
        shrink    = height * math.tan(math.radians(draft))
        top_scale = max(0.05, 1.0 - 2 * shrink / min(base_w, base_d))

    top_w = round(base_w * top_scale, 3)
    top_d = round(base_d * top_scale, 3)

    return [{
        "type": "ai.sweep.taper",
        "params": {
            "base_width_mm":  base_w,
            "base_depth_mm":  base_d,
            "top_width_mm":   top_w,
            "top_depth_mm":   top_d,
            "height_mm":      height,
            "draft_angle_deg": draft,
            "top_scale":      top_scale,
            "profile_shape":  profile,
        }
    }]


def _compile_helical_sweep(di: DesignIntent) -> list[dict]:
    """
    Profile swept along a helix — spring, coil, or thread geometry.
    Outputs a single ai.sweep.helix command (delegates to PdHelix C# logic
    enhanced with DIIR-computed parameters).
    """
    profile_r  = di.getf("profile_radius_mm",  3.0)
    helix_r    = di.getf("helix_radius_mm",   20.0)
    pitch      = di.getf("pitch_mm",           max(profile_r * 2.5, 8.0))
    height     = di.getf("height_mm",          60.0)
    turns      = di.getf("turns",               0.0)  # overrides height if > 0
    taper      = di.getf("taper_angle_deg",     0.0)
    profile_sh = di.gets("profile_shape",     "circle")
    profile_w  = di.getf("profile_width_mm",   profile_r * 2)
    profile_h  = di.getf("profile_height_mm",  profile_r * 2)

    if turns > 0:
        height = round(turns * pitch, 3)

    return [{
        "type": "ai.sweep.helix",
        "params": {
            "profile_radius_mm": profile_r,
            "profile_shape":     profile_sh,
            "profile_width_mm":  profile_w,
            "profile_height_mm": profile_h,
            "helix_radius_mm":   helix_r,
            "pitch_mm":          pitch,
            "height_mm":         height,
            "turns":             turns if turns > 0 else round(height / pitch, 3),
            "taper_angle_deg":   taper,
        }
    }]


def _compile_component_graph(di: DesignIntent) -> list[dict]:
    """
    Component Graph compiler — the open-ended mode.
    Composes arbitrary primitives from the registry using relation rules.

    DIIR params expected:
      components: [{id, type, params}]   — named primitive instances
      relations:  [{type, ...args}]       — how components connect
      geometry_type: parametric|voxel|hybrid (optional override)

    Supported relation types:
      union      (a, b)              — bool.union the two components
      subtract   (base, tool)        — bool.subtract tool from base
      intersect  (a, b)              — bool.intersect
      lattice_fill (container, filler) — the hollow + lattice pipeline

    The compiler resolves each component through the existing _COMPILERS
    registry, so every existing class is a valid component type.
    """
    components = di.get("components", [])
    relations  = di.get("relations",  [])

    if not isinstance(components, list) or len(components) == 0:
        di.error("component_graph: 'components' list is empty or missing")
        return []

    all_cmds:   list[dict] = []
    comp_first_step: dict[str, int] = {}   # component_id -> index of its current result cmd (1-based)
    step_counter: int = 0

    def _component_key(value: Any) -> str:
        return str(value or "").strip().lower().replace(" ", "_").replace("-", "_")

    def _resolve_component_step(value: Any) -> int | None:
        key = _component_key(value)
        if not key:
            return None
        if key in comp_first_step:
            return comp_first_step[key]

        candidates = [key]
        for suffix in ("_structure", "_body", "_hull", "_model", "_assembly", "_shell"):
            if key.endswith(suffix):
                candidates.append(key[:-len(suffix)])
        for prefix in ("structure_", "body_", "hull_", "model_"):
            if key.startswith(prefix):
                candidates.append(key[len(prefix):])

        for candidate in candidates:
            if candidate in comp_first_step:
                return comp_first_step[candidate]
        return None

    # ── Compile each component ───────────────────────────────────────────────
    for comp in components:
        if not isinstance(comp, dict):
            continue
        cid   = _component_key(comp.get("id", f"comp_{len(comp_first_step)}"))
        ctype = comp.get("type", "").strip().lower().replace(" ","_").replace("-","_")
        cparams = dict(comp.get("params", {}) or {})
        if ctype in ("lattice_gyroid", "gyroid_lattice") and not cparams.get("infill"):
            cparams["infill"] = "gyroid"
        if ctype in ("lattice_voronoi", "voronoi_lattice") and not cparams.get("infill"):
            cparams["infill"] = "voronoi"
        if not ctype:
            di.warn(f"component '{cid}': missing type — skipped")
            continue

        # Build a throw-away DesignIntent for this component
        sub_raw = {"diir": {"class": ctype, "label": cid, "p": cparams,
                            "geometry_type": comp.get("geometry_type", "")}}
        sub_cmds, sub_warns, sub_errs, _yg = compile_diir(sub_raw)
        for w in sub_warns: di.warn(f"{cid}: {w}")
        for e in sub_errs:  di.warn(f"{cid} skipped — {e}")
        if sub_errs or not sub_cmds:
            continue

        # component_graph relations depend on server-session shape IDs ($1, $2, ...).
        # Frontend-only parametric commands (sketch_command / cad.*) do not produce
        # those IDs, so skip such components to avoid mixed-session pipelines.
        def _is_frontend_cmd(c: dict) -> bool:
            t = c.get("type", "")
            if t == "sketch_command":
                return True
            if isinstance(t, str) and t.startswith("cad."):
                return True
            return c.get("op") in ("pad", "pocket", "revolve") and bool(c.get("geom"))

        if any(isinstance(c, dict) and _is_frontend_cmd(c) for c in sub_cmds):
            di.warn(
                f"{cid} ({ctype}) uses frontend-only parametric commands; "
                "component_graph supports only server-session components. Skipped."
            )
            continue

        # Record the current result step for this component (1-based global step).
        # Multi-command proxy compilers, shells, and booleans should bind to the
        # final usable shape, not the first temporary construction step.
        comp_first_step[cid] = step_counter + len(sub_cmds)
        all_cmds.extend(sub_cmds)
        step_counter += len(sub_cmds)

    if not all_cmds:
        di.error("component_graph: no components compiled successfully")
        return []

    # ── Apply relations ──────────────────────────────────────────────────────
    for rel in (relations or []):
        if not isinstance(rel, dict):
            continue
        rtype = str(rel.get("type", "") or "").lower().replace("-", "_").replace(" ", "_")
        if rtype.startswith("boolean_"):
            rtype = rtype.removeprefix("boolean_")

        if rtype in ("union", "subtract", "intersect"):
            a_id = rel.get("a") or rel.get("base")
            b_id = rel.get("b") or rel.get("tool") or rel.get("filler")
            a_step = _resolve_component_step(a_id)
            b_step = _resolve_component_step(b_id)
            if a_step is None or b_step is None:
                di.warn(f"relation {rtype}: unknown component id '{a_id}' or '{b_id}' — skipped")
                continue
            bool_type = {"union": "bool.union",
                         "subtract": "bool.subtract",
                         "intersect": "bool.intersect"}[rtype]
            all_cmds.append({
                "type": bool_type,
                "params": {"shape_a_id": f"${a_step}", "shape_b_id": f"${b_step}"}
            })
            # Track the result step as the combined shape's new first step
            step_counter += 1
            comp_first_step[_component_key(a_id)] = step_counter

        elif rtype == "lattice_fill":
            # Full hollow + lattice 5-step pipeline:
            # container → shell → lattice → intersect → union
            container = rel.get("container")
            filler    = rel.get("filler")
            wall      = float(rel.get("wall_thickness_mm", 3.0))
            c_step = _resolve_component_step(container)
            f_step = _resolve_component_step(filler)
            if c_step is None or f_step is None:
                di.warn(f"lattice_fill: unknown ids '{container}' / '{filler}' — skipped")
                continue
            all_cmds.extend([
                {"type": "mesh.shell",    "params": {"source_id": f"${c_step}", "thickness_mm": wall}},
                {"type": "bool.intersect","params": {"shape_a_id": f"${f_step}",
                                                      "shape_b_id": f"${c_step}"}},
                {"type": "bool.union",    "params": {
                    "shape_a_id": f"${step_counter + 1}",
                    "shape_b_id": f"${step_counter + 2}"
                }},
            ])
            step_counter += 3
        else:
            di.warn(f"relation type '{rtype}' not recognised — skipped")

    return all_cmds


def _compile_gear_pair(di: DesignIntent) -> list[dict]:
    """
    External spur gear pair: two meshing gears with auto-computed centre distance
    and tooth phase alignment.

    Gear 1 (drive) sits at the origin.
    Gear 2 (driven) is offset along +X by C = module × (z1 + z2) / 2.
    Phase offset = 180° + 180°/z2 so a tooth SPACE on gear 2 faces gear 1's tooth
    exactly at the mesh line.

    Both gears share: module_mm, thickness_mm, bore_diameter_mm, pressure_angle_deg
    """
    mod  = di.getf("module_mm",           2.0)
    gw   = di.getf("thickness_mm",       10.0)
    bore = di.getf("bore_diameter_mm",    8.0)
    pa   = di.getf("pressure_angle_deg", 20.0)

    # Rule engine has already clamped and stored these in derived
    z1   = di.geti("teeth_drive",   20)
    z2   = di.geti("teeth_driven",  40)
    C    = di.getf("centre_distance_mm", mod * (z1 + z2) / 2.0)
    ph2  = di.getf("driven_phase_deg",   180.0 + 180.0 / max(z2, 6))

    # Step offsets — allow user to stack gears at different Z heights (default: same level)
    z_drive  = di.getf("z_offset_drive_mm",  0.0)
    z_driven = di.getf("z_offset_driven_mm", 0.0)

    return [
        # ── Gear 1 (drive) — at origin ────────────────────────────────────────
        {
            "type":   "ai.part.gear",
            "params": {
                "teeth":               z1,
                "module_mm":           mod,
                "width_mm":            gw,
                "bore_diameter_mm":    bore,
                "pressure_angle_deg":  pa,
                "offset_x_mm":         0.0,
                "offset_y_mm":         0.0,
                "offset_z_mm":         z_drive,
                "phase_offset_deg":    0.0,
            }
        },
        # ── Gear 2 (driven) — offset along +X by centre distance ───────────
        {
            "type":   "ai.part.gear",
            "params": {
                "teeth":               z2,
                "module_mm":           mod,
                "width_mm":            gw,
                "bore_diameter_mm":    bore,
                "pressure_angle_deg":  pa,
                "offset_x_mm":         round(C, 3),
                "offset_y_mm":         0.0,
                "offset_z_mm":         z_driven,
                "phase_offset_deg":    round(ph2, 4),
            }
        },
    ]


# ── External CAD Import ──────────────────────────────────────────────────────

def _compile_external_cad_import(di: DesignIntent) -> list[dict]:
    """
    External CAD import proxy for the current runtime.

    The full import/reconstruct/auto-fit chain is a future execution surface.
    Until a real local CAD asset is present, emit a lightweight airplane-like
    executable proxy so downstream lattice and boolean operations can run.
    """
    model_id = di.gets("model_id", di.gets("id", "external_model"))
    target_width_mm = di.getf("target_width_mm", di.getf("wingspan_mm", 0.0))
    target_length_mm = di.getf("target_length_mm", di.getf("length_mm", 0.0))

    span = target_width_mm if target_width_mm > 0 else 120.0
    length = target_length_mm if target_length_mm > 0 else 140.0
    radius = max(5.0, min(span, length) * 0.07)
    wing_chord = max(16.0, length * 0.24)
    wing_thickness = max(2.0, radius * 0.36)
    tail_span = max(24.0, span * 0.35)
    tail_chord = max(10.0, wing_chord * 0.45)
    tail_z = -length * 0.38
    wall = max(1.5, di.getf("wall_thickness_mm", 2.0))
    label = di.label or "External CAD proxy"

    return [
        {
            "type": "shape.cylinder",
            "params": {
                "label": f"{label} fuselage proxy",
                "radius_mm": round(radius, 3),
                "length_mm": round(length, 3),
                "center": {"x": 0, "y": 0, "z": 0},
                "source_model_id": model_id,
            },
        },
        {
            "type": "mesh.shell",
            "params": {
                "source_id": "$1",
                "thickness_mm": round(wall, 3),
                "label": f"{label} shell",
            },
        },
        {
            "type": "shape.box",
            "params": {
                "label": f"{label} main wing proxy",
                "length_mm": round(wing_chord, 3),
                "width_mm": round(span, 3),
                "depth_mm": round(wing_thickness, 3),
                "center": {"x": 0, "y": 0, "z": 0},
            },
        },
        {
            "type": "shape.box",
            "params": {
                "label": f"{label} tailplane proxy",
                "length_mm": round(tail_chord, 3),
                "width_mm": round(tail_span, 3),
                "depth_mm": round(max(1.5, wing_thickness * 0.7), 3),
                "center": {"x": 0, "y": 0, "z": round(tail_z, 3)},
            },
        },
        {
            "type": "bool.union",
            "params": {
                "shape_a_id": "$2",
                "shape_b_id": "$3",
                "label": f"{label} winged shell",
            },
        },
        {
            "type": "bool.union",
            "params": {
                "shape_a_id": "$5",
                "shape_b_id": "$4",
                "label": f"{label} executable proxy",
                "source_model_id": model_id,
            },
        },
    ]


# ═══════════════════════════════════════════════════════════════════════════════
#  COMPILER REGISTRY
# ═══════════════════════════════════════════════════════════════════════════════

_COMPILERS: dict[str, Callable[[DesignIntent], list[dict]]] = {
    # Hollow + lattice
    "hollow_sphere_with_lattice":   _compile_hollow_sphere_with_lattice,
    "hollow_sphere":                _compile_hollow_sphere_with_lattice,
    "hollow_box_with_lattice":      _compile_hollow_box_with_lattice,
    "hollow_box":                   _compile_hollow_box_with_lattice,
    "hollow_cylinder_with_lattice": _compile_hollow_cylinder_with_lattice,
    "hollow_cylinder":              _compile_hollow_cylinder_with_lattice,
    # Standalone lattice
    "lattice_sphere":               _compile_lattice_sphere,
    "lattice_ball":                 _compile_lattice_sphere,
    "lattice_gyroid":               _compile_lattice_sphere,
    "gyroid_lattice":               _compile_lattice_sphere,
    "lattice_voronoi":              _compile_lattice_sphere,
    "voronoi_lattice":              _compile_lattice_sphere,
    "lattice_box":                  _compile_lattice_box,
    "lattice_cube":                 _compile_lattice_box,
    # Mechanical
    "bracket":                      _compile_bracket,
    "mounting_bracket":             _compile_bracket,
    "pipe_flange":                  _compile_pipe_flange,
    "flange":                       _compile_pipe_flange,
    "pressure_vessel":              _compile_pressure_vessel,
    "vessel":                       _compile_pressure_vessel,
    # Fasteners
    "bolt":                         _compile_bolt,
    "nut":                          _compile_nut,
    "eng_bolt":                     _compile_bolt,
    "eng_nut":                      _compile_nut,
    # Bio / aero
    "bio_bone":                     _compile_bio_bone,
    "bone":                         _compile_bio_bone,
    "c_foil":                       _compile_c_foil,
    "hydrofoil":                    _compile_hydrofoil,
    "t_foil":                       _compile_hydrofoil,
    "propeller":                    _compile_propeller,
    # Primitives
    "sphere":                       _compile_sphere,
    "box":                          _compile_box,
    "cube":                         _compile_box,
    "cylinder":                     _compile_cylinder,
    "pipe":                         _compile_pipe,
    "ring":                         _compile_ring,
    "torus":                        _compile_ring,
    # Mathematical / procedural
    "polyhedron":                   _compile_polyhedron,
    "tpms_surface":                 _compile_tpms_surface,
    "tpms":                         _compile_tpms_surface,
    # Geodesic sphere
    "geodesic_sphere":              _compile_geodesic_sphere,
    "geodesic":                     _compile_geodesic_sphere,
    # Advanced lattice generators
    "advanced_lattice":             _compile_advanced_lattice,
    "octet_lattice":                _compile_advanced_lattice,
    "grid_lattice":                 _compile_advanced_lattice,
    "tetrahedral_lattice":          _compile_advanced_lattice,
    "bcc_lattice":                  _compile_advanced_lattice,
    "fcc_lattice":                  _compile_advanced_lattice,
    "diamond_lattice":              _compile_advanced_lattice,
    # Lattice fill
    "lattice_fill":                 _compile_lattice_fill,
    "volume_lattice":               _compile_lattice_fill,
    # SDF operations
    "sdf_smooth_union":             _compile_sdf_smooth_union,
    "smooth_union":                 _compile_sdf_smooth_union,
    "sdf_smooth_subtract":          _compile_sdf_smooth_subtract,
    "smooth_subtract":              _compile_sdf_smooth_subtract,
    # Fractals
    "fractal":                      _compile_fractal,
    "menger_sponge":                _compile_fractal,
    "sierpinski":                   _compile_fractal,
    "mandelbulb":                   _compile_mandelbulb,
    # Procedural / organic
    "noise_sphere":                 _compile_noise_sphere,
    "organic_sphere":               _compile_noise_sphere,
    "noise_field":                  _compile_noise_field,
    "voronoi_sphere":               _compile_voronoi_sphere,
    "lsystem_branch":               _compile_lsystem_branch,
    "lsystem_scaffold":             _compile_lsystem_branch,
    "crystal_growth":               _compile_crystal_growth,
    "crystal_lattice":              _compile_crystal_growth,
    "supershape":                   _compile_supershape,
    "gielis_supershape":            _compile_supershape,
    "field_driven_shell":           _compile_field_driven_shell,
    "field_driven_lattice":         _compile_field_driven_lattice,
    "stress_optimized":             _compile_stress_optimized,
    "thermal_optimized":            _compile_thermal_optimized,
    # Geometry conversion
    "mesh_to_voxel":                _compile_convert_mesh_to_voxel,
    "voxelize":                     _compile_convert_mesh_to_voxel,
    "extract_shell":                _compile_convert_extract_shell,
    "shell_surface":                _compile_convert_extract_shell,
    "thicken_surface":              _compile_convert_thicken,
    "thicken":                      _compile_convert_thicken,
    # Expanded TPMS
    "neovius":                      _compile_expanded_tpms,
    "iwp":                          _compile_expanded_tpms,
    "lidinoid":                     _compile_expanded_tpms,
    "fischer_koch":                 _compile_expanded_tpms,
    "expanded_tpms":                _compile_expanded_tpms,
    # 3D Voronoi
    "voronoi_box":                  _compile_voronoi_box,
    "3d_voronoi":                   _compile_voronoi_box,
    "voronoi_fill":                 _compile_voronoi_fill,
    "voronoi_infill":               _compile_voronoi_fill,
    # SDF Deformations
    "twist":                        _compile_sdf_twist,
    "sdf_twist":                    _compile_sdf_twist,
    "bend":                         _compile_sdf_bend,
    "sdf_bend":                     _compile_sdf_bend,
    "taper":                        _compile_sdf_taper,
    "sdf_taper":                    _compile_sdf_taper,
    "morph":                        _compile_sdf_morph,
    "sdf_morph":                    _compile_sdf_morph,
    "blend_shapes":                 _compile_sdf_morph,
    # Subdivision
    "subdivide":                    _compile_subdivide,
    "subdivision":                  _compile_subdivide,
    "subdivision_surface":          _compile_subdivide,
    "smooth_mesh":                  _compile_subdivide,
    # Parametric surfaces
    "parametric_surface":           _compile_parametric_surface,
    "torus_knot":                   _compile_parametric_surface,
    "klein_bottle":                 _compile_parametric_surface,
    "enneper":                      _compile_parametric_surface,
    "boy_surface":                  _compile_parametric_surface,
    "trefoil_knot":                 _compile_parametric_surface,
    # Gyroid field
    "gyroid_field":                 _compile_gyroid_field,
    "gyroid_threshold":             _compile_gyroid_field,
    # New mechanical
    "gear":                         _compile_gear,
    "spur_gear":                    _compile_gear,
    "helical_gear":                 _compile_gear,
    "heat_sink":                    _compile_heat_sink,
    "heatsink":                     _compile_heat_sink,
    "impeller":                     _compile_impeller,
    "centrifugal_impeller":         _compile_impeller,
    "radial_impeller":              _compile_impeller,
    "snap_fit":                     _compile_snap_fit,
    "cantilever_clip":              _compile_snap_fit,
    "snap_hook":                    _compile_snap_fit,
    "living_hinge":                 _compile_living_hinge,
    "flex_hinge":                   _compile_living_hinge,
    "hinge_panel":                  _compile_living_hinge,
    # Gear assemblies
    "gear_pair":                    _compile_gear_pair,
    "external_gear_pair":           _compile_gear_pair,
    "spur_gear_pair":               _compile_gear_pair,
    # Component graph — open-ended composition
    "component_graph":              _compile_component_graph,
    "assembly":                     _compile_component_graph,
    "composite":                    _compile_component_graph,
    "hybrid_assembly":              _compile_component_graph,
    "design":                       _compile_component_graph,
    # Sweep / Loft generators
    "swept_solid":                  _compile_swept_solid,
    "swept_profile":                _compile_swept_solid,
    "swept_shape":                  _compile_swept_solid,
    "lofted_solid":                 _compile_lofted_solid,
    "loft":                         _compile_lofted_solid,
    "lofted_shape":                 _compile_lofted_solid,
    "pipe_sweep":                   _compile_pipe_sweep,
    "swept_pipe":                   _compile_pipe_sweep,
    "bent_pipe":                    _compile_pipe_sweep,
    "tapered_extrude":              _compile_tapered_extrude,
    "draft_extrude":                _compile_tapered_extrude,
    "taper":                        _compile_tapered_extrude,
    "helical_sweep":                _compile_helical_sweep,
    "coil":                         _compile_helical_sweep,
    "spring":                       _compile_helical_sweep,
    "thread_sweep":                 _compile_helical_sweep,
    
    # External CAD Import
    "external_cad_import":          _compile_external_cad_import,
    "cad_import":                   _compile_external_cad_import,
    "import_model":                 _compile_external_cad_import,
    "ai.import.external":           _compile_external_cad_import,
}


# ═══════════════════════════════════════════════════════════════════════════════
#  PUBLIC API
# ═══════════════════════════════════════════════════════════════════════════════

def register_plugin_compiler(
    cls_name: str,
    compiler: Callable[[DesignIntent], list[dict]],
    *,
    aliases: list[str] | tuple[str, ...] | None = None,
    description: str = "",
) -> None:
    """Register an additional DIIR compiler from a Phase 5 plugin."""
    normalized = str(cls_name or "").strip()
    if not normalized:
        raise ValueError("Plugin compiler registration requires a non-empty class name.")

    keys = [normalized]
    for alias in aliases or ():
        alias_name = str(alias or "").strip()
        if alias_name:
            keys.append(alias_name)

    for key in keys:
        _COMPILERS[key] = compiler
        if description:
            _PLUGIN_DIIR_CATALOGUE_LINES[key] = description


def plugin_catalogue_lines() -> list[str]:
    """Return compact catalogue lines for plugin-contributed DIIR classes."""
    return [_PLUGIN_DIIR_CATALOGUE_LINES[key] for key in sorted(_PLUGIN_DIIR_CATALOGUE_LINES)]


def parse_diir(raw: dict) -> DesignIntent | None:
    """
    Parse a raw dict (from AI JSON output) into a DesignIntent.
    Returns None if `raw` is not a valid DIIR envelope.

    Accepts:
        {"diir": {"class": "...", "label": "...", "p": {...}, ...}}
    """
    if not isinstance(raw, dict) or "diir" not in raw:
        return None
    d = raw["diir"]
    if not isinstance(d, dict):
        return None

    # Normalise class name
    cls = d.get("class", d.get("cls", "")).strip().lower()
    cls = cls.replace(" ", "_").replace("-", "_")
    if not cls:
        return None

    # Normalise params — accept "p", "params", or "parameters"
    params = d.get("p", d.get("params", d.get("parameters", {})))
    if not isinstance(params, dict):
        params = {}

    # Resolve geometry_type (plan-level label) → internal geometry mode
    # Accept both `geometry_type` and `geometry_system` for compatibility.
    raw_g = d.get("geometry_type", d.get("geometry_system", "")).strip().lower()
    geometry_system = raw_g if raw_g else ""
    gtype = _GEOM_SYSTEM_TO_MODE.get(raw_g, "")
    if gtype not in (GEOM_PARAMETRIC, GEOM_VOXEL, GEOM_HYBRID):
        gtype = detect_geometry_type(cls)
        if not geometry_system:
            geometry_system = gtype

    # Optional metadata fields (do not affect compilation unless a compiler uses them)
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

    di = DesignIntent(
        cls           = cls,
        label         = d.get("label", cls),
        p             = params,
        mfg           = d.get("mfg", d.get("manufacturing", "3d_print")),
        material      = d.get("material", ""),
        quality       = d.get("quality", "standard"),
        geometry_type = gtype,
        geometry_system = geometry_system,
        intent        = intent,
        construction_strategy = strategy,
        relationships = rels,
        feature_sequence = feats,
    )
    _apply_rules(di)
    return di


def compile_diir(raw: dict) -> tuple[list[dict], list[str], list[str], str]:
    """
    Full DIIR compilation pipeline:
        parse → validate → apply rules → compile → CAD commands

    Returns
    -------
    (commands, warnings, errors, geometry_type)
        commands      = []   if errors is non-empty (compilation failed)
        warnings      = []   if no rule adjustments were made
        geometry_type = "parametric" | "voxel" | "hybrid"
    """
    di = parse_diir(raw)
    if di is None:
        return [], [], ["Input is not a valid DIIR envelope — must have {\"diir\": {...}}"], GEOM_VOXEL

    # Apply engineering rules (mutates di.derived, di.warnings, di.errors)
    _apply_rules(di)
    gtype = di.geometry_type or detect_geometry_type(di.cls)

    if not di.ok:
        return [], di.warnings, di.errors, gtype

    # Look up exact compiler
    compiler = _COMPILERS.get(di.cls)

    # Fuzzy fallback: longest prefix match
    if compiler is None:
        best_match = None
        best_len   = 0
        for key in _COMPILERS:
            if di.cls.startswith(key) or key.startswith(di.cls.split("_")[0]):
                if len(key) > best_len:
                    best_match = key
                    best_len   = len(key)
        if best_match:
            compiler = _COMPILERS[best_match]
            di.warn(f"DIIR class '{di.cls}' matched compiler '{best_match}'")

    if compiler is None:
        avail = ", ".join(sorted(_COMPILERS.keys()))
        return [], di.warnings, [
            f"No compiler for DIIR class '{di.cls}'. "
            f"Available: {avail}"
        ], gtype

    # Compile
    try:
        cmds = compiler(di)
    except Exception as exc:
        return [], di.warnings, [f"Compiler '{di.cls}' raised: {exc}"], gtype

    if not cmds:
        return [], di.warnings, [f"Compiler '{di.cls}' produced no commands"], gtype

    return cmds, di.warnings, [], gtype


def _merged_params(di: DesignIntent) -> dict:
    merged = dict(di.p or {})
    # derived overrides raw
    merged.update(di.derived or {})
    return merged


def _feature_sequence_from_cmds(cmds: list[dict]) -> list[dict]:
    seq: list[dict] = []
    for c in cmds:
        if not isinstance(c, dict):
            continue
        t = c.get("type", "")
        if t == "sketch_command":
            geom = c.get("geom", [])
            seq.append({
                "type": "sketch_command",
                "op": c.get("op", ""),
                "plane": c.get("plane", "XY"),
                "depth_mm": c.get("depth_mm", None),
                "angle_deg": c.get("angle_deg", None),
                "geom_count": len(geom) if isinstance(geom, list) else 0,
            })
            continue

        p = c.get("params", {})
        slim: dict = {}
        if isinstance(p, dict):
            for k, v in p.items():
                if isinstance(v, (int, float, str, bool)) or v is None:
                    slim[k] = v
                elif isinstance(v, list) and len(v) <= 8 and all(isinstance(x, (int, float, str, bool)) for x in v):
                    slim[k] = v
                else:
                    slim[k] = f"<{type(v).__name__}>"
        seq.append({"type": t, "params": slim})
    return seq


def _command_dependencies(params: dict[str, Any]) -> list[int]:
    deps: set[int] = set()

    def visit(value: Any) -> None:
        if isinstance(value, str) and value.startswith("$") and value[1:].isdigit():
            deps.add(int(value[1:]))
            return
        if isinstance(value, dict):
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(params)
    return sorted(deps)


def _is_frontend_cmd(cmd: dict[str, Any]) -> bool:
    ctype = str(cmd.get("type", "") or "")
    if ctype == "sketch_command":
        return True
    if ctype == "geometry_update":
        return True
    if any(ctype.startswith(prefix) for prefix in _FRONTEND_COMMAND_PREFIXES if prefix.endswith(".")):
        return True
    if ctype in _FRONTEND_COMMAND_PREFIXES:
        return True
    return bool(cmd.get("op") in ("pad", "pocket", "revolve") and cmd.get("geom"))


def _execution_profile_for_commands(cmds: list[dict]) -> dict[str, Any]:
    server_only = True
    frontend_only = True
    command_types: list[str] = []
    unsupported: list[str] = []

    for cmd in cmds:
        if not isinstance(cmd, dict):
            continue
        ctype = str(cmd.get("type", "") or "")
        command_types.append(ctype)
        is_frontend = _is_frontend_cmd(cmd)
        is_server = ctype in _SERVER_COMMAND_TYPES
        if not is_server:
            server_only = False
        if not is_frontend:
            frontend_only = False
        if not is_server and not is_frontend:
            unsupported.append(ctype or "<anonymous>")

    if not command_types:
        mode = "empty"
    elif unsupported:
        mode = "unsupported"
    elif server_only:
        mode = "server"
    elif frontend_only:
        mode = "frontend"
    else:
        mode = "mixed"

    return {
        "mode": mode,
        "command_types": command_types,
        "server_supported_types": sorted({t for t in command_types if t in _SERVER_COMMAND_TYPES}),
        "frontend_supported_types": sorted({t for t in command_types if any(t.startswith(prefix.rstrip(".")) for prefix in _FRONTEND_COMMAND_PREFIXES) or t == "sketch_command"}),
        "unsupported_types": sorted(set(unsupported)),
        "server_sequence_safe": mode == "server",
        "frontend_sequence_safe": mode == "frontend",
    }


def _operation_role(command_type: str) -> str:
    if command_type.startswith("shape."):
        return "primitive"
    if command_type.startswith("bool."):
        return "boolean"
    if command_type.startswith("mesh."):
        return "modifier"
    if command_type.startswith("ai.lattice."):
        return "lattice"
    if command_type.startswith("field.driven."):
        return "field"
    if command_type.startswith("export."):
        return "export"
    if command_type.startswith("measure.") or command_type.startswith("inspect."):
        return "analysis"
    if command_type == "sketch_command" or command_type.startswith("cad.") or command_type.startswith("pd."):
        return "parametric"
    return "custom"


def _topology_effect(command_type: str) -> str:
    if command_type.startswith("shape."):
        return "creates new topology seed"
    if command_type == "bool.union":
        return "merges disjoint or overlapping bodies"
    if command_type == "bool.subtract":
        return "removes material from base topology"
    if command_type == "bool.intersect":
        return "clips topology to shared volume"
    if command_type.startswith("mesh.shell"):
        return "converts solid mass into shell topology"
    if command_type.startswith("mesh."):
        return "locally modifies boundary topology"
    if command_type.startswith("ai.lattice."):
        return "creates periodic internal topology"
    if command_type.startswith("field.driven.shell"):
        return "reinforces topology according to scalar-field intensity"
    if command_type.startswith("field.driven.lattice"):
        return "embeds adaptive lattice topology from scalar-field intensity"
    if command_type.startswith("export."):
        return "serializes resolved topology"
    if command_type.startswith("measure."):
        return "samples topology state"
    return "custom topology transform"


def _constraint_catalogue(di: DesignIntent, params: dict[str, Any], execution_profile: dict[str, Any]) -> list[dict[str, Any]]:
    constraints: list[dict[str, Any]] = []

    if params.get("wall_thickness_mm"):
        constraints.append({
            "kind": "min_wall",
            "severity": "high",
            "source": "manufacturing",
            "description": f"Maintain wall thickness >= {params['wall_thickness_mm']} mm.",
            "metric": {"wall_thickness_mm": params["wall_thickness_mm"]},
        })

    if params.get("beam_radius_mm"):
        constraints.append({
            "kind": "beam_floor",
            "severity": "medium",
            "source": "voxelization",
            "description": f"Maintain beam radius >= {params['beam_radius_mm']} mm for voxel fidelity.",
            "metric": {"beam_radius_mm": params["beam_radius_mm"]},
        })

    inner_radius = params.get("inner_radius_mm")
    outer_radius = params.get("outer_radius_mm")
    if isinstance(inner_radius, (int, float)) and isinstance(outer_radius, (int, float)):
        constraints.append({
            "kind": "concentric_clearance",
            "severity": "high",
            "source": "topology",
            "description": "Inner radius must remain smaller than outer radius.",
            "metric": {"inner_radius_mm": inner_radius, "outer_radius_mm": outer_radius},
        })

    for rel in di.relationships or []:
        if not isinstance(rel, dict):
            continue
        constraints.append({
            "kind": str(rel.get("type", "relationship")),
            "severity": "medium",
            "source": "relationships",
            "description": f"Preserve relationship '{rel.get('type', 'unknown')}' between referenced components.",
            "metric": dict(rel),
        })

    if params.get("support_required"):
        constraints.append({
            "kind": "support_strategy",
            "severity": "medium",
            "source": "manufacturing",
            "description": "Overhangs exceed the self-support limit; plan support or reorientation.",
            "metric": {"support_required": True},
        })

    if params.get("field_path") or params.get("scalar_field_path"):
        constraints.append({
            "kind": "scalar_field_dependency",
            "severity": "high",
            "source": "simulation",
            "description": "Field-driven operation depends on an imported scalar field generated by simulation.",
            "metric": {"field_path": params.get("field_path", params.get("scalar_field_path"))},
        })

    if di.cls.startswith("gear_pair"):
        constraints.append({
            "kind": "gear_mesh",
            "severity": "high",
            "source": "mechanism",
            "description": "Preserve center distance and phase alignment for meshing gears.",
            "metric": {
                "centre_distance_mm": params.get("centre_distance_mm"),
                "gear_ratio": params.get("gear_ratio"),
            },
        })

    if execution_profile.get("unsupported_types"):
        constraints.append({
            "kind": "execution_surface",
            "severity": "high",
            "source": "runtime",
            "description": "Some generated commands do not map to the active execution surfaces.",
            "metric": {"unsupported_types": execution_profile["unsupported_types"]},
        })

    return constraints


def build_gsl_plan(di: DesignIntent, cmds: list[dict]) -> dict[str, Any]:
    params = _merged_params(di)
    execution_profile = _execution_profile_for_commands(cmds)
    operations: list[dict[str, Any]] = []
    dependency_edges: list[dict[str, int]] = []

    for index, cmd in enumerate(cmds, start=1):
        if not isinstance(cmd, dict):
            continue
        command_type = str(cmd.get("type", "") or "sketch_command")
        params_block = cmd.get("params", {})
        if not isinstance(params_block, dict):
            params_block = {}
        deps = _command_dependencies(params_block)
        operations.append({
            "step": index,
            "command_type": command_type,
            "role": _operation_role(command_type),
            "dependencies": deps,
            "topology_effect": _topology_effect(command_type),
            "params": {
                key: value
                for key, value in params_block.items()
                if isinstance(value, (int, float, str, bool)) or value is None
            },
        })
        dependency_edges.extend({"from_step": dep, "to_step": index} for dep in deps)

    counts = {
        "primitive_count": sum(1 for op in operations if op["role"] == "primitive"),
        "boolean_count": sum(1 for op in operations if op["role"] == "boolean"),
        "modifier_count": sum(1 for op in operations if op["role"] == "modifier"),
        "lattice_count": sum(1 for op in operations if op["role"] == "lattice"),
        "analysis_count": sum(1 for op in operations if op["role"] == "analysis"),
    }
    constraints = _constraint_catalogue(di, params, execution_profile)

    autonomous_plan: list[dict[str, Any]] = [
        {"step": 1, "phase": "intent", "description": f"Normalize intent '{di.cls}' into GSL operations."},
        {"step": 2, "phase": "constraints", "description": "Apply engineering, manufacturing, and spatial constraints."},
    ]
    next_step = len(autonomous_plan) + 1
    for operation in operations:
        autonomous_plan.append({
            "step": next_step,
            "phase": "prepare",
            "description": f"Prepare inputs for step {operation['step']} ({operation['command_type']}).",
            "gsl_step": operation["step"],
        })
        next_step += 1
        autonomous_plan.append({
            "step": next_step,
            "phase": "execute",
            "description": f"Execute {operation['command_type']} and update topology state.",
            "gsl_step": operation["step"],
        })
        next_step += 1
        autonomous_plan.append({
            "step": next_step,
            "phase": "verify",
            "description": f"Verify dependencies and manufacturability after step {operation['step']}.",
            "gsl_step": operation["step"],
        })
        next_step += 1
        if operation["role"] in ("boolean", "modifier", "lattice"):
            autonomous_plan.append({
                "step": next_step,
                "phase": "refine",
                "description": f"Refine local topology around {operation['command_type']}.",
                "gsl_step": operation["step"],
            })
            next_step += 1

    autonomous_plan.append({
        "step": next_step,
        "phase": "report",
        "description": "Package command preview, constraints, and execution profile for downstream agents.",
    })

    return {
        "logical_translation": [op["command_type"] for op in operations],
        "operation_sequence": operations,
        "dependency_edges": dependency_edges,
        "abstract_model": {
            "intent_class": di.cls,
            "geometry_type": di.geometry_type or detect_geometry_type(di.cls),
            "geometry_system": di.geometry_system or di.geometry_type or detect_geometry_type(di.cls),
            **counts,
        },
        "constraints": constraints,
        "execution_profile": execution_profile,
        "autonomous_build_plan": autonomous_plan,
        "expandable_step_budget": max(50, len(operations) * 5 + len(constraints) + 6),
    }


def compile_diir_ex(raw: dict) -> tuple[list[dict], list[str], list[str], str, dict]:
    """
    Extended DIIR compilation pipeline:
      parse -> rules -> compile -> CAD commands

    Returns (commands, warnings, errors, geometry_type, meta)
      meta contains:
        intent_class, label, intent, construction_strategy,
        geometry_system, geometry_type (internal mode),
        parameters(raw+derived), derived_parameters,
        warnings, relationships, feature_sequence, command_preview
    """
    di = parse_diir(raw)
    if di is None:
        err = ["Input is not a valid DIIR envelope - must have {\"diir\": {...}}"]
        meta = {
            "ok": False,
            "intent_class": "",
            "label": "",
            "parameters": {},
            "raw_parameters": {},
            "derived_parameters": {},
            "warnings": [],
            "errors": err,
            "relationships": [],
            "feature_sequence": [],
            "geometry_type": GEOM_VOXEL,
            "gsl_plan": {},
            "manufacturing_profile": {},
            "material_profile": {},
        }
        return [], [], err, GEOM_VOXEL, meta

    _apply_rules(di)
    gtype = di.geometry_type or detect_geometry_type(di.cls)
    merged = _merged_params(di)

    rels = di.relationships if isinstance(di.relationships, list) else []
    if not rels:
        # For component_graph, treat boolean relations as relationships metadata
        rs = merged.get("relations", merged.get("relationships", []))
        if isinstance(rs, list):
            rels = rs

    meta = {
        "ok": di.ok,
        "intent_class": di.cls,
        "label": di.label,
        "intent": dict(di.intent or {}),
        "construction_strategy": list(di.construction_strategy or []),
        "parameters": merged,
        "raw_parameters": dict(di.p or {}),
        "derived_parameters": dict(di.derived or {}),
        "warnings": list(di.warnings or []),
        "errors": list(di.errors or []),
        "relationships": rels,
        "feature_sequence": list(di.feature_sequence or []),
        "command_preview": [],
        "geometry_system": (di.geometry_system or "").strip().lower() or gtype,
        "geometry_type": gtype,
        "manufacturing_profile": _process_profile(di),
        "material_profile": _material_profile(di),
        "gsl_plan": {},
    }

    if not di.ok:
        return [], di.warnings, di.errors, gtype, meta

    # Look up exact compiler
    compiler = _COMPILERS.get(di.cls)

    # Fuzzy fallback: longest prefix match
    if compiler is None:
        best_match = None
        best_len = 0
        for key in _COMPILERS:
            if di.cls.startswith(key) or key.startswith(di.cls.split("_")[0]):
                if len(key) > best_len:
                    best_match = key
                    best_len = len(key)
        if best_match:
            compiler = _COMPILERS[best_match]
            di.warn(f"DIIR class '{di.cls}' matched compiler '{best_match}'")
            meta["warnings"] = list(di.warnings or [])

    if compiler is None:
        avail = ", ".join(sorted(_COMPILERS.keys()))
        err = [f"No compiler for DIIR class '{di.cls}'. Available: {avail}"]
        meta["ok"] = False
        meta["errors"] = err
        return [], di.warnings, err, gtype, meta

    # Compile
    try:
        cmds = compiler(di)
    except Exception as exc:
        err = [f"Compiler '{di.cls}' raised: {exc}"]
        meta["ok"] = False
        meta["errors"] = err
        return [], di.warnings, err, gtype, meta

    if not cmds:
        err = [f"Compiler '{di.cls}' produced no commands"]
        meta["ok"] = False
        meta["errors"] = err
        return [], di.warnings, err, gtype, meta

    # If no explicit feature_sequence was supplied, infer a compact one from commands
    if not meta["feature_sequence"]:
        meta["feature_sequence"] = _feature_sequence_from_cmds(cmds)
    # Always provide a slim command preview for UI plan rendering.
    meta["command_preview"] = _feature_sequence_from_cmds(cmds)
    meta["gsl_plan"] = build_gsl_plan(di, cmds)
    meta["execution_profile"] = meta["gsl_plan"].get("execution_profile", {})

    unsupported = meta["execution_profile"].get("unsupported_types", [])
    if unsupported:
        message = (
            "Generated commands require execution surfaces not available in the current "
            f"Phase 2 runtime: {', '.join(unsupported)}"
        )
        if message not in di.warnings:
            di.warn(message)
        meta["warnings"] = list(di.warnings or [])

    return cmds, di.warnings, [], gtype, meta


def available_classes() -> list[str]:
    """Return all registered DIIR object class names."""
    return sorted(_COMPILERS.keys())


def diir_prompt_catalogue() -> str:
    """
    Return a compact string listing all DIIR classes and their key parameters.
    Used to inject into the AI system prompt.
    """
    lines = [
        # ── GEOMETRY TYPE / SYSTEM ANNOTATION ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────",
        # Add geometry_type to any DIIR (plan-level labels are mapped internally):",
        # {\"diir\":{\"class\":\"...\",\"geometry_type\":\"parametric|procedural|polyhedron|voxel_field|sdf|lattice_generator|hybrid\",\"p\":{...}}}",
        "# geometry_type is auto-detected from class name; override when the design intent is ambiguous.",
        "# Optional plan fields: intent:{...}, construction_strategy:[...], feature_sequence:[...].",
        "",
        # ── COMPONENT GRAPH ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────",
        "component_graph              geometry_type, components:[{id,type,params}], relations:[{type,a/b or container/filler, wall_thickness_mm}]",
        "  # relation types: union(a,b) | subtract(base,tool) | intersect(a,b) | lattice_fill(container,filler,wall_thickness_mm)",
        "  # Example hybrid: vessel + gyroid infill:",
        "  # {\"diir\":{\"class\":\"component_graph\",\"geometry_type\":\"hybrid\",\"label\":\"Pressure vessel with gyroid core\",",
        "  #   \"p\":{\"components\":[{\"id\":\"hull\",\"type\":\"pressure_vessel\",\"params\":{\"outer_radius_mm\":80}},",
        "  #                      {\"id\":\"fill\",\"type\":\"lattice_sphere\",\"params\":{\"outer_radius_mm\":77,\"infill\":\"gyroid\"}}],",
        "  #   \"relations\":[{\"type\":\"lattice_fill\",\"container\":\"hull\",\"filler\":\"fill\",\"wall_thickness_mm\":3}]}}}",
        "",
        "hollow_sphere_with_lattice   outer_radius_mm, wall_thickness_mm, infill(voronoi|gyroid|schwartz), beam_radius_mm, node_count",
        "hollow_box_with_lattice      length_mm, [width_mm, depth_mm], wall_thickness_mm, infill",
        "hollow_cylinder_with_lattice outer_radius_mm, length_mm, wall_thickness_mm, infill",
        "lattice_sphere               outer_radius_mm, infill, beam_radius_mm, node_count, cell_size_mm",
        "lattice_box                  size_mm, infill, beam_radius_mm, node_count, cell_size_mm",
        "polyhedron                   type(tetrahedron|cube|octahedron|dodecahedron|icosahedron|small_stellated_dodecahedron|great_dodecahedron|great_icosahedron|great_stellated), radius_mm(or scale), [x_mm,y_mm,z_mm], shell",
        "tpms_surface                 type(gyroid|schwarz_p|schwarz_d|diamond), cell_size_mm, thickness_mm, [bounding_radius_mm|box_size_mm]",
        "geodesic_sphere              radius_mm, frequency(1-6), [shell, shell_thickness_mm]",
        "advanced_lattice             lattice_type(grid|octet|tetrahedral|bcc|fcc|diamond), cell_size_mm, beam_radius_mm, [size_mm|size_x_mm,size_y_mm,size_z_mm]",
        "lattice_fill                 source(shape_id), lattice_type, cell_size_mm, beam_radius_mm, wall_thickness_mm",
        "sdf_smooth_union             a(shape_id), b(shape_id), smooth_radius_mm",
        "sdf_smooth_subtract          a(shape_id), b(shape_id), smooth_radius_mm",
        "fractal                      fractal_type(menger|sierpinski), size_mm, depth(1-3), [beam_radius_mm]",
        "mandelbulb                   power, iterations, scale_mm, shell_thickness_mm",
        "noise_sphere                 radius_mm, amplitude_mm, frequency, [u_segments, v_segments]",
        "noise_field                  noise_type(perlin|simplex|ridged), box_size_mm, amplitude_mm, frequency, octaves, threshold",
        "voronoi_sphere               radius_mm, cell_count(8-300), beam_radius_mm, [seed]",
        "lsystem_branch               axiom, rule_forward, iterations, segment_length_mm, branch_angle_deg, beam_radius_mm",
        "crystal_growth               seed_count, growth_steps, growth_bias_axis, branching_factor, beam_radius_mm",
        "supershape                   preset(round|hex|quad|tri), radius_mm, height_mm, symmetry_m, n1, n2, n3, twist_deg",
        "field_driven_shell           shape_id, field_path, min_thickness_mm, max_thickness_mm, threshold, influence_radius_mm",
        "field_driven_lattice         shape_id, field_path, min_beam_radius_mm, max_beam_radius_mm, cell_size_mm, threshold",
        "stress_optimized             shape_id, field_path, [min_thickness_mm,max_thickness_mm,threshold]",
        "thermal_optimized            shape_id, field_path, [min_beam_radius_mm,max_beam_radius_mm,cell_size_mm,threshold]",
        "mesh_to_voxel                source(shape_id), [smooth]",
        "extract_shell                source(shape_id), thickness_mm",
        "thicken_surface              source(shape_id), thickness_mm",
        "bracket                      width_mm, height_mm, thickness_mm, hole_diameter_mm, holes_x(int), holes_y(int), fillet_radius_mm, rib_height_mm",
        "pipe_flange                  outer_radius_mm, inner_radius_mm, length_mm, flange_radius_mm, bolt_count, bolt_diameter_mm, bolt_pcd_mm",
        "bolt                         diameter_mm, length_mm, head_type(hex|socket|flat)",
        "nut                          diameter_mm, thickness_mm",
        "pressure_vessel              outer_radius_mm, cylinder_length_mm, wall_thickness_mm, cap_type(hemisphere|flat)",
        "bio_bone                     length_mm, outer_radius_mm, cortical_mm",
        "c_foil                       span_mm, chord_mm, sweep_deg, attack_deg, lattice_infill",
        "hydrofoil                    main_span_mm, mast_length_mm, chord_mm, winglets",
        "propeller                    blades, diameter_mm, pitch_mm, hub_radius_mm",
        "gear                         teeth, module_mm, thickness_mm, bore_diameter_mm, pressure_angle_deg",
        "gear_pair                    teeth_drive, teeth_driven, module_mm, thickness_mm, bore_diameter_mm, pressure_angle_deg",
        "heat_sink                    base_width_mm, base_depth_mm, base_height_mm, fin_count, fin_height_mm, fin_thickness_mm",
        "impeller                     blade_count, outer_radius_mm, hub_radius_mm, height_mm, blade_angle_deg, blade_thickness_mm",
        "snap_fit                     beam_length_mm, beam_width_mm, beam_thickness_mm, hook_height_mm, hook_depth_mm, base_thickness_mm",
        "living_hinge                 panel_width_mm, panel_length_mm, panel_thickness_mm, hinge_thickness_mm(0.3-1.0), hinge_length_mm",
        "swept_solid                  profile_shape(circle|rect|ellipse), profile_radius_mm, profile_width_mm, profile_height_mm, path_type(line|arc|s_curve), path_length_mm, path_bend_radius_mm, path_bend_angle_deg, wall_thickness_mm",
        "lofted_solid                 section_count(2-6), section_shapes([circle|rect]), section_radii_mm([r1,r2,...]), section_heights_mm([z1,z2,...]), wall_thickness_mm, closed",
        "pipe_sweep                   outer_radius_mm, wall_thickness_mm, path_type(line|arc|s_curve|helix), path_length_mm, bend_radius_mm, bend_angle_deg, helix_radius_mm, turns",
        "tapered_extrude              base_width_mm, base_depth_mm, height_mm, draft_angle_deg, top_scale(0.05-1.0), profile_shape(rect|circle)",
        "helical_sweep                profile_shape(circle|rect), profile_radius_mm, helix_radius_mm, pitch_mm, height_mm, turns, taper_angle_deg",
        "external_cad_import          model_id, target_width_mm, target_length_mm, auto_scale_to_standards",
        "sphere / box / cylinder / pipe / ring   (primitives — prefer direct commands for these)",
    ]
    plugin_lines = plugin_catalogue_lines()
    if plugin_lines:
        lines.append("")
        lines.append("# Plugin-contributed DIIR classes")
        lines.extend(plugin_lines)
    return "\n  ".join(lines)


# ═══════════════════════════════════════════════════════════════════════════════
#  GEOMETRY HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _linspace(start: float, stop: float, n: int) -> list[float]:
    """n evenly-spaced values from start to stop inclusive."""
    if n <= 1:
        return [start]
    return [start + (stop - start) * i / (n - 1) for i in range(n)]


def _hemisphere_arc(r: float, cap_h: float, npts: int,
                    x_center: float, y_start: float,
                    clockwise: bool) -> list[dict]:
    """
    Generate a hemisphere arc as a polyline for revolve profiles.
    Returns list of {"x": ..., "y": ...} dicts.
    """
    pts = []
    angles = _linspace(0.0, math.pi / 2, npts)
    if not clockwise:
        angles = list(reversed(angles))
    for a in angles:
        x = x_center + r * math.sin(a)
        dy = cap_h * math.cos(a) if clockwise else cap_h * (1 - math.cos(a))
        y = y_start + dy
        pts.append({"x": round(x, 3), "y": round(y, 3)})
    return pts


def _make_line_path(length: float, steps: int = 8) -> list[list[float]]:
    """Straight path along +Z from 0 to length. Returns [[x,y,z], ...]"""
    return [[0.0, 0.0, round(length * i / (steps - 1), 3)] for i in range(steps)]


def _make_arc_path(length: float, bend_radius: float, bend_angle_deg: float,
                   steps: int = 16) -> list[list[float]]:
    """Circular arc path. Total arc length = length. Returns [[x,y,z], ...]"""
    angle_rad = math.radians(bend_angle_deg)
    pts = []
    for i in range(steps):
        t = i / (steps - 1)
        a = t * angle_rad
        # Arc in the XZ plane, bending away from +X
        x = round(bend_radius * (1.0 - math.cos(a)), 3)
        z = round(bend_radius * math.sin(a), 3)
        pts.append([x, 0.0, z])
    return pts


def _make_s_curve_path(length: float, amplitude: float = 0.0,
                       steps: int = 20) -> list[list[float]]:
    """S-curve (sine-wave) path along Z. amplitude defaults to length/6."""
    if amplitude <= 0:
        amplitude = length / 6.0
    pts = []
    for i in range(steps):
        t = i / (steps - 1)
        z = round(t * length, 3)
        x = round(amplitude * math.sin(2 * math.pi * t), 3)
        pts.append([x, 0.0, z])
    return pts


def _make_helix_path(helix_radius: float, pitch: float, height: float,
                     turns: float = 0.0, steps_per_turn: int = 20) -> list[list[float]]:
    """Helical path. turns overrides height if > 0."""
    if turns > 0:
        height = turns * pitch
    n_turns = height / pitch if pitch > 0 else 1.0
    steps = max(12, int(n_turns * steps_per_turn))
    pts = []
    for i in range(steps + 1):
        t = i / steps
        angle = t * n_turns * 2 * math.pi
        z = round(t * height, 3)
        x = round(helix_radius * math.cos(angle), 3)
        y = round(helix_radius * math.sin(angle), 3)
        pts.append([x, y, z])
    return pts


def _path_to_flat(pts: list[list[float]]) -> list[float]:
    """Flatten [[x,y,z],...] to [x,y,z,x,y,z,...] for geometry server."""
    out = []
    for p in pts:
        out.extend(p)
    return out


def _circle_profile(radius: float, segs: int = 16) -> list[float]:
    """2D circle profile as flat [x,y,x,y,...] array."""
    pts = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        pts.extend([round(radius * math.cos(a), 3),
                    round(radius * math.sin(a), 3)])
    return pts


def _rect_profile(width: float, height: float) -> list[float]:
    """2D rectangle profile as flat [x,y,...] array."""
    hw, hh = width / 2, height / 2
    return [-hw, -hh,  hw, -hh,  hw,  hh,  -hw,  hh]


def _gear_outline_pts(teeth: int, module: float,
                      pressure_angle_deg: float) -> list[dict]:
    """
    Simplified spur-gear outer profile as a closed polyline.
    Approximates involute flanks with 3 points per side (6 per tooth).
    Returns a list of {"x", "y"} dicts suitable for a sketch polyline.

    Geometry reference:
        pitch radius   r_p = module * teeth / 2
        addendum       r_a = r_p + module          (tip circle)
        dedendum       r_d = r_p - 1.25 * module   (root circle)
        base circle    r_b = r_p * cos(pressure_angle)
    """
    pa       = math.radians(pressure_angle_deg)
    r_p      = module * teeth / 2.0
    r_a      = r_p + module
    r_d      = max(module * 0.1, r_p - 1.25 * module)
    r_b      = r_p * math.cos(pa)

    pitch_a  = 2.0 * math.pi / teeth          # angle per tooth (full pitch)
    # Half-tooth width at pitch circle in angle
    hw_p     = math.pi / (2.0 * teeth)        # = pitch_a / 4  (standard 50% tooth)
    # Addendum half-width (narrower at tip)
    hw_a     = hw_p * (r_p / r_a) * 0.78      # empirical scale for clean tips
    # Dedendum half-width (wider at root)
    hw_d     = hw_p * (r_p / r_d) * 0.55 if r_d > 0 else hw_p

    pts: list[dict] = []
    for i in range(teeth):
        base = i * pitch_a

        # ── Right flank (tooth left side when viewed from outside) ─────────
        # Root → pitch → tip
        pts.append({"x": round(r_d * math.cos(base - hw_d), 3),
                    "y": round(r_d * math.sin(base - hw_d), 3)})
        pts.append({"x": round(r_p * math.cos(base - hw_p), 3),
                    "y": round(r_p * math.sin(base - hw_p), 3)})
        pts.append({"x": round(r_a * math.cos(base - hw_a), 3),
                    "y": round(r_a * math.sin(base - hw_a), 3)})

        # ── Left flank (tooth right side) ─────────────────────────────────
        # Tip → pitch → root
        pts.append({"x": round(r_a * math.cos(base + hw_a), 3),
                    "y": round(r_a * math.sin(base + hw_a), 3)})
        pts.append({"x": round(r_p * math.cos(base + hw_p), 3),
                    "y": round(r_p * math.sin(base + hw_p), 3)})
        pts.append({"x": round(r_d * math.cos(base + hw_d), 3),
                    "y": round(r_d * math.sin(base + hw_d), 3)})

    return pts
