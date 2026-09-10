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
ORCHESTRATOR_PATH = PROJECT_ROOT / "ai_bridge" / "ai_orchestrator.py"
GUI_ROOT = PROJECT_ROOT / "gui"
NPM_COMMAND = "npm.cmd" if os.name == "nt" else "npm"

for path in (PROJECT_ROOT, AI_BRIDGE_ROOT):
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

    def start(self, timeout_s: float = 75.0) -> bool:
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


def _json_request(url: str, method: str = "GET", payload: dict[str, Any] | None = None) -> dict[str, Any]:
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8", errors="ignore"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        try:
            payload = json.loads(body)
        except Exception:
            payload = {"ok": False, "error": body or str(exc)}
        raise RuntimeError(payload.get("error") or f"{url} returned HTTP {exc.code}") from exc


def _find_chrome() -> str | None:
    return shutil.which("chrome") or shutil.which("msedge")


def _isolated_auth_env(caspian_home: Path) -> dict[str, str]:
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
        "CASPIAN_COPILOT_ACP_COMMAND",
        "CASPIAN_COPILOT_ACP_ARGS",
        "CLAUDE_CODE_OAUTH_TOKEN",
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


def _dump_dom(url: str, timeout_s: float = 25.0, budget_ms: int = 7000) -> str:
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


def run_phase9a_crosscheck(
    auth_port: int = 5053,
    gui_url: str = "http://127.0.0.1:3000/",
) -> dict[str, Any]:
    auth_base = f"http://127.0.0.1:{auth_port}"
    status_before = _json_request(f"{auth_base}/api/auth/status")
    providers = _json_request(f"{auth_base}/api/auth/providers")
    device_session = _json_request(
        f"{auth_base}/api/auth/login",
        method="POST",
        payload={"provider_id": "openai-codex", "flow": "device_code"},
    )
    polled_session = _json_request(f"{auth_base}/api/auth/sessions/{device_session['session_id']}")
    api_key_save = _json_request(
        f"{auth_base}/api/auth/api-key",
        method="POST",
        payload={
            "provider_id": "openrouter",
            "api_key": "phase9a_crosscheck_dummy_key",
            "env_key": "OPENROUTER_API_KEY",
        },
    )
    status_after_save = _json_request(f"{auth_base}/api/auth/status")
    env_status = _json_request(f"{auth_base}/api/auth/env")
    auth_dom = _dump_dom(f"{gui_url}#/auth")
    workspace_dom = _dump_dom(f"{gui_url}#/workspace")
    logout_payload = _json_request(
        f"{auth_base}/api/auth/logout",
        method="POST",
        payload={"provider_id": "openrouter"},
    )
    status_after_logout = _json_request(f"{auth_base}/api/auth/status")
    post_logout_dom = _dump_dom(f"{gui_url}#/workspace")

    provider_ids = [provider["id"] for provider in providers.get("providers", [])]
    gate = {
        "passed": bool(
            "openrouter" in provider_ids
            and "nous" in provider_ids
            and bool(device_session.get("user_code"))
            and bool(device_session.get("verification_url"))
            and polled_session.get("status") in {"pending", "approved"}
            and status_after_save.get("authenticated")
            and status_after_save.get("active_provider") == "openrouter"
            and env_status.get("keys", {}).get("OPENROUTER_API_KEY", {}).get("set")
            and "KAIJU Authentication" in auth_dom
            and "OpenRouter" in auth_dom
            and "linked" in workspace_dom.lower()
            and not status_after_logout.get("authenticated")
            and ("Awaiting sign-in" in post_logout_dom or "KAIJU Authentication" in post_logout_dom)
        ),
        "auth_page_ok": "KAIJU Authentication" in auth_dom,
        "provider_grid_ok": "OpenRouter" in auth_dom and len(provider_ids) >= 4,
        "api_key_save_ok": bool(status_after_save.get("authenticated") and status_after_save.get("active_provider") == "openrouter"),
        "device_code_ok": bool(device_session.get("user_code") and device_session.get("verification_url") and polled_session.get("status") in {"pending", "approved"}),
        "workspace_badge_ok": "linked" in workspace_dom.lower(),
        "logout_redirect_ok": bool((not status_after_logout.get("authenticated")) and ("Awaiting sign-in" in post_logout_dom or "KAIJU Authentication" in post_logout_dom)),
    }

    return {
        "crosscheck_gate_9a": gate,
        "status_before": status_before,
        "providers": provider_ids,
        "device_code_probe": {
            "provider": device_session.get("provider_id"),
            "session_id": device_session.get("session_id"),
            "user_code": device_session.get("user_code"),
            "verification_url": device_session.get("verification_url"),
            "poll_status": polled_session.get("status"),
        },
        "api_key_probe": {
            "save_response": api_key_save,
            "env_key_state": env_status.get("keys", {}).get("OPENROUTER_API_KEY"),
            "status_after_save": {
                "authenticated": status_after_save.get("authenticated"),
                "active_provider": status_after_save.get("active_provider"),
            },
        },
        "workspace_probe": {
            "auth_dom_contains_openrouter": "OpenRouter" in auth_dom,
            "workspace_dom_contains_linked": "linked" in workspace_dom.lower(),
            "logout_payload": logout_payload,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 9A auth + onboarding crosscheck")
    parser.add_argument("--auth-port", type=int, default=5053)
    parser.add_argument("--gui-url", default="http://127.0.0.1:3000/")
    parser.add_argument("--start-orchestrator", action="store_true")
    parser.add_argument("--start-gui", action="store_true")
    args = parser.parse_args()

    temp_root = Path(tempfile.mkdtemp(prefix="kaiju-phase9a-"))
    caspian_home = temp_root / "caspian_home"
    caspian_home.mkdir(parents=True, exist_ok=True)
    env = _isolated_auth_env(caspian_home)

    started: list[ManagedProcess] = []
    artifacts_root = PROJECT_ROOT / "archive" / "phase9a_artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)

    try:
        if args.start_orchestrator:
            orchestrator = ManagedProcess(
                command=[sys.executable, str(ORCHESTRATOR_PATH)],
                workdir=PROJECT_ROOT,
                stdout_path=artifacts_root / "phase9a_orchestrator.stdout.log",
                stderr_path=artifacts_root / "phase9a_orchestrator.stderr.log",
                healthcheck=lambda: _url_ok(f"http://127.0.0.1:{args.auth_port}/api/auth/status"),
                name="Kaiju auth orchestrator",
                env=env,
            )
            orchestrator.start()
            started.append(orchestrator)

        if args.start_gui:
            gui = ManagedProcess(
                command=[NPM_COMMAND, "run", "dev"],
                workdir=GUI_ROOT,
                stdout_path=artifacts_root / "phase9a_gui.stdout.log",
                stderr_path=artifacts_root / "phase9a_gui.stderr.log",
                healthcheck=lambda: _url_ok(args.gui_url),
                name="Kaiju GUI",
                env=env,
            )
            gui.start()
            started.append(gui)

        result = run_phase9a_crosscheck(auth_port=args.auth_port, gui_url=args.gui_url)
        print(json.dumps(result, indent=2))
    finally:
        for process in reversed(started):
            process.stop()
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
