from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

import websockets


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(PROJECT_ROOT / "ai_bridge") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "ai_bridge"))

from cem.common import ManagedGeometryServer, ensure_directory
from collaborative_cem import run_collaborative_cem
from geometry_client import GeometryGrpcClient


class ManagedProcess:
    def __init__(
        self,
        command: list[str],
        workdir: Path,
        stdout_path: Path,
        stderr_path: Path,
        healthcheck,
        name: str,
    ) -> None:
        self.command = command
        self.workdir = workdir
        self.stdout_path = stdout_path
        self.stderr_path = stderr_path
        self.healthcheck = healthcheck
        self.name = name
        self.process: subprocess.Popen[str] | None = None

    def is_ready(self) -> bool:
        try:
            return bool(self.healthcheck())
        except Exception:
            return False

    def start(self, timeout_s: float = 60.0) -> bool:
        if self.is_ready():
            return False

        ensure_directory(self.stdout_path.parent)
        stdout_handle = self.stdout_path.open("w", encoding="utf-8")
        stderr_handle = self.stderr_path.open("w", encoding="utf-8")
        self.process = subprocess.Popen(
            self.command,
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
                raise RuntimeError(f"{self.name} exited early with code {self.process.returncode}.")
            time.sleep(1.0)
        raise TimeoutError(f"{self.name} did not become ready before timeout.")

    def stop(self) -> None:
        if self.process is None:
            return
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.process = None


def _url_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            return 200 <= response.status < 400
    except Exception:
        return False


async def _ws_ok(url: str) -> bool:
    try:
        async with websockets.connect(url, max_size=None, ping_interval=None, ping_timeout=None) as socket:
            await asyncio.wait_for(socket.recv(), timeout=10)
        return True
    except Exception:
        return False


async def _recv_until(socket, predicate, timeout_s: float = 90.0) -> dict[str, Any]:
    deadline = asyncio.get_running_loop().time() + timeout_s
    while True:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise TimeoutError("Timed out waiting for websocket message.")
        raw = await asyncio.wait_for(socket.recv(), timeout=remaining)
        message = json.loads(raw)
        if predicate(message):
            return message


def _create_probe_assets() -> dict[str, str]:
    asset_root = ensure_directory(PROJECT_ROOT / "phase8_artifacts")
    sketch_path = asset_root / "phase8_bracket_sketch.png"
    audio_sidecar = asset_root / "phase8_voice_prompt.wav.txt"
    audio_path = asset_root / "phase8_voice_prompt.wav"

    try:
        from PIL import Image, ImageDraw

        image = Image.new("RGB", (420, 260), "white")
        draw = ImageDraw.Draw(image)
        draw.rectangle((40, 90, 360, 180), outline="black", width=5)
        draw.rectangle((70, 55, 130, 215), outline="black", width=5)
        draw.ellipse((95, 115, 145, 165), outline="black", width=5)
        draw.ellipse((255, 115, 305, 165), outline="black", width=5)
        image.save(sketch_path)
    except Exception:
        sketch_path.write_bytes(b"")

    audio_path.write_bytes(b"RIFF0000WAVEfmt ")
    audio_sidecar.write_text(
        "Build a lightweight pressure vessel with gyroid infill that withstands 200 PSI.",
        encoding="utf-8",
    )

    return {
        "sketch_path": str(sketch_path),
        "audio_path": str(audio_path),
    }


async def run_phase8_crosscheck(geometry_port: int = 5050, frontend_port: int = 5051) -> dict[str, Any]:
    ai_url = f"ws://localhost:{frontend_port}/ai"
    assets = _create_probe_assets()

    async with websockets.connect(ai_url, max_size=None, ping_interval=None, ping_timeout=None) as socket:
        greeting = await _recv_until(socket, lambda msg: msg.get("type") == "ai_connected", timeout_s=15.0)

        await socket.send(json.dumps({
            "type": "ai_message",
            "content": "Build a lightweight pressure vessel with gyroid infill that withstands 200 PSI and export it to STL.",
        }))

        autonomous_messages: list[dict[str, Any]] = []
        autonomous_result: dict[str, Any] | None = None
        while True:
            raw = await asyncio.wait_for(socket.recv(), timeout=180.0)
            message = json.loads(raw)
            autonomous_messages.append(message)
            if message.get("type") == "autonomous_design_result":
                autonomous_result = message
                break
            if message.get("type") in {"error", "ai_error"}:
                autonomous_result = message
                break

        final_shape_id = ""
        export_path = ""
        if autonomous_result and autonomous_result.get("type") == "autonomous_design_result":
            result_payload = autonomous_result.get("result", {})
            final_shape_id = str(result_payload.get("final_shape_id", ""))
            export_path = str(result_payload.get("export_path", ""))

        await socket.send(json.dumps({
            "type": "multimodal_design",
            "content": "Use the attached voice and sketch to build the same concept.",
            "asset_paths": [assets["audio_path"], assets["sketch_path"]],
        }))
        multimodal_result = await _recv_until(socket, lambda msg: msg.get("type") == "multimodal_design_result", timeout_s=180.0)

        selection_payload = {
            "objectId": final_shape_id,
            "point": {"x": 0.0, "y": 0.0, "z": 0.0},
            "normal": {"x": 0.0, "y": 0.0, "z": 1.0},
        }
        await socket.send(json.dumps({"type": "spatial_select", "selection": selection_payload}))
        spatial_ack = await _recv_until(socket, lambda msg: msg.get("type") == "spatial_selection", timeout_s=30.0)

        await socket.send(json.dumps({
            "type": "spatial_edit",
            "instruction": "Make this section hollow and add cooling channels.",
            "selection": selection_payload,
        }))
        spatial_result = await _recv_until(socket, lambda msg: msg.get("type") == "spatial_edit_result", timeout_s=180.0)

        await socket.send(json.dumps({
            "type": "collaborative_cem",
            "content": "Design a rocket nozzle, its cooling system, and validate the structural mount for 3500 N thrust.",
        }))
        collaborative_result = await _recv_until(socket, lambda msg: msg.get("type") == "collaborative_cem_result", timeout_s=300.0)

    async with GeometryGrpcClient(port=geometry_port) as client:
        properties = await client.get_properties(final_shape_id) if final_shape_id else None

    direct_collaboration = await run_collaborative_cem(
        "Design a rocket nozzle, its cooling system, and validate the structural mount for 3500 N thrust.",
        geometry_port=geometry_port,
    )

    passed = bool(
        greeting.get("type") == "ai_connected"
        and autonomous_result
        and autonomous_result.get("type") == "autonomous_design_result"
        and final_shape_id
        and Path(export_path).exists()
        and multimodal_result.get("result", {}).get("multimodal", {})
        and spatial_ack.get("selection", {}).get("object_id")
        and spatial_result.get("result", {}).get("final_shape_id")
        and collaborative_result.get("result", {}).get("status")
        and direct_collaboration.nozzle.get("final_shape_id")
    )

    return {
        "crosscheck_gate_8": {
            "passed": passed,
            "nl_to_geometry_ok": bool(final_shape_id),
            "simulation_loop_ok": bool(autonomous_result and autonomous_result.get("result", {}).get("simulation")),
            "export_ok": bool(export_path and Path(export_path).exists()),
            "multimodal_ok": bool(multimodal_result.get("result", {}).get("multimodal", {})),
            "blue_selector_ok": bool(spatial_result.get("result", {}).get("final_shape_id")),
            "collaborative_cem_ok": bool(collaborative_result.get("result", {}).get("status")),
        },
        "autonomous_probe": {
            "shape_id": final_shape_id,
            "export_path": export_path,
            "volume_cubic_mm": float(properties.properties.volume_cubic_mm) if properties else 0.0,
            "message_types_seen": [message.get("type", "") for message in autonomous_messages],
            "result": autonomous_result.get("result", {}) if autonomous_result else {},
        },
        "multimodal_probe": {
            "assets": assets,
            "result": multimodal_result.get("result", {}),
        },
        "spatial_probe": {
            "selection": spatial_ack.get("selection", {}),
            "result": spatial_result.get("result", {}),
        },
        "collaborative_probe": {
            "ws_result": collaborative_result.get("result", {}),
            "direct_result": direct_collaboration.to_dict(),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 8 AI superpowers crosscheck")
    parser.add_argument("--geometry-port", type=int, default=5050)
    parser.add_argument("--frontend-port", type=int, default=5051)
    parser.add_argument("--start-server", action="store_true")
    parser.add_argument("--start-orchestrator", action="store_true")
    parser.add_argument("--keep-processes", action="store_true")
    args = parser.parse_args()

    geometry_server = ManagedGeometryServer()
    orchestrator = ManagedProcess(
        command=[sys.executable, str(PROJECT_ROOT / "ai_bridge" / "ai_orchestrator.py")],
        workdir=PROJECT_ROOT / "ai_bridge",
        stdout_path=PROJECT_ROOT / "ai_bridge" / "phase8_orchestrator.stdout.log",
        stderr_path=PROJECT_ROOT / "ai_bridge" / "phase8_orchestrator.stderr.log",
        healthcheck=lambda: asyncio.run(_ws_ok(f"ws://localhost:{args.frontend_port}/ai")),
        name="AI orchestrator",
    )

    started_geometry = False
    started_orchestrator = False
    try:
        if args.start_server:
            started_geometry = geometry_server.start()
        if args.start_orchestrator:
            started_orchestrator = orchestrator.start()

        payload = asyncio.run(run_phase8_crosscheck(geometry_port=args.geometry_port, frontend_port=args.frontend_port))
        print(json.dumps(payload, indent=2))
    finally:
        if started_orchestrator and not args.keep_processes:
            orchestrator.stop()
        if started_geometry and not args.keep_processes:
            geometry_server.stop()


if __name__ == "__main__":
    main()
