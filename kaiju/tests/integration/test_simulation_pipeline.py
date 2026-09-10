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
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
for path in (PROJECT_ROOT, AI_BRIDGE_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from cem_library.common import ManagedGeometryServer, ensure_directory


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
        async with websockets.connect(url, max_size=None) as socket:
            await asyncio.wait_for(socket.recv(), timeout=10)
        return True
    except Exception:
        return False


def _read_http(url: str) -> str:
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.read().decode("utf-8", errors="ignore")


async def _recv_until(socket, predicate, timeout_s: float = 45.0) -> dict[str, Any]:
    deadline = asyncio.get_running_loop().time() + timeout_s
    while True:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise TimeoutError("Timed out waiting for websocket message.")
        raw = await asyncio.wait_for(socket.recv(), timeout=remaining)
        message = json.loads(raw)
        if predicate(message):
            return message


async def run_phase6_crosscheck(
    geometry_port: int = 5050,
    frontend_port: int = 5051,
    gui_url: str = "http://127.0.0.1:3000/",
) -> dict[str, Any]:
    ai_url = f"ws://localhost:{frontend_port}/ai"

    gui_html = _read_http(gui_url)
    gui_http_ok = "KAIJU LCEM Workspace" in gui_html
    mesh_health_ok = _url_ok("http://localhost:5052/")

    async with websockets.connect(ai_url, max_size=None) as socket:
        greeting = await _recv_until(socket, lambda msg: msg.get("type") == "ai_connected", timeout_s=15.0)

        await socket.send(json.dumps({
            "type": "shape.sphere",
            "params": {
                "label": "phase6_ws_sphere",
                "radius_mm": 50,
                "center": {"x": 0, "y": 0, "z": 0},
            },
        }))
        geometry_ready = await _recv_until(socket, lambda msg: msg.get("type") == "geometry_ready")
        shape_id = geometry_ready["objectId"]

        mesh_preview_url = f"http://localhost:5052/api/mesh/{shape_id}"
        mesh_preview = json.loads(_read_http(mesh_preview_url))

        await socket.send(json.dumps({
            "type": "measure.all",
            "params": {
                "object_id": shape_id,
            },
        }))
        measurement = await _recv_until(socket, lambda msg: msg.get("type") == "measurement")

        await socket.send(json.dumps({
            "type": "shape.box",
            "params": {
                "label": "phase6_workflow_box",
                "center": {"x": 0, "y": 0, "z": 0},
                "length_mm": 84,
                "width_mm": 54,
                "depth_mm": 42,
            },
        }))
        workflow_box = await _recv_until(socket, lambda msg: msg.get("type") == "geometry_ready")

        await socket.send(json.dumps({
            "type": "mesh.shell",
            "params": {
                "object_id": workflow_box["objectId"],
                "thickness_mm": 3,
                "label": "phase6_workflow_shell",
            },
        }))
        workflow_shell = await _recv_until(socket, lambda msg: msg.get("type") == "geometry_ready")

        await socket.send(json.dumps({
            "type": "cad_search",
            "query": "OpenXY bracket CAD",
        }))
        cad_search = await _recv_until(socket, lambda msg: msg.get("type") == "cad_search_results", timeout_s=80.0)

        await socket.send(json.dumps({
            "type": "ai_message",
            "content": "Create a 35 mm sphere named Phase 6 AI probe.",
        }))

        ai_prompt_messages: list[str] = []
        ai_prompt_terminal: dict[str, Any] | None = None
        ai_shape: dict[str, Any] | None = None
        deadline = asyncio.get_running_loop().time() + 120.0
        terminal_types = {"geometry_ready", "ai_reply", "ai_error", "error", "diir_info", "gsl_plan"}
        while asyncio.get_running_loop().time() < deadline:
            raw = await asyncio.wait_for(socket.recv(), timeout=deadline - asyncio.get_running_loop().time())
            message = json.loads(raw)
            ai_prompt_messages.append(message.get("type", ""))
            if message.get("type") == "geometry_ready":
                ai_shape = message
                ai_prompt_terminal = message
                break
            if message.get("type") in terminal_types:
                ai_prompt_terminal = message
                if message.get("type") in {"ai_error", "error"}:
                    break
        if ai_prompt_terminal is None:
            raise TimeoutError("AI prompt did not produce a websocket response.")

    return {
        "crosscheck_gate_6": {
            "passed": bool(
                gui_http_ok
                and mesh_health_ok
                and greeting.get("type") == "ai_connected"
                and len(mesh_preview.get("vertices", [])) > 0
                and len(mesh_preview.get("faces", [])) > 0
                and bool(measurement.get("data", {}).get("objectId"))
                and bool(workflow_shell.get("objectId"))
                and isinstance(cad_search.get("results", []), list)
                and bool(ai_prompt_terminal)
            ),
            "gui_http_ok": gui_http_ok,
            "geometry_rest_ok": mesh_health_ok,
            "ai_ws_ok": greeting.get("type") == "ai_connected",
            "mesh_preview_ok": len(mesh_preview.get("vertices", [])) > 0 and len(mesh_preview.get("faces", [])) > 0,
            "measurement_ok": bool(measurement.get("data", {}).get("objectId")),
            "workflow_ok": bool(workflow_shell.get("objectId")),
            "cad_search_ok": isinstance(cad_search.get("results", []), list),
            "ai_prompt_ok": bool(ai_prompt_terminal),
            "ai_prompt_generated_geometry": bool(ai_shape and ai_shape.get("objectId")),
            "aesthetic_audit_ready": gui_http_ok,
        },
        "gui_probe": {
            "url": gui_url,
            "title_present": gui_http_ok,
        },
        "geometry_probe": {
            "shape_id": shape_id,
            "mesh_preview_url": mesh_preview_url,
            "vertex_count": len(mesh_preview.get("vertices", [])) // 3,
            "face_count": len(mesh_preview.get("faces", [])) // 3,
            "measurement": measurement,
        },
        "workflow_probe": {
            "box_shape_id": workflow_box.get("objectId"),
            "shell_shape_id": workflow_shell.get("objectId"),
        },
        "cad_search_probe": {
            "result_count": len(cad_search.get("results", [])),
        },
        "ai_prompt_probe": {
            "terminal_type": ai_prompt_terminal.get("type") if ai_prompt_terminal else "",
            "shape_id": ai_shape.get("objectId") if ai_shape else "",
            "label": ai_shape.get("label") if ai_shape else "",
            "message_types_seen": ai_prompt_messages,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 6 GUI crosscheck")
    parser.add_argument("--geometry-port", type=int, default=5050)
    parser.add_argument("--frontend-port", type=int, default=5051)
    parser.add_argument("--gui-url", type=str, default="http://127.0.0.1:3000/")
    parser.add_argument("--start-server", action="store_true")
    parser.add_argument("--start-orchestrator", action="store_true")
    parser.add_argument("--start-gui", action="store_true")
    parser.add_argument("--keep-processes", action="store_true")
    args = parser.parse_args()

    geometry_server = ManagedGeometryServer()
    python_exe = sys.executable
    npm_exe = "npm.cmd" if sys.platform.startswith("win") else "npm"

    orchestrator = ManagedProcess(
        command=[python_exe, str(PROJECT_ROOT / "ai_bridge" / "ai_orchestrator.py")],
        workdir=PROJECT_ROOT / "ai_bridge",
        stdout_path=PROJECT_ROOT / "logs" / "orchestrator.stdout.log",
        stderr_path=PROJECT_ROOT / "logs" / "orchestrator.stderr.log",
        healthcheck=lambda: asyncio.run(_ws_ok(f"ws://localhost:{args.frontend_port}/ai")),
        name="AI orchestrator",
    )
    gui = ManagedProcess(
        command=[npm_exe, "run", "dev"],
        workdir=PROJECT_ROOT / "gui",
        stdout_path=PROJECT_ROOT / "logs" / "vite.stdout.log",
        stderr_path=PROJECT_ROOT / "logs" / "vite.stderr.log",
        healthcheck=lambda: _url_ok(args.gui_url),
        name="GUI dev server",
    )

    started_geometry = False
    started_orchestrator = False
    started_gui = False
    try:
        if args.start_server:
            started_geometry = geometry_server.start()
        if args.start_orchestrator:
            started_orchestrator = orchestrator.start()
        if args.start_gui:
            started_gui = gui.start()

        payload = asyncio.run(
            run_phase6_crosscheck(
                geometry_port=args.geometry_port,
                frontend_port=args.frontend_port,
                gui_url=args.gui_url,
            )
        )
        print(json.dumps(payload, indent=2))
    finally:
        if started_gui and not args.keep_processes:
            gui.stop()
        if started_orchestrator and not args.keep_processes:
            orchestrator.stop()
        if started_geometry and not args.keep_processes:
            geometry_server.stop()


if __name__ == "__main__":
    main()
