from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from phase8_common import PROJECT_ROOT, REPORT_ROOT, script_result, write_report


PYTHON_TESTS = [
    "unit/test_geometry_primitives.py",
    "unit/test_boolean_operations.py",
    "unit/test_tpms_lattices.py",
    "unit/test_field_operations.py",
    "unit/test_topology_optimizer.py",
    "unit/test_rule_engine.py",
    "unit/test_spec_objects.py",
    "unit/test_material_database.py",
    "integration/test_caspian_geometry_routing.py",
    "integration/test_fea_pipeline.py",
    "integration/test_cfd_pipeline.py",
    "integration/test_deterministic_loop.py",
    "integration/test_node_graph_execution.py",
    "integration/test_assembly_manager.py",
    "e2e/test_full_heat_exchanger_workflow.py",
    "e2e/test_full_bracket_workflow.py",
    "e2e/test_full_gui_smoke.py",
]


def _run_npm(command: list[str], timeout_s: int = 240) -> dict[str, Any]:
    out_dir = REPORT_ROOT / "phase8_suite"
    out_dir.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", "_".join(command)).strip("_")
    stdout_path = out_dir / f"{name}.stdout.log"
    stderr_path = out_dir / f"{name}.stderr.log"
    started = time.time()
    result: dict[str, Any] = {
        "command": command,
        "stdout": str(stdout_path.relative_to(PROJECT_ROOT)),
        "stderr": str(stderr_path.relative_to(PROJECT_ROOT)),
    }
    try:
        with stdout_path.open("w", encoding="utf-8") as stdout, stderr_path.open("w", encoding="utf-8") as stderr:
            completed = subprocess.run(
                ["npm.cmd" if sys.platform.startswith("win") else "npm", *command],
                cwd=str(PROJECT_ROOT / "gui"),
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
    result["duration_s"] = round(time.time() - started, 3)
    return result


def run_phase8_suite(include_gui: bool = False) -> dict[str, Any]:
    python_results = [script_result(test, timeout_s=180) for test in PYTHON_TESTS]
    gui_results: list[dict[str, Any]] = []
    if include_gui:
        gui_results.append(_run_npm(["run", "build"], timeout_s=240))
        gui_results.append(_run_npm(["run", "test:e2e:ci"], timeout_s=300))
    report = {
        "phase": "reconstruction_phase_8",
        "goal": "Full system testing: unit, integration, E2E, fixtures, and GUI Playwright coverage.",
        "passed": all(item["passed"] for item in python_results + gui_results),
        "python_total": len(python_results),
        "python_failed": [item["script"] for item in python_results if not item["passed"]],
        "gui_total": len(gui_results),
        "gui_failed": [item["command"] for item in gui_results if not item["passed"]],
        "python_results": python_results,
        "gui_results": gui_results,
    }
    write_report("reconstruction_phase8_report", report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Kaiju Reconstruction Phase 8 suite.")
    parser.add_argument("--include-gui", action="store_true", help="Also run npm build and Playwright smoke tests.")
    args = parser.parse_args()
    report = run_phase8_suite(include_gui=args.include_gui)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
