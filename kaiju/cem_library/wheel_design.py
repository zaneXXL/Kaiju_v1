from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class RoverWheelSpec:
    label: str = "reference_rover_wheel"
    outer_radius_mm: float = 90.0
    hub_radius_mm: float = 28.0
    width_mm: float = 48.0
    tread_pattern: str = "chevron"
    layer_count: int = 3
    spoke_count: int = 18
    tread_depth_mm: float = 4.0
    beam_radius_mm: float = 1.6
    terrain: str = "regolith"

    @classmethod
    def from_dict(cls, payload: dict[str, Any] | None) -> "RoverWheelSpec":
        payload = dict(payload or {})
        fields = {field: payload.get(field) for field in cls.__dataclass_fields__ if field in payload}
        spec = cls(**fields)
        spec.outer_radius_mm = float(spec.outer_radius_mm)
        spec.hub_radius_mm = float(spec.hub_radius_mm)
        spec.width_mm = float(spec.width_mm)
        spec.layer_count = max(1, min(8, int(spec.layer_count)))
        spec.spoke_count = max(6, min(72, int(spec.spoke_count)))
        spec.tread_depth_mm = float(spec.tread_depth_mm)
        spec.beam_radius_mm = float(spec.beam_radius_mm)
        if spec.hub_radius_mm >= spec.outer_radius_mm:
            spec.hub_radius_mm = spec.outer_radius_mm * 0.35
        return spec

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _layer_payloads(spec: RoverWheelSpec) -> list[dict[str, Any]]:
    span = spec.outer_radius_mm - spec.hub_radius_mm
    layers = []
    for index in range(spec.layer_count):
        t0 = index / spec.layer_count
        t1 = (index + 1) / spec.layer_count
        layers.append(
            {
                "index": index + 1,
                "inner_radius_mm": round(spec.hub_radius_mm + span * t0, 3),
                "outer_radius_mm": round(spec.hub_radius_mm + span * t1, 3),
                "spoke_count": max(6, round(spec.spoke_count * (0.72 + t1 * 0.28))),
                "role": "hub web" if index == 0 else "compliant terrain layer" if index == spec.layer_count - 1 else "load transfer layer",
            }
        )
    return layers


def design_rover_wheel(spec: RoverWheelSpec | dict[str, Any] | None = None) -> dict[str, Any]:
    spec = spec if isinstance(spec, RoverWheelSpec) else RoverWheelSpec.from_dict(spec)
    layers = _layer_payloads(spec)
    circumference = 2.0 * math.pi * spec.outer_radius_mm
    tread_pitch_mm = circumference / max(spec.spoke_count, 1)
    contact_patch_mm = math.sqrt(max(spec.outer_radius_mm * spec.tread_depth_mm * 2.0, 1.0))
    compliance_index = min(1.0, (spec.outer_radius_mm - spec.hub_radius_mm) / max(spec.outer_radius_mm, 1.0) * (1.0 + spec.layer_count / 12.0))

    commands = [
        {
            "type": "shape.cylinder",
            "params": {
                "label": f"{spec.label} outer tire blank",
                "radius_mm": round(spec.outer_radius_mm, 3),
                "length_mm": round(spec.width_mm, 3),
            },
        },
        {
            "type": "shape.cylinder",
            "params": {
                "label": f"{spec.label} hub void",
                "radius_mm": round(spec.hub_radius_mm, 3),
                "length_mm": round(spec.width_mm + 4.0, 3),
            },
        },
        {
            "type": "bool.subtract",
            "params": {
                "shape_a_id": "$1",
                "shape_b_id": "$2",
                "label": f"{spec.label} wheel ring",
            },
        },
        {
            "type": "lattice.conformal",
            "params": {
                "object_id": "$3",
                "label": f"{spec.label} compliant spoke lattice",
                "lattice_type": "octet",
                "cell_size_mm": round(max((spec.outer_radius_mm - spec.hub_radius_mm) / max(spec.layer_count * 2.0, 1.0), 8.0), 3),
                "beam_radius_mm": round(spec.beam_radius_mm, 3),
                "layers": spec.layer_count,
                "u_count": spec.spoke_count,
                "v_count": spec.layer_count + 2,
            },
        },
    ]
    if spec.tread_depth_mm > 0:
        commands.append(
            {
                "type": "mesh.modulate_volume",
                "params": {
                    "object_id": "$4",
                    "label": f"{spec.label} {spec.tread_pattern} tread modulation",
                    "mode": "sine",
                    "amplitude_mm": round(spec.tread_depth_mm, 3),
                    "wavelength_mm": round(tread_pitch_mm, 3),
                    "axis": "circumferential",
                },
            }
        )

    return {
        "module": "RoverWheel",
        "kind": "wheel_design",
        "spec": spec.to_dict(),
        "summary": f"{spec.outer_radius_mm:.0f} mm rover wheel with {spec.layer_count} layers, {spec.spoke_count} spokes, and {spec.tread_pattern} tread.",
        "layers": layers,
        "terrain_model": {
            "terrain": spec.terrain,
            "tread_pitch_mm": round(tread_pitch_mm, 3),
            "contact_patch_mm": round(contact_patch_mm, 3),
            "compliance_index": round(compliance_index, 4),
            "estimated_sinkage_mm": round((1.0 - compliance_index) * 8.0 + spec.tread_depth_mm * 0.35, 3),
        },
        "commands": commands,
        "reference_sources": ["reference_libraries/RoverWheel"],
    }
