from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any

from diir import compile_diir_ex
from geometry_client import GeometryGrpcClient
from knowledge_graph import load_knowledge_graph


@dataclass
class AuditFinding:
    severity: str
    category: str
    message: str
    metric: dict[str, Any] = field(default_factory=dict)
    suggestion: str = ""
    auto_refinement: dict[str, Any] | None = None


@dataclass
class DesignAuditResult:
    status: str
    score: int
    summary: str
    findings: list[AuditFinding] = field(default_factory=list)
    auto_refinements: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "score": self.score,
            "summary": self.summary,
            "findings": [asdict(finding) for finding in self.findings],
            "auto_refinements": list(self.auto_refinements),
            "metrics": dict(self.metrics),
        }


def _severity_points(severity: str) -> int:
    return {"high": 22, "medium": 10, "low": 4, "info": 0}.get(severity, 0)


def _score(findings: list[AuditFinding]) -> int:
    total = 100 - sum(_severity_points(finding.severity) for finding in findings)
    return max(0, min(100, total))


def _summary_from_findings(findings: list[AuditFinding]) -> str:
    if not findings:
        return "No major design-audit issues detected."
    counts = {
        "high": sum(1 for finding in findings if finding.severity == "high"),
        "medium": sum(1 for finding in findings if finding.severity == "medium"),
        "low": sum(1 for finding in findings if finding.severity == "low"),
    }
    parts = []
    if counts["high"]:
        parts.append(f"{counts['high']} high-risk")
    if counts["medium"]:
        parts.append(f"{counts['medium']} medium-risk")
    if counts["low"]:
        parts.append(f"{counts['low']} low-risk")
    return "Design audit found " + ", ".join(parts) + " issues."


def _process_profile(meta: dict[str, Any]) -> dict[str, Any]:
    profile = meta.get("manufacturing_profile", {})
    return profile if isinstance(profile, dict) else {}


def _material_profile(meta: dict[str, Any]) -> dict[str, Any]:
    profile = meta.get("material_profile", {})
    return profile if isinstance(profile, dict) else {}


def _candidate_dimensions(meta: dict[str, Any]) -> list[float]:
    params = meta.get("parameters", {})
    if not isinstance(params, dict):
        return []
    dims: list[float] = []
    for key in (
        "length_mm",
        "width_mm",
        "depth_mm",
        "height_mm",
        "base_width_mm",
        "base_depth_mm",
        "base_height_mm",
        "box_size_mm",
        "size_mm",
        "outer_radius_mm",
        "radius_mm",
        "diameter_mm",
    ):
        value = float(params.get(key, 0.0) or 0.0)
        if value > 0:
            dims.append(value * (2.0 if key in ("outer_radius_mm", "radius_mm") else 1.0))
    return dims


