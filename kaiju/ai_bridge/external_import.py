from __future__ import annotations

import asyncio
import json
import math
import re
import struct
import sys
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

import requests


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geometry_client import GeometryGrpcClient
from simulation.gmsh_bridge import gmsh


Triangle = tuple[
    tuple[float, float, float],
    tuple[float, float, float],
    tuple[float, float, float],
]

_BINARY_STL_HEADER_BYTES = 80
_BINARY_STL_TRIANGLE_BYTES = 50
_UNIT_TO_MM = {
    "micron": 0.001,
    "millimeter": 1.0,
    "centimeter": 10.0,
    "meter": 1000.0,
    "inch": 25.4,
    "foot": 304.8,
}


@dataclass
class PreparedMeshArtifact:
    source: str
    original_path: str
    source_format: str
    normalized_stl_path: str
    triangle_count: int
    raw_bounds_mm: dict[str, dict[str, float]]
    normalized_bounds_mm: dict[str, dict[str, float]]
    scale_factor: float
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _looks_like_url(value: str) -> bool:
    parsed = urllib.parse.urlparse(value)
    return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc)


def _safe_name(value: str) -> str:
    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    return sanitized.strip("._") or "artifact"


def _vector_sub(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _normalize(vector: tuple[float, float, float]) -> tuple[float, float, float]:
    length = math.sqrt(vector[0] ** 2 + vector[1] ** 2 + vector[2] ** 2)
    if length <= 1e-12:
        return (0.0, 0.0, 0.0)
    return (vector[0] / length, vector[1] / length, vector[2] / length)


def _triangle_normal(triangle: Triangle) -> tuple[float, float, float]:
    a, b, c = triangle
    return _normalize(_cross(_vector_sub(b, a), _vector_sub(c, a)))


def _scale_triangle(triangle: Triangle, factor: float) -> Triangle:
    return tuple(
        (vertex[0] * factor, vertex[1] * factor, vertex[2] * factor)
        for vertex in triangle
    )  # type: ignore[return-value]


def _bounds_from_triangles(triangles: Iterable[Triangle]) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    minimum = [float("inf"), float("inf"), float("inf")]
    maximum = [float("-inf"), float("-inf"), float("-inf")]
    any_vertex = False

    for triangle in triangles:
        for vertex in triangle:
            any_vertex = True
            for axis in range(3):
                minimum[axis] = min(minimum[axis], vertex[axis])
                maximum[axis] = max(maximum[axis], vertex[axis])

    if not any_vertex:
        return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    return (minimum[0], minimum[1], minimum[2]), (maximum[0], maximum[1], maximum[2])


def _bounds_payload(bounds: tuple[tuple[float, float, float], tuple[float, float, float]]) -> dict[str, dict[str, float]]:
    minimum, maximum = bounds
    return {
        "min": {"x": minimum[0], "y": minimum[1], "z": minimum[2]},
        "max": {"x": maximum[0], "y": maximum[1], "z": maximum[2]},
    }


def _longest_span(bounds: tuple[tuple[float, float, float], tuple[float, float, float]]) -> float:
    minimum, maximum = bounds
    return max(maximum[axis] - minimum[axis] for axis in range(3))


def _write_binary_stl(path: Path, triangles: list[Triangle], header: str = "Kaiju External Import") -> Path:
    encoded_header = header.encode("ascii", errors="replace")[:_BINARY_STL_HEADER_BYTES]
    encoded_header = encoded_header.ljust(_BINARY_STL_HEADER_BYTES, b" ")

    with path.open("wb") as handle:
        handle.write(encoded_header)
        handle.write(struct.pack("<I", len(triangles)))
        for triangle in triangles:
            normal = _triangle_normal(triangle)
            payload = normal + triangle[0] + triangle[1] + triangle[2] + (0,)
            handle.write(struct.pack("<12fH", *payload))

    return path


def _load_binary_stl(path: Path) -> list[Triangle]:
    data = path.read_bytes()
    if len(data) < 84:
        raise ValueError(f"STL file '{path}' is too small to be valid.")
    triangle_count = struct.unpack_from("<I", data, _BINARY_STL_HEADER_BYTES)[0]
    expected_length = _BINARY_STL_HEADER_BYTES + 4 + triangle_count * _BINARY_STL_TRIANGLE_BYTES
    if expected_length != len(data):
        raise ValueError("Binary STL size mismatch; file may actually be ASCII STL.")

    triangles: list[Triangle] = []
    offset = _BINARY_STL_HEADER_BYTES + 4
    for _ in range(triangle_count):
        values = struct.unpack_from("<12fH", data, offset)
        triangles.append(
            (
                (values[3], values[4], values[5]),
                (values[6], values[7], values[8]),
                (values[9], values[10], values[11]),
            )
        )
        offset += _BINARY_STL_TRIANGLE_BYTES
    return triangles


def _load_ascii_stl(path: Path) -> list[Triangle]:
    triangles: list[Triangle] = []
    current_vertices: list[tuple[float, float, float]] = []

    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.strip()
        if not stripped.lower().startswith("vertex "):
            continue
        parts = stripped.split()
        if len(parts) < 4:
            continue
        current_vertices.append((float(parts[1]), float(parts[2]), float(parts[3])))
        if len(current_vertices) == 3:
            triangles.append((current_vertices[0], current_vertices[1], current_vertices[2]))
            current_vertices = []

    if not triangles:
        raise ValueError(f"ASCII STL '{path}' did not contain any triangles.")
    return triangles


def _load_stl_triangles(path: Path) -> list[Triangle]:
    try:
        return _load_binary_stl(path)
    except Exception:
        return _load_ascii_stl(path)


def _resolve_obj_index(raw_index: str, vertex_count: int) -> int:
    index = int(raw_index)
    if index > 0:
        return index - 1
    return vertex_count + index


def _load_obj_triangles(path: Path) -> list[Triangle]:
    vertices: list[tuple[float, float, float]] = []
    triangles: list[Triangle] = []

    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("v "):
            parts = stripped.split()
            vertices.append((float(parts[1]), float(parts[2]), float(parts[3])))
            continue
        if not stripped.startswith("f "):
            continue

        parts = stripped.split()[1:]
        if len(parts) < 3:
            continue

        face_indices = [
            _resolve_obj_index(part.split("/")[0], len(vertices))
            for part in parts
            if part.split("/")[0]
        ]
        for index in range(1, len(face_indices) - 1):
            triangles.append(
                (
                    vertices[face_indices[0]],
                    vertices[face_indices[index]],
                    vertices[face_indices[index + 1]],
                )
            )

    if not triangles:
        raise ValueError(f"OBJ file '{path}' did not contain any triangles.")
    return triangles


def _parse_3mf_transform(raw_transform: str) -> tuple[float, ...]:
    values = [float(part) for part in raw_transform.split()]
    if len(values) != 12:
        raise ValueError("3MF build transform must contain 12 numbers.")
    return tuple(values)


def _apply_3mf_transform(
    vertex: tuple[float, float, float],
    transform: tuple[float, ...] | None,
) -> tuple[float, float, float]:
    if transform is None:
        return vertex
    x, y, z = vertex
    return (
        transform[0] * x + transform[1] * y + transform[2] * z + transform[3],
        transform[4] * x + transform[5] * y + transform[6] * z + transform[7],
        transform[8] * x + transform[9] * y + transform[10] * z + transform[11],
    )


def _load_3mf_triangles(path: Path) -> list[Triangle]:
    with zipfile.ZipFile(path, "r") as archive:
        model_name = next((name for name in archive.namelist() if name.endswith(".model")), "")
        if not model_name:
            raise ValueError(f"3MF file '{path}' did not contain a 3D model payload.")
        root = ET.fromstring(archive.read(model_name))

    namespace = {"m": root.tag.split("}")[0].strip("{")}
    unit_scale = _UNIT_TO_MM.get(root.attrib.get("unit", "millimeter").lower(), 1.0)
    resources = root.find("m:resources", namespace)
    if resources is None:
        raise ValueError(f"3MF file '{path}' did not contain resources.")

    object_meshes: dict[str, list[Triangle]] = {}
    for obj in resources.findall("m:object", namespace):
        object_id = obj.attrib.get("id", "")
        mesh = obj.find("m:mesh", namespace)
        if not object_id or mesh is None:
            continue

        vertices_node = mesh.find("m:vertices", namespace)
        triangles_node = mesh.find("m:triangles", namespace)
        if vertices_node is None or triangles_node is None:
            continue

        vertices: list[tuple[float, float, float]] = []
        for vertex in vertices_node.findall("m:vertex", namespace):
            vertices.append(
                (
                    float(vertex.attrib.get("x", "0")) * unit_scale,
                    float(vertex.attrib.get("y", "0")) * unit_scale,
                    float(vertex.attrib.get("z", "0")) * unit_scale,
                )
            )

        triangles: list[Triangle] = []
        for triangle in triangles_node.findall("m:triangle", namespace):
            v1 = int(triangle.attrib["v1"])
            v2 = int(triangle.attrib["v2"])
            v3 = int(triangle.attrib["v3"])
            triangles.append((vertices[v1], vertices[v2], vertices[v3]))
        object_meshes[object_id] = triangles

    build = root.find("m:build", namespace)
    resolved: list[Triangle] = []
    if build is not None:
        for item in build.findall("m:item", namespace):
            object_id = item.attrib.get("objectid", "")
            if object_id not in object_meshes:
                continue
            transform = None
            if "transform" in item.attrib:
                transform = _parse_3mf_transform(item.attrib["transform"])
            for triangle in object_meshes[object_id]:
                resolved.append(
                    (
                        _apply_3mf_transform(triangle[0], transform),
                        _apply_3mf_transform(triangle[1], transform),
                        _apply_3mf_transform(triangle[2], transform),
                    )
                )
    else:
        for triangles in object_meshes.values():
            resolved.extend(triangles)

    if not resolved:
        raise ValueError(f"3MF file '{path}' did not contain any triangle meshes.")
    return resolved


def _convert_step_to_stl(step_path: Path, stl_path: Path) -> Path:
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 1)
        gmsh.model.add(step_path.stem)
        gmsh.model.occ.importShapes(str(step_path))
        gmsh.model.occ.synchronize()
        gmsh.model.mesh.generate(2)
        gmsh.write(str(stl_path))
    finally:
        gmsh.finalize()
    return stl_path


