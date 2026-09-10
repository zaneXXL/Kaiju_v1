from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import yaml


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
CASPIAN_ROOT = PROJECT_ROOT / "caspian"
ORCHESTRATOR_PATH = PROJECT_ROOT / "ai_bridge" / "ai_orchestrator.py"
GUI_ROOT = PROJECT_ROOT / "gui"
NPM_COMMAND = "npm.cmd" if os.name == "nt" else "npm"

for path in (PROJECT_ROOT, AI_BRIDGE_ROOT, CASPIAN_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from caspian_state import SessionDB  # noqa: E402


class ManagedProcess:
    def __init__(
        self,
        command: list[str],
        workdir: Path,
        stdout_path: Path,
        stderr_path: Path,
        healthcheck,
        name: str,
        env: dict[str, str] | None = None,
    ) -> None:
        self.command = command
        self.workdir = workdir
        self.stdout_path = stdout_path
        self.stderr_path = stderr_path
        self.healthcheck = healthcheck
        self.name = name
        self.env = env or os.environ.copy()
        self.process: subprocess.Popen[str] | None = None
        self._stdout_handle = None
        self._stderr_handle = None

    def is_ready(self) -> bool:
        try:
            return bool(self.healthcheck())
        except Exception:
            return False

    def start(self, timeout_s: float = 90.0) -> bool:
        if self.is_ready():
            return False
        self.stdout_path.parent.mkdir(parents=True, exist_ok=True)
        self._stdout_handle = self.stdout_path.open("w", encoding="utf-8")
        self._stderr_handle = self.stderr_path.open("w", encoding="utf-8")
        self.process = subprocess.Popen(
            self.command,
            cwd=str(self.workdir),
            stdout=self._stdout_handle,
            stderr=self._stderr_handle,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=self.env,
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
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.process = None
        if self._stdout_handle:
            self._stdout_handle.close()
            self._stdout_handle = None
        if self._stderr_handle:
            self._stderr_handle.close()
            self._stderr_handle = None


def _url_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=4) as response:
            return 200 <= response.status < 400
    except Exception:
        return False


def _json_request(url: str, method: str = "GET", payload: dict[str, Any] | None = None, timeout_s: float = 25.0) -> dict[str, Any]:
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return json.loads(response.read().decode("utf-8", errors="ignore"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        try:
            parsed = json.loads(body)
        except Exception:
            parsed = {"ok": False, "error": body or str(exc)}
        raise RuntimeError(parsed.get("error") or f"{url} returned HTTP {exc.code}") from exc


def _find_chrome() -> str | None:
    return shutil.which("chrome") or shutil.which("msedge")


def _isolated_env(caspian_home: Path) -> dict[str, str]:
    env = os.environ.copy()
    blocked_exact = {
        "OPENAI_API_KEY",
        "OPENROUTER_API_KEY",
        "OPENROUTER_BASE_URL",
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "HF_TOKEN",
        "CASPIAN_PORTAL_BASE_URL",
        "NOUS_PORTAL_BASE_URL",
        "CASPIAN_CODEX_BASE_URL",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "CASPIAN_COPILOT_ACP_COMMAND",
        "CASPIAN_COPILOT_ACP_ARGS",
        "TELEGRAM_BOT_TOKEN",
        "DISCORD_BOT_TOKEN",
        "SLACK_BOT_TOKEN",
        "API_SERVER_KEY",
        "WEBHOOK_SECRET",
    }
    blocked_suffixes = ("_API_KEY", "_TOKEN", "_BASE_URL", "_OAUTH_TOKEN")
    for key in list(env):
        upper = key.upper()
        if upper.startswith("VITE_"):
            continue
        if upper in blocked_exact or upper.endswith(blocked_suffixes):
            env.pop(key, None)
    env["CASPIAN_HOME"] = str(caspian_home)
    env["PYTHONUTF8"] = "1"
    return env


def _dump_dom(url: str, timeout_s: float = 30.0, budget_ms: int = 12000) -> str:
    chrome = _find_chrome()
    if not chrome:
        return ""
    result = subprocess.run(
        [
            chrome,
            "--headless=new",
            "--disable-gpu",
            f"--virtual-time-budget={budget_ms}",
            "--dump-dom",
            url,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Chrome headless dump failed.")
    return result.stdout or ""


def _panel_report() -> dict[str, Any]:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is required for the Phase 9F panel coverage check.")
    script = """
import { platformsPanel } from './src/panels/settings/platforms.js';

console.log(JSON.stringify({
  panelId: platformsPanel.id,
  sectionKeys: platformsPanel.sectionKeys ?? [],
  title: platformsPanel.title,
}));
"""
    result = subprocess.run(
        [node, "--input-type=module", "-e", script],
        cwd=str(GUI_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        check=True,
    )
    return json.loads(result.stdout)


def _find_platform(payload: dict[str, Any], platform_id: str) -> dict[str, Any]:
    return next((platform for platform in payload.get("platforms", []) if platform.get("id") == platform_id), {})


def _seed_gateway_session(caspian_home: Path) -> dict[str, Any]:
    db = SessionDB(caspian_home / "state.db")
    session_id = "phase9f_gateway_session"
    db.create_session(
        session_id,
        "gateway",
        model="phase9f-model",
        system_prompt="Phase 9F gateway smoke test",
    )
    db.set_session_title(session_id, "Phase 9F Gateway Session")
    db.append_message(session_id, "user", "Summarize the gateway runtime state.")
    db.append_message(session_id, "assistant", "Gateway runtime is healthy and the platform dashboard is connected.")
    sessions = db.list_sessions_rich(source="gateway", limit=10, order_by_last_active=True)
    db.close()
    return {
        "session_id": session_id,
        "session_row": next((row for row in sessions if row.get("id") == session_id), {}),
        "session_count": len(sessions),
    }


def _wait_for_status(auth_base: str, predicate, timeout_s: float = 120.0) -> dict[str, Any]:
    deadline = time.time() + timeout_s
    last_payload: dict[str, Any] = {}
    while time.time() < deadline:
        last_payload = _json_request(f"{auth_base}/api/gateway/status")
        if predicate(last_payload):
            return last_payload
        time.sleep(0.75)
    raise TimeoutError(f"Gateway status did not reach the expected state: {last_payload}")


def run_phase9f_crosscheck(
    auth_port: int = 5053,
    gui_url: str = "http://127.0.0.1:3000/",
) -> dict[str, Any]:
    auth_base = f"http://127.0.0.1:{auth_port}"
    panel_report = _panel_report()

    config_before = _json_request(f"{auth_base}/api/config")
    status_before = _json_request(f"{auth_base}/api/gateway/status")
    platforms_before = _json_request(f"{auth_base}/api/gateway/platforms")
    sessions_before = _json_request(f"{auth_base}/api/gateway/sessions?limit=25")

    telegram_patch = _json_request(
        f"{auth_base}/api/gateway/platforms",
        method="PATCH",
        payload={
            "platform": "telegram",
            "enabled": False,
            "reply_to_mode": "all",
            "gateway_restart_notification": True,
            "section": {
                "reactions": True,
                "allowed_chats": "12345,67890",
            },
            "secrets": {
                "TELEGRAM_BOT_TOKEN": "phase9f_telegram_token",
            },
        },
    )
    api_server_patch = _json_request(
        f"{auth_base}/api/gateway/platforms",
        method="PATCH",
        payload={
            "platform": "api_server",
            "enabled": True,
            "env": {
                "API_SERVER_ENABLED": "true",
                "API_SERVER_HOST": "127.0.0.1",
                "API_SERVER_PORT": "8642",
                "API_SERVER_CORS_ORIGINS": "http://localhost:3000",
                "API_SERVER_MODEL_NAME": "phase9f-model",
            },
            "secrets": {
                "API_SERVER_KEY": "phase9f_api_server_key",
            },
        },
    )
    webhook_patch = _json_request(
        f"{auth_base}/api/gateway/platforms",
        method="PATCH",
        payload={
            "platform": "webhook",
            "enabled": True,
            "env": {
                "WEBHOOK_ENABLED": "true",
                "WEBHOOK_PORT": "8650",
            },
            "secrets": {
                "WEBHOOK_SECRET": "phase9f_webhook_secret",
            },
        },
    )

    platforms_after_patch = _json_request(f"{auth_base}/api/gateway/platforms")
    config_after_patch = _json_request(f"{auth_base}/api/config")
    config_path = Path(config_after_patch["config_path"])
    config_file = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    gateway_start = _json_request(f"{auth_base}/api/gateway/start", method="POST", payload={}, timeout_s=90.0)
    status_running = _wait_for_status(auth_base, lambda payload: bool(payload.get("running")))
    seeded_session = _seed_gateway_session(Path(config_after_patch["config_path"]).parent)
    sessions_after_seed = _json_request(f"{auth_base}/api/gateway/sessions?limit=25")
    gateway_dom = _dump_dom(f"{gui_url}#/gateway")
    settings_dom = _dump_dom(f"{gui_url}?settingsPanel=platforms#/settings")
    gateway_stop = _json_request(f"{auth_base}/api/gateway/stop", method="POST", payload={}, timeout_s=40.0)
    status_stopped = _wait_for_status(auth_base, lambda payload: not payload.get("running"))

    gateway_rows = platforms_after_patch.get("platforms", [])
    telegram_row = _find_platform(platforms_after_patch, "telegram")
    api_server_row = _find_platform(platforms_after_patch, "api_server")
    webhook_row = _find_platform(platforms_after_patch, "webhook")
    disconnected_rows = [row for row in gateway_rows if not row.get("connected")]
    connected_rows = [row for row in gateway_rows if row.get("connected")]
    session_row = next((row for row in sessions_after_seed.get("sessions", []) if row.get("session_id") == seeded_session["session_id"]), {})

    telegram_config = (((config_file.get("platforms") or {}).get("telegram") or {}))
    api_server_config = (((config_file.get("platforms") or {}).get("api_server") or {}))
    webhook_config = (((config_file.get("platforms") or {}).get("webhook") or {}))

    gate = {
        "passed": bool(
            panel_report.get("panelId") == "platforms"
            and {"platforms", "telegram", "discord", "slack"}.issubset(set(panel_report.get("sectionKeys", [])))
            and "Gateway Dashboard" in gateway_dom
            and "Platform Cards" in gateway_dom
            and "Active Gateway Sessions" in gateway_dom
            and "Start Gateway" in gateway_dom
            and "Stop Gateway" in gateway_dom
            and "Gateway Platform Configuration" in settings_dom
            and "Messaging and Integration Targets" in settings_dom
            and "Open Gateway Dashboard" in settings_dom
            and telegram_row.get("configured") is True
            and telegram_row.get("connected") is False
            and api_server_row.get("connected") is True
            and webhook_row.get("connected") is True
            and len(connected_rows) >= 2
            and len(disconnected_rows) >= 1
            and bool(status_running.get("running"))
            and bool(status_running.get("connected_platforms"))
            and bool(not status_stopped.get("running"))
            and bool(session_row)
            and int(session_row.get("message_count") or 0) >= 2
            and "gateway" in str(session_row.get("source") or "").lower()
            and telegram_config.get("enabled") is False
            and api_server_config.get("enabled") is True
            and webhook_config.get("enabled") is True
        ),
        "panel_ok": bool(
            panel_report.get("panelId") == "platforms"
            and {"platforms", "telegram", "discord", "slack"}.issubset(set(panel_report.get("sectionKeys", [])))
        ),
        "gateway_route_ok": bool(
            "Gateway Dashboard" in gateway_dom
            and "Platform Cards" in gateway_dom
            and "Start Gateway" in gateway_dom
            and "Stop Gateway" in gateway_dom
        ),
        "platform_edit_ok": bool(
            telegram_row.get("configured") is True
            and telegram_row.get("connected") is False
            and api_server_row.get("connected") is True
            and webhook_row.get("connected") is True
        ),
        "session_list_ok": bool(
            bool(session_row)
            and int(session_row.get("message_count") or 0) >= 2
            and "Phase 9F Gateway Session" in gateway_dom
            and "Summarize the gateway runtime state." in gateway_dom
        ),
        "runtime_start_stop_ok": bool(
            bool(gateway_start.get("running") or status_running.get("running"))
            and not status_stopped.get("running")
            and gateway_stop.get("action") == "stop"
        ),
    }

    return {
        "crosscheck_gate_9f": gate,
        "gateway_probe": {
            "status_before": status_before,
            "status_running": status_running,
            "status_stopped": status_stopped,
            "start_response": gateway_start,
            "stop_response": gateway_stop,
            "connected_rows": len(connected_rows),
            "disconnected_rows": len(disconnected_rows),
        },
        "platform_probe": {
            "panel": panel_report,
            "before_count": len(platforms_before.get("platforms", [])),
            "after_count": len(platforms_after_patch.get("platforms", [])),
            "telegram": telegram_row,
            "api_server": api_server_row,
            "webhook": webhook_row,
            "config_path": str(config_path),
            "telegram_config": telegram_config,
            "api_server_config": api_server_config,
            "webhook_config": webhook_config,
            "telegram_patch": telegram_patch,
            "api_server_patch": api_server_patch,
            "webhook_patch": webhook_patch,
        },
        "session_probe": {
            "before_count": len(sessions_before.get("sessions", [])),
            "after_count": len(sessions_after_seed.get("sessions", [])),
            "seeded_session": seeded_session,
            "session_row": session_row,
        },
        "dom_probe": {
            "gateway_contains_dashboard": "Gateway Dashboard" in gateway_dom,
            "gateway_contains_platform_cards": "Platform Cards" in gateway_dom,
            "gateway_contains_sessions": "Active Gateway Sessions" in gateway_dom,
            "settings_contains_platform_config": "Gateway Platform Configuration" in settings_dom,
            "settings_contains_gateway_button": "Open Gateway Dashboard" in settings_dom,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 9F gateway + platform management crosscheck")
    parser.add_argument("--auth-port", type=int, default=5053)
    parser.add_argument("--gui-url", default="http://127.0.0.1:3000/")
    parser.add_argument("--start-orchestrator", action="store_true")
    parser.add_argument("--start-gui", action="store_true")
    args = parser.parse_args()

    temp_root = Path(tempfile.mkdtemp(prefix="kaiju-phase9f-"))
    caspian_home = temp_root / "caspian_home"
    caspian_home.mkdir(parents=True, exist_ok=True)
    env = _isolated_env(caspian_home)

    started: list[ManagedProcess] = []
    artifacts_root = PROJECT_ROOT / "archive" / "phase9f_artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)

    try:
        if args.start_orchestrator:
            orchestrator = ManagedProcess(
                command=[sys.executable, str(ORCHESTRATOR_PATH)],
                workdir=PROJECT_ROOT,
                stdout_path=artifacts_root / "phase9f_orchestrator.stdout.log",
                stderr_path=artifacts_root / "phase9f_orchestrator.stderr.log",
                healthcheck=lambda: _url_ok(f"http://127.0.0.1:{args.auth_port}/api/auth/status"),
                name="Kaiju gateway orchestrator",
                env=env,
            )
            orchestrator.start()
            started.append(orchestrator)

        if args.start_gui:
            gui = ManagedProcess(
                command=[NPM_COMMAND, "run", "dev"],
                workdir=GUI_ROOT,
                stdout_path=artifacts_root / "phase9f_gui.stdout.log",
                stderr_path=artifacts_root / "phase9f_gui.stderr.log",
                healthcheck=lambda: _url_ok(args.gui_url),
                name="Kaiju GUI",
                env=env,
            )
            gui.start()
            started.append(gui)

        result = run_phase9f_crosscheck(auth_port=args.auth_port, gui_url=args.gui_url)
        print(json.dumps(result, indent=2))
    finally:
        for process in reversed(started):
            process.stop()
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
