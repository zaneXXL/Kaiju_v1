from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class ModalAnalysisResult:
    natural_frequencies_hz: list[float]
    damping_ratio: float
    excitation_hz: float
    resonance_risk: str
    critical_mode: int
    mode_shapes: list[dict[str, Any]]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def run_modal_analysis(
    *,
    mass_kg: float = 1.0,
    stiffness_n_m: float = 1_000_000.0,
    damping_ratio: float = 0.025,
    num_modes: int = 6,
    excitation_hz: float = 0.0,
) -> ModalAnalysisResult:
    mass_kg = max(float(mass_kg), 1e-6)
    stiffness_n_m = max(float(stiffness_n_m), 1.0)
    damping_ratio = max(0.0, min(float(damping_ratio), 0.35))
    num_modes = max(1, min(int(num_modes), 16))
    excitation_hz = max(float(excitation_hz), 0.0)

    base = math.sqrt(stiffness_n_m / mass_kg) / (2.0 * math.pi)
    frequencies = [round(base * (mode + 1) ** 1.72, 3) for mode in range(num_modes)]
    if excitation_hz:
        critical_index = min(range(num_modes), key=lambda idx: abs(frequencies[idx] - excitation_hz))
        distance = abs(frequencies[critical_index] - excitation_hz) / max(frequencies[critical_index], 1.0)
        risk = "high" if distance < 0.05 else "medium" if distance < 0.15 else "low"
    else:
        critical_index = 0
        risk = "unexcited"

    mode_shapes = []
    for idx, freq in enumerate(frequencies, start=1):
        samples = [
            {
                "x": round(t / 7.0, 4),
                "y": round(math.sin(t * idx * math.pi / 7.0) * 0.08 * idx, 6),
                "z": round(math.cos(t * idx * math.pi / 7.0) * 0.04 * idx, 6),
            }
            for t in range(8)
        ]
        mode_shapes.append({"mode": idx, "frequency_hz": freq, "samples": samples})

    return ModalAnalysisResult(
        natural_frequencies_hz=frequencies,
        damping_ratio=round(damping_ratio, 5),
        excitation_hz=round(excitation_hz, 3),
        resonance_risk=risk,
        critical_mode=critical_index + 1,
        mode_shapes=mode_shapes,
        summary=f"Modal analysis found {num_modes} modes. Critical mode {critical_index + 1}: {risk} resonance risk.",
    )