def audit_diir_meta(meta: dict[str, Any]) -> DesignAuditResult:
    findings: list[AuditFinding] = []
    kg = load_knowledge_graph()
    params = meta.get("parameters", {})
    if not isinstance(params, dict):
        params = {}
    execution_profile = (meta.get("gsl_plan", {}) or {}).get("execution_profile", {})
    if not isinstance(execution_profile, dict):
        execution_profile = {}

    unsupported = execution_profile.get("unsupported_types", [])
    if unsupported:
        findings.append(
            AuditFinding(
                severity="high",
                category="execution",
                message="Generated commands exceed the current runtime surfaces.",
                metric={"unsupported_types": unsupported},
                suggestion="Use server-safe or frontend-safe commands for this Phase 2 runtime.",
            )
        )

    if params.get("support_required"):
        findings.append(
            AuditFinding(
                severity="medium",
                category="manufacturing",
                message="The current process needs support or reorientation for this overhang profile.",
                metric={"support_required": True},
                suggestion="Rotate the part or add sacrificial support strategy.",
            )
        )

    material_key = str((meta.get("material_profile", {}) or {}).get("key", meta.get("material", "")))
    process_key = str((meta.get("manufacturing_profile", {}) or {}).get("key", meta.get("mfg", "")))
    if material_key and process_key and hasattr(kg, "compatible_processes"):
        compatible = {profile.key for profile in kg.compatible_processes(material_key)}
        if compatible and process_key not in compatible:
            findings.append(
                AuditFinding(
                    severity="high",
                    category="compatibility",
                    message="Selected material and manufacturing process are a weak match.",
                    metric={"material": material_key, "process": process_key, "compatible_processes": sorted(compatible)},
                    suggestion="Switch to a compatible process or adapt the material choice before fabrication.",
                )
            )

    process = _process_profile(meta)
    material = _material_profile(meta)
    wall = float(params.get("wall_thickness_mm", 0.0) or 0.0)
    min_wall = float(process.get("min_wall_mm", 0.0) or 0.0)
    if wall > 0 and min_wall > 0 and wall <= min_wall * 1.05:
        findings.append(
            AuditFinding(
                severity="medium",
                category="structural",
                message="Wall thickness is sitting on the manufacturing floor.",
                metric={"wall_thickness_mm": wall, "process_floor_mm": min_wall},
                suggestion="Increase wall thickness or add ribs before simulation.",
                auto_refinement={"type": "mesh.offset", "params": {"shape_id": "$final", "distance_mm": 0.5}},
            )
        )

    beam_radius = float(params.get("beam_radius_mm", 0.0) or 0.0)
    min_feature = float(process.get("min_feature_mm", 0.0) or 0.0)
    if beam_radius > 0 and min_feature > 0 and beam_radius <= min_feature * 1.05:
        findings.append(
            AuditFinding(
                severity="medium",
                category="voxel",
                message="Beam radius is close to the voxel/manufacturing floor.",
                metric={"beam_radius_mm": beam_radius, "min_feature_mm": min_feature},
                suggestion="Increase beam radius to improve robustness.",
            )
        )

    dims = sorted(dimension for dimension in _candidate_dimensions(meta) if dimension > 0)
    if len(dims) >= 2:
        phi = (1.0 + math.sqrt(5.0)) / 2.0
        dominant_ratio = dims[-1] / max(dims[0], 0.1)
        if dominant_ratio > 3.75:
            findings.append(
                AuditFinding(
                    severity="low",
                    category="proportion",
                    message="Overall proportions are very stretched and may need functional justification.",
                    metric={"dominant_ratio": round(dominant_ratio, 3)},
                    suggestion="Review envelope proportions or add intermediate structure to balance the form.",
                )
            )
        elif 1.45 <= dominant_ratio <= 1.85:
            findings.append(
                AuditFinding(
                    severity="info",
                    category="proportion",
                    message="Primary dimensions sit near the golden-ratio band.",
                    metric={"dominant_ratio": round(dominant_ratio, 3), "golden_ratio": round(phi, 3)},
                )
            )

    if str(material.get("family", "")).lower() == "polymer" and float(params.get("fillet_radius_mm", 0.0) or 0.0) <= 0:
        if str(meta.get("intent_class", "")).startswith(("bracket", "pressure_vessel", "snap_fit")):
            findings.append(
                AuditFinding(
                    severity="low",
                    category="stress",
                    message="Polymer structural parts benefit from fillets at stress transitions.",
                    metric={"material": material.get("key", "")},
                    suggestion="Apply a small fillet before performance prediction.",
                    auto_refinement={"type": "mesh.fillet", "params": {"shape_id": "$final", "radius_mm": 2.0}},
                )
            )

    hole_diameter = float(params.get("hole_diameter_mm", 0.0) or 0.0)
    width_mm = float(params.get("width_mm", params.get("base_width_mm", 0.0)) or 0.0)
    height_mm = float(params.get("height_mm", params.get("base_height_mm", 0.0)) or 0.0)
    if hole_diameter > 0 and width_mm > 0 and height_mm > 0:
        edge_margin_ratio = min(width_mm, height_mm) / max(hole_diameter, 0.1)
        if edge_margin_ratio < 5.0:
            findings.append(
                AuditFinding(
                    severity="medium",
                    category="stress",
                    message="Large holes relative to the overall envelope may create stress concentration zones.",
                    metric={"edge_margin_ratio": round(edge_margin_ratio, 3), "hole_diameter_mm": hole_diameter},
                    suggestion="Increase local material around holes or add fillets/ribs before loading.",
                    auto_refinement={"type": "mesh.fillet", "params": {"shape_id": "$final", "radius_mm": 1.5}},
                )
            )

    for warning in meta.get("warnings", []) or []:
        text = str(warning)
        if "support" in text.lower() or "overhang" in text.lower():
            severity = "medium"
        else:
            severity = "low"
        findings.append(
            AuditFinding(
                severity=severity,
                category="rule-engine",
                message=text,
            )
        )

    auto_refinements = [finding.auto_refinement for finding in findings if finding.auto_refinement]
    score = _score(findings)
    status = "pass" if score >= 85 else "review" if score >= 65 else "risk"
    return DesignAuditResult(
        status=status,
        score=score,
        summary=_summary_from_findings(findings),
        findings=findings,
        auto_refinements=auto_refinements,
        metrics={
            "execution_mode": execution_profile.get("mode", ""),
            "constraint_count": len((meta.get("gsl_plan", {}) or {}).get("constraints", []) or []),
            "intent_class": meta.get("intent_class", ""),
        },
    )


