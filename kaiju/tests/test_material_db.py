from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from knowledge_graph import compare_materials_payload, load_knowledge_graph, material_database_payload


def run_test() -> dict:
    graph = load_knowledge_graph()
    materials = graph.materials()
    metals = graph.materials_by_category("metal")
    comparison = compare_materials_payload(["aluminum_6061", "titanium_ti64", "copper_c101"])
    payload = material_database_payload(category="polymer", search="peek")
    assert len(materials) >= 50
    assert len(metals) >= 10
    assert comparison["best"]["strength"] == "titanium_ti64"
    assert payload["count"] >= 1
    return {
        "passed": True,
        "material_count": len(materials),
        "metal_count": len(metals),
        "categories": material_database_payload()["categories"],
        "comparison_best": comparison["best"],
    }


if __name__ == "__main__":
    print(json.dumps(run_test(), indent=2))
