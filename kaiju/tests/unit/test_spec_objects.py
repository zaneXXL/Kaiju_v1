from __future__ import annotations

import json
from pathlib import Path

from phase8_common import PROJECT_ROOT, read_text, write_report


SPEC_FILES = [
    "StructuralSpec.cs",
    "HeatExchangerSpec.cs",
    "PropulsionSpec.cs",
    "AerodynamicSpec.cs",
    "LatticeSpec.cs",
    "MedicalImplantSpec.cs",
    "AcousticSpec.cs",
]


def run_test() -> dict:
    base = PROJECT_ROOT / "core" / "engine" / "SpecificationObjects"
    interface = read_text("core/engine/SpecificationObjects/IGeometrySpec.cs")
    files = {path.name: path for path in base.glob("*.cs")}
    checks = {
        "interface_exists": "interface IGeometrySpec" in interface,
        "validation_contract": "ValidationResult Validate()" in interface,
        "boundary_conditions": "IReadOnlyList<BoundaryCondition>" in interface,
        "spec_domain_enum": "enum SpecDomain" in interface,
        "all_required_specs_present": all(name in files for name in SPEC_FILES),
    }
    for name in SPEC_FILES:
        text = Path(files[name]).read_text(encoding="utf-8") if name in files else ""
        checks[f"{name}_implements_contract"] = "IGeometrySpec" in text and "Validate()" in text
    report = {"phase8_slot": "unit.spec_objects", "passed": all(checks.values()), "checks": checks}
    write_report("phase8_unit_spec_objects", report)
    return report


def test_spec_objects() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
