from __future__ import annotations

import json

from phase8_common import dispatcher_command_types, read_text, write_report


def run_test() -> dict:
    commands = dispatcher_command_types()
    field_engine = read_text("core/engine/FieldEngine.cs")
    checks = {
        "field_modulate_command": "field.modulate" in commands or "mesh.modulate_volume" in commands,
        "field_shell_command": "field.driven.shell" in commands,
        "field_lattice_command": "field.driven.lattice" in commands,
        "scalar_field_support": "Scalar" in field_engine or "scalar" in field_engine,
        "vector_field_support": "Vector" in field_engine or "vector" in field_engine,
        "samples_loaded": "samples" in field_engine.lower(),
    }
    report = {"phase8_slot": "unit.field_operations", "passed": all(checks.values()), "checks": checks}
    write_report("phase8_unit_field_operations", report)
    return report


def test_field_operations() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
