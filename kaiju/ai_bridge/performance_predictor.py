from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from geometry_client import GeometryGrpcClient
from knowledge_graph import load_knowledge_graph

DEFAULT_PERFORMANCE_STORE = Path(__file__).resolve().parent / "performance_observations.json"
NUMERIC_FEATURES = (
    "length_mm",
    "width_mm",
    "height_mm",
    "wall_thickness_mm",
    "volume_cubic_mm",
    "mass_g",
    "load_n",
    "rib_count",
    "hole_count",
    "lattice_density",
    "infill_density",
)
TARGET_KEYS = (
    "max_stress_mpa",
    "peak_stress_mpa",
    "displacement_mm",
    "mass_g",
    "safety_factor",
    "drag_coefficient",
    "pressure_drop_pa",
    "temperature_delta_c",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _coerce_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _deep_numeric(data: dict[str, Any], *keys: str, default: float = 0.0) -> float:
    for key in keys:
        if key in data:
            return _coerce_float(data.get(key), default)
    return default


def _normalize_key(value: str) -> str:
    return str(value or "").strip().lower().replace(" ", "_").replace("-", "_")


def extract_design_features(design_params: dict[str, Any] | None) -> dict[str, float]:
    """Convert loose design params into stable numeric features for ML-lite prediction."""

    params = design_params or {}
    bounds = params.get("bounds") if isinstance(params.get("bounds"), dict) else {}
    size = params.get("size") if isinstance(params.get("size"), dict) else {}
    volume = _deep_numeric(params, "volume_cubic_mm", "volumeCubicMm", "volume_mm3", default=0.0)
    length = _deep_numeric(params, "length_mm", "length", default=0.0)
    width = _deep_numeric(params, "width_mm", "width", default=0.0)
    height = _deep_numeric(params, "height_mm", "height", default=0.0)
    if bounds:
        min_pt = bounds.get("min", {}) if isinstance(bounds.get("min"), dict) else {}
        max_pt = bounds.get("max", {}) if isinstance(bounds.get("max"), dict) else {}
        length = length or abs(_coerce_float(max_pt.get("x")) - _coerce_float(min_pt.get("x")))
        width = width or abs(_coerce_float(max_pt.get("y")) - _coerce_float(min_pt.get("y")))
        height = height or abs(_coerce_float(max_pt.get("z")) - _coerce_float(min_pt.get("z")))
    if size:
        length = length or _deep_numeric(size, "x", "length", default=0.0)
        width = width or _deep_numeric(size, "y", "width", default=0.0)
        height = height or _deep_numeric(size, "z", "height", default=0.0)
    if not volume and length and width and height:
        volume = length * width * height
    wall = _deep_numeric(params, "wall_thickness_mm", "wall_mm", "thickness_mm", "thickness", default=2.0)
    mass = _deep_numeric(params, "mass_g", "estimated_mass_g", default=0.0)
    if not mass and volume:
        density = _deep_numeric(params, "density_g_cm3", default=1.24)
        mass = volume / 1000.0 * density
    return {
        "length_mm": length or 50.0,
        "width_mm": width or 30.0,
        "height_mm": height or 10.0,
        "wall_thickness_mm": wall,
        "volume_cubic_mm": volume or 15000.0,
        "mass_g": mass or 18.6,
        "load_n": _deep_numeric(params, "load_n", "load_force_n", "force_n", default=500.0),
        "rib_count": _deep_numeric(params, "rib_count", "ribs", default=0.0),
        "hole_count": _deep_numeric(params, "hole_count", "holes", "mounting_holes", default=0.0),
        "lattice_density": _deep_numeric(params, "lattice_density", "relative_density", default=0.0),
        "infill_density": _deep_numeric(params, "infill_density", "infill", default=0.0),
    }


def extract_targets(sim_result: dict[str, Any] | None) -> dict[str, float]:
    result = sim_result or {}
    targets: dict[str, float] = {}
    for key in TARGET_KEYS:
        if key in result:
            targets["max_stress_mpa" if key == "peak_stress_mpa" else key] = _coerce_float(result.get(key))
    if "passed" in result and "safety_factor" not in targets:
        targets["safety_factor"] = 1.4 if bool(result.get("passed")) else 0.75
    return targets


@dataclass
class PerformanceObservation:
    design_id: str
    features: dict[str, float]
    targets: dict[str, float]
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "PerformanceObservation":
        return cls(
            design_id=str(payload.get("design_id", "")),
            features={str(k): _coerce_float(v) for k, v in dict(payload.get("features") or {}).items()},
            targets={str(k): _coerce_float(v) for k, v in dict(payload.get("targets") or {}).items()},
            metadata=dict(payload.get("metadata") or {}),
            created_at=str(payload.get("created_at", _utc_now())),
        )


@dataclass
class PredictionEnvelope:
    predictions: dict[str, float]
    confidence: float
    intervals: dict[str, dict[str, float]]
    warnings: list[str] = field(default_factory=list)
    neighbors: list[dict[str, Any]] = field(default_factory=list)
    sensitivity: dict[str, dict[str, float]] = field(default_factory=dict)
    sample_count: int = 0
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PerformancePredictor:
    """ML-lite predictor using persistent observations, k-NN, and simple sensitivity slopes."""

    def __init__(self, store_path: str | Path | None = None) -> None:
        self.store_path = Path(store_path) if store_path else DEFAULT_PERFORMANCE_STORE
        self.observations: list[PerformanceObservation] = []
        self.training_runs = 0
        self.load()

    def load(self) -> None:
        if not self.store_path.exists():
            self.observations = []
            return
        try:
            payload = json.loads(self.store_path.read_text(encoding="utf-8"))
            self.training_runs = int(payload.get("training_runs", 0) or 0)
            self.observations = [
                PerformanceObservation.from_dict(item)
                for item in payload.get("observations", [])
                if isinstance(item, dict)
            ]
        except Exception:
            self.observations = []

    def save(self) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": "phase7.performance_predictor.v1",
            "training_runs": self.training_runs,
            "observations": [item.to_dict() for item in self.observations],
        }
        self.store_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def add_observation(
        self,
        design_id: str,
        design_params: dict[str, Any] | None,
        sim_result: dict[str, Any] | None,
        metadata: dict[str, Any] | None = None,
    ) -> PerformanceObservation:
        observation = PerformanceObservation(
            design_id=str(design_id or f"design_{len(self.observations) + 1:04d}"),
            features=extract_design_features(design_params),
            targets=extract_targets(sim_result),
            metadata=dict(metadata or {}),
        )
        if observation.targets:
            self.observations.append(observation)
            self.save()
        return observation

    def _feature_scale(self, key: str) -> float:
        values = [abs(item.features.get(key, 0.0)) for item in self.observations]
        values.append(1.0)
        return max(values)

    def _distance(self, features: dict[str, float], item: PerformanceObservation) -> float:
        total = 0.0
        for key in NUMERIC_FEATURES:
            scale = self._feature_scale(key)
            delta = (features.get(key, 0.0) - item.features.get(key, 0.0)) / max(scale, 1.0)
            total += delta * delta
        return math.sqrt(total)

    def _heuristic_prediction(self, features: dict[str, float]) -> dict[str, float]:
        volume = max(features.get("volume_cubic_mm", 1.0), 1.0)
        wall = max(features.get("wall_thickness_mm", 1.0), 0.1)
        length = max(features.get("length_mm", 1.0), 1.0)
        height = max(features.get("height_mm", 1.0), 1.0)
        load = max(features.get("load_n", 1.0), 1.0)
        rib_factor = 1.0 + 0.075 * features.get("rib_count", 0.0)
        hole_penalty = 1.0 + 0.045 * features.get("hole_count", 0.0)
        slenderness = length / max(height, 1.0)
        stress = (load * slenderness * hole_penalty) / max(wall * math.sqrt(volume), 1.0) * 18.0 / rib_factor
        displacement = load * length / max(volume * wall * rib_factor, 1.0) * 1.7
        mass = features.get("mass_g") or volume / 1000.0 * 1.24
        safety_factor = max(0.1, 260.0 / max(stress, 1.0))
        return {
            "max_stress_mpa": round(stress, 4),
            "displacement_mm": round(displacement, 4),
            "mass_g": round(mass, 4),
            "safety_factor": round(safety_factor, 4),
        }

    def _ranked_neighbors(self, features: dict[str, float], k: int) -> list[tuple[PerformanceObservation, float]]:
        ranked = [(item, self._distance(features, item)) for item in self.observations if item.targets]
        ranked.sort(key=lambda pair: pair[1])
        return ranked[: max(1, int(k))]

    def _intervals(self, neighbors: list[tuple[PerformanceObservation, float]], predictions: dict[str, float]) -> dict[str, dict[str, float]]:
        intervals: dict[str, dict[str, float]] = {}
        for key, value in predictions.items():
            samples = [item.targets[key] for item, _ in neighbors if key in item.targets]
            if len(samples) <= 1:
                spread = abs(value) * 0.22 + 1.0
            else:
                avg = sum(samples) / len(samples)
                spread = math.sqrt(sum((sample - avg) ** 2 for sample in samples) / (len(samples) - 1))
            intervals[key] = {"low": round(value - spread, 4), "high": round(value + spread, 4)}
        return intervals

    def sensitivity(self, target_key: str = "max_stress_mpa") -> dict[str, dict[str, float]]:
        result: dict[str, dict[str, float]] = {}
        samples = [item for item in self.observations if target_key in item.targets]
        if len(samples) < 3:
            return result
        target_values = [item.targets[target_key] for item in samples]
        mean_y = sum(target_values) / len(target_values)
        for key in NUMERIC_FEATURES:
            values = [item.features.get(key, 0.0) for item in samples]
            mean_x = sum(values) / len(values)
            denom = sum((value - mean_x) ** 2 for value in values)
            if denom <= 0:
                continue
            slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(values, target_values)) / denom
            result[key] = {"target": target_key, "slope": round(slope, 6)}
        return result

    def predict(self, design_params: dict[str, Any] | None, *, k: int = 5) -> PredictionEnvelope:
        features = extract_design_features(design_params)
        heuristic = self._heuristic_prediction(features)
        warnings: list[str] = []
        if not self.observations:
            warnings.append("No learned observations yet; using engineering heuristics only.")
            return PredictionEnvelope(
                predictions=heuristic,
                confidence=0.24,
                intervals=self._intervals([], heuristic),
                warnings=warnings,
                sample_count=0,
                summary="Prediction uses baseline engineering heuristics. Run simulations to improve confidence.",
            )
        neighbors = self._ranked_neighbors(features, k)
        predictions: dict[str, float] = dict(heuristic)
        all_targets = sorted({key for item, _ in neighbors for key in item.targets.keys()})
        for target in all_targets:
            weighted_sum = 0.0
            weight_total = 0.0
            for item, distance in neighbors:
                if target not in item.targets:
                    continue
                weight = 1.0 / (distance + 0.06)
                weighted_sum += item.targets[target] * weight
                weight_total += weight
            if weight_total > 0:
                predictions[target] = round(weighted_sum / weight_total, 4)
        nearest_distance = neighbors[0][1] if neighbors else 1.0
        similarity_score = 1.0 / (1.0 + nearest_distance)
        sample_score = min(1.0, len(self.observations) / 18.0)
        confidence = min(0.95, 0.28 + 0.46 * similarity_score + 0.21 * sample_score)
        if predictions.get("safety_factor", 2.0) < 1.15:
            warnings.append("This design is predicted to be near or below safety factor targets.")
        if predictions.get("max_stress_mpa", 0.0) > _coerce_float((design_params or {}).get("allowable_stress_mpa"), 320.0):
            warnings.append("Predicted stress may exceed allowable stress before FEA.")
        summary = (
            f"Predicted stress {predictions.get('max_stress_mpa', 0.0):.1f} MPa, "
            f"displacement {predictions.get('displacement_mm', 0.0):.3f} mm, "
            f"confidence {confidence:.0%} from {len(self.observations)} learned run(s)."
        )
        return PredictionEnvelope(
            predictions=predictions,
            confidence=round(confidence, 4),
            intervals=self._intervals(neighbors, predictions),
            warnings=warnings,
            neighbors=[
                {"design_id": item.design_id, "distance": round(distance, 5), "targets": item.targets}
                for item, distance in neighbors
            ],
            sensitivity=self.sensitivity("max_stress_mpa"),
            sample_count=len(self.observations),
            summary=summary,
        )

    def confidence_for(self, prediction: dict[str, Any] | PredictionEnvelope) -> float:
        if isinstance(prediction, PredictionEnvelope):
            return float(prediction.confidence)
        if isinstance(prediction, dict):
            if "confidence" in prediction:
                return _coerce_float(prediction.get("confidence"), 0.0)
            if "sample_count" in prediction:
                return min(0.94, 0.24 + _coerce_float(prediction.get("sample_count")) / 24.0)
        return 0.0

    def retrain(self, force: bool = False) -> dict[str, Any]:
        if force or self.observations:
            self.training_runs += 1
            self.save()
        return {
            "status": "trained" if self.observations else "empty",
            "training_runs": self.training_runs,
            "sample_count": len(self.observations),
            "features": list(NUMERIC_FEATURES),
            "targets": sorted({key for item in self.observations for key in item.targets}),
        }


