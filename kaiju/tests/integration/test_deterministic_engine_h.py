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

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
CASPIAN_ROOT = PROJECT_ROOT / "caspian"
ORCHESTRATOR_PATH = PROJECT_ROOT / "ai_bridge" / "ai_orchestrator.py"
GUI_ROOT = PROJECT_ROOT / "gui"
NPM_COMMAND = "npm.cmd" if os.name == "nt" else "npm"

for path in (PROJECT_ROOT, AI_BRIDGE_ROOT, CASPIAN_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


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


def _dump_dom(url: str, timeout_s: float = 30.0, budget_ms: int = 12000) -> str:
    chrome = _find_chrome()
    if not chrome:
        return ""
    try:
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
    except subprocess.TimeoutExpired:
        return ""
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Chrome headless dump failed.")
    return result.stdout or ""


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


def _module_import_smoke() -> dict[str, bool]:
    import importlib

    modules = [
        "caspian_cli.main",
        "caspian_cli.setup",
        "caspian_cli.web_server",
        "caspian_cli.tools_config",
        "caspian_cli.nous_subscription",
        "caspian_cli.auth_backend",
        "caspian_cli.plugins_backend",
        "ai_orchestrator",
    ]
    result: dict[str, bool] = {}
    for name in modules:
        try:
            importlib.import_module(name)
            result[name] = True
        except Exception:
            result[name] = False
    return result


def run_phase9h_crosscheck(
    auth_port: int = 5053,
    gui_url: str = "http://127.0.0.1:3000/",
    temp_root: Path | None = None,
) -> dict[str, Any]:
    temp_root = temp_root or Path(tempfile.mkdtemp(prefix="kaiju-phase9h-"))
    caspian_home = temp_root / "caspian_home"
    caspian_home.mkdir(parents=True, exist_ok=True)
    env = _isolated_env(caspian_home)

    deleted_paths = [
        PROJECT_ROOT / "caspian" / "cli.py",
        PROJECT_ROOT / "caspian" / "rl_cli.py",
        PROJECT_ROOT / "caspian" / "tui_gateway",
        PROJECT_ROOT / "caspian" / "caspian_cli" / "auth_commands.py",
        PROJECT_ROOT / "caspian" / "caspian_cli" / "plugins_cmd.py",
    ]
    deletion_checks = {str(path): not path.exists() for path in deleted_paths}

    started: list[ManagedProcess] = []
    artifacts_root = PROJECT_ROOT / "archive" / "phase9h_artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)
    try:
        orchestrator = ManagedProcess(
            command=[sys.executable, str(ORCHESTRATOR_PATH)],
            workdir=PROJECT_ROOT,
            stdout_path=artifacts_root / "phase9h_orchestrator.stdout.log",
            stderr_path=artifacts_root / "phase9h_orchestrator.stderr.log",
            healthcheck=lambda: _url_ok(f"http://127.0.0.1:{auth_port}/api/auth/status"),
            name="Kaiju agent orchestrator",
            env=env,
        )
        orchestrator.start()
        started.append(orchestrator)

        gui = ManagedProcess(
            command=[NPM_COMMAND, "run", "dev"],
            workdir=GUI_ROOT,
            stdout_path=artifacts_root / "phase9h_gui.stdout.log",
            stderr_path=artifacts_root / "phase9h_gui.stderr.log",
            healthcheck=lambda: _url_ok(gui_url),
            name="Kaiju GUI",
            env=env,
        )
        gui.start()
        started.append(gui)

        imports = _module_import_smoke()
        dashboard_dom = _dump_dom(f"{gui_url}#/dashboard")
        auth_dom = _dump_dom(f"{gui_url}#/auth")
        settings_dom = _dump_dom(f"{gui_url}#/settings")
        workspace_dom = _dump_dom(f"{gui_url}#/workspace", timeout_s=20.0, budget_ms=4000)
        status = _json_request(f"http://127.0.0.1:{auth_port}/api/agent/status")

        gate = {
            "passed": bool(
                all(deletion_checks.values())
                and all(imports.values())
                and status.get("ok")
                and "Agent Dashboard" in dashboard_dom
                and "KAIJU Authentication" in auth_dom
                and "KAIJU Settings" in settings_dom
            ),
            "deletions": deletion_checks,
            "imports": imports,
            "dashboard_dom": {
                "contains_dashboard": "Agent Dashboard" in dashboard_dom,
                "contains_auth_copy": "KAIJU Authentication" in auth_dom,
                "contains_settings_copy": "KAIJU Settings" in settings_dom,
            },
            "workspace_dom": {
                "captured": bool(workspace_dom),
                "contains_dashboard_button": "Dashboard" in workspace_dom,
            },
            "agent_status": status,
        }
        return {"crosscheck_gate_9h": gate}
    finally:
        for process in reversed(started):
            process.stop()
        shutil.rmtree(temp_root, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 9H cleanup crosscheck")
    parser.add_argument("--auth-port", type=int, default=5053)
    parser.add_argument("--gui-url", default="http://127.0.0.1:3000/")
    args = parser.parse_args()
    result = run_phase9h_crosscheck(auth_port=args.auth_port, gui_url=args.gui_url)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
