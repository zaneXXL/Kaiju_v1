from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from geometry_client import GeometryGrpcClient
from knowledge_graph import load_knowledge_graph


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