def _infer_scale_factor(
    longest_dimension_mm: float,
    auto_scale_to_standards: bool,
    target_longest_dimension_mm: float,
    notes: list[str],
) -> float:
    if longest_dimension_mm <= 1e-9:
        return 1.0

    if target_longest_dimension_mm > 0:
        scale = target_longest_dimension_mm / longest_dimension_mm
        notes.append(
            f"Scaled mesh so the longest dimension matches {target_longest_dimension_mm:.3f} mm."
        )
        return scale

    if not auto_scale_to_standards:
        return 1.0

    if longest_dimension_mm < 1.0:
        notes.append("Auto-scaled small model from likely meters into millimeters.")
        return 1000.0
    if longest_dimension_mm <= 24.0:
        notes.append("Auto-scaled compact model from likely inches into millimeters.")
        return 25.4
    return 1.0


def prepare_mesh_artifact(
    source_path: str | Path,
    output_dir: str | Path,
    *,
    auto_scale_to_standards: bool = True,
    target_longest_dimension_mm: float = 0.0,
) -> PreparedMeshArtifact:
    source_path = Path(source_path).expanduser().resolve()
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if not source_path.exists():
        raise FileNotFoundError(f"Import source '{source_path}' does not exist.")

    format_name = source_path.suffix.lower().lstrip(".")
    notes: list[str] = []
    triangles: list[Triangle]

    if format_name == "stl":
        triangles = _load_stl_triangles(source_path)
    elif format_name == "obj":
        triangles = _load_obj_triangles(source_path)
    elif format_name == "3mf":
        triangles = _load_3mf_triangles(source_path)
    elif format_name in {"stp", "step"}:
        raw_stl = output_dir / f"{_safe_name(source_path.stem)}_raw_from_step.stl"
        _convert_step_to_stl(source_path, raw_stl)
        triangles = _load_stl_triangles(raw_stl)
        notes.append("Converted STEP geometry to STL through Gmsh OCC import.")
    else:
        raise ValueError(
            f"Unsupported mesh import format '{format_name}'. Supported formats: STL, OBJ, 3MF, STEP."
        )

    raw_bounds = _bounds_from_triangles(triangles)
    scale_factor = _infer_scale_factor(
        _longest_span(raw_bounds),
        auto_scale_to_standards,
        target_longest_dimension_mm,
        notes,
    )
    if abs(scale_factor - 1.0) > 1e-9:
        triangles = [_scale_triangle(triangle, scale_factor) for triangle in triangles]

    normalized_bounds = _bounds_from_triangles(triangles)
    normalized_stl_path = output_dir / f"{_safe_name(source_path.stem)}_normalized.stl"
    _write_binary_stl(normalized_stl_path, triangles, header=f"Kaiju Import {source_path.name}")

    return PreparedMeshArtifact(
        source=str(source_path),
        original_path=str(source_path),
        source_format=format_name,
        normalized_stl_path=str(normalized_stl_path),
        triangle_count=len(triangles),
        raw_bounds_mm=_bounds_payload(raw_bounds),
        normalized_bounds_mm=_bounds_payload(normalized_bounds),
        scale_factor=scale_factor,
        notes=notes,
    )


