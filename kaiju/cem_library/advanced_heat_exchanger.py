from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


@dataclass
class HelixHeatExchangerSpec:
    label: str = "helix_heatx_core"
    length_mm: float = 120.0
    outer_radius_mm: float = 38.0
    wall_thickness_mm: float = 2.0
    hot_channel_radius_mm: float = 3.2
    cold_channel_radius_mm: float = 3.0
    helix_radius_mm: float = 21.0
    turns: float = 6.0
    fin_count: int = 24
    hot_mass_flow_kg_s: float = 0.12
    cold_mass_flow_kg_s: float = 0.10
    hot_inlet_temp_c: float = 92.0
    cold_inlet_temp_c: float = 22.0
    material_key: str = "copper_c101"

    @classmethod
    def from_dict(cls, payload: dict[str, Any] | None) -> "HelixHeatExchangerSpec":
        payload = dict(payload or {})
        fields = {field: payload.get(field) for field in cls.__dataclass_fields__ if field in payload}
        spec = cls(**fields)
        for field in (
            "length_mm",
            "outer_radius_mm",
            "wall_thickness_mm",
            "hot_channel_radius_mm",
            "cold_channel_radius_mm",
            "helix_radius_mm",
            "turns",
            "hot_mass_flow_kg_s",
            "cold_mass_flow_kg_s",
            "hot_inlet_temp_c",
            "cold_inlet_temp_c",
        ):
            setattr(spec, field, float(getattr(spec, field)))
        spec.fin_count = int(_clamp(int(spec.fin_count), 4, 96))
        return spec

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _reynolds(mass_flow: float, radius_mm: float, viscosity_pa_s: float = 0.0008, density_kg_m3: float = 997.0) -> float:
    diameter_m = max(radius_mm * 2.0 / 1000.0, 1e-6)
    area_m2 = math.pi * (radius_mm / 1000.0) ** 2
    velocity = mass_flow / max(density_kg_m3 * area_m2, 1e-9)
    return density_kg_m3 * velocity * diameter_m / max(viscosity_pa_s, 1e-9)


def _pressure_drop_pa(length_mm: float, radius_mm: float, mass_flow: float) -> float:
    diameter_m = max(radius_mm * 2.0 / 1000.0, 1e-6)
    length_m = max(length_mm / 1000.0, 1e-6)
    area_m2 = math.pi * (radius_mm / 1000.0) ** 2
    velocity = mass_flow / max(997.0 * area_m2, 1e-9)
    reynolds = _reynolds(mass_flow, radius_mm)
    friction = 64.0 / max(reynolds, 1.0) if reynolds < 2300 else 0.3164 / max(reynolds, 1.0) ** 0.25
    return friction * (length_m / diameter_m) * 0.5 * 997.0 * velocity * velocity


def design_helix_heat_exchanger(spec: HelixHeatExchangerSpec | dict[str, Any] | None = None) -> dict[str, Any]:
    spec = spec if isinstance(spec, HelixHeatExchangerSpec) else HelixHeatExchangerSpec.from_dict(spec)
    helix_length = math.sqrt(spec.length_mm**2 + (2.0 * math.pi * spec.helix_radius_mm * spec.turns) ** 2)
    hot_re = _reynolds(spec.hot_mass_flow_kg_s, spec.hot_channel_radius_mm)
    cold_re = _reynolds(spec.cold_mass_flow_kg_s, spec.cold_channel_radius_mm)
    hot_dp = _pressure_drop_pa(helix_length, spec.hot_channel_radius_mm, spec.hot_mass_flow_kg_s)
    cold_dp = _pressure_drop_pa(helix_length, spec.cold_channel_radius_mm, spec.cold_mass_flow_kg_s)
    area_m2 = (2.0 * math.pi * spec.hot_channel_radius_mm / 1000.0) * (helix_length / 1000.0) * 2.0
    u_value = 420.0 + min(hot_re, cold_re) * 0.018
    c_min = min(spec.hot_mass_flow_kg_s, spec.cold_mass_flow_kg_s) * 4180.0
    ntu = u_value * area_m2 / max(c_min, 1.0)
    effectiveness = 1.0 - math.exp(-ntu)
    heat_duty_w = effectiveness * c_min * max(spec.hot_inlet_temp_c - spec.cold_inlet_temp_c, 0.0)

    commands = [
        {
            "type": "shape.cylinder",
            "params": {
                "label": f"{spec.label} pressure jacket",
                "radius_mm": round(spec.outer_radius_mm, 3),
                "length_mm": round(spec.length_mm, 3),
            },
        },
        {
            "type": "mesh.shell",
            "params": {
                "source_id": "$1",
                "thickness_mm": round(spec.wall_thickness_mm, 3),
                "label": f"{spec.label} shelled jacket",
            },
        },
        {
            "type": "ai.sweep.helix",
            "params": {
                "label": f"{spec.label} hot helical channel",
                "profile_radius_mm": round(spec.hot_channel_radius_mm, 3),
                "helix_radius_mm": round(spec.helix_radius_mm, 3),
                "height_mm": round(spec.length_mm, 3),
                "turns": round(spec.turns, 3),
                "pitch_mm": round(spec.length_mm / max(spec.turns, 0.25), 3),
            },
        },
        {
            "type": "ai.sweep.helix",
            "params": {
                "label": f"{spec.label} cold counter-helix",
                "profile_radius_mm": round(spec.cold_channel_radius_mm, 3),
                "helix_radius_mm": round(max(spec.helix_radius_mm - spec.hot_channel_radius_mm * 2.2, spec.cold_channel_radius_mm * 2.0), 3),
                "height_mm": round(spec.length_mm, 3),
                "turns": round(-spec.turns, 3),
                "pitch_mm": round(spec.length_mm / max(spec.turns, 0.25), 3),
            },
        },
        {"type": "bool.union", "params": {"shape_a_id": "$2", "shape_b_id": "$3", "label": f"{spec.label} hot-side body"}},
        {"type": "bool.union", "params": {"shape_a_id": "$5", "shape_b_id": "$4", "label": f"{spec.label} integrated HelixHeatX"}},
    ]

    return {
        "module": "HelixHeatX",
        "kind": "advanced_heat_exchanger",
        "spec": spec.to_dict(),
        "summary": f"Helical counterflow heat exchanger with {effectiveness:.2f} effectiveness and {heat_duty_w:,.0f} W duty.",
        "thermal": {
            "helix_path_length_mm": round(helix_length, 3),
            "heat_transfer_area_m2": round(area_m2, 5),
            "u_value_w_m2k": round(u_value, 2),
            "ntu": round(ntu, 4),
            "effectiveness": round(effectiveness, 4),
            "heat_duty_w": round(heat_duty_w, 2),
            "hot_reynolds": round(hot_re, 2),
            "cold_reynolds": round(cold_re, 2),
            "hot_pressure_drop_pa": round(hot_dp, 2),
            "cold_pressure_drop_pa": round(cold_dp, 2),
        },
        "wizard": {
            "sliders": [
                {"key": "turns", "min": 2, "max": 14, "step": 0.25, "value": spec.turns},
                {"key": "helix_radius_mm", "min": 8, "max": 45, "step": 0.5, "value": spec.helix_radius_mm},
                {"key": "fin_count", "min": 4, "max": 96, "step": 1, "value": spec.fin_count},
                {"key": "wall_thickness_mm", "min": 0.8, "max": 5.0, "step": 0.1, "value": spec.wall_thickness_mm},
            ]
        },
        "commands": commands,
        "reference_sources": ["reference_libraries/HelixHeatX/src/HelixHeatX"],
    }
