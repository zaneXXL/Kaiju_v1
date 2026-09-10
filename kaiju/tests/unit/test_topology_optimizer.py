from __future__ import annotations

import json

from phase8_common import script_result, write_report


def run_test() -> dict:
    child = script_result("test_topology_optimizer.py", timeout_s=120)
    report = {"phase8_slot": "unit.topology_optimizer", "passed": child["passed"], "child": child}
    write_report("phase8_unit_topology_optimizer", report)
    return report


def test_topology_optimizer() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