def download_remote_file(url: str, output_dir: str | Path) -> Path:
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    response = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Kaiju Phase 5 Importer)"},
        allow_redirects=True,
        timeout=60,
    )
    response.raise_for_status()

    parsed = urllib.parse.urlparse(response.url)
    file_name = Path(urllib.parse.unquote(parsed.path)).name
    file_name = _safe_name(file_name or "downloaded_model")
    destination = output_dir / file_name
    destination.write_bytes(response.content)
    return destination


async def import_mesh_source_async(
    source: str | Path,
    *,
    label: str = "",
    geometry_port: int = 5050,
    auto_scale_to_standards: bool = True,
    target_longest_dimension_mm: float = 0.0,
    center_on_origin: bool = True,
    translation_mm: tuple[float, float, float] = (0.0, 0.0, 0.0),
    smoothen_mm: float = 0.0,
    output_dir: str | Path | None = None,
) -> dict:
    staging_dir = Path(output_dir or (PROJECT_ROOT / "import_cache" / _safe_name(label or "external_import")))
    staging_dir.mkdir(parents=True, exist_ok=True)

    if isinstance(source, Path):
        source_value = str(source)
    else:
        source_value = source

    if _looks_like_url(source_value):
        downloaded_path = download_remote_file(source_value, staging_dir)
    else:
        downloaded_path = Path(source_value).expanduser().resolve()

    artifact = prepare_mesh_artifact(
        downloaded_path,
        staging_dir,
        auto_scale_to_standards=auto_scale_to_standards,
        target_longest_dimension_mm=target_longest_dimension_mm,
    )

    normalized_path = Path(artifact.normalized_stl_path).resolve()
    relative_mesh_path = normalized_path.relative_to(PROJECT_ROOT).as_posix()
    async with GeometryGrpcClient(port=geometry_port) as client:
        shape = await client.import_mesh(
            path=relative_mesh_path,
            format="stl",
            scale_factor=1.0,
            center_on_origin=center_on_origin,
            translation_mm=translation_mm,
            smoothen_mm=smoothen_mm,
            label=label or normalized_path.stem,
        )

    return {
        "success": True,
        "artifact": artifact.to_dict(),
        "shape_id": str(shape.shape_id),
        "label": str(shape.label),
        "triangle_count": artifact.triangle_count,
        "mesh": {
            "vertices": list(shape.mesh.vertices),
            "faces": list(shape.mesh.faces),
        },
    }


def import_mesh_source(*args, **kwargs) -> dict:
    return asyncio.run(import_mesh_source_async(*args, **kwargs))

