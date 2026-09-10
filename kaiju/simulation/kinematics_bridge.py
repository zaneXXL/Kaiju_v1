from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class JointDefinition:
    id: str
    joint_type: str
    parent: str = ""
    child: str = ""
    axis: tuple[float, float, float] = (0.0, 0.0, 1.0)
    origin: tuple[float, float, float] = (0.0, 0.0, 0.0)
    value: float = 0.0
    limit_min: float = -math.pi
    limit_max: float = math.pi
    link_length_mm: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AssemblyConstraint:
    id: str
    constraint_type: str
    component_a: str
    component_b: str = ""
    target_a: str = ""
    target_b: str = ""
    value: float = 0.0
    axis: tuple[float, float, float] = (0.0, 0.0, 1.0)
    ratio: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AssemblyConstraintResult:
    constraints: list[dict[str, Any]]
    degrees_of_freedom_removed: int
    warnings: list[str] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class KinematicsResult:
    joints: list[dict[str, Any]]
    frames: list[dict[str, Any]]
    end_effector: dict[str, float]
    keyframe_path: str = ""
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class KinematicsBridge:
    VALID_CONSTRAINT_TYPES = {
        "coincident": 3,
        "concentric": 4,
        "parallel": 2,
        "perpendicular": 2,
        "distance": 1,
        "angle": 1,
        "tangent": 2,
        "lock": 6,
        "gear": 1,
        "cam": 1,
    }

    def __init__(self, work_root: str | Path | None = None) -> None:
        self.work_root = Path(work_root or (PROJECT_ROOT / "outputs" / "simulation_results" / "kinematics"))
        self.work_root.mkdir(parents=True, exist_ok=True)

    def solve_forward(
        self,
        joints: list[JointDefinition | dict[str, Any]],
        job_name: str = "kinematic_case",
        export_keyframes: bool = True,
        keyframe_count: int = 24,
    ) -> KinematicsResult:
        normalized = [self._coerce_joint(item) for item in joints]
        x = y = z = 0.0
        theta = 0.0
        frames: list[dict[str, Any]] = []
        for joint in normalized:
            ox, oy, oz = joint.origin
            x += ox
            y += oy
            z += oz
            if joint.joint_type == "revolute":
                theta += max(joint.limit_min, min(joint.value, joint.limit_max))
            elif joint.joint_type == "prismatic":
                travel = max(joint.limit_min, min(joint.value, joint.limit_max))
                ax, ay, az = self._normalize_axis(joint.axis)
                x += ax * travel
                y += ay * travel
                z += az * travel
            elif joint.joint_type == "ball":
                theta += joint.value
            link = max(joint.link_length_mm, 0.0)
            x += math.cos(theta) * link
            y += math.sin(theta) * link
            frames.append(
                {
                    "joint_id": joint.id,
                    "joint_type": joint.joint_type,
                    "position": {"x": x, "y": y, "z": z},
                    "rotation_z_rad": theta,
                }
            )

        result = KinematicsResult(
            joints=[joint.to_dict() for joint in normalized],
            frames=frames,
            end_effector={"x": x, "y": y, "z": z},
            summary=f"Forward kinematics solved for {len(normalized)} joints.",
        )
        if export_keyframes:
            result.keyframe_path = str(self.export_keyframes(normalized, job_name, keyframe_count))
        return result

    def solve_inverse_planar(
        self,
        target: tuple[float, float, float] | dict[str, float],
        link_lengths_mm: tuple[float, float],
        elbow: str = "down",
        job_name: str = "ik_case",
    ) -> KinematicsResult:
        if isinstance(target, dict):
            tx = float(target.get("x", 0.0))
            ty = float(target.get("y", 0.0))
            tz = float(target.get("z", 0.0))
        else:
            tx, ty, tz = target
        l1, l2 = max(link_lengths_mm[0], 1e-9), max(link_lengths_mm[1], 1e-9)
        radius = math.hypot(tx, ty)
        clamped = min(max(radius, abs(l1 - l2) + 1e-9), l1 + l2 - 1e-9)
        cos_elbow = (clamped * clamped - l1 * l1 - l2 * l2) / (2.0 * l1 * l2)
        cos_elbow = min(1.0, max(-1.0, cos_elbow))
        elbow_angle = math.acos(cos_elbow)
        if elbow.lower() == "up":
            elbow_angle = -elbow_angle
        shoulder_angle = math.atan2(ty, tx) - math.atan2(l2 * math.sin(elbow_angle), l1 + l2 * math.cos(elbow_angle))
        joints = [
            JointDefinition("shoulder", "revolute", child="link_1", value=shoulder_angle, link_length_mm=l1),
            JointDefinition("elbow", "revolute", parent="link_1", child="link_2", value=elbow_angle, link_length_mm=l2),
            JointDefinition("z_offset", "prismatic", parent="link_2", child="tool", axis=(0.0, 0.0, 1.0), value=tz, limit_min=-1e6, limit_max=1e6),
        ]
        result = self.solve_forward(joints, job_name=job_name)
        result.summary = (
            f"Planar inverse kinematics solved. Shoulder {math.degrees(shoulder_angle):.2f} deg, "
            f"elbow {math.degrees(elbow_angle):.2f} deg."
        )
        return result

    def validate_constraints(self, constraints: list[AssemblyConstraint | dict[str, Any]]) -> AssemblyConstraintResult:
        normalized = [self._coerce_constraint(item) for item in constraints]
        warnings: list[str] = []
        dof_removed = 0
        seen_pairs: set[tuple[str, str, str]] = set()
        for constraint in normalized:
            ctype = constraint.constraint_type
            if ctype not in self.VALID_CONSTRAINT_TYPES:
                warnings.append(f"{constraint.id}: unsupported constraint type '{ctype}'.")
                continue
            if not constraint.component_a:
                warnings.append(f"{constraint.id}: missing component_a.")
            if ctype != "lock" and not constraint.component_b:
                warnings.append(f"{constraint.id}: missing component_b for {ctype}.")
            pair = tuple(sorted([constraint.component_a, constraint.component_b]) + [ctype])
            if pair in seen_pairs:
                warnings.append(f"{constraint.id}: duplicate {ctype} constraint between components.")
            seen_pairs.add(pair)
            if ctype == "gear" and abs(constraint.ratio) <= 1e-9:
                warnings.append(f"{constraint.id}: gear ratio cannot be zero.")
            dof_removed += self.VALID_CONSTRAINT_TYPES.get(ctype, 0)
        return AssemblyConstraintResult(
            constraints=[constraint.to_dict() for constraint in normalized],
            degrees_of_freedom_removed=dof_removed,
            warnings=warnings,
            summary=f"Validated {len(normalized)} assembly constraint(s), removing approximately {dof_removed} DOF.",
        )

    def export_keyframes(
        self,
        joints: list[JointDefinition],
        job_name: str,
        keyframe_count: int = 24,
    ) -> Path:
        keyframe_count = max(2, min(int(keyframe_count), 240))
        work_dir = self.work_root / job_name
        work_dir.mkdir(parents=True, exist_ok=True)
        keyframe_path = work_dir / f"{job_name}_keyframes.json"
        keyframes = []
        for index in range(keyframe_count):
            ratio = index / max(keyframe_count - 1, 1)
            animated = []
            for joint in joints:
                clone = JointDefinition(**joint.to_dict())
                if clone.joint_type in {"revolute", "ball"}:
                    clone.value = clone.value * math.sin(ratio * math.pi * 2.0)
                elif clone.joint_type == "prismatic":
                    clone.value = clone.value * ratio
                animated.append(clone)
            pose = self.solve_forward(animated, export_keyframes=False)
            keyframes.append({"t": ratio, "frames": pose.frames, "end_effector": pose.end_effector})
        keyframe_path.write_text(json.dumps({"keyframes": keyframes}, indent=2), encoding="utf-8")
        return keyframe_path

    @staticmethod
    def _coerce_joint(payload: JointDefinition | dict[str, Any]) -> JointDefinition:
        if isinstance(payload, JointDefinition):
            return payload
        axis = payload.get("axis", (0.0, 0.0, 1.0))
        origin = payload.get("origin", (0.0, 0.0, 0.0))
        if isinstance(axis, dict):
            axis = (axis.get("x", 0.0), axis.get("y", 0.0), axis.get("z", 1.0))
        if isinstance(origin, dict):
            origin = (origin.get("x", 0.0), origin.get("y", 0.0), origin.get("z", 0.0))
        return JointDefinition(
            id=str(payload.get("id", payload.get("name", "joint"))),
            joint_type=str(payload.get("joint_type", payload.get("type", "fixed"))).lower(),
            parent=str(payload.get("parent", "")),
            child=str(payload.get("child", "")),
            axis=tuple(float(v) for v in axis),
            origin=tuple(float(v) for v in origin),
            value=float(payload.get("value", 0.0) or 0.0),
            limit_min=float(payload.get("limit_min", -math.pi) or -math.pi),
            limit_max=float(payload.get("limit_max", math.pi) or math.pi),
            link_length_mm=float(payload.get("link_length_mm", payload.get("length_mm", 0.0)) or 0.0),
        )

    @staticmethod
    def _coerce_constraint(payload: AssemblyConstraint | dict[str, Any]) -> AssemblyConstraint:
        if isinstance(payload, AssemblyConstraint):
            return payload
        axis = payload.get("axis", (0.0, 0.0, 1.0))
        if isinstance(axis, dict):
            axis = (axis.get("x", 0.0), axis.get("y", 0.0), axis.get("z", 1.0))
        return AssemblyConstraint(
            id=str(payload.get("id", payload.get("constraint_id", "constraint"))),
            constraint_type=str(payload.get("constraint_type", payload.get("type", "lock"))).lower(),
            component_a=str(payload.get("component_a", payload.get("a", ""))),
            component_b=str(payload.get("component_b", payload.get("b", ""))),
            target_a=str(payload.get("target_a", "")),
            target_b=str(payload.get("target_b", "")),
            value=float(payload.get("value", payload.get("distance_mm", payload.get("angle_deg", 0.0))) or 0.0),
            axis=tuple(float(v) for v in axis),
            ratio=float(payload.get("ratio", payload.get("gear_ratio", 1.0)) or 1.0),
            metadata=payload.get("metadata", {}) if isinstance(payload.get("metadata", {}), dict) else {},
        )

    @staticmethod
    def _normalize_axis(axis: tuple[float, float, float]) -> tuple[float, float, float]:
        length = math.sqrt(axis[0] ** 2 + axis[1] ** 2 + axis[2] ** 2)
        if length <= 1e-12:
            return 0.0, 0.0, 1.0
        return axis[0] / length, axis[1] / length, axis[2] / length
