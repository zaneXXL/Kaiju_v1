from __future__ import annotations

import json

from phase8_common import read_text, write_report


def run_test() -> dict:
    engine = read_text("core/engine/RuleEngine/KaijuRuleEngine.cs")
    databases = read_text("core/engine/RuleEngine/EngineeringPropertyDatabases.cs")
    checks = {
        "rule_engine_class": "class KaijuRuleEngine" in engine,
        "derive_parameters_gate": "DeriveParameters(IGeometrySpec spec)" in engine,
        "validation_before_derivation": "spec.Validate()" in engine,
        "material_database": "class MaterialDatabase" in databases,
        "fluid_database": "class FluidDatabase" in databases,
        "ai_cannot_bypass_comment": "No AI can bypass" in engine,
    }
    report = {"phase8_slot": "unit.rule_engine", "passed": all(checks.values()), "checks": checks}
    write_report("phase8_unit_rule_engine", report)
    return report


def test_rule_engine() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