@dataclass
class PerformanceReport:
    status: str
    summary: str
    predictions: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "summary": self.summary,
            "predictions": dict(self.predictions),
            "warnings": list(self.warnings),
        }


def _coerce_profile(meta: dict[str, Any], key: str) -> dict[str, Any]:
    profile = meta.get(key, {})
    return profile if isinstance(profile, dict) else {}


async def predict_performance(
    shape_id: str,
    meta: dict[str, Any] | None = None,
    geometry_port: int = 5050,
) -> PerformanceReport:
    meta = meta or {}
    kg = load_knowledge_graph()
    material = _coerce_profile(meta, "material_profile")
    process = _coerce_profile(meta, "manufacturing_profile")
    warnings: list[str] = []

    async with GeometryGrpcClient(port=geometry_port) as client:
        props = await client.get_properties(shape_id)

    bounds = props.properties.bounds
    size_x = max(0.0, bounds.max.x - bounds.min.x)
    size_y = max(0.0, bounds.max.y - bounds.min.y)
    size_z = max(0.0, bounds.max.z - bounds.min.z)
    bbox_volume = size_x * size_y * size_z
    volume_mm3 = float(props.properties.volume_cubic_mm)
    volume_cm3 = volume_mm3 / 1000.0
    occupancy = volume_mm3 / bbox_volume if bbox_volume > 0 else 0.0

    if not material:
        fallback = kg.get_material("pla") if hasattr(kg, "get_material") else None
        material = fallback.to_dict() if hasattr(fallback, "to_dict") else {}
        warnings.append("No material was specified; predictor fell back to PLA-like defaults.")

    if not process:
        fallback = kg.get_process("fdm") if hasattr(kg, "get_process") else None
        process = fallback.to_dict() if hasattr(fallback, "to_dict") else {}
        warnings.append("No manufacturing process was specified; predictor fell back to FDM-like defaults.")

    density = float(material.get("density_g_cm3", 1.24) or 1.24)
    yield_strength = float(material.get("yield_strength_mpa", 45.0) or 45.0)
    youngs_modulus = float(material.get("youngs_modulus_gpa", 2.5) or 2.5)
    conductivity = float(material.get("thermal_conductivity_w_mk", 0.19) or 0.19)
    specific_heat = float(material.get("specific_heat_j_gk", 1.0) or 1.0)
    material_cost = float(material.get("cost_per_cm3_usd", 0.08) or 0.08)
    throughput = float(process.get("throughput_cm3_per_hr", 12.0) or 12.0)
    machine_rate = float(process.get("machine_rate_usd_per_hr", 3.5) or 3.5)
    safety_factor = float(material.get("design_safety_factor", 2.0) or 2.0)
    anisotropy_penalty = float(material.get("anisotropy_penalty", 1.0) or 1.0)
    anisotropy_z_penalty = float(process.get("anisotropy_z_penalty", 1.0) or 1.0)

    mass_g = volume_cm3 * density
    center_estimate = {
        "x_mm": round((bounds.min.x + bounds.max.x) / 2.0, 3),
        "y_mm": round((bounds.min.y + bounds.max.y) / 2.0, 3),
        "z_mm": round((bounds.min.z + bounds.max.z) / 2.0, 3),
    }

    max_dim = max(size_x, size_y, size_z, 0.1)
    avg_cross_section_mm2 = volume_mm3 / max_dim
    estimated_load_n = avg_cross_section_mm2 * yield_strength / max(safety_factor, 1.0) * max(occupancy, 0.2)
    stiffness_index = (avg_cross_section_mm2 * youngs_modulus * 1000.0) / max(max_dim, 0.1)
    stiffness_index /= max(anisotropy_penalty * anisotropy_z_penalty, 0.1)
    buckling_risk_index = (max_dim / max((avg_cross_section_mm2 ** 0.5), 0.1)) / max(occupancy, 0.2)

    bbox_surface_area = 2.0 * ((size_x * size_y) + (size_x * size_z) + (size_y * size_z))
    complexity_factor = 1.0 + max(0.0, (1.0 - occupancy)) * 0.75
    thermal_spreading_index = conductivity * (bbox_surface_area / 100.0) * complexity_factor
    thermal_mass_index = mass_g * specific_heat

    build_time_hr = volume_cm3 / max(throughput, 0.1)
    manufacturing_cost_usd = (volume_cm3 * material_cost) + (build_time_hr * machine_rate)
    cost_breakdown = {
        "material_usd": round(volume_cm3 * material_cost, 2),
        "machine_usd": round(build_time_hr * machine_rate, 2),
    }

    status = "ok"
    if estimated_load_n < 100.0:
        status = "review"
        warnings.append("Estimated load capacity is modest; verify with simulation before fabrication.")
    if build_time_hr > 10.0:
        warnings.append("Predicted build time is long; consider a faster process or a lighter design.")
    if buckling_risk_index > 10.0:
        warnings.append("Geometry is slender relative to section area; buckling risk may dominate.")

    material_key = str(material.get("key", ""))
    process_key = str(process.get("key", ""))
    compatible = {profile.key for profile in kg.compatible_processes(material_key)} if material_key and hasattr(kg, "compatible_processes") else set()
    if compatible and process_key and process_key not in compatible:
        status = "review"
        warnings.append(f"Process '{process_key}' is not a preferred match for material '{material_key}'.")

    summary = (
        f"Estimated mass {mass_g:.2f} g, load capacity {estimated_load_n:.0f} N, "
        f"thermal index {thermal_spreading_index:.2f}, stiffness index {stiffness_index:.1f}, "
        f"manufacturing cost ${manufacturing_cost_usd:.2f}."
    )

    return PerformanceReport(
        status=status,
        summary=summary,
        predictions={
            "shape_id": shape_id,
            "volume_cubic_mm": round(volume_mm3, 3),
            "mass_g": round(mass_g, 3),
            "center_of_mass_estimate_mm": center_estimate,
            "occupancy_ratio": round(occupancy, 4),
            "estimated_load_capacity_n": round(estimated_load_n, 2),
            "stiffness_index": round(stiffness_index, 2),
            "buckling_risk_index": round(buckling_risk_index, 3),
            "thermal_spreading_index": round(thermal_spreading_index, 3),
            "thermal_mass_index": round(thermal_mass_index, 3),
            "manufacturing_cost_usd": round(manufacturing_cost_usd, 2),
            "cost_breakdown_usd": cost_breakdown,
            "build_time_hr": round(build_time_hr, 2),
            "material": material.get("key", ""),
            "process": process.get("key", ""),
        },
        warnings=warnings,
    )


def performance_frontend_payload(report: PerformanceReport, shape_id: str) -> dict[str, Any]:
    payload = report.to_dict()
    payload["shape_id"] = shape_id
    return {
        "type": "performance_report",
        "shapeId": shape_id,
        "report": payload,
    }
