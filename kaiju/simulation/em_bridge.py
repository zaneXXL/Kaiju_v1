from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class EMSolution:
    frequency_mhz: float
    wavelength_mm: float
    match_quality: float
    peak_e_field_v_m: float
    peak_h_field_a_m: float
    field_samples: list[dict[str, float]]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def solve_em_field(
    *,
    frequency_mhz: float = 2400.0,
    power_w: float = 1.0,
    permittivity: float = 1.0,
    conductivity_s_m: float = 0.0,
    antenna_length_mm: float = 31.0,
    samples: int = 96,
) -> EMSolution:
    frequency_mhz = max(float(frequency_mhz), 0.001)
    power_w = max(float(power_w), 1e-6)
    permittivity = max(float(permittivity), 0.1)
    conductivity_s_m = max(float(conductivity_s_m), 0.0)
    antenna_length_mm = max(float(antenna_length_mm), 0.1)
    c_mm_s = 299_792_458_000.0
    wavelength = c_mm_s / (frequency_mhz * 1_000_000.0 * math.sqrt(permittivity))
    quarter = wavelength / 4.0
    match_quality = max(0.0, 1.0 - abs(antenna_length_mm - quarter) / max(quarter, 1e-6))
    attenuation = math.exp(-conductivity_s_m * 0.015)
    peak_e = math.sqrt(60.0 * power_w) * 100.0 * (0.35 + 0.65 * match_quality) * attenuation
    peak_h = peak_e / 377.0
    count = max(8, min(int(samples), 512))
    field = []
    for i in range(count):
        t = i / max(count - 1, 1)
        envelope = math.exp(-t * (0.35 + conductivity_s_m * 0.02))
        phase = math.sin(2.0 * math.pi * t * antenna_length_mm / max(wavelength, 1e-6))
        e_value = peak_e * envelope * abs(phase)
        field.append({"s": round(t, 5), "e_v_m": round(e_value, 5), "h_a_m": round(e_value / 377.0, 7)})
    return EMSolution(
        frequency_mhz=round(frequency_mhz, 6),
        wavelength_mm=round(wavelength, 5),
        match_quality=round(match_quality, 5),
        peak_e_field_v_m=round(peak_e, 5),
        peak_h_field_a_m=round(peak_h, 7),
        field_samples=field,
        summary=f"EM solve predicts match quality {match_quality:.2f} and peak E-field {peak_e:.1f} V/m.",
    )
