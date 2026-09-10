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
ORCHESTRATOR_PATH = PROJECT_ROOT / "ai_bridge" / "ai_orchestrator.py"
GUI_ROOT = PROJECT_ROOT / "gui"
NPM_COMMAND = "npm.cmd" if os.name == "nt" else "npm"

for path in (PROJECT_ROOT, AI_BRIDGE_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
REQUIRED_AUX_TASKS = {
    "vision",
    "compression",
    "web_extract",
    "session_search",
    "approval",
    "mcp",
    "title_generation",
    "skills_hub",
}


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
            parsed = json.loads(body)
        except Exception:
            parsed = {"ok": False, "error": body or str(exc)}
        raise RuntimeError(parsed.get("error") or f"{url} returned HTTP {exc.code}") from exc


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


def _dump_dom(url: str, timeout_s: float = 25.0, budget_ms: int = 8000) -> str:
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


def _provider_panel_report() -> dict[str, Any]:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is required for the Phase 9C panel coverage check.")
    script = """
import { providersPanel } from './src/panels/settings/providers.js';

console.log(JSON.stringify({
  panelId: providersPanel.id,
  sectionKeys: providersPanel.sectionKeys ?? [],
  title: providersPanel.title,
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


def run_phase9c_crosscheck(
    auth_port: int = 5053,
    gui_url: str = "http://127.0.0.1:3000/",
) -> dict[str, Any]:
    auth_base = f"http://127.0.0.1:{auth_port}"
    panel_report = _provider_panel_report()

    auth_save = _json_request(
        f"{auth_base}/api/auth/api-key",
        method="POST",
        payload={
            "provider_id": "openrouter",
            "api_key": "phase9c_crosscheck_dummy_key",
            "env_key": "OPENROUTER_API_KEY",
        },
    )
    current_before = _json_request(f"{auth_base}/api/models/current")
    openrouter_available = _json_request(f"{auth_base}/api/models/available?provider=openrouter")
    deepseek_available = _json_request(f"{auth_base}/api/models/available?provider=deepseek")
    auxiliary_before = _json_request(f"{auth_base}/api/models/auxiliary")
    config_before = _json_request(f"{auth_base}/api/config")

    provider_rows = openrouter_available.get("providers", [])
    connected_rows = [row for row in provider_rows if row.get("connected")]
    disconnected_rows = [row for row in provider_rows if not row.get("connected")]
    openrouter_row = next((row for row in provider_rows if row.get("id") == "openrouter"), {})
    openrouter_models = openrouter_available.get("available_models", [])
    if not openrouter_models:
        raise RuntimeError("OpenRouter did not expose any available models for Phase 9C.")
    switch_model_id = str(openrouter_models[0])

    switch_payload = _json_request(
        f"{auth_base}/api/models/switch",
        method="POST",
        payload={"provider": "openrouter", "model": switch_model_id},
    )
    current_after = _json_request(f"{auth_base}/api/models/current")
    config_after = _json_request(f"{auth_base}/api/config")
    config_path = Path(config_after["config_path"])
    config_file = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    auxiliary_after = _json_request(
        f"{auth_base}/api/models/auxiliary",
        method="PATCH",
        payload={
            "task": "vision",
            "provider": "openrouter",
            "model": switch_model_id,
        },
    )
    config_file_after_aux = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    auxiliary_reset = _json_request(
        f"{auth_base}/api/models/auxiliary",
        method="PATCH",
        payload={"reset_all": True},
    )
    config_file_after_reset = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    providers_dom = _dump_dom(f"{gui_url}?settingsPanel=providers#/settings")
    task_ids = {task.get("task") for task in auxiliary_before.get("tasks", [])}
    provider_ids = [row.get("id") for row in provider_rows]
    vision_after = next((task for task in auxiliary_after.get("tasks", []) if task.get("task") == "vision"), {})
    vision_reset = next((task for task in auxiliary_reset.get("tasks", []) if task.get("task") == "vision"), {})

    gate = {
        "passed": bool(
            panel_report.get("panelId") == "providers"
            and {"model", "providers", "auxiliary"}.issubset(set(panel_report.get("sectionKeys", [])))
            and openrouter_row.get("connected")
            and openrouter_available.get("selected_provider") == "openrouter"
            and bool(openrouter_models)
            and deepseek_available.get("selected_provider") == "deepseek"
            and switch_payload.get("current", {}).get("provider") == "openrouter"
            and switch_payload.get("current", {}).get("model") == switch_model_id
            and current_after.get("current", {}).get("provider") == "openrouter"
            and current_after.get("current", {}).get("model") == switch_model_id
            and ((config_after.get("config", {}).get("model") or {}).get("provider") == "openrouter")
            and ((config_after.get("config", {}).get("model") or {}).get("default") == switch_model_id)
            and ((config_file.get("model") or {}).get("provider") == "openrouter")
            and ((config_file.get("model") or {}).get("default") == switch_model_id)
            and REQUIRED_AUX_TASKS.issubset(task_ids)
            and vision_after.get("provider") == "openrouter"
            and vision_after.get("model") == switch_model_id
            and vision_reset.get("provider") == "auto"
            and not vision_reset.get("model")
            and (((config_file_after_aux.get("auxiliary") or {}).get("vision") or {}).get("provider") == "openrouter")
            and (((config_file_after_aux.get("auxiliary") or {}).get("vision") or {}).get("model") == switch_model_id)
            and (((config_file_after_reset.get("auxiliary") or {}).get("vision") or {}).get("provider") == "auto")
            and not (((config_file_after_reset.get("auxiliary") or {}).get("vision") or {}).get("model"))
            and "Provider and Model Management" in providers_dom
            and "Provider Status" in providers_dom
            and "Model Picker" in providers_dom
            and "Auxiliary Model Routing" in providers_dom
            and "OpenRouter" in providers_dom
            and "Connected" in providers_dom
            and "Disconnected" in providers_dom
            and bool(connected_rows)
            and bool(disconnected_rows)
        ),
        "provider_panel_ok": bool(
            panel_report.get("panelId") == "providers"
            and {"model", "providers", "auxiliary"}.issubset(set(panel_report.get("sectionKeys", [])))
            and "Provider and Model Management" in providers_dom
        ),
        "provider_status_ok": bool(openrouter_row.get("connected") and bool(connected_rows) and bool(disconnected_rows)),
        "browse_models_ok": bool(
            openrouter_available.get("selected_provider") == "openrouter"
            and bool(openrouter_models)
            and deepseek_available.get("selected_provider") == "deepseek"
        ),
        "switch_model_ok": bool(
            current_after.get("current", {}).get("provider") == "openrouter"
            and current_after.get("current", {}).get("model") == switch_model_id
            and ((config_file.get("model") or {}).get("default") == switch_model_id)
        ),
        "auxiliary_ok": bool(
            REQUIRED_AUX_TASKS.issubset(task_ids)
            and vision_after.get("provider") == "openrouter"
            and vision_after.get("model") == switch_model_id
            and vision_reset.get("provider") == "auto"
            and not vision_reset.get("model")
            and (((config_file_after_aux.get("auxiliary") or {}).get("vision") or {}).get("provider") == "openrouter")
            and (((config_file_after_aux.get("auxiliary") or {}).get("vision") or {}).get("model") == switch_model_id)
            and (((config_file_after_reset.get("auxiliary") or {}).get("vision") or {}).get("provider") == "auto")
            and not (((config_file_after_reset.get("auxiliary") or {}).get("vision") or {}).get("model"))
        ),
    }

    return {
        "crosscheck_gate_9c": gate,
        "auth_probe": {
            "active_provider": auth_save.get("status", {}).get("active_provider"),
            "provider_id": auth_save.get("provider_id"),
        },
        "provider_probe": {
            "provider_ids": provider_ids,
            "selected_openrouter": openrouter_available.get("selected_provider"),
            "selected_deepseek": deepseek_available.get("selected_provider"),
            "openrouter_connected": openrouter_row.get("connected"),
            "openrouter_model_count": len(openrouter_models),
            "connected_provider_count": len(connected_rows),
            "disconnected_provider_count": len(disconnected_rows),
        },
        "switch_probe": {
            "current_before": current_before.get("current"),
            "current_after": current_after.get("current"),
            "switch_model_id": switch_model_id,
            "config_model_before": config_before.get("config", {}).get("model"),
            "config_model_after": config_after.get("config", {}).get("model"),
        },
        "auxiliary_probe": {
            "task_count": auxiliary_before.get("task_count"),
            "task_ids": sorted(task_ids),
            "required_tasks": sorted(REQUIRED_AUX_TASKS),
            "vision_after_patch": vision_after,
            "vision_after_reset": vision_reset,
            "vision_file_after_patch": ((config_file_after_aux.get("auxiliary") or {}).get("vision") or {}),
            "vision_file_after_reset": ((config_file_after_reset.get("auxiliary") or {}).get("vision") or {}),
        },
        "dom_probe": {
            "contains_provider_status": "Provider Status" in providers_dom,
            "contains_model_picker": "Model Picker" in providers_dom,
            "contains_auxiliary": "Auxiliary Model Routing" in providers_dom,
            "contains_connected": "Connected" in providers_dom,
            "contains_disconnected": "Disconnected" in providers_dom,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 9C provider and model management crosscheck")
    parser.add_argument("--auth-port", type=int, default=5053)
    parser.add_argument("--gui-url", default="http://127.0.0.1:3000/")
    parser.add_argument("--start-orchestrator", action="store_true")
    parser.add_argument("--start-gui", action="store_true")
    args = parser.parse_args()

    temp_root = Path(tempfile.mkdtemp(prefix="kaiju-phase9c-"))
    caspian_home = temp_root / "caspian_home"
    caspian_home.mkdir(parents=True, exist_ok=True)
    env = _isolated_auth_env(caspian_home)

    started: list[ManagedProcess] = []
    artifacts_root = PROJECT_ROOT / "archive" / "phase9c_artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)

    try:
        if args.start_orchestrator:
            orchestrator = ManagedProcess(
                command=[sys.executable, str(ORCHESTRATOR_PATH)],
                workdir=PROJECT_ROOT,
                stdout_path=artifacts_root / "phase9c_orchestrator.stdout.log",
                stderr_path=artifacts_root / "phase9c_orchestrator.stderr.log",
                healthcheck=lambda: _url_ok(f"http://127.0.0.1:{args.auth_port}/api/models/current"),
                name="Kaiju model orchestrator",
                env=env,
            )
            orchestrator.start()
            started.append(orchestrator)

        if args.start_gui:
            gui = ManagedProcess(
                command=[NPM_COMMAND, "run", "dev"],
                workdir=GUI_ROOT,
                stdout_path=artifacts_root / "phase9c_gui.stdout.log",
                stderr_path=artifacts_root / "phase9c_gui.stderr.log",
                healthcheck=lambda: _url_ok(args.gui_url),
                name="Kaiju GUI",
                env=env,
            )
            gui.start()
            started.append(gui)

        result = run_phase9c_crosscheck(auth_port=args.auth_port, gui_url=args.gui_url)
        print(json.dumps(result, indent=2))
    finally:
        for process in reversed(started):
            process.stop()
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
