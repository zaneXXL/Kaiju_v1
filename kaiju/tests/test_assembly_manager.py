from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
for path in (PROJECT_ROOT, AI_BRIDGE_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from assembly_manager import AssemblyConstraint, AssemblyManager, Component
from simulation.kinematics_bridge import KinematicsBridge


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


def make_bbox(index: int) -> dict:
    start = index * 12.0
    return {
        "min": {"x": start, "y": -5.0, "z": -5.0},
        "max": {"x": start + 8.0, "y": 5.0, "z": 5.0},
    }


def main() -> int:
    with tempfile.TemporaryDirectory() as temp_dir:
        store_path = Path(temp_dir) / "assemblies.json"
        manager = AssemblyManager(store_path)
        assembly = manager.create_assembly("Phase 2 Verification Assembly", "asm_phase2")

        for index in range(60):
            parent_id = "comp_000" if index and index % 5 else None
            assembly.add_component(
                Component(
                    id=f"comp_{index:03d}",
                    name=f"Component {index:03d}",
                    geometry_id=f"shape_{index:03d}",
                    parent_id=parent_id,
                    loaded=index < 12,
                    lod_level=3 if index < 12 else 0,
                    metadata={
                        "triangle_count": 18000 + index * 25,
                        "material": "aluminum_6061" if index % 2 else "titanium_ti6al4v",
                        "quantity": 1 + (index % 3 == 0),
                        "mass_g": 12.5 + index,
                        "cost_usd": 4.2 + index * 0.1,
                    },
                    bbox=make_bbox(index),
                )
            )

        lock = assembly.add_constraint(AssemblyConstraint("lock_root", "lock", "comp_000"))
        mate = assembly.add_constraint(AssemblyConstraint("mate_001", "coincident", "comp_001", "comp_000"))
        assembly.isolate(["comp_001", "shape_002"])
        assembly.load_subassembly("comp_000", lod=2)
        manager.save()

        restored = AssemblyManager(store_path).active()
        validation = KinematicsBridge().validate_constraints([lock.to_dict(), mate.to_dict()]).to_dict()
        bom = restored.bill_of_materials()
        bbox = restored.get_bounding_box()

        checks = {
            "component_count": len(restored.components),
            "constraint_count": len(restored.constraints),
            "bom_rows": len(bom["rows"]),
            "loaded_memory_mb": restored.get_loaded_memory_mb(),
            "bbox_span_x": bbox["max"]["x"] - bbox["min"]["x"],
            "constraint_warnings": validation["warnings"],
            "root_locked": restored.components["comp_000"].locked,
            "isolate_preserved": restored.components["comp_001"].visible and restored.components["comp_002"].visible,
        }
        passed = (
            checks["component_count"] == 60
            and checks["constraint_count"] == 2
            and checks["bom_rows"] == 60
            and checks["loaded_memory_mb"] > 0
            and checks["bbox_span_x"] > 600
            and checks["root_locked"]
            and not checks["constraint_warnings"]
        )
        write_report("assembly_manager", {"passed": passed, "checks": checks})
        if not passed:
            print(json.dumps(checks, indent=2))
            return 1

    print("Assembly manager Phase 2 verification passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
