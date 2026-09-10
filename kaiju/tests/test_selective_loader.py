from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
for path in (PROJECT_ROOT, AI_BRIDGE_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from assembly_manager import Assembly, AssemblyConstraint, Component
from selective_loader import SelectiveLoader


REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "upgrade_phase2_report.json"


def write_report(section: str, payload: dict) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report = {}
    if REPORT_PATH.exists():
        try:
            report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        except Exception:
            report = {}
    report[section] = payload
    report["phase"] = "upgrade_v2_phase_2"
    report["passed"] = all(value.get("passed", False) for key, value in report.items() if isinstance(value, dict) and key != "metadata")
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")


def make_component(index: int, loaded: bool = True) -> Component:
    return Component(
        id=f"comp_{index:03d}",
        name=f"LOD Part {index:03d}",
        geometry_id=f"shape_{index:03d}",
        loaded=loaded,
        lod_level=3 if loaded else 0,
        metadata={"triangle_count": 1_000_000, "material": "steel_4140"},
        bbox={
            "min": {"x": index * 35.0, "y": -8.0, "z": -8.0},
            "max": {"x": index * 35.0 + 18.0, "y": 8.0, "z": 8.0},
        },
    )


def build_assembly(count: int = 60) -> Assembly:
    assembly = Assembly("asm_lod", "Selective Loading Stress Assembly")
    for index in range(count):
        assembly.add_component(make_component(index, loaded=True))
    assembly.add_constraint(AssemblyConstraint("shaft_dependency", "concentric", "comp_010", "comp_011"))
    assembly.freeze("comp_000")
    return assembly


def main() -> int:
    assembly = build_assembly()
    loader = SelectiveLoader(memory_budget_mb=32)

    budget_report = loader.enforce_memory_budget(assembly).to_dict()
    camera_report = loader.update_for_camera(assembly, {"x": 12, "y": 0, "z": 0}, ["comp_010"]).to_dict()
    dependency_loader = SelectiveLoader(memory_budget_mb=1024)
    dependency_report = dependency_loader.load_component(assembly, "comp_010", lod=3).to_dict()

    simplified_lod1 = loader.simplify_mesh_payload(
        {"vertices": list(range(300)), "faces": list(range(300))},
        lod=1,
    )
    simplified_lod0 = loader.simplify_mesh_payload(
        {"vertices": list(range(300)), "faces": list(range(300))},
        lod=0,
    )

    checks = {
        "memory_budget_mb": budget_report["memory_budget_mb"],
        "memory_used_after_budget_mb": budget_report["memory_used_mb"],
        "budget_decisions": len(budget_report["decisions"]),
        "camera_decisions": len(camera_report["decisions"]),
        "dependency_loaded": assembly.require_component("comp_011").loaded,
        "dependency_report_decisions": dependency_report["decisions"],
        "lod1_face_count": len(simplified_lod1["faces"]),
        "lod0_face_count": len(simplified_lod0["faces"]),
        "locked_root_still_loaded": assembly.require_component("comp_000").loaded,
    }
    passed = (
        checks["memory_used_after_budget_mb"] <= checks["memory_budget_mb"]
        and checks["budget_decisions"] > 0
        and checks["dependency_loaded"]
        and checks["lod1_face_count"] < 300
        and checks["lod0_face_count"] <= 36
        and checks["locked_root_still_loaded"]
    )
    write_report("selective_loader", {"passed": passed, "checks": checks})
    if not passed:
        print(json.dumps(checks, indent=2))
        return 1

    print("Selective loader Phase 2 verification passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
