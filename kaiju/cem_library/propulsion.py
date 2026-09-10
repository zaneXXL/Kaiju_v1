from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


G0 = 9.80665
R_UNIVERSAL = 8314.46


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


class GasDynamics:
    """Small Python port of the reference CEM gas-dynamics helpers."""

    @staticmethod
    def exhaust_velocity(chamber_pressure_bar: float, exit_pressure_bar: float, gamma: float = 1.22, chamber_temp_k: float = 3300.0, molar_mass: float = 24.0) -> float:
        if exit_pressure_bar >= chamber_pressure_bar:
            return 0.0
        pressure_ratio = max(exit_pressure_bar / chamber_pressure_bar, 1e-6)
        term = 1.0 - pressure_ratio ** ((gamma - 1.0) / gamma)
        return math.sqrt((2.0 * gamma / (gamma - 1.0)) * (R_UNIVERSAL * chamber_temp_k / molar_mass) * term)

    @staticmethod
    def throat_area_for_thrust(thrust_n: float, chamber_pressure_pa: float, thrust_coefficient: float = 1.6) -> float:
        return max(thrust_n, 1.0) / max(chamber_pressure_pa * thrust_coefficient, 1.0)

    @staticmethod
    def area_to_radius_mm(area_m2: float) -> float:
        return math.sqrt(max(area_m2, 1e-12) / math.pi) * 1000.0

    @staticmethod
    def mass_flow(chamber_pressure_bar: float, throat_radius_mm: float, c_star: float = 1750.0) -> float:
        pressure_pa = chamber_pressure_bar * 100000.0
        throat_area = math.pi * (throat_radius_mm / 1000.0) ** 2
        return pressure_pa * throat_area / c_star


class FluidDynamics:
    @staticmethod
    def de_laval_radius(z_mm: float, throat_z_mm: float, chamber_z_mm: float, chamber_radius_mm: float, throat_radius_mm: float, exit_radius_mm: float) -> float:
        if z_mm < throat_z_mm:
            t = z_mm / max(throat_z_mm, 1e-6)
            return throat_radius_mm + (exit_radius_mm - throat_radius_mm) * (1.0 - t) ** 1.5
        if z_mm < chamber_z_mm:
            t = (z_mm - throat_z_mm) / max(chamber_z_mm - throat_z_mm, 1e-6)
            blend = (1.0 - math.cos(t * math.pi)) * 0.5
            return throat_radius_mm + (chamber_radius_mm - throat_radius_mm) * blend
        return chamber_radius_mm


class Thermal:
    @staticmethod
    def wall_heat_flux_kw_m2(chamber_temp_k: float, wall_temp_k: float, gas_coeff_w_m2k: float = 1800.0) -> float:
        return max(chamber_temp_k - wall_temp_k, 0.0) * gas_coeff_w_m2k / 1000.0

    @staticmethod
    def cooling_channel_count(thrust_n: float, throat_radius_mm: float) -> int:
        return int(_clamp(round(8 + thrust_n / 450.0 + throat_radius_mm / 3.0), 12, 72))


class Mechanics:
    @staticmethod
    def pressure_wall_thickness_mm(pressure_bar: float, radius_mm: float, yield_strength_mpa: float = 900.0, safety_factor: float = 2.0) -> float:
        pressure_mpa = pressure_bar * 0.1
        return max((pressure_mpa * radius_mm * safety_factor) / max(yield_strength_mpa, 1.0), 2.0)


class FractalMath:
    @staticmethod
    def golden_stage_spacing(stage_count: int, length_mm: float) -> list[float]:
        if stage_count <= 1:
            return [0.0]
        phi = (1.0 + math.sqrt(5.0)) * 0.5
        raw = [(i / max(stage_count - 1, 1)) ** (1.0 / phi) for i in range(stage_count)]
        return [round(length_mm * item / max(raw[-1], 1e-6), 3) for item in raw]


@dataclass
class PropulsionSpec:
    label: str = "reference_turbojet"
    thrust_n: float = 3500.0
    mass_flow_kg_s: float = 5.2
    pressure_ratio: float = 7.5
    turbine_inlet_temp_k: float = 1250.0
    chamber_pressure_bar: float = 18.0
    expansion_ratio: float = 7.0
    inlet_radius_mm: float = 72.0
    material_key: str = "inconel_718"
    stage_count: int = 5

    @classmethod
    def from_dict(cls, payload: dict[str, Any] | None) -> "PropulsionSpec":
        payload = dict(payload or {})
        fields = {field: payload.get(field) for field in cls.__dataclass_fields__ if field in payload}
        spec = cls(**fields)
        spec.thrust_n = float(spec.thrust_n)
        spec.mass_flow_kg_s = float(spec.mass_flow_kg_s)
        spec.pressure_ratio = float(spec.pressure_ratio)
        spec.turbine_inlet_temp_k = float(spec.turbine_inlet_temp_k)
        spec.chamber_pressure_bar = float(spec.chamber_pressure_bar)
        spec.expansion_ratio = float(spec.expansion_ratio)
        spec.inlet_radius_mm = float(spec.inlet_radius_mm)
        spec.stage_count = int(_clamp(int(spec.stage_count), 2, 14))
        return spec

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _section(label: str, z0: float, length: float, radius_in: float, radius_out: float, role: str) -> dict[str, Any]:
    return {
        "label": label,
        "role": role,
        "z0_mm": round(z0, 3),
        "z1_mm": round(z0 + length, 3),
        "length_mm": round(length, 3),
        "radius_in_mm": round(radius_in, 3),
        "radius_out_mm": round(radius_out, 3),
    }


