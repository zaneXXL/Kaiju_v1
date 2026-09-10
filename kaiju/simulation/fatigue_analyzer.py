from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


MATERIAL_SN = {
    "aluminum": {"sigma_f_mpa": 420.0, "b": -0.095, "endurance_limit_mpa": 95.0},
    "steel": {"sigma_f_mpa": 900.0, "b": -0.075, "endurance_limit_mpa": 260.0},
    "titanium": {"sigma_f_mpa": 780.0, "b": -0.082, "endurance_limit_mpa": 310.0},
    "pla": {"sigma_f_mpa": 62.0, "b": -0.12, "endurance_limit_mpa": 18.0},
}


@dataclass
class FatigueLifeResult:
    material: str
    cycles_to_failure: float
    requested_cycles: float
    damage_fraction: float
    safety_factor: float
    field_samples: list[dict[str, float]]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def predict_fatigue_life(
    *,
    stress_amplitude_mpa: float = 80.0,
    mean_stress_mpa: float = 15.0,
    material_key: str = "aluminum",
    requested_cycles: float = 1_000_000.0,
    samples: int = 64,
) -> FatigueLifeResult:
    material = MATERIAL_SN.get(str(material_key).lower(), MATERIAL_SN["aluminum"])
    stress_amplitude_mpa = max(float(stress_amplitude_mpa), 1e-6)
    mean_stress_mpa = max(float(mean_stress_mpa), 0.0)
    requested_cycles = max(float(requested_cycles), 1.0)
    corrected = stress_amplitude_mpa / max(1.0 - mean_stress_mpa / max(material["sigma_f_mpa"], 1.0), 0.2)
    if corrected <= material["endurance_limit_mpa"]:
        cycles = 1.0e9
    else:
        cycles = 0.5 * (corrected / material["sigma_f_mpa"]) ** (1.0 / material["b"])
    damage = requested_cycles / max(cycles, 1.0)
    safety = cycles / requested_cycles

    count = max(8, min(int(samples), 512))
    field = []
    for i in range(count):
        theta = 2.0 * math.pi * i / count
        local_stress = corrected * (0.72 + 0.28 * abs(math.sin(theta * 2.0)))
        local_cycles = 1.0e9 if local_stress <= material["endurance_limit_mpa"] else 0.5 * (local_stress / material["sigma_f_mpa"]) ** (1.0 / material["b"])
        field.append(
            {
                "u": round(math.cos(theta), 6),
                "v": round(math.sin(theta), 6),
                "stress_mpa": round(local_stress, 4),
                "life_cycles": round(local_cycles, 2),
            }
        )

    return FatigueLifeResult(
        material=str(material_key).lower(),
        cycles_to_failure=round(cycles, 2),
        requested_cycles=round(requested_cycles, 2),
        damage_fraction=round(damage, 8),
        safety_factor=round(safety, 4),
        field_samples=field,
        summary=f"Fatigue life is {cycles:.2e} cycles; damage={damage:.3g} for requested duty.",
    )
