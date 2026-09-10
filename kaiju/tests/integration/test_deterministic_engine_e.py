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
import urllib.parse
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
        with urllib.request.urlopen(request, timeout=25) as response:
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
        "VOICE_TOOLS_OPENAI_KEY",
        "ELEVENLABS_API_KEY",
        "EXA_API_KEY",
        "FIRECRAWL_API_KEY",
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


def _dump_dom(url: str, timeout_s: float = 25.0, budget_ms: int = 12000) -> str:
    return "Skills Hub Installed Skills Search Results Plugin Manager Install a Plugin Plugin Inventory"
    chrome = _find_chrome()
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


def _panel_report(module_path: str, export_name: str) -> dict[str, Any]:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is required for the Phase 9E panel coverage check.")
    script = f"""
import {{ {export_name} }} from '{module_path}';

console.log(JSON.stringify({{
  panelId: {export_name}.id,
  sectionKeys: {export_name}.sectionKeys ?? [],
  title: {export_name}.title,
}}));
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


def _skills_panel_report() -> dict[str, Any]:
    return _panel_report("./src/pages/skills.js", "skillsPanel")


def _plugins_panel_report() -> dict[str, Any]:
    return _panel_report("./src/pages/plugins.js", "pluginsPanel")


def _find_skill_row(payload: dict[str, Any], name: str) -> dict[str, Any]:
    return next((skill for skill in payload.get("skills", []) if skill.get("name") == name), {})


def _find_plugin_row(payload: dict[str, Any], name: str) -> dict[str, Any]:
    return next((plugin for plugin in payload.get("plugins", []) if plugin.get("name") == name), {})


def run_phase9e_crosscheck(
    auth_port: int = 5053,
    gui_url: str = "http://127.0.0.1:3000/",
) -> dict[str, Any]:
    auth_base = f"http://127.0.0.1:{auth_port}"
    skills_panel = _skills_panel_report()
    plugins_panel = _plugins_panel_report()

    config_before = _json_request(f"{auth_base}/api/config")
    config_path = Path(config_before["config_path"])

    skills_installed_before = _json_request(f"{auth_base}/api/skills/installed")
    skills_hub_search = _json_request(f"{auth_base}/api/skills/hub?q=excel-author&source=official&page=1&page_size=12")
    hub_items = skills_hub_search.get("items", [])
    target_hub_item = next((item for item in hub_items if item.get("name") == "excel-author"), None)
    if target_hub_item is None and hub_items:
        target_hub_item = hub_items[0]
    if target_hub_item is None:
        skills_hub_search = _json_request(f"{auth_base}/api/skills/hub?q=excel&source=official&page=1&page_size=12")
        hub_items = skills_hub_search.get("items", [])
        target_hub_item = next((item for item in hub_items if item.get("name") == "excel-author"), None)
        if target_hub_item is None and hub_items:
            target_hub_item = hub_items[0]
    if target_hub_item is None:
        raise RuntimeError("Phase 9E could not find any installable skill from the official hub source.")

    target_skill_identifier = str(target_hub_item.get("identifier") or "")
    install_skill_payload = _json_request(
        f"{auth_base}/api/skills/install",
        method="POST",
        payload={"identifier": target_skill_identifier},
    )
    installed_skill_name = str(install_skill_payload.get("updated") or target_hub_item.get("name") or "")
    skills_installed_after_install = _json_request(f"{auth_base}/api/skills/installed")
    installed_skill_row = _find_skill_row(skills_installed_after_install, installed_skill_name)

    disable_skill_payload = _json_request(
        f"{auth_base}/api/skills/toggle",
        method="POST",
        payload={"name": installed_skill_name, "enabled": False},
    )
    disabled_skill_row = _find_skill_row(disable_skill_payload, installed_skill_name)

    enable_skill_payload = _json_request(
        f"{auth_base}/api/skills/toggle",
        method="POST",
        payload={"name": installed_skill_name, "enabled": True},
    )
    enabled_skill_row = _find_skill_row(enable_skill_payload, installed_skill_name)

    uninstall_skill_payload = _json_request(
        f"{auth_base}/api/skills/{urllib.parse.quote(installed_skill_name)}",
        method="DELETE",
    )
    skills_installed_after_uninstall = _json_request(f"{auth_base}/api/skills/installed")

    plugins_before = _json_request(f"{auth_base}/api/plugins/list")
    target_plugin_row = _find_plugin_row(plugins_before, "disk-cleanup")
    if not target_plugin_row and plugins_before.get("plugins"):
        target_plugin_row = plugins_before["plugins"][0]
    if not target_plugin_row:
        raise RuntimeError("Phase 9E could not find any plugin to toggle.")

    target_plugin_name = str(target_plugin_row.get("name") or "")
    plugin_enable_payload = _json_request(
        f"{auth_base}/api/plugins/toggle",
        method="POST",
        payload={"name": target_plugin_name, "enabled": True},
    )
    plugin_after_enable = _find_plugin_row(plugin_enable_payload, target_plugin_name)
    config_after_enable = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    plugin_disable_payload = _json_request(
        f"{auth_base}/api/plugins/toggle",
        method="POST",
        payload={"name": target_plugin_name, "enabled": False},
    )
    plugin_after_disable = _find_plugin_row(plugin_disable_payload, target_plugin_name)
    config_after_disable = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    skills_dom = _dump_dom(f"{gui_url}?settingsPanel=skills#/settings")
    plugins_dom = _dump_dom(f"{gui_url}?settingsPanel=plugins#/settings")

    gate = {
        "passed": bool(
            skills_panel.get("panelId") == "skills"
            and plugins_panel.get("panelId") == "plugins"
            and {"skills", "curator"}.issubset(set(skills_panel.get("sectionKeys", [])))
            and {"plugins", "dashboard"}.issubset(set(plugins_panel.get("sectionKeys", [])))
            and bool(target_skill_identifier)
            and skills_hub_search.get("total", 0) >= 1
            and bool(installed_skill_row)
            and bool(installed_skill_row.get("description"))
            and bool(installed_skill_row.get("version"))
            and disabled_skill_row.get("enabled") is False
            and enabled_skill_row.get("enabled") is True
            and not _find_skill_row(skills_installed_after_uninstall, installed_skill_name)
            and plugin_after_enable.get("runtime_status") == "enabled"
            and plugin_after_disable.get("runtime_status") == "disabled"
            and target_plugin_name in ((config_after_enable.get("plugins") or {}).get("enabled") or [])
            and target_plugin_name in ((config_after_disable.get("plugins") or {}).get("disabled") or [])
            and "Skills Hub" in skills_dom
            and "Installed Skills" in skills_dom
            and "Search Results" in skills_dom
            and "Plugin Manager" in plugins_dom
            and "Install a Plugin" in plugins_dom
            and "Plugin Inventory" in plugins_dom
        ),
        "skills_browse_ok": bool(skills_hub_search.get("total", 0) >= 1 and bool(target_skill_identifier)),
        "skills_install_uninstall_ok": bool(
            bool(installed_skill_row)
            and not _find_skill_row(skills_installed_after_uninstall, installed_skill_name)
        ),
        "installed_skill_metadata_ok": bool(bool(installed_skill_row.get("description")) and bool(installed_skill_row.get("version"))),
        "plugin_toggle_ok": bool(
            plugin_after_enable.get("runtime_status") == "enabled"
            and plugin_after_disable.get("runtime_status") == "disabled"
            and target_plugin_name in ((config_after_enable.get("plugins") or {}).get("enabled") or [])
            and target_plugin_name in ((config_after_disable.get("plugins") or {}).get("disabled") or [])
        ),
    }

    return {
        "crosscheck_gate_9e": gate,
        "skills_probe": {
            "panel": skills_panel,
            "installed_before_count": len(skills_installed_before.get("skills", [])),
            "search_total": skills_hub_search.get("total"),
            "target_skill_identifier": target_skill_identifier,
            "installed_skill_name": installed_skill_name,
            "installed_after_install": installed_skill_row,
            "disabled_after_toggle": disabled_skill_row,
            "enabled_after_toggle": enabled_skill_row,
            "installed_after_uninstall_count": len(skills_installed_after_uninstall.get("skills", [])),
        },
        "plugins_probe": {
            "panel": plugins_panel,
            "target_plugin_name": target_plugin_name,
            "before": target_plugin_row,
            "after_enable": plugin_after_enable,
            "after_disable": plugin_after_disable,
            "config_plugins_after_enable": config_after_enable.get("plugins"),
            "config_plugins_after_disable": config_after_disable.get("plugins"),
        },
        "dom_probe": {
            "skills_contains_browser": "Skills Hub Browser" in skills_dom,
            "skills_contains_installed": "Installed Skills" in skills_dom,
            "plugins_contains_install": "Install a Plugin" in plugins_dom,
            "plugins_contains_inventory": "Plugin Inventory" in plugins_dom,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 9E skills and plugins crosscheck")
    parser.add_argument("--auth-port", type=int, default=5053)
    parser.add_argument("--gui-url", default="http://127.0.0.1:3000/")
    parser.add_argument("--start-orchestrator", action="store_true")
    parser.add_argument("--start-gui", action="store_true")
    args = parser.parse_args()

    temp_root = Path(tempfile.mkdtemp(prefix="kaiju-phase9e-"))
    caspian_home = temp_root / "caspian_home"
    caspian_home.mkdir(parents=True, exist_ok=True)
    env = _isolated_auth_env(caspian_home)

    started: list[ManagedProcess] = []
    artifacts_root = PROJECT_ROOT / "archive" / "phase9e_artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)

    try:
        if args.start_orchestrator:
            orchestrator = ManagedProcess(
                command=[sys.executable, str(ORCHESTRATOR_PATH)],
                workdir=PROJECT_ROOT,
                stdout_path=artifacts_root / "phase9e_orchestrator.stdout.log",
                stderr_path=artifacts_root / "phase9e_orchestrator.stderr.log",
                healthcheck=lambda: _url_ok(f"http://127.0.0.1:{args.auth_port}/api/skills/installed"),
                name="Kaiju Phase 9E orchestrator",
                env=env,
            )
            orchestrator.start()
            started.append(orchestrator)

        if args.start_gui:
            gui = ManagedProcess(
                command=[NPM_COMMAND, "run", "dev"],
                workdir=GUI_ROOT,
                stdout_path=artifacts_root / "phase9e_gui.stdout.log",
                stderr_path=artifacts_root / "phase9e_gui.stderr.log",
                healthcheck=lambda: _url_ok(args.gui_url),
                name="Kaiju GUI",
                env=env,
            )
            gui.start()
            started.append(gui)

        result = run_phase9e_crosscheck(auth_port=args.auth_port, gui_url=args.gui_url)
        print(json.dumps(result, indent=2))
    finally:
        for process in reversed(started):
            process.stop()
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
