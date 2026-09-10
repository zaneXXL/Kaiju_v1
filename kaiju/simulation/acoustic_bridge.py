from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class AcousticSolution:
    frequency_hz: float
    source_spl_db: float
    insertion_loss_db: float
    resonant_modes_hz: list[float]
    spl_samples: list[dict[str, float]]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def solve_acoustics(
    *,
    frequency_hz: float = 1000.0,
    source_spl_db: float = 92.0,
    cavity_volume_l: float = 2.0,
    baffle_count: int = 3,
    samples: int = 80,
) -> AcousticSolution:
    frequency_hz = max(float(frequency_hz), 1.0)
    source_spl_db = float(source_spl_db)
    cavity_volume_l = max(float(cavity_volume_l), 0.05)
    baffle_count = max(0, int(baffle_count))
    speed = 343.0
    characteristic = (cavity_volume_l / 1000.0) ** (1.0 / 3.0)
    resonant_modes = [round(speed * (idx + 1) / max(2.0 * characteristic, 1e-6), 2) for idx in range(4)]
    proximity = min(abs(frequency_hz - mode) / max(mode, 1.0) for mode in resonant_modes)
    insertion_loss = max(0.0, 4.5 * baffle_count - 12.0 * max(0.0, 0.08 - proximity))
    count = max(8, min(int(samples), 512))
    spl = []
    for i in range(count):
        x = i / max(count - 1, 1)
        standing = abs(math.sin(2.0 * math.pi * frequency_hz / speed * x * characteristic))
        value = source_spl_db - insertion_loss + standing * 6.0 - x * 2.5
        spl.append({"x": round(x, 5), "spl_db": round(value, 4), "pressure_pa": round(20e-6 * 10 ** (value / 20.0), 6)})
    return AcousticSolution(
        frequency_hz=round(frequency_hz, 3),
        source_spl_db=round(source_spl_db, 3),
        insertion_loss_db=round(insertion_loss, 3),
        resonant_modes_hz=resonant_modes,
        spl_samples=spl,
        summary=f"Acoustic BEM surrogate predicts {insertion_loss:.1f} dB insertion loss at {frequency_hz:.0f} Hz.",
    )
