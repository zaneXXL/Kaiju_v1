from __future__ import annotations

import json

from phase8_common import PROJECT_ROOT, write_report
from phase8_suite import PYTHON_TESTS, run_phase8_suite


def run_test() -> dict:
    required_paths = [
        *(PROJECT_ROOT / "tests" / test for test in PYTHON_TESTS),
        PROJECT_ROOT / "tests" / "fixtures" / "specs" / "heat_exchanger_spec.json",
        PROJECT_ROOT / "tests" / "fixtures" / "specs" / "bracket_spec.json",
        PROJECT_ROOT / "tests" / "fixtures" / "meshes" / "README.md",
        PROJECT_ROOT / "gui" / "playwright.config.js",
        PROJECT_ROOT / "gui" / "tests" / "e2e" / "gui-smoke.spec.js",
    ]
    structure_checks = {str(path.relative_to(PROJECT_ROOT)): path.exists() for path in required_paths}
    suite = run_phase8_suite(include_gui=False)
    report = {
        "phase": "reconstruction_phase_8",
        "passed": all(structure_checks.values()) and suite["passed"],
        "structure_checks": structure_checks,
        "suite": suite,
    }
    write_report("reconstruction_phase8_gate", report)
    return report


def test_reconstruction_phase8() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