def design_propulsion_stack(spec: PropulsionSpec | dict[str, Any] | None = None) -> dict[str, Any]:
    spec = spec if isinstance(spec, PropulsionSpec) else PropulsionSpec.from_dict(spec)
    chamber_pressure_pa = spec.chamber_pressure_bar * 100000.0
    throat_area = GasDynamics.throat_area_for_thrust(spec.thrust_n, chamber_pressure_pa)
    throat_radius = GasDynamics.area_to_radius_mm(throat_area)
    exit_radius = throat_radius * math.sqrt(max(spec.expansion_ratio, 1.0))
    chamber_radius = max(spec.inlet_radius_mm * 0.82, throat_radius * 2.4)
    wall = Mechanics.pressure_wall_thickness_mm(spec.chamber_pressure_bar, chamber_radius)
    exhaust_velocity = GasDynamics.exhaust_velocity(spec.chamber_pressure_bar, 1.013)
    mass_flow = GasDynamics.mass_flow(spec.chamber_pressure_bar, throat_radius)
    isp = exhaust_velocity / G0
    heat_flux = Thermal.wall_heat_flux_kw_m2(spec.turbine_inlet_temp_k, 720.0)
    cooling_channels = Thermal.cooling_channel_count(spec.thrust_n, throat_radius)

    compressor_len = max(180.0, spec.inlet_radius_mm * 5.2)
    combustor_len = max(130.0, chamber_radius * 2.4)
    turbine_len = max(120.0, spec.inlet_radius_mm * 2.1)
    nozzle_len = max(140.0, exit_radius * 3.0)
    inlet_len = max(80.0, spec.inlet_radius_mm * 1.4)

    z = 0.0
    sections = [
        _section("Inlet diffuser", z, inlet_len, spec.inlet_radius_mm, spec.inlet_radius_mm * 0.92, "inlet"),
    ]
    z += inlet_len
    compressor_exit = max(chamber_radius * 0.72, spec.inlet_radius_mm * 0.56)
    sections.append(_section("Axial compressor", z, compressor_len, spec.inlet_radius_mm * 0.92, compressor_exit, "compressor"))
    z += compressor_len
    sections.append(_section("Annular combustor", z, combustor_len, chamber_radius, chamber_radius, "combustor"))
    z += combustor_len
    sections.append(_section("Turbine section", z, turbine_len, chamber_radius * 0.92, throat_radius * 1.6, "turbine"))
    z += turbine_len
    sections.append(_section("Exhaust nozzle", z, nozzle_len, throat_radius * 1.6, exit_radius, "nozzle"))
    total_length = z + nozzle_len

    stage_positions = FractalMath.golden_stage_spacing(spec.stage_count, compressor_len)
    cross_section = []
    for section in sections:
        cross_section.append({"z_mm": section["z0_mm"], "radius_mm": section["radius_in_mm"], "role": section["role"]})
        cross_section.append({"z_mm": section["z1_mm"], "radius_mm": section["radius_out_mm"], "role": section["role"]})

    commands = [
        {
            "type": "shape.cylinder",
            "params": {
                "label": f"{spec.label} outer casing",
                "radius_mm": round(max(spec.inlet_radius_mm, chamber_radius, exit_radius) + wall, 3),
                "length_mm": round(total_length, 3),
                "center": {"x": 0, "y": 0, "z": round(total_length * 0.5, 3)},
            },
        },
        {
            "type": "mesh.shell",
            "params": {
                "source_id": "$1",
                "thickness_mm": round(wall, 3),
                "label": f"{spec.label} pressure shell",
            },
        },
        {
            "type": "ai.sweep.helix",
            "params": {
                "label": f"{spec.label} compressor blade lattice",
                "profile_radius_mm": round(max(1.2, spec.inlet_radius_mm * 0.028), 3),
                "helix_radius_mm": round((spec.inlet_radius_mm + compressor_exit) * 0.36, 3),
                "pitch_mm": round(compressor_len / max(spec.stage_count, 1), 3),
                "height_mm": round(compressor_len, 3),
                "turns": round(spec.stage_count * 1.15, 3),
            },
        },
        {
            "type": "bool.union",
            "params": {
                "shape_a_id": "$2",
                "shape_b_id": "$3",
                "label": f"{spec.label} integrated propulsion CEM",
            },
        },
    ]

    return {
        "module": "CEM-reference",
        "kind": "propulsion",
        "spec": spec.to_dict(),
        "summary": f"{spec.thrust_n:,.0f} N propulsion stack with {spec.stage_count} compressor stages and {cooling_channels} cooling channels.",
        "physics": {
            "throat_radius_mm": round(throat_radius, 3),
            "exit_radius_mm": round(exit_radius, 3),
            "chamber_radius_mm": round(chamber_radius, 3),
            "wall_thickness_mm": round(wall, 3),
            "mass_flow_kg_s": round(mass_flow, 4),
            "exhaust_velocity_m_s": round(exhaust_velocity, 2),
            "specific_impulse_s": round(isp, 2),
            "heat_flux_kw_m2": round(heat_flux, 2),
            "cooling_channel_count": cooling_channels,
        },
        "sections": sections,
        "stage_positions_mm": stage_positions,
        "cross_section": cross_section,
        "commands": commands,
        "reference_sources": [
            "reference_libraries/CEM-reference/MyFirstApp/Algorithms/Physics",
            "reference_libraries/CEM-reference/MyFirstApp/Products/Propulsion",
        ],
    }
