from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol


class ICellArray(Protocol):
    def to_payload(self) -> dict[str, Any]:
        ...


class ILatticeType(Protocol):
    def to_payload(self) -> dict[str, Any]:
        ...


class IBeamThickness(Protocol):
    def to_payload(self) -> dict[str, Any]:
        ...


@dataclass
class CellArray:
    mode: str = "regular"
    volume_type: str = "box"
    size_x_mm: float = 80.0
    size_y_mm: float = 60.0
    size_z_mm: float = 40.0
    cell_size_mm: float = 10.0
    noise: float = 0.0
    conformal_target_id: str = ""
    u_count: int = 8
    v_count: int = 6
    layers: int = 1

    def to_payload(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LatticeType:
    topology: str = "octet"
    connection_logic: str = "corner_center"
    spline_bias: float = 0.0
    anisotropy: float = 0.0

    def to_payload(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BeamThickness:
    mode: str = "constant"
    radius_mm: float = 1.2
    min_radius_mm: float = 0.8
    max_radius_mm: float = 1.8
    gradient_axis: str = "z"

    def to_payload(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AdvancedLatticeSpec:
    label: str = "reference_advanced_lattice"
    cell_array: CellArray = field(default_factory=CellArray)
    lattice_type: LatticeType = field(default_factory=LatticeType)
    beam_thickness: BeamThickness = field(default_factory=BeamThickness)
    material_key: str = "aluminum_7075_t6"

    @classmethod
    def from_dict(cls, payload: dict[str, Any] | None) -> "AdvancedLatticeSpec":
        payload = dict(payload or {})

        def section(name: str) -> dict[str, Any]:
            value = payload.get(name)
            return dict(value) if isinstance(value, dict) else payload

        cell = CellArray(**{key: value for key, value in section("cell_array").items() if key in CellArray.__dataclass_fields__})
        lattice = LatticeType(**{key: value for key, value in section("lattice_type").items() if key in LatticeType.__dataclass_fields__})
        beam = BeamThickness(**{key: value for key, value in section("beam_thickness").items() if key in BeamThickness.__dataclass_fields__})
        return cls(
            label=str(payload.get("label", "reference_advanced_lattice") or "reference_advanced_lattice"),
            cell_array=cell,
            lattice_type=lattice,
            beam_thickness=beam,
            material_key=str(payload.get("material_key", "aluminum_7075_t6") or "aluminum_7075_t6"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "cell_array": self.cell_array.to_payload(),
            "lattice_type": self.lattice_type.to_payload(),
            "beam_thickness": self.beam_thickness.to_payload(),
            "material_key": self.material_key,
        }


def design_advanced_lattice(spec: AdvancedLatticeSpec | dict[str, Any] | None = None) -> dict[str, Any]:
    spec = spec if isinstance(spec, AdvancedLatticeSpec) else AdvancedLatticeSpec.from_dict(spec)
    cell = spec.cell_array
    lattice = spec.lattice_type
    beam = spec.beam_thickness
    cells_x = max(1, round(cell.size_x_mm / max(cell.cell_size_mm, 1.0)))
    cells_y = max(1, round(cell.size_y_mm / max(cell.cell_size_mm, 1.0)))
    cells_z = max(1, round(cell.size_z_mm / max(cell.cell_size_mm, 1.0)))
    cell_count = cells_x * cells_y * cells_z
    topology_factor = {
        "grid": 3.0,
        "octet": 12.0,
        "tetrahedral": 8.0,
        "bcc": 8.0,
        "fcc": 14.0,
        "diamond": 10.0,
        "kelvin": 9.0,
        "voronoi": 7.0,
    }.get(lattice.topology.lower(), 6.0)
    relative_density = min(0.78, topology_factor * math.pi * beam.radius_mm**2 / max(cell.cell_size_mm**2, 1.0))
    beam_count = int(cell_count * topology_factor * 0.5)

    command_type = "lattice.conformal_array" if cell.conformal_target_id else "lattice.cell_array"
    params = {
        "label": spec.label,
        "cell_array": cell.to_payload(),
        "lattice_type_spec": lattice.to_payload(),
        "beam_thickness": beam.to_payload(),
        "lattice_type": lattice.topology,
        "cell_size_mm": cell.cell_size_mm,
        "beam_radius_mm": beam.radius_mm,
        "size_x_mm": cell.size_x_mm,
        "size_y_mm": cell.size_y_mm,
        "size_z_mm": cell.size_z_mm,
        "volume_type": cell.volume_type,
        "u_count": cell.u_count,
        "v_count": cell.v_count,
        "layers": cell.layers,
    }
    if cell.conformal_target_id:
        params["reference_shape_id"] = cell.conformal_target_id
        params["object_id"] = cell.conformal_target_id

    return {
        "module": "LatticeLibrary",
        "kind": "advanced_lattice",
        "spec": spec.to_dict(),
        "summary": f"{lattice.topology} {cell.mode} cell array with {cell_count:,} cells and estimated density {relative_density:.2f}.",
        "interfaces": {
            "ICellArray": cell.to_payload(),
            "ILatticeType": lattice.to_payload(),
            "IBeamThickness": beam.to_payload(),
        },
        "metrics": {
            "cell_count": cell_count,
            "beam_count_estimate": beam_count,
            "relative_density": round(relative_density, 4),
            "cells_xyz": [cells_x, cells_y, cells_z],
        },
        "commands": [{"type": command_type, "params": params}],
        "reference_sources": ["reference_libraries/LatticeLibrary"],
    }
