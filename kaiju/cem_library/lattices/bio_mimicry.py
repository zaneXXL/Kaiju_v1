from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class BiomimicryLattice:
    topology: str
    node_count: int
    beam_count: int
    relative_density: float
    nodes: list[dict[str, float]]
    beams: list[dict[str, Any]]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def generate_biomimicry_lattice(
    *,
    topology: str = "trabecular_bone",
    size_mm: float = 60.0,
    cell_size_mm: float = 8.0,
    relative_density: float = 0.22,
) -> BiomimicryLattice:
    topology = str(topology or "trabecular_bone").lower()
    size_mm = max(float(size_mm), 5.0)
    cell_size_mm = max(float(cell_size_mm), 1.0)
    relative_density = max(0.03, min(float(relative_density), 0.85))
    grid = max(2, min(int(round(size_mm / cell_size_mm)), 16))
    nodes = []
    for ix in range(grid):
        for iy in range(grid):
            for iz in range(grid):
                phase = ix * 0.73 + iy * 1.19 + iz * 1.61
                density_gate = 0.5 + 0.5 * math.sin(phase)
                if topology.startswith("wood"):
                    keep = iz % 2 == 0 or density_gate < relative_density
                elif topology.startswith("coral"):
                    keep = density_gate < relative_density * 1.6 or (ix + iy + iz) % 5 == 0
                else:
                    keep = density_gate < relative_density * 1.35 or abs(ix - iy) <= 1
                if keep:
                    nodes.append({"x": round((ix - grid / 2) * cell_size_mm, 5), "y": round((iy - grid / 2) * cell_size_mm, 5), "z": round((iz - grid / 2) * cell_size_mm, 5)})
    beams = []
    for i, a in enumerate(nodes):
        for j in range(i + 1, min(i + 10, len(nodes))):
            b = nodes[j]
            distance = math.dist((a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"]))
            if distance <= cell_size_mm * (1.52 if topology.startswith("trabecular") else 1.22):
                beams.append({"a": i, "b": j, "radius_mm": round(cell_size_mm * (0.045 + relative_density * 0.05), 5)})
    return BiomimicryLattice(
        topology=topology,
        node_count=len(nodes),
        beam_count=len(beams),
        relative_density=round(relative_density, 5),
        nodes=nodes[:1200],
        beams=beams[:2400],
        summary=f"{topology} lattice generated with {len(nodes)} nodes and {len(beams)} beams.",
    )
