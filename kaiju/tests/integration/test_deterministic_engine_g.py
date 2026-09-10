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


def _seed_agent_runtime(caspian_home: Path) -> dict[str, Any]:
    logs_dir = caspian_home / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    (logs_dir / "agent.log").write_text(
        "\n".join(
            [
                "2026-05-21 10:00:00 INFO agent.runtime: Phase 9G agent booted",
                "2026-05-21 10:00:01 WARNING agent.runtime: Phase 9G sample warning",
                "2026-05-21 10:00:02 ERROR agent.runtime: Phase 9G sample error",
                "2026-05-21 10:00:03 INFO agent.scheduler: Dashboard monitor ready",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (logs_dir / "errors.log").write_text(
        "\n".join(
            [
                "2026-05-21 10:00:00 ERROR agent.errors: Phase 9G error stream primed",
                "2026-05-21 10:00:01 WARNING agent.errors: Phase 9G warning stream primed",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (logs_dir / "gateway.log").write_text(
        "2026-05-21 10:00:00 INFO gateway.runtime: Gateway mirror ready\n",
        encoding="utf-8",
    )

    db = SessionDB(caspian_home / "state.db")
    try:
        agent_session = "phase9g_agent_session"
        gateway_session = "phase9g_gateway_session"
        db.create_session(
            agent_session,
            "agent",
            model="phase9g-model",
            system_prompt="Phase 9G dashboard monitor session",
        )
        db.set_session_title(agent_session, "Phase 9G Agent Session")
        db.append_message(agent_session, "user", "Check dashboard runtime health.")
        db.append_message(agent_session, "assistant", "Dashboard runtime health looks ready.")

        db.create_session(
            gateway_session,
            "gateway",
            model="phase9g-gateway-model",
            system_prompt="Phase 9G gateway mirror session",
        )
        db.set_session_title(gateway_session, "Phase 9G Gateway Session")
        db.append_message(gateway_session, "user", "Mirror the dashboard status.")
        db.append_message(gateway_session, "assistant", "Dashboard status is mirrored.")
    finally:
        db.close()

    return {
        "logs_dir": str(logs_dir),
        "agent_session": agent_session,
        "gateway_session": gateway_session,
    }


def _create_cron_probe_script(temp_root: Path) -> Path:
    script_path = temp_root / "phase9g_cron_probe.py"
    script_path.write_text(
        "from pathlib import Path\n"
        "print('phase9g cron probe')\n"
        "Path('phase9g_cron_probe.out').write_text('ok\\n', encoding='utf-8')\n",
        encoding="utf-8",
    )
    return script_path


def run_phase9g_crosscheck(
    auth_port: int = 5053,
    gui_url: str = "http://127.0.0.1:3000/",
    temp_root: Path | None = None,
) -> dict[str, Any]:
    auth_base = f"http://127.0.0.1:{auth_port}"
    temp_root = temp_root or Path(tempfile.mkdtemp(prefix="kaiju-phase9g-"))
    caspian_home = temp_root / "caspian_home"
    caspian_home.mkdir(parents=True, exist_ok=True)
    seed_info = _seed_agent_runtime(caspian_home)

    status = _json_request(f"{auth_base}/api/agent/status")
    doctor = _json_request(f"{auth_base}/api/agent/doctor")
    doctor_fix = _json_request(f"{auth_base}/api/agent/doctor?fix=1")
    logs_agent = _json_request(f"{auth_base}/api/agent/logs?log=agent&limit=10")
    logs_errors = _json_request(f"{auth_base}/api/agent/logs?log=errors&limit=10")
    sessions = _json_request(f"{auth_base}/api/agent/sessions?limit=25")
    usage = _json_request(f"{auth_base}/api/agent/usage?days=30")
    cron_list_before = _json_request(
        f"{auth_base}/api/agent/cron",
        method="POST",
        payload={"action": "list", "show_all": True},
    )

    probe_script = _create_cron_probe_script(temp_root)
    cron_create = _json_request(
        f"{auth_base}/api/agent/cron",
        method="POST",
        payload={
            "action": "create",
            "schedule": "every 1d",
            "name": "Phase 9G Dashboard Probe",
            "prompt": "Emit a probe line for the Phase 9G dashboard.",
            "deliver": "local",
            "repeat": 1,
            "script": str(probe_script),
            "workdir": str(temp_root),
            "no_agent": True,
        },
    )
    job = cron_create.get("job") or {}
    job_id = str(job.get("id") or "").strip()
    if not job_id:
        raise RuntimeError("Cron job creation did not return a job id.")
    cron_pause = _json_request(
        f"{auth_base}/api/agent/cron",
        method="POST",
        payload={"action": "pause", "job_id": job_id, "reason": "phase9g pause probe"},
    )
    cron_resume = _json_request(
        f"{auth_base}/api/agent/cron",
        method="POST",
        payload={"action": "resume", "job_id": job_id},
    )
    cron_trigger = _json_request(
        f"{auth_base}/api/agent/cron",
        method="POST",
        payload={"action": "trigger", "job_id": job_id},
    )
    cron_delete = _json_request(
        f"{auth_base}/api/agent/cron",
        method="POST",
        payload={"action": "delete", "job_id": job_id},
    )
    cron_list_after = _json_request(
        f"{auth_base}/api/agent/cron",
        method="POST",
        payload={"action": "list", "show_all": True},
    )

    dashboard_dom = _dump_dom(f"{gui_url}#/dashboard")

    gate = {
        "passed": bool(
            status.get("ok")
            and str(status.get("agent_state") or "").lower() in {"running", "stopped"}
            and isinstance(doctor.get("summary"), dict)
            and int((doctor.get("summary") or {}).get("lines") or 0) > 0
            and bool(doctor.get("output"))
            and doctor_fix.get("fix") is True
            and int(logs_agent.get("count") or 0) > 0
            and int(logs_errors.get("count") or 0) > 0
            and logs_errors.get("log_name") == "errors"
            and int(sessions.get("count") or 0) >= 2
            and bool(usage.get("ok"))
            and cron_list_before.get("ok")
            and cron_create.get("ok")
            and job_id
            and cron_pause.get("ok")
            and cron_resume.get("ok")
            and cron_trigger.get("ok")
            and cron_delete.get("ok")
            and cron_list_after.get("ok")
            and int(cron_list_after.get("count") or 0) == int(cron_list_before.get("count") or 0)
            and "Agent Dashboard" in dashboard_dom
            and "Recent Sessions" in dashboard_dom
            and "Log Viewer" in dashboard_dom
            and "Cron Manager" in dashboard_dom
            and "Run Doctor" in dashboard_dom
            and "Tail Controls" in dashboard_dom
            and "Scheduled Jobs" in dashboard_dom
        ),
        "status_ok": status,
        "doctor_ok": doctor,
        "doctor_fix": doctor_fix,
        "logs_agent": logs_agent,
        "logs_errors": logs_errors,
        "sessions": sessions,
        "usage": usage,
        "cron": {
            "before": cron_list_before,
            "create": cron_create,
            "pause": cron_pause,
            "resume": cron_resume,
            "trigger": cron_trigger,
            "delete": cron_delete,
            "after": cron_list_after,
        },
        "dashboard_dom": {
            "contains_dashboard": "Agent Dashboard" in dashboard_dom,
            "contains_sessions": "Recent Sessions" in dashboard_dom,
            "contains_logs": "Log Viewer" in dashboard_dom,
            "contains_cron": "Cron Manager" in dashboard_dom,
            "contains_doctor_button": "Run Doctor" in dashboard_dom,
            "contains_tail_controls": "Tail Controls" in dashboard_dom,
            "contains_scheduled_jobs": "Scheduled Jobs" in dashboard_dom,
        },
        "seed_info": seed_info,
    }
    return {"crosscheck_gate_9g": gate}


def main() -> None:
    parser = argparse.ArgumentParser(description="Kaiju Phase 9G agent runtime dashboard crosscheck")
    parser.add_argument("--auth-port", type=int, default=5053)
    parser.add_argument("--gui-url", default="http://127.0.0.1:3000/")
    parser.add_argument("--start-orchestrator", action="store_true")
    parser.add_argument("--start-gui", action="store_true")
    args = parser.parse_args()

    temp_root = Path(tempfile.mkdtemp(prefix="kaiju-phase9g-"))
    caspian_home = temp_root / "caspian_home"
    caspian_home.mkdir(parents=True, exist_ok=True)
    env = _isolated_env(caspian_home)

    started: list[ManagedProcess] = []
    artifacts_root = PROJECT_ROOT / "archive" / "phase9g_artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)

    try:
        if args.start_orchestrator:
            orchestrator = ManagedProcess(
                command=[sys.executable, str(ORCHESTRATOR_PATH)],
                workdir=PROJECT_ROOT,
                stdout_path=artifacts_root / "phase9g_orchestrator.stdout.log",
                stderr_path=artifacts_root / "phase9g_orchestrator.stderr.log",
                healthcheck=lambda: _url_ok(f"http://127.0.0.1:{args.auth_port}/api/auth/status"),
                name="Kaiju agent orchestrator",
                env=env,
            )
            orchestrator.start()
            started.append(orchestrator)

        if args.start_gui:
            gui = ManagedProcess(
                command=[NPM_COMMAND, "run", "dev"],
                workdir=GUI_ROOT,
                stdout_path=artifacts_root / "phase9g_gui.stdout.log",
                stderr_path=artifacts_root / "phase9g_gui.stderr.log",
                healthcheck=lambda: _url_ok(args.gui_url),
                name="Kaiju GUI",
                env=env,
            )
            gui.start()
            started.append(gui)

        result = run_phase9g_crosscheck(auth_port=args.auth_port, gui_url=args.gui_url, temp_root=temp_root)
        print(json.dumps(result, indent=2))
    finally:
        for process in reversed(started):
            process.stop()
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
