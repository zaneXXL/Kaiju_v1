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


def _find_schema_node(root: dict[str, Any], path: str) -> dict[str, Any] | None:
    current = root
    for segment in path.split("."):
        children = current.get("children", [])
        current = next((child for child in children if child.get("key") == segment), None)
        if current is None:
            return None
    return current


def _panel_coverage_report() -> dict[str, Any]:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is required for the Phase 9B panel coverage check.")
    script = """
import { generalPanel } from './src/panels/settings/general.js';
import { terminalPanel } from './src/panels/settings/terminal.js';
import { displayPanel } from './src/panels/settings/display.js';
import { browserPanel } from './src/panels/settings/browser.js';
import { checkpointsPanel } from './src/panels/settings/checkpoints.js';

const panels = [generalPanel, terminalPanel, displayPanel, browserPanel, checkpointsPanel];
const coveredKeys = [...new Set(panels.flatMap((panel) => panel.sectionKeys ?? []))];
console.log(JSON.stringify({
  panelIds: panels.map((panel) => panel.id),
  coveredKeys,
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


def run_phase9b_crosscheck(
    auth_port: int = 5053,
    gui_url: str = "http://127.0.0.1:3000/",
) -> dict[str, Any]:
    auth_base = f"http://127.0.0.1:{auth_port}"
    config_payload = _json_request(f"{auth_base}/api/config")
    raw_payload = _json_request(f"{auth_base}/api/config/raw")
    schema_payload = _json_request(f"{auth_base}/api/config/schema")
    coverage = _panel_coverage_report()

    all_section_keys = [section["key"] for section in schema_payload.get("sections", [])]
    covered_keys = coverage.get("coveredKeys", [])
    remaining_keys = [key for key in all_section_keys if key not in covered_keys]
    represented_keys_match = (set(covered_keys) | set(remaining_keys)) == set(all_section_keys)

    config_path = Path(config_payload["config_path"])
    patch_response = _json_request(
        f"{auth_base}/api/config",
        method="PATCH",
        payload={"path": "agent.max_turns", "value": 137},
    )
    patched_file = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    reset_response = _json_request(f"{auth_base}/api/config/reset", method="POST", payload={})
    reset_file = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    general_dom = _dump_dom(f"{gui_url}?settingsPanel=general#/settings")
    terminal_dom = _dump_dom(f"{gui_url}?settingsPanel=terminal#/settings")

    terminal_backend_node = _find_schema_node(schema_payload.get("schema", {}), "terminal.backend") or {}
    terminal_backend_values = {option.get("value") for option in terminal_backend_node.get("options", [])}
    required_backends = {"local", "docker", "ssh", "modal", "vercel_sandbox"}
    default_max_turns = ((_find_schema_node(schema_payload.get("schema", {}), "agent.max_turns") or {}).get("default"))

    gate = {
        "passed": bool(
            "KAIJU Settings" in general_dom
            and "General Runtime Controls" in general_dom
            and "Terminal and Sandbox Backends" in terminal_dom
            and "Docker" in terminal_dom
            and "SSH" in terminal_dom
            and "Local" in terminal_dom
            and "Modal" in terminal_dom
            and "Vercel" in terminal_dom
            and patch_response.get("config", {}).get("agent", {}).get("max_turns") == 137
            and ((patched_file.get("agent") or {}).get("max_turns") == 137)
            and reset_response.get("config", {}).get("agent", {}).get("max_turns") == default_max_turns
            and ((reset_file.get("agent") or {}).get("max_turns") == default_max_turns)
            and required_backends.issubset(terminal_backend_values)
            and bool(remaining_keys)
            and represented_keys_match
        ),
        "settings_page_ok": "KAIJU Settings" in general_dom and "General Runtime Controls" in general_dom,
        "all_sections_represented": bool(remaining_keys and represented_keys_match),
        "auto_save_ok": bool(
            patch_response.get("config", {}).get("agent", {}).get("max_turns") == 137
            and ((patched_file.get("agent") or {}).get("max_turns") == 137)
        ),
        "reset_ok": bool(
            reset_response.get("config", {}).get("agent", {}).get("max_turns") == default_max_turns
            and ((reset_file.get("agent") or {}).get("max_turns") == default_max_turns)
        ),
        "terminal_selector_ok": bool(
            required_backends.issubset(terminal_backend_values)
            and all(label in terminal_dom for label in ("Docker", "SSH", "Local", "Modal", "Vercel"))
        ),
    }

    return {
        "crosscheck_gate_9b": gate,
        "coverage": {
            "panel_ids": coverage.get("panelIds", []),
            "curated_keys": covered_keys,
            "advanced_remaining_keys": remaining_keys,
            "top_level_section_count": len(all_section_keys),
        },
        "config_probe": {
            "config_path": str(config_path),
            "raw_keys_before_patch": sorted(raw_payload.get("raw", {}).keys()),
            "patched_max_turns": patch_response.get("config", {}).get("agent", {}).get("max_turns"),
            "file_max_turns_after_patch": (patched_file.get("agent") or {}).get("max_turns"),
            "reset_max_turns": reset_response.get("config", {}).get("agent", {}).get("max_turns"),
            "file_max_turns_after_reset": (reset_file.get("agent") or {}).get("max_turns"),
            "default_max_turns": default_max_turns,
        },
        "terminal_backend_probe": {
            "schema_values": sorted(terminal_backend_values),
            "required_values_present": sorted(required_backends),
        },
        "dom_probe": {
            "general_contains_settings": "KAIJU Settings" in general_dom,
            "general_contains_reset": "Reset Defaults" in general_dom,
            "terminal_contains_backend_labels": {
                "Docker": "Docker" in terminal_dom,
                "SSH": "SSH" in terminal_dom,
                "Local": "Local" in terminal_dom,
                "Modal": "Modal" in terminal_dom,
                "Vercel": "Vercel" in terminal_dom,
            },
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 9B settings dashboard crosscheck")
    parser.add_argument("--auth-port", type=int, default=5053)
    parser.add_argument("--gui-url", default="http://127.0.0.1:3000/")
    parser.add_argument("--start-orchestrator", action="store_true")
    parser.add_argument("--start-gui", action="store_true")
    args = parser.parse_args()

    temp_root = Path(tempfile.mkdtemp(prefix="kaiju-phase9b-"))
    caspian_home = temp_root / "caspian_home"
    caspian_home.mkdir(parents=True, exist_ok=True)
    env = _isolated_auth_env(caspian_home)

    started: list[ManagedProcess] = []
    artifacts_root = PROJECT_ROOT / "archive" / "phase9b_artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)

    try:
        if args.start_orchestrator:
            orchestrator = ManagedProcess(
                command=[sys.executable, str(ORCHESTRATOR_PATH)],
                workdir=PROJECT_ROOT,
                stdout_path=artifacts_root / "phase9b_orchestrator.stdout.log",
                stderr_path=artifacts_root / "phase9b_orchestrator.stderr.log",
                healthcheck=lambda: _url_ok(f"http://127.0.0.1:{args.auth_port}/api/config"),
                name="Kaiju config orchestrator",
                env=env,
            )
            orchestrator.start()
            started.append(orchestrator)

        if args.start_gui:
            gui = ManagedProcess(
                command=[NPM_COMMAND, "run", "dev"],
                workdir=GUI_ROOT,
                stdout_path=artifacts_root / "phase9b_gui.stdout.log",
                stderr_path=artifacts_root / "phase9b_gui.stderr.log",
                healthcheck=lambda: _url_ok(args.gui_url),
                name="Kaiju GUI",
                env=env,
            )
            gui.start()
            started.append(gui)

        result = run_phase9b_crosscheck(auth_port=args.auth_port, gui_url=args.gui_url)
        print(json.dumps(result, indent=2))
    finally:
        for process in reversed(started):
            process.stop()
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
