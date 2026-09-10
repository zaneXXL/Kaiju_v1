"""Phase 6 WebSocket integration smoke test.

Starts or reuses the Python AI orchestrator, connects to ws://localhost:5051/ai,
and probes stable non-geometry handlers so the test can run without launching
the heavy geometry/solver stack.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import websockets


PROJECT_ROOT = Path(__file__).resolve().parents[1]
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
REPORT_DIR = PROJECT_ROOT / "tests" / "reports"
REPORT_PATH = REPORT_DIR / "smoke_test_report.json"
WS_URL = "ws://localhost:5051/ai"


def port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.25)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def start_orchestrator(temp_home: Path) -> subprocess.Popen[str]:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stdout = (REPORT_DIR / "smoke_orchestrator.stdout.log").open("w", encoding="utf-8")
    stderr = (REPORT_DIR / "smoke_orchestrator.stderr.log").open("w", encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(PROJECT_ROOT), str(AI_BRIDGE), env.get("PYTHONPATH", "")])
    env["CASPIAN_HOME"] = str(temp_home)
    return subprocess.Popen(
        [sys.executable, str(AI_BRIDGE / "ai_orchestrator.py")],
        cwd=PROJECT_ROOT,
        env=env,
        stdout=stdout,
        stderr=stderr,
        text=True,
    )


async def wait_for_ws(timeout_s: float) -> None:
    deadline = time.time() + timeout_s
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            async with websockets.connect(WS_URL, max_size=None) as ws:
                await asyncio.wait_for(ws.recv(), timeout=5)
                return
        except Exception as exc:  # noqa: BLE001 - report the last connection failure.
            last_error = exc
            await asyncio.sleep(0.5)
    raise RuntimeError(f"WebSocket did not become ready: {last_error}")


async def recv_until(ws: websockets.WebSocketClientProtocol, request_id: str, expected_type: str, timeout_s: float = 20) -> dict[str, Any]:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        raw = await asyncio.wait_for(ws.recv(), timeout=max(0.5, deadline - time.time()))
        message = json.loads(raw)
        if message.get("request_id") == request_id and message.get("type") == expected_type:
            return message
        if message.get("request_id") == request_id and message.get("type") in {"error", "ai_error"}:
            return message
    raise TimeoutError(f"Timed out waiting for {expected_type} / {request_id}")


async def probe_ws() -> list[dict[str, Any]]:
    probes: list[dict[str, Any]] = [
        {"type": "memory_store", "content": "Phase 6 smoke memory", "tags": ["phase6"], "expect": "memory_result"},
        {"type": "memory_recall", "query": "phase 6", "limit": 3, "expect": "memory_result"},
        {"type": "memory_list", "limit": 3, "expect": "memory_result"},
        {"type": "voice_transcribe", "text": "Phase 6 voice smoke", "expect": "voice_result"},
        {"type": "voice_synthesize", "text": "Kaiju systems ready", "expect": "voice_result"},
        {"type": "browser_action", "action": "screenshot", "url": "https://example.com", "expect": "browser_result"},
        {"type": "web_search", "query": "computational engineering", "limit": 2, "expect": "web_result", "allow_not_ok": True},
        {"type": "web_read", "url": "https://example.com", "expect": "web_result"},
        {"type": "generate_image", "prompt": "technical CAD bracket concept", "expect": "image_result"},
        {"type": "checkpoint_save", "label": "phase6_smoke", "files": [], "expect": "checkpoint_result"},
        {"type": "checkpoint_list", "expect": "checkpoint_result"},
        {"type": "todo_add", "content": "Finish Phase 6 smoke test", "priority": "high", "expect": "todo_result"},
        {"type": "todo_list", "expect": "todo_result"},
        {"type": "optional_skills_list", "expect": "optional_skills_result"},
        {"type": "caspian_subsystem_status", "expect": "caspian_subsystem_result"},
    ]

    results: list[dict[str, Any]] = []
    async with websockets.connect(WS_URL, max_size=None) as ws:
        await asyncio.wait_for(ws.recv(), timeout=10)  # ai_connected
        for index, probe in enumerate(probes, start=1):
            request_id = f"phase6_smoke_{index:02d}"
            expected = str(probe.pop("expect"))
            allow_not_ok = bool(probe.pop("allow_not_ok", False))
            payload = {**probe, "request_id": request_id}
            await ws.send(json.dumps(payload))
            response = await recv_until(ws, request_id, expected)
            backend_ok = bool(response.get("ok", response.get("type") == expected))
            ok = response.get("type") == expected and (backend_ok or allow_not_ok)
            results.append(
                {
                    "request": payload["type"],
                    "expected": expected,
                    "response_type": response.get("type"),
                    "ok": ok,
                    "backend_ok": backend_ok,
                    "allow_not_ok": allow_not_ok,
                    "message": response.get("message") or response.get("error") or response.get("payload") or "",
                }
            )
    return results


async def run(args: argparse.Namespace) -> int:
    process: subprocess.Popen[str] | None = None
    temp_dir = tempfile.TemporaryDirectory(prefix="kaiju_phase6_smoke_")
    try:
        temp_home = Path(temp_dir.name)
        if not port_open(5051):
            if args.reuse_only:
                raise RuntimeError("AI orchestrator is not running on port 5051 and --reuse-only was set.")
            process = start_orchestrator(temp_home)
        await wait_for_ws(args.timeout)
        probes = await probe_ws()
        report = {
            "phase": "mega_phase_6_smoke_test",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "ws_url": WS_URL,
            "started_orchestrator": process is not None,
            "probe_count": len(probes),
            "probes": probes,
            "passed": all(item["ok"] for item in probes),
        }
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Smoke test {'passed' if report['passed'] else 'failed'}: {REPORT_PATH}")
        return 0 if report["passed"] else 1
    finally:
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
        temp_dir.cleanup()


def main() -> int:
    parser = argparse.ArgumentParser(description="Kaiju Phase 6 WebSocket smoke test")
    parser.add_argument("--reuse-only", action="store_true", help="Do not start the orchestrator; require an existing service.")
    parser.add_argument("--start-orchestrator", action="store_true", help="Accepted for run_all compatibility; starts only when needed.")
    parser.add_argument("--timeout", type=float, default=60.0, help="Seconds to wait for the orchestrator WebSocket.")
    args = parser.parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
