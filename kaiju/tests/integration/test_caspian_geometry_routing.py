from __future__ import annotations

import json

from phase8_common import script_result, write_report


def run_test() -> dict:
    child = script_result("test_ai_command_routing.py", timeout_s=180)
    report = {"phase8_slot": "integration.caspian_geometry_routing", "passed": child["passed"], "child": child}
    write_report("phase8_integration_caspian_geometry_routing", report)
    return report


def test_caspian_geometry_routing() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
