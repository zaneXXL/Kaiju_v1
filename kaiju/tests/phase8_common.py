from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


TEST_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = TEST_ROOT.parent
REPO_ROOT = PROJECT_ROOT.parent
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
REPORT_ROOT = TEST_ROOT / "reports"

for path in (PROJECT_ROOT, AI_BRIDGE_ROOT, TEST_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


def read_text(relative_path: str) -> str:
    return (PROJECT_ROOT / relative_path).read_text(encoding="utf-8")


def read_json(relative_path: str) -> dict[str, Any]:
    return json.loads((PROJECT_ROOT / relative_path).read_text(encoding="utf-8"))


def dispatcher_command_types() -> set[str]:
    text = read_text("core/engine/CommandDispatcher.cs")
    return set(re.findall(r'case\s+"([^"]+)":', text))


def write_report(name: str, payload: dict[str, Any]) -> Path:
    REPORT_ROOT.mkdir(parents=True, exist_ok=True)
    target = REPORT_ROOT / f"{name}.json"
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target


def script_result(relpath: str, timeout_s: int = 120) -> dict[str, Any]:
    script = TEST_ROOT / relpath
    output_dir = REPORT_ROOT / "phase8_suite"
    output_dir.mkdir(parents=True, exist_ok=True)
    stdout_path = output_dir / f"{script.stem}.stdout.log"
    stderr_path = output_dir / f"{script.stem}.stderr.log"
    env = os.environ.copy()
    pythonpath = [str(PROJECT_ROOT), str(AI_BRIDGE_ROOT), str(TEST_ROOT)]
    if env.get("PYTHONPATH"):
        pythonpath.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(pythonpath)
    started_at = time.time()
    result: dict[str, Any] = {
        "script": relpath,
        "stdout": str(stdout_path.relative_to(PROJECT_ROOT)),
        "stderr": str(stderr_path.relative_to(PROJECT_ROOT)),
    }
    try:
        with stdout_path.open("w", encoding="utf-8") as stdout, stderr_path.open("w", encoding="utf-8") as stderr:
            completed = subprocess.run(
                [sys.executable, str(script)],
                cwd=str(PROJECT_ROOT),
                env=env,
                stdout=stdout,
                stderr=stderr,
                text=True,
                timeout=timeout_s,
                check=False,
            )
        result["returncode"] = completed.returncode
        result["passed"] = completed.returncode == 0
    except subprocess.TimeoutExpired:
        result["returncode"] = None
        result["passed"] = False
        result["error"] = f"Timed out after {timeout_s} seconds."
    result["duration_s"] = round(time.time() - started_at, 3)
    return result


def exit_with_report(report: dict[str, Any]) -> None:
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report.get("passed") else 1)
