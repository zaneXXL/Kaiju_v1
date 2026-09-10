from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


MATERIAL_ALPHA = {
    "aluminum": 23.0e-6,
    "steel": 12.0e-6,
    "titanium": 8.6e-6,
    "inconel": 13.0e-6,
    "pla": 68.0e-6,
}


@dataclass
class DistortionPrediction:
    material: str
    max_distortion_mm: float
    recommended_scale_compensation: dict[str, float]
    offset_samples: list[dict[str, float]]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def predict_distortion(
    *,
    material_key: str = "aluminum",
    build_height_mm: float = 80.0,
    bed_temperature_c: float = 25.0,
    heat_treatment_c: float = 180.0,
    residual_stress_mpa: float = 90.0,
    samples: int = 80,
) -> DistortionPrediction:
    material = str(material_key).lower()
    alpha = MATERIAL_ALPHA.get(material, MATERIAL_ALPHA["aluminum"])
    height = max(float(build_height_mm), 1.0)
    delta_t = max(float(heat_treatment_c) - float(bed_temperature_c), 0.0)
    stress_factor = max(float(residual_stress_mpa), 0.0) / 250.0
    max_distortion = height * alpha * delta_t * (1.0 + stress_factor * 0.65)
    count = max(8, min(int(samples), 512))
    offsets = []
    for i in range(count):
        z = i / max(count - 1, 1)
        curl = max_distortion * (math.sin(z * math.pi) ** 1.4)
        offsets.append({"z": round(z, 5), "dx_mm": round(curl * 0.55, 6), "dy_mm": round(-curl * 0.35, 6), "dz_mm": round(curl, 6)})
    return DistortionPrediction(
        material=material,
        max_distortion_mm=round(max_distortion, 6),
        recommended_scale_compensation={
            "x": round(1.0 - max_distortion / max(height * 10.0, 1.0), 8),
            "y": round(1.0 + max_distortion / max(height * 14.0, 1.0), 8),
            "z": round(1.0 - max_distortion / max(height * 8.0, 1.0), 8),
        },
        offset_samples=offsets,
        summary=f"Predicted max print distortion {max_distortion:.3f} mm for {material}.",
    )
