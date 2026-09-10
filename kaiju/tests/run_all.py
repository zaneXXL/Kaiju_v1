from __future__ import annotations

import argparse
import fnmatch
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


TEST_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = TEST_ROOT.parent
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
REPORT_ROOT = TEST_ROOT / "reports"
RUN_REPORT_ROOT = REPORT_ROOT / "run_all"

DEFAULT_PATTERNS = [
    "unit/test_*.py",
    "integration/test_*.py",
    "test_*.py",
    "smoke_test.py",
    "final_crosscheck.py",
    "rule_test.py",
]
MANAGED_SERVICE_ARGS: dict[str, list[str]] = {
    "test_field_engine.py": ["--start-server"],
    "test_ai_bridge.py": ["--start-server"],
    "test_simulation_pipeline.py": ["--start-server", "--start-orchestrator", "--start-gui"],
    "test_advanced_geometry.py": ["--start-server"],
    "test_node_graph.py": ["--start-server", "--start-orchestrator"],
    "test_deterministic_engine_a.py": ["--start-orchestrator", "--start-gui"],
    "test_deterministic_engine_b.py": ["--start-orchestrator", "--start-gui"],
    "test_deterministic_engine_c.py": ["--start-orchestrator", "--start-gui"],
    "test_deterministic_engine_d.py": ["--start-orchestrator", "--start-gui"],
    "test_deterministic_engine_e.py": ["--start-orchestrator", "--start-gui"],
    "test_deterministic_engine_f.py": ["--start-orchestrator", "--start-gui"],
    "test_deterministic_engine_g.py": ["--start-orchestrator", "--start-gui"],
    "test_deterministic_engine_h.py": ["--start-orchestrator", "--start-gui"],
    "smoke_test.py": ["--start-orchestrator"],
}


def discover_scripts(patterns: list[str]) -> list[Path]:
    scripts: list[Path] = []
    for script in TEST_ROOT.rglob("*.py"):
        if script.name in {"__init__.py", Path(__file__).name}:
            continue
        if "__pycache__" in script.parts:
            continue
        rel_name = script.relative_to(TEST_ROOT).as_posix()
        if any(fnmatch.fnmatch(rel_name, pattern) or fnmatch.fnmatch(script.name, pattern) for pattern in patterns):
            scripts.append(script)
    return sorted(scripts, key=lambda path: path.relative_to(TEST_ROOT).as_posix())


def run_script(script: Path, python_exe: str, timeout_s: int, managed_services: bool) -> dict[str, Any]:
    RUN_REPORT_ROOT.mkdir(parents=True, exist_ok=True)
    stdout_path = RUN_REPORT_ROOT / f"{script.stem}.stdout.log"
    stderr_path = RUN_REPORT_ROOT / f"{script.stem}.stderr.log"
    extra_args = MANAGED_SERVICE_ARGS.get(script.name, []) if managed_services else []
    command = [python_exe, str(script), *extra_args]
    env = os.environ.copy()
    pythonpath_parts = [str(PROJECT_ROOT), str(AI_BRIDGE_ROOT)]
    if env.get("PYTHONPATH"):
        pythonpath_parts.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(pythonpath_parts)

    started_at = time.time()
    result: dict[str, Any] = {
        "script": script.name,
        "command": command,
        "stdout": str(stdout_path.relative_to(PROJECT_ROOT)),
        "stderr": str(stderr_path.relative_to(PROJECT_ROOT)),
        "managed_services": bool(extra_args),
    }
    try:
        with stdout_path.open("w", encoding="utf-8") as stdout_handle, stderr_path.open(
            "w", encoding="utf-8"
        ) as stderr_handle:
            completed = subprocess.run(
                command,
                cwd=str(PROJECT_ROOT),
                env=env,
                stdout=stdout_handle,
                stderr=stderr_handle,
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


def write_summary(results: list[dict[str, Any]]) -> Path:
    REPORT_ROOT.mkdir(parents=True, exist_ok=True)
    summary = {
        "runner": "kaiju.tests.run_all",
        "project_root": str(PROJECT_ROOT),
        "passed": all(item["passed"] for item in results),
        "total": len(results),
        "failed": [item["script"] for item in results if not item["passed"]],
        "results": results,
    }
    report_path = REPORT_ROOT / "run_all_report.json"
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    master_path = REPORT_ROOT / "master_test_report.json"
    master_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return report_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Kaiju crosscheck scripts from one cleaned test harness.")
    parser.add_argument("patterns", nargs="*", default=DEFAULT_PATTERNS, help="Filename patterns to run.")
    parser.add_argument("--python", default=sys.executable, help="Python executable used for child tests.")
    parser.add_argument("--timeout", type=int, default=600, help="Timeout in seconds per test script.")
    parser.add_argument("--fail-fast", action="store_true", help="Stop after the first failing script.")
    parser.add_argument(
        "--managed-services",
        action="store_true",
        help="Pass start flags to crosschecks that can launch their own local services.",
    )
    args = parser.parse_args()

    scripts = discover_scripts(args.patterns)
    if not scripts:
        print("No test scripts matched the requested patterns.", file=sys.stderr)
        return 2

    results: list[dict[str, Any]] = []
    for script in scripts:
        print(f"Running {script.name}...")
        result = run_script(script, args.python, args.timeout, args.managed_services)
        results.append(result)
        status = "PASS" if result["passed"] else "FAIL"
        print(f"{status} {script.name} ({result['duration_s']}s)")
        if args.fail_fast and not result["passed"]:
            break

    report_path = write_summary(results)
    print(f"Report written to {report_path.relative_to(PROJECT_ROOT)}")
    return 0 if all(item["passed"] for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
