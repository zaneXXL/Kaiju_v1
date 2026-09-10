from __future__ import annotations

import json

from phase8_common import dispatcher_command_types, read_text, write_report


def run_test() -> dict:
    commands = dispatcher_command_types()
    dispatcher = read_text("core/engine/CommandDispatcher.cs")
    checks = {
        "union": "bool.union" in commands and "BoolUnionAsync" in dispatcher,
        "subtract": "bool.subtract" in commands and "BoolSubtractAsync" in dispatcher,
        "intersect": "bool.intersect" in commands and "BoolIntersectAsync" in dispatcher,
        "smooth_union": "bool.smooth_union" in commands,
        "smooth_subtract": "bool.smooth_subtract" in commands,
        "smooth_intersect": "bool.smooth_intersect" in commands,
    }
    report = {"phase8_slot": "unit.boolean_operations", "passed": all(checks.values()), "checks": checks}
    write_report("phase8_unit_boolean_operations", report)
    return report


def test_boolean_operations() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
