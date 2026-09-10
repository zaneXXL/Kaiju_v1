from __future__ import annotations

import json

from phase8_common import dispatcher_command_types, read_text, write_report


def run_test() -> dict:
    commands = dispatcher_command_types()
    sweeps = read_text("core/engine/GeometryStore.Sweeps.cs")
    checks = {
        "sphere_command": "shape.sphere" in commands,
        "box_command": "shape.box" in commands,
        "cylinder_command": "shape.cylinder" in commands,
        "helix_ai_alias": "ai.sweep.helix" in commands,
        "helix_cad_alias": "shape.helical_sweep" in commands,
        "helix_store_method": "CreateHelicalSweepAsync" in sweeps,
    }
    report = {"phase8_slot": "unit.geometry_primitives", "passed": all(checks.values()), "checks": checks}
    write_report("phase8_unit_geometry_primitives", report)
    return report


def test_geometry_primitives() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
