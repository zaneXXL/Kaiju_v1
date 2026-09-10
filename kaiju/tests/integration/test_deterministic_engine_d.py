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


def _tools_panel_report() -> dict[str, Any]:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is required for the Phase 9D panel coverage check.")
    script = """
import { toolsPanel } from './src/panels/settings/tools.js';

console.log(JSON.stringify({
  panelId: toolsPanel.id,
  sectionKeys: toolsPanel.sectionKeys ?? [],
  title: toolsPanel.title,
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


def _find_tool(categories: list[dict[str, Any]], tool_id: str) -> dict[str, Any]:
    return next((tool for tool in categories if tool.get("id") == tool_id), {})


def _find_provider(tool: dict[str, Any], name_fragment: str) -> dict[str, Any]:
    fragment = name_fragment.lower()
    return next((provider for provider in tool.get("providers", []) if fragment in str(provider.get("name", "")).lower()), {})


def run_phase9d_crosscheck(
    auth_port: int = 5053,
    gui_url: str = "http://127.0.0.1:3000/",
) -> dict[str, Any]:
    auth_base = f"http://127.0.0.1:{auth_port}"
    panel_report = _tools_panel_report()

    status_before = _json_request(f"{auth_base}/api/tools/status")
    categories_before = _json_request(f"{auth_base}/api/tools/categories")
    config_before = _json_request(f"{auth_base}/api/config")
    config_path = Path(config_before["config_path"])

    categories = categories_before.get("categories", [])
    tts_tool = _find_tool(categories, "tts")
    web_tool = _find_tool(categories, "web")
    tts_provider_names = [provider.get("name") for provider in tts_tool.get("providers", [])]
    edge_provider = _find_provider(tts_tool, "edge")
    openai_provider = _find_provider(tts_tool, "openai")
    eleven_provider = _find_provider(tts_tool, "eleven")
    exa_provider = _find_provider(web_tool, "exa")

    missing_guidance_ok = bool(
        openai_provider.get("env_vars")
        and next((item for item in openai_provider.get("env_vars", []) if item.get("key") == "VOICE_TOOLS_OPENAI_KEY" and item.get("url")), None)
        and exa_provider.get("env_vars")
        and next((item for item in exa_provider.get("env_vars", []) if item.get("key") == "EXA_API_KEY" and item.get("url")), None)
        and any(tool.get("missing_env") for tool in status_before.get("toolsets", []))
    )

    tts_enable = _json_request(
        f"{auth_base}/api/tools/config",
        method="PATCH",
        payload={"toolset": "tts", "enabled": True},
    )
    web_enable = _json_request(
        f"{auth_base}/api/tools/config",
        method="PATCH",
        payload={"toolset": "web", "enabled": True},
    )
    edge_switch = _json_request(
        f"{auth_base}/api/tools/config",
        method="PATCH",
        payload={"toolset": "tts", "provider_id": edge_provider.get("id")},
    )
    env_save = _json_request(
        f"{auth_base}/api/tools/env",
        method="POST",
        payload={
            "values": {
                "ELEVENLABS_API_KEY": "phase9d_elevenlabs_key",
                "VOICE_TOOLS_OPENAI_KEY": "phase9d_openai_key",
                "EXA_API_KEY": "phase9d_exa_key",
            },
        },
    )
    eleven_switch = _json_request(
        f"{auth_base}/api/tools/config",
        method="PATCH",
        payload={"toolset": "tts", "provider_id": eleven_provider.get("id")},
    )
    openai_switch = _json_request(
        f"{auth_base}/api/tools/config",
        method="PATCH",
        payload={"toolset": "tts", "provider_id": openai_provider.get("id")},
    )
    web_switch = _json_request(
        f"{auth_base}/api/tools/config",
        method="PATCH",
        payload={"toolset": "web", "provider_id": exa_provider.get("id")},
    )
    mcp_patch = _json_request(
        f"{auth_base}/api/tools/config",
        method="PATCH",
        payload={
            "mcp_servers": [
                {
                    "name": "phase9d_demo",
                    "enabled": True,
                    "transport": "http",
                    "url": "http://127.0.0.1:7999/mcp",
                    "tools_include": ["demo_lookup", "demo_create"],
                    "tools_exclude": ["demo_delete"],
                }
            ]
        },
    )

    config_after = _json_request(f"{auth_base}/api/config")
    status_after = _json_request(f"{auth_base}/api/tools/status")
    categories_after = _json_request(f"{auth_base}/api/tools/categories")
    config_file = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    tools_dom = _dump_dom(f"{gui_url}?settingsPanel=tools#/settings")

    tts_section = (config_after.get("config", {}).get("tts") or {})
    web_section = (config_after.get("config", {}).get("web") or {})
    mcp_servers = status_after.get("mcp_servers", [])
    mcp_server = next((server for server in mcp_servers if server.get("name") == "phase9d_demo"), {})
    platform_toolsets = ((config_file.get("platform_toolsets") or {}).get("cli") or [])

    gate = {
        "passed": bool(
            panel_report.get("panelId") == "tools"
            and {"toolsets", "platform_toolsets", "web", "browser", "tts", "mcp_servers"}.issubset(set(panel_report.get("sectionKeys", [])))
            and "Microsoft Edge TTS" in tts_provider_names
            and "OpenAI TTS" in tts_provider_names
            and "ElevenLabs" in tts_provider_names
            and missing_guidance_ok
            and any(tool.get("id") == "tts" and tool.get("enabled") for tool in tts_enable.get("toolsets", []))
            and any(tool.get("id") == "web" and tool.get("enabled") for tool in web_enable.get("toolsets", []))
            and tts_section.get("provider") == "openai"
            and web_section.get("backend") == "exa"
            and (config_file.get("tts") or {}).get("provider") == "openai"
            and (config_file.get("web") or {}).get("backend") == "exa"
            and "tts" in platform_toolsets
            and "web" in platform_toolsets
            and bool(env_save.get("saved_keys"))
            and bool(mcp_server)
            and mcp_server.get("url") == "http://127.0.0.1:7999/mcp"
            and mcp_server.get("tools_include") == ["demo_lookup", "demo_create"]
            and mcp_server.get("tools_exclude") == ["demo_delete"]
            and "Tool Configuration" in tools_dom
            and "Tool Availability Matrix" in tools_dom
            and "Text-to-Speech" in tools_dom
            and "MCP Server Editor" in tools_dom
            and ("✓" in tools_dom or "Missing Setup" in tools_dom)
        ),
        "tool_grid_ok": bool(
            "Tool Availability Matrix" in tools_dom
            and any(tool.get("id") == "tts" for tool in status_before.get("toolsets", []))
            and any(tool.get("id") == "web" for tool in status_before.get("toolsets", []))
        ),
        "missing_env_guidance_ok": missing_guidance_ok,
        "tts_provider_ok": bool(
            "Microsoft Edge TTS" in tts_provider_names
            and "OpenAI TTS" in tts_provider_names
            and "ElevenLabs" in tts_provider_names
            and tts_section.get("provider") == "openai"
        ),
        "web_backend_ok": bool(web_section.get("backend") == "exa"),
        "mcp_editor_ok": bool(
            mcp_server
            and mcp_server.get("url") == "http://127.0.0.1:7999/mcp"
            and mcp_server.get("tools_include") == ["demo_lookup", "demo_create"]
        ),
    }

    return {
        "crosscheck_gate_9d": gate,
        "panel_probe": panel_report,
        "status_probe": {
            "tool_count": len(status_before.get("toolsets", [])),
            "tts_before": next((tool for tool in status_before.get("toolsets", []) if tool.get("id") == "tts"), {}),
            "web_before": next((tool for tool in status_before.get("toolsets", []) if tool.get("id") == "web"), {}),
            "tts_after": next((tool for tool in status_after.get("toolsets", []) if tool.get("id") == "tts"), {}),
            "web_after": next((tool for tool in status_after.get("toolsets", []) if tool.get("id") == "web"), {}),
        },
        "provider_probe": {
            "tts_provider_names": tts_provider_names,
            "edge_provider": edge_provider.get("id"),
            "openai_provider": openai_provider.get("id"),
            "eleven_provider": eleven_provider.get("id"),
            "exa_provider": exa_provider.get("id"),
        },
        "config_probe": {
            "config_path": str(config_path),
            "tts_before": config_before.get("config", {}).get("tts"),
            "tts_after": config_after.get("config", {}).get("tts"),
            "web_after": config_after.get("config", {}).get("web"),
            "platform_toolsets_cli": platform_toolsets,
            "saved_keys": env_save.get("saved_keys", []),
            "edge_switch_updated": edge_switch.get("updated"),
            "eleven_switch_updated": eleven_switch.get("updated"),
            "openai_switch_updated": openai_switch.get("updated"),
            "web_switch_updated": web_switch.get("updated"),
        },
        "mcp_probe": {
            "status_count": len(mcp_servers),
            "server": mcp_server,
            "config_file_mcp": (config_file.get("mcp_servers") or {}).get("phase9d_demo"),
            "patch_updated": mcp_patch.get("updated"),
        },
        "dom_probe": {
            "contains_tool_configuration": "Tool Configuration" in tools_dom,
            "contains_matrix": "Tool Availability Matrix" in tools_dom,
            "contains_tts": "Text-to-Speech" in tools_dom,
            "contains_mcp": "MCP Server Editor" in tools_dom,
        },
        "category_probe": {
            "tool_ids": [tool.get("id") for tool in categories_after.get("categories", [])],
            "tts_provider_count": len(tts_tool.get("providers", [])),
            "web_provider_count": len(web_tool.get("providers", [])),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 9D tool configuration crosscheck")
    parser.add_argument("--auth-port", type=int, default=5053)
    parser.add_argument("--gui-url", default="http://127.0.0.1:3000/")
    parser.add_argument("--start-orchestrator", action="store_true")
    parser.add_argument("--start-gui", action="store_true")
    args = parser.parse_args()

    temp_root = Path(tempfile.mkdtemp(prefix="kaiju-phase9d-"))
    caspian_home = temp_root / "caspian_home"
    caspian_home.mkdir(parents=True, exist_ok=True)
    env = _isolated_auth_env(caspian_home)

    started: list[ManagedProcess] = []
    artifacts_root = PROJECT_ROOT / "archive" / "phase9d_artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)

    try:
        if args.start_orchestrator:
            orchestrator = ManagedProcess(
                command=[sys.executable, str(ORCHESTRATOR_PATH)],
                workdir=PROJECT_ROOT,
                stdout_path=artifacts_root / "phase9d_orchestrator.stdout.log",
                stderr_path=artifacts_root / "phase9d_orchestrator.stderr.log",
                healthcheck=lambda: _url_ok(f"http://127.0.0.1:{args.auth_port}/api/tools/status"),
                name="Kaiju tools orchestrator",
                env=env,
            )
            orchestrator.start()
            started.append(orchestrator)

        if args.start_gui:
            gui = ManagedProcess(
                command=[NPM_COMMAND, "run", "dev"],
                workdir=GUI_ROOT,
                stdout_path=artifacts_root / "phase9d_gui.stdout.log",
                stderr_path=artifacts_root / "phase9d_gui.stderr.log",
                healthcheck=lambda: _url_ok(args.gui_url),
                name="Kaiju GUI",
                env=env,
            )
            gui.start()
            started.append(gui)

        result = run_phase9d_crosscheck(auth_port=args.auth_port, gui_url=args.gui_url)
        print(json.dumps(result, indent=2))
    finally:
        for process in reversed(started):
            process.stop()
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