async def audit_shape_geometry(
    shape_id: str,
    meta: dict[str, Any] | None = None,
    geometry_port: int = 5050,
) -> DesignAuditResult:
    meta = meta or {}
    findings: list[AuditFinding] = []

    async with GeometryGrpcClient(port=geometry_port) as client:
        props = await client.get_properties(shape_id)

        bounds = props.properties.bounds
        size_x = max(0.0, bounds.max.x - bounds.min.x)
        size_y = max(0.0, bounds.max.y - bounds.min.y)
        size_z = max(0.0, bounds.max.z - bounds.min.z)
        dims = [dimension for dimension in (size_x, size_y, size_z) if dimension > 0]
        min_dim = min(dims) if dims else 0.0
        max_dim = max(dims) if dims else 0.0
        bbox_volume = size_x * size_y * size_z
        volume = float(props.properties.volume_cubic_mm)
        occupancy = volume / bbox_volume if bbox_volume > 0 else 0.0

        process = _process_profile(meta)
        min_feature = float(process.get("min_feature_mm", 0.0) or 0.0)
        if min_dim > 0 and min_feature > 0 and min_dim < min_feature * 2.5:
            findings.append(
                AuditFinding(
                    severity="high",
                    category="thin-feature",
                    message="The resolved geometry contains at least one very thin axis dimension.",
                    metric={"min_dimension_mm": round(min_dim, 3), "min_feature_mm": min_feature},
                    suggestion="Increase section thickness before export or simulation.",
                    auto_refinement={"type": "mesh.offset", "params": {"shape_id": shape_id, "distance_mm": 0.5}},
                )
            )

        if max_dim > 0 and min_dim > 0 and max_dim / max(min_dim, 0.1) > 8.0:
            findings.append(
                AuditFinding(
                    severity="medium",
                    category="slenderness",
                    message="The part is highly slender and may need support or reinforcement.",
                    metric={"aspect_ratio": round(max_dim / max(min_dim, 0.1), 3)},
                    suggestion="Add ribs, fillets, or a support strategy before fabrication.",
                )
            )

        if occupancy < 0.12 and min_dim < 8.0:
            findings.append(
                AuditFinding(
                    severity="medium",
                    category="shell-fragility",
                    message="Low occupied volume inside a tight envelope suggests fragile shell-like geometry.",
                    metric={"occupancy_ratio": round(occupancy, 4)},
                    suggestion="Thicken shell walls or reduce cavity volume.",
                )
            )

        phi = (1.0 + math.sqrt(5.0)) / 2.0
        dominant_ratio = max_dim / max(min_dim, 0.1) if max_dim > 0 and min_dim > 0 else 0.0
        if 1.45 <= dominant_ratio <= 1.85:
            findings.append(
                AuditFinding(
                    severity="info",
                    category="proportion",
                    message="Resolved geometry sits near the golden-ratio span heuristic.",
                    metric={"dominant_ratio": round(dominant_ratio, 3), "golden_ratio": round(phi, 3)},
                )
            )
        elif dominant_ratio > 10.0:
            findings.append(
                AuditFinding(
                    severity="medium",
                    category="proportion",
                    message="Resolved geometry is extremely elongated.",
                    metric={"dominant_ratio": round(dominant_ratio, 3)},
                    suggestion="Revisit load path or add intermediate support members.",
                )
            )

        center = (
            (bounds.min.x + bounds.max.x) / 2.0,
            (bounds.min.y + bounds.max.y) / 2.0,
            (bounds.min.z + bounds.max.z) / 2.0,
        )
        spans = {}
        rays = {
            "x": ((bounds.min.x - 5.0, center[1], center[2]), (1.0, 0.0, 0.0)),
            "y": ((center[0], bounds.min.y - 5.0, center[2]), (0.0, 1.0, 0.0)),
            "z": ((center[0], center[1], bounds.min.z - 5.0), (0.0, 0.0, 1.0)),
        }
        for axis, (origin, direction) in rays.items():
            hit = await client.ray_cast(shape_id, origin, direction)
            spans[axis] = {
                "hit": bool(hit.hit),
                "point": {"x": hit.point.x, "y": hit.point.y, "z": hit.point.z},
            }

        if not all(sample["hit"] for sample in spans.values()):
            findings.append(
                AuditFinding(
                    severity="low",
                    category="raycast",
                    message="Axis-aligned surface probing could not confirm all primary surface hits.",
                    metric={"surface_probes": spans},
                    suggestion="Inspect the topology for disconnected or highly occluded regions.",
                )
            )

        if meta and str(meta.get("intent_class", "")).startswith(("bracket", "pressure_vessel", "snap_fit")):
            fillet_radius = float((meta.get("parameters", {}) or {}).get("fillet_radius_mm", 0.0) or 0.0)
            if fillet_radius <= 0 and occupancy > 0.35:
                findings.append(
                    AuditFinding(
                        severity="medium",
                        category="sharp-corner",
                        message="Structural geometry appears dense but lacks an explicit corner-relief feature.",
                        metric={"occupancy_ratio": round(occupancy, 4)},
                        suggestion="Add fillets or smoothing to reduce stress concentration at edge transitions.",
                        auto_refinement={"type": "mesh.fillet", "params": {"shape_id": shape_id, "radius_mm": 2.0}},
                    )
                )

    auto_refinements = [finding.auto_refinement for finding in findings if finding.auto_refinement]
    score = _score(findings)
    status = "pass" if score >= 85 else "review" if score >= 65 else "risk"
    return DesignAuditResult(
        status=status,
        score=score,
        summary=_summary_from_findings(findings),
        findings=findings,
        auto_refinements=auto_refinements,
        metrics={
            "shape_id": shape_id,
            "volume_cubic_mm": volume,
            "bbox_volume_cubic_mm": bbox_volume,
            "occupancy_ratio": round(occupancy, 4),
            "dimensions_mm": {"x": size_x, "y": size_y, "z": size_z},
        },
    )


async def audit_phase2_design(
    diir_env: dict[str, Any] | None = None,
    meta: dict[str, Any] | None = None,
    shape_id: str | None = None,
    geometry_port: int = 5050,
) -> dict[str, Any]:
    if meta is None and diir_env is not None:
        _cmds, _warnings, _errors, _gtype, meta = compile_diir_ex(diir_env)
    meta = meta or {}

    plan_audit = audit_diir_meta(meta)
    geometry_audit = None
    if shape_id:
        geometry_audit = await audit_shape_geometry(shape_id, meta=meta, geometry_port=geometry_port)

    payload = {
        "plan": plan_audit.to_dict(),
        "geometry": geometry_audit.to_dict() if geometry_audit else None,
    }
    return payload


def design_audit_frontend_payload(audit_payload: dict[str, Any], shape_id: str | None = None) -> dict[str, Any]:
    return {
        "type": "design_audit",
        "shapeId": shape_id,
        "report": audit_payload,
    }
