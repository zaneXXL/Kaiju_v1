from __future__ import annotations

import math
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from statistics import fmean
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
VENDOR_GMSH = PROJECT_ROOT / "vendor" / "gmsh"
if str(VENDOR_GMSH) not in sys.path:
    sys.path.insert(0, str(VENDOR_GMSH))

import gmsh  # type: ignore


@dataclass
class MeshQualityReport:
    mesh_path: str
    element_path: str
    node_count: int
    element_count: int
    min_quality: float
    mean_quality: float
    max_quality: float
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class MeshDataset:
    nodes: dict[int, tuple[float, float, float]]
    tetrahedra: list[tuple[int, int, int, int, int]]


class GmshBridge:
    def __init__(self, work_root: Path | None = None) -> None:
        self.work_root = work_root or (PROJECT_ROOT / "outputs" / "simulation_results")
        self.work_root.mkdir(parents=True, exist_ok=True)

    def _configure_meshing(self, mesh_size_mm: float) -> None:
        gmsh.option.setNumber("General.Terminal", 1)
        gmsh.option.setNumber("Mesh.MeshSizeMin", mesh_size_mm)
        gmsh.option.setNumber("Mesh.MeshSizeMax", mesh_size_mm)
        gmsh.option.setNumber("Mesh.Algorithm3D", 4)
        gmsh.option.setNumber("Mesh.Optimize", 1)

    def _import_stl_as_geometry(self, stl_path: Path, surface_angle_deg: float) -> list[int]:
        gmsh.merge(str(stl_path))
        gmsh.model.mesh.classifySurfaces(
            math.radians(surface_angle_deg),
            True,
            True,
            math.pi,
        )
        gmsh.model.mesh.createGeometry()
        surfaces = gmsh.model.getEntities(2)
        surface_tags = [tag for _dim, tag in surfaces]
        if not surface_tags:
            raise RuntimeError("No triangulated surfaces were recovered from the STL during meshing.")
        return surface_tags

    @staticmethod
    def _surface_bounds(surface_tags: list[int]) -> tuple[float, float, float, float, float, float]:
        mins = [float("inf"), float("inf"), float("inf")]
        maxs = [float("-inf"), float("-inf"), float("-inf")]
        for tag in surface_tags:
            xmin, ymin, zmin, xmax, ymax, zmax = gmsh.model.getBoundingBox(2, tag)
            mins[0] = min(mins[0], xmin)
            mins[1] = min(mins[1], ymin)
            mins[2] = min(mins[2], zmin)
            maxs[0] = max(maxs[0], xmax)
            maxs[1] = max(maxs[1], ymax)
            maxs[2] = max(maxs[2], zmax)
        return mins[0], mins[1], mins[2], maxs[0], maxs[1], maxs[2]

    @staticmethod
    def _add_box_shell(
        xmin: float,
        ymin: float,
        zmin: float,
        xmax: float,
        ymax: float,
        zmax: float,
    ) -> list[int]:
        p000 = gmsh.model.geo.addPoint(xmin, ymin, zmin)
        p100 = gmsh.model.geo.addPoint(xmax, ymin, zmin)
        p110 = gmsh.model.geo.addPoint(xmax, ymax, zmin)
        p010 = gmsh.model.geo.addPoint(xmin, ymax, zmin)
        p001 = gmsh.model.geo.addPoint(xmin, ymin, zmax)
        p101 = gmsh.model.geo.addPoint(xmax, ymin, zmax)
        p111 = gmsh.model.geo.addPoint(xmax, ymax, zmax)
        p011 = gmsh.model.geo.addPoint(xmin, ymax, zmax)

        l1 = gmsh.model.geo.addLine(p000, p100)
        l2 = gmsh.model.geo.addLine(p100, p110)
        l3 = gmsh.model.geo.addLine(p110, p010)
        l4 = gmsh.model.geo.addLine(p010, p000)
        l5 = gmsh.model.geo.addLine(p001, p101)
        l6 = gmsh.model.geo.addLine(p101, p111)
        l7 = gmsh.model.geo.addLine(p111, p011)
        l8 = gmsh.model.geo.addLine(p011, p001)
        l9 = gmsh.model.geo.addLine(p000, p001)
        l10 = gmsh.model.geo.addLine(p100, p101)
        l11 = gmsh.model.geo.addLine(p110, p111)
        l12 = gmsh.model.geo.addLine(p010, p011)

        bottom = gmsh.model.geo.addPlaneSurface([gmsh.model.geo.addCurveLoop([l1, l2, l3, l4])])
        top = gmsh.model.geo.addPlaneSurface([gmsh.model.geo.addCurveLoop([l5, l6, l7, l8])])
        xmin_face = gmsh.model.geo.addPlaneSurface([gmsh.model.geo.addCurveLoop([-l4, l12, l8, -l9])])
        xmax_face = gmsh.model.geo.addPlaneSurface([gmsh.model.geo.addCurveLoop([l10, l6, -l11, -l2])])
        ymin_face = gmsh.model.geo.addPlaneSurface([gmsh.model.geo.addCurveLoop([l9, l5, -l10, -l1])])
        ymax_face = gmsh.model.geo.addPlaneSurface([gmsh.model.geo.addCurveLoop([-l3, l11, l7, -l12])])
        return [bottom, top, xmin_face, xmax_face, ymin_face, ymax_face]

    def _finalize_mesh(
        self,
        msh_path: Path,
        su2_path: Path,
        export_su2: bool,
        warnings: list[str],
    ) -> MeshQualityReport:
        gmsh.model.mesh.generate(3)
        gmsh.write(str(msh_path))
        if export_su2:
            gmsh.write(str(su2_path))

        node_tags, _coords, _params = gmsh.model.mesh.getNodes()
        element_count = 0
        quality_element_tags: list[int] = []
        for dim, tag in gmsh.model.getEntities(3):
            element_types, element_tags, _node_tags = gmsh.model.mesh.getElements(dim, tag)
            for _etype, tags in zip(element_types, element_tags):
                element_count += len(tags)
                quality_element_tags.extend(int(element_tag) for element_tag in tags)

        qualities = []
        if quality_element_tags:
            qualities = list(gmsh.model.mesh.getElementQualities(quality_element_tags))

        if not qualities:
            qualities = [0.0]
            warnings.append("Gmsh did not report element quality values; quality summary was defaulted.")

        return MeshQualityReport(
            mesh_path=str(msh_path),
            element_path=str(su2_path if export_su2 else msh_path),
            node_count=len(node_tags),
            element_count=element_count,
            min_quality=min(qualities),
            mean_quality=fmean(qualities),
            max_quality=max(qualities),
            warnings=warnings,
        )

    def generate_volume_mesh(
        self,
        stl_path: str | Path,
        output_dir: str | Path,
        mesh_size_mm: float = 2.5,
        model_name: str = "kaiju_model",
        surface_angle_deg: float = 40.0,
        boundary_layer: bool = False,
        export_su2: bool = False,
    ) -> MeshQualityReport:
        stl_path = Path(stl_path)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        msh_path = output_dir / f"{model_name}.msh"
        su2_path = output_dir / f"{model_name}.su2"
        warnings: list[str] = []

        gmsh.initialize()
        try:
            self._configure_meshing(mesh_size_mm)
            gmsh.model.add(model_name)
            surface_tags = self._import_stl_as_geometry(stl_path, surface_angle_deg)

            if boundary_layer:
                try:
                    field_tag = gmsh.model.mesh.field.add("BoundaryLayer")
                    gmsh.model.mesh.field.setNumbers(field_tag, "FacesList", surface_tags)
                    gmsh.model.mesh.field.setNumber(field_tag, "hwall_n", max(mesh_size_mm * 0.35, 0.15))
                    gmsh.model.mesh.field.setNumber(field_tag, "thickness", max(mesh_size_mm * 3.0, 0.75))
                    gmsh.model.mesh.field.setAsBoundaryLayer(field_tag)
                except Exception as exc:
                    warnings.append(f"Boundary layer request fell back to standard tetra meshing: {exc}")

            surface_loop = gmsh.model.geo.addSurfaceLoop(surface_tags)
            gmsh.model.geo.addVolume([surface_loop])
            gmsh.model.geo.synchronize()
            return self._finalize_mesh(msh_path, su2_path, export_su2, warnings)
        finally:
            gmsh.finalize()

    def generate_box_proxy_mesh(
        self,
        bounds: tuple[float, float, float, float, float, float],
        output_dir: str | Path,
        mesh_size_mm: float = 12.0,
        model_name: str = "kaiju_proxy_box",
    ) -> MeshQualityReport:
        """Generate a fast tetrahedral proxy mesh from a bounding box.

        This is intended for smoke tests and early CEM screening where the
        full voxel STL can contain hundreds of thousands of surface triangles.
        Solver fidelity stays lower, but boundary/load plumbing is exercised.
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        msh_path = output_dir / f"{model_name}.msh"
        su2_path = output_dir / f"{model_name}.su2"
        xmin, ymin, zmin, xmax, ymax, zmax = bounds
        dx = max(xmax - xmin, mesh_size_mm)
        dy = max(ymax - ymin, mesh_size_mm)
        dz = max(zmax - zmin, mesh_size_mm)
        warnings = ["Fast proxy mesh generated from geometry bounds; not a high-fidelity tetra mesh."]

        gmsh.initialize()
        try:
            self._configure_meshing(mesh_size_mm)
            gmsh.model.add(model_name)
            volume = gmsh.model.occ.addBox(xmin, ymin, zmin, dx, dy, dz)
            gmsh.model.occ.synchronize()
            gmsh.model.addPhysicalGroup(3, [volume], name="proxy_solid")
            return self._finalize_mesh(msh_path, su2_path, False, warnings)
        finally:
            gmsh.finalize()

    def generate_external_flow_mesh(
        self,
        stl_path: str | Path,
        output_dir: str | Path,
        mesh_size_mm: float = 5.0,
        model_name: str = "kaiju_external_flow",
        surface_angle_deg: float = 40.0,
        inlet_padding_ratio: float = 1.8,
        outlet_padding_ratio: float = 2.6,
        transverse_padding_ratio: float = 1.7,
        flow_axis: str = "x",
    ) -> MeshQualityReport:
        stl_path = Path(stl_path)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        msh_path = output_dir / f"{model_name}.msh"
        su2_path = output_dir / f"{model_name}.su2"
        warnings: list[str] = []

        gmsh.initialize()
        try:
            self._configure_meshing(mesh_size_mm)
            gmsh.model.add(model_name)
            surface_tags = self._import_stl_as_geometry(stl_path, surface_angle_deg)
            xmin, ymin, zmin, xmax, ymax, zmax = self._surface_bounds(surface_tags)
            dx = max(xmax - xmin, 1.0)
            dy = max(ymax - ymin, 1.0)
            dz = max(zmax - zmin, 1.0)
            span = max(dx, dy, dz)
            inlet_pad = max(span * inlet_padding_ratio, mesh_size_mm * 4.0)
            outlet_pad = max(span * outlet_padding_ratio, mesh_size_mm * 5.0)
            transverse_pad = max(span * transverse_padding_ratio, mesh_size_mm * 4.0)
            axis = flow_axis.strip().lower()

            if axis == "x":
                box_min = (xmin - inlet_pad, ymin - transverse_pad, zmin - transverse_pad)
                box_max = (xmax + outlet_pad, ymax + transverse_pad, zmax + transverse_pad)
            elif axis == "y":
                box_min = (xmin - transverse_pad, ymin - inlet_pad, zmin - transverse_pad)
                box_max = (xmax + transverse_pad, ymax + outlet_pad, zmax + transverse_pad)
            else:
                box_min = (xmin - transverse_pad, ymin - transverse_pad, zmin - inlet_pad)
                box_max = (xmax + transverse_pad, ymax + transverse_pad, zmax + outlet_pad)

            outer_surfaces = self._add_box_shell(*box_min, *box_max)
            inner_loop = gmsh.model.geo.addSurfaceLoop(surface_tags)
            outer_loop = gmsh.model.geo.addSurfaceLoop(outer_surfaces)
            fluid_volume = gmsh.model.geo.addVolume([outer_loop, inner_loop])
            gmsh.model.geo.synchronize()

            wall_group = gmsh.model.addPhysicalGroup(2, surface_tags)
            gmsh.model.setPhysicalName(2, wall_group, "wall")
            farfield_group = gmsh.model.addPhysicalGroup(2, outer_surfaces)
            gmsh.model.setPhysicalName(2, farfield_group, "farfield")
            volume_group = gmsh.model.addPhysicalGroup(3, [fluid_volume])
            gmsh.model.setPhysicalName(3, volume_group, "fluid")

            return self._finalize_mesh(msh_path, su2_path, True, warnings)
        finally:
            gmsh.finalize()

    def load_mesh_dataset(self, mesh_path: str | Path) -> MeshDataset:
        mesh_path = Path(mesh_path)
        gmsh.initialize()
        try:
            gmsh.open(str(mesh_path))
            node_tags, node_coords, _params = gmsh.model.mesh.getNodes()
            nodes = {
                int(node_tags[index]): (
                    float(node_coords[index * 3]),
                    float(node_coords[index * 3 + 1]),
                    float(node_coords[index * 3 + 2]),
                )
                for index in range(len(node_tags))
            }

            tetrahedra: list[tuple[int, int, int, int, int]] = []
            for dim, tag in gmsh.model.getEntities(3):
                element_types, element_tags, node_tag_blocks = gmsh.model.mesh.getElements(dim, tag)
                for element_type, tags, node_block in zip(element_types, element_tags, node_tag_blocks):
                    if element_type != 4:
                        continue
                    nodes_per_element = 4
                    for idx, element_tag in enumerate(tags):
                        start = idx * nodes_per_element
                        conn = node_block[start:start + nodes_per_element]
                        tetrahedra.append(
                            (
                                int(element_tag),
                                int(conn[0]),
                                int(conn[1]),
                                int(conn[2]),
                                int(conn[3]),
                            )
                        )

            if not tetrahedra:
                raise RuntimeError(f"No first-order tetrahedra were found in '{mesh_path}'.")

            return MeshDataset(nodes=nodes, tetrahedra=tetrahedra)
        finally:
            gmsh.finalize()


def main() -> None:
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Generate a 3D Gmsh volume mesh from an STL file.")
    parser.add_argument("stl_path")
    parser.add_argument("output_dir")
    parser.add_argument("--mesh-size-mm", type=float, default=2.5)
    parser.add_argument("--boundary-layer", action="store_true")
    parser.add_argument("--export-su2", action="store_true")
    args = parser.parse_args()

    bridge = GmshBridge()
    report = bridge.generate_volume_mesh(
        args.stl_path,
        args.output_dir,
        mesh_size_mm=args.mesh_size_mm,
        boundary_layer=args.boundary_layer,
        export_su2=args.export_su2,
    )
    print(json.dumps(report.to_dict(), indent=2))


if __name__ == "__main__":
    main()
