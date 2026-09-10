from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class TopologyIteration:
    iteration: int
    volume_fraction: float
    compliance_proxy: float
    density_min: float
    density_mean: float
    density_max: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TopologyOptimizationResult:
    density_field_path: str
    iterations: list[TopologyIteration] = field(default_factory=list)
    target_volume_fraction: float = 0.35
    final_volume_fraction: float = 0.0
    retained_sample_count: int = 0
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["iterations"] = [item.to_dict() for item in self.iterations]
        return data


class TopologyOptimizer:
    """SIMP-style density optimizer for voxel/scalar-field handoff.

    This is intentionally solver-light: it consumes a stress scalar field from
    FEA and produces a density scalar field the C# FieldEngine can use for
    material retention/removal. High-stress regions retain material, low-stress
    regions are iteratively eroded toward the requested volume fraction.
    """

    def __init__(self, work_root: str | Path | None = None) -> None:
        self.work_root = Path(work_root or (PROJECT_ROOT / "outputs" / "simulation_results" / "topology"))
        self.work_root.mkdir(parents=True, exist_ok=True)

    def optimize_from_stress_field(
        self,
        stress_field: str | Path | dict[str, Any] | list[dict[str, Any]],
        job_name: str = "topology_case",
        volume_fraction: float = 0.35,
        iterations: int = 30,
        penalization: float = 3.0,
        min_density: float = 0.05,
        move_limit: float = 0.18,
    ) -> TopologyOptimizationResult:
        samples = self._load_samples(stress_field)
        if not samples:
            raise ValueError(
                "Topology optimization requires a real stress scalar field. "
                "Run FEA first or pass a field payload with non-empty samples."
            )

        volume_fraction = max(0.05, min(float(volume_fraction), 0.95))
        iterations = max(1, min(int(iterations), 250))
        penalization = max(1.0, float(penalization))
        min_density = max(0.001, min(float(min_density), 0.5))
        move_limit = max(0.01, min(float(move_limit), 0.5))

        stresses = [max(0.0, float(sample.get("value", 0.0))) for sample in samples]
        min_stress = min(stresses) if stresses else 0.0
        max_stress = max(stresses) if stresses else 1.0
        span = max(max_stress - min_stress, 1e-9)
        normalized_stress = [(value - min_stress) / span for value in stresses]
        densities = [volume_fraction for _sample in samples]
        history: list[TopologyIteration] = []

        for iteration in range(1, iterations + 1):
            targets = [
                min_density + (1.0 - min_density) * (stress_value ** (1.0 / penalization))
                for stress_value in normalized_stress
            ]
            densities = [
                max(min_density, min(1.0, density + max(-move_limit, min(move_limit, target - density))))
                for density, target in zip(densities, targets)
            ]
            densities = self._rescale_to_volume_fraction(densities, volume_fraction, min_density)
            compliance = sum(
                stress / max(density ** penalization, 1e-9)
                for stress, density in zip(stresses, densities)
            ) / max(len(densities), 1)
            history.append(
                TopologyIteration(
                    iteration=iteration,
                    volume_fraction=sum(densities) / len(densities),
                    compliance_proxy=compliance,
                    density_min=min(densities),
                    density_mean=sum(densities) / len(densities),
                    density_max=max(densities),
                )
            )

        field_samples = []
        for sample, density, stress in zip(samples, densities, stresses):
            field_samples.append(
                {
                    "position": sample.get("position", {"x": 0.0, "y": 0.0, "z": 0.0}),
                    "value": density,
                    "density": density,
                    "source_stress": stress,
                    "normalized": (density - min_density) / max(1.0 - min_density, 1e-9),
                    "retain": density >= volume_fraction,
                }
            )

        work_dir = self.work_root / job_name
        work_dir.mkdir(parents=True, exist_ok=True)
        density_path = work_dir / f"{job_name}_density_field.json"
        payload = {
            "name": "optimized_density",
            "field_type": "density",
            "unit": "fraction",
            "target_volume_fraction": volume_fraction,
            "final_volume_fraction": sum(densities) / len(densities),
            "for_engine": "Kaiju FieldEngine",
            "samples": field_samples,
        }
        density_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        final_volume = sum(densities) / len(densities)
        summary = (
            f"SIMP topology optimization completed in {iterations} iterations. "
            f"Target volume {volume_fraction:.2f}, final volume {final_volume:.2f}."
        )
        return TopologyOptimizationResult(
            density_field_path=str(density_path),
            iterations=history,
            target_volume_fraction=volume_fraction,
            final_volume_fraction=final_volume,
            retained_sample_count=sum(1 for density in densities if density >= volume_fraction),
            summary=summary,
        )

    @staticmethod
    def _rescale_to_volume_fraction(
        densities: list[float],
        volume_fraction: float,
        min_density: float,
    ) -> list[float]:
        if not densities:
            return densities
        for _ in range(20):
            mean = sum(densities) / len(densities)
            if abs(mean - volume_fraction) < 1e-5:
                break
            scale = volume_fraction / max(mean, 1e-9)
            densities = [max(min_density, min(1.0, density * scale)) for density in densities]
        return densities

    @staticmethod
    def _load_samples(stress_field: str | Path | dict[str, Any] | list[dict[str, Any]]) -> list[dict[str, Any]]:
        data: Any = stress_field
        if isinstance(stress_field, (str, Path)):
            path = Path(stress_field)
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
            else:
                return []
        if isinstance(data, dict):
            samples = data.get("samples", [])
        else:
            samples = data
        if not isinstance(samples, list):
            return []
        normalized = []
        for index, sample in enumerate(samples):
            if not isinstance(sample, dict):
                continue
            position = sample.get("position")
            if not isinstance(position, dict):
                position = {"x": float(index), "y": 0.0, "z": 0.0}
            normalized.append({
                "position": {
                    "x": float(position.get("x", 0.0) or 0.0),
                    "y": float(position.get("y", 0.0) or 0.0),
                    "z": float(position.get("z", 0.0) or 0.0),
                },
                "value": float(sample.get("value", sample.get("stress", 0.0)) or 0.0),
            })
        return normalized

def optimize_topology(*args: Any, **kwargs: Any) -> TopologyOptimizationResult:
    return TopologyOptimizer().optimize_from_stress_field(*args, **kwargs)
