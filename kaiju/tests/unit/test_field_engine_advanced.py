from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import Any


TEST_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = TEST_ROOT.parent
REPORT_PATH = TEST_ROOT / "reports" / "phase4_engine_report.json"

if str(TEST_ROOT) not in sys.path:
    sys.path.insert(0, str(TEST_ROOT))


TEST_MODULES = [
    "test_transient_solver",
    "test_topology_optimizer",
    "test_cht_solver",
    "test_toolpath_generator",
    "test_kinematics",
    "test_material_db",
]


def run_phase4_engine_crosscheck() -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    failures: list[str] = []
    for module_name in TEST_MODULES:
        try:
            module = importlib.import_module(module_name)
            result = module.run_test()
            result = result if isinstance(result, dict) else {"passed": bool(result)}
            result["module"] = module_name
            results.append(result)
            if not result.get("passed"):
                failures.append(module_name)
        except Exception as exc:
            failures.append(module_name)
            results.append({"module": module_name, "passed": False, "error": str(exc)})
    return {
        "phase": "mega_phase_4",
        "status": "passed" if not failures else "failed",
        "test_count": len(TEST_MODULES),
        "failures": failures,
        "results": results,
    }


def main() -> int:
    report = run_phase4_engine_crosscheck()
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
