from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE_DIR = PROJECT_ROOT / "ai_bridge"
DEV_SUPPORT_DIR = PROJECT_ROOT / "dev_support"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(AI_BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE_DIR))

from geometry_client import GeometryGrpcClient
from knowledge_graph import load_knowledge_graph
from performance_predictor import predict_performance


@dataclass
class ManufacturingArtifact:
    format: str
    path: str
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GeometryArtifact:
    shape_id: str
    label: str
    volume_cubic_mm: float
    bounds: dict[str, dict[str, float]]
    manufacturing_files: list[ManufacturingArtifact] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "shape_id": self.shape_id,
            "label": self.label,
            "volume_cubic_mm": self.volume_cubic_mm,
            "bounds": self.bounds,
            "manufacturing_files": [artifact.to_dict() for artifact in self.manufacturing_files],
        }


def ensure_directory(path: str | Path) -> Path:
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def bounds_to_dict(bounds: Any) -> dict[str, dict[str, float]]:
    return {
        "min": {"x": float(bounds.min.x), "y": float(bounds.min.y), "z": float(bounds.min.z)},
        "max": {"x": float(bounds.max.x), "y": float(bounds.max.y), "z": float(bounds.max.z)},
    }


def build_analysis_meta(material_key: str, process_key: str) -> dict[str, Any]:
    kg = load_knowledge_graph()
    material = kg.get_material(material_key) or kg.get_material("pla")
    process = kg.get_process(process_key) or kg.get_process("fdm")
    return {
        "material_profile": material.to_dict() if material is not None else {},
        "manufacturing_profile": process.to_dict() if process is not None else {},
    }


async def export_geometry_artifact(
    client: GeometryGrpcClient,
    shape_id: str,
    label: str,
    output_dir: str | Path,
    stem: str,
    export_vdb: bool = True,
) -> GeometryArtifact:
    output_dir = ensure_directory(output_dir)
    props = await client.get_properties(shape_id)
    files: list[ManufacturingArtifact] = []

    stl_rel = (output_dir.relative_to(PROJECT_ROOT) / f"{stem}.stl").as_posix()
    stl_reply = await client.export_stl(shape_id, stl_rel, timeout=60.0)
    files.append(ManufacturingArtifact(format="stl", path=stl_reply.path, description="Triangle-mesh manufacturing export"))

    if export_vdb:
        vdb_rel = (output_dir.relative_to(PROJECT_ROOT) / f"{stem}.vdb").as_posix()
        vdb_reply = await client.export_openvdb(shape_id, vdb_rel, timeout=60.0)
        files.append(ManufacturingArtifact(format="openvdb", path=vdb_reply.path, description="Volumetric manufacturing export"))

    return GeometryArtifact(
        shape_id=shape_id,
        label=label,
        volume_cubic_mm=float(props.properties.volume_cubic_mm),
        bounds=bounds_to_dict(props.properties.bounds),
        manufacturing_files=files,
    )


async def generic_performance_report(shape_id: str, material_key: str, process_key: str, geometry_port: int = 5050) -> dict[str, Any]:
    meta = build_analysis_meta(material_key, process_key)
    report = await predict_performance(shape_id, meta=meta, geometry_port=geometry_port)
    payload = report.to_dict()
    payload["shape_id"] = shape_id
    return payload


def write_json_report(path: str | Path, payload: dict[str, Any]) -> str:
    target = Path(path)
    ensure_directory(target.parent)
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return str(target)


class ManagedGeometryServer:
    def __init__(
        self,
        executable: str | Path | None = None,
        workdir: str | Path | None = None,
        stdout_path: str | Path | None = None,
        stderr_path: str | Path | None = None,
        health_url: str = "http://localhost:5052/",
    ) -> None:
        self.executable = Path(executable or (PROJECT_ROOT / "bin" / "Debug" / "net8.0" / "Kaiju.VoxelEngine.exe"))
        self.workdir = Path(workdir or PROJECT_ROOT)
        self.stdout_path = Path(stdout_path or (DEV_SUPPORT_DIR / "logs" / "geometry_server.stdout.log"))
        self.stderr_path = Path(stderr_path or (DEV_SUPPORT_DIR / "logs" / "geometry_server.stderr.log"))
        self.health_url = health_url
        self.process: subprocess.Popen[str] | None = None

    def is_ready(self) -> bool:
        try:
            with urllib.request.urlopen(self.health_url, timeout=2) as response:
                return response.status == 200
        except Exception:
            return False

    def start(self, timeout_s: float = 45.0) -> bool:
        if self.is_ready():
            return False

        ensure_directory(self.stdout_path.parent)
        stdout_handle = self.stdout_path.open("w", encoding="utf-8")
        stderr_handle = self.stderr_path.open("w", encoding="utf-8")
        self.process = subprocess.Popen(
            [str(self.executable)],
            cwd=str(self.workdir),
            stdout=stdout_handle,
            stderr=stderr_handle,
            text=True,
        )

        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if self.is_ready():
                return True
            if self.process.poll() is not None:
                raise RuntimeError(f"Geometry server exited early with code {self.process.returncode}.")
            time.sleep(1.0)

        raise TimeoutError("Geometry server did not become ready before timeout.")

    def stop(self) -> None:
        if self.process is None:
            return
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.process = None
