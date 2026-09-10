from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
GUI = PROJECT_ROOT / "gui"
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from product_builder import ProductBuilder


REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "upgrade_phase7_report.json"


def read_gui_css() -> str:
    chunks = sorted((GUI / "src" / "styles").glob("*.css"))
    return "\n".join([
        (GUI / "index.css").read_text(encoding="utf-8"),
        *(path.read_text(encoding="utf-8") for path in chunks),
    ])


def write_report(payload: dict) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    existing = {}
    if REPORT_PATH.exists():
        existing = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    checks_by_name = {item.get("name", str(index)): item for index, item in enumerate(existing.get("checks", []))}
    for item in payload.get("checks", []):
        checks_by_name[item.get("name", str(len(checks_by_name)))] = item
    checks = list(checks_by_name.values())
    existing.update(payload)
    existing["checks"] = checks
    existing["phase"] = "upgrade_v2_phase7"
    existing["passed"] = all(item.get("passed", False) for item in checks)
    REPORT_PATH.write_text(json.dumps(existing, indent=2), encoding="utf-8")


def test_bracket_product_plan_build_validate() -> dict:
    with tempfile.TemporaryDirectory() as raw:
        builder = ProductBuilder(Path(raw) / "products.json")
        plan = builder.plan_product("Build a lightweight bracket with 4 mounting holes that survives 2200 N")
        assert plan.title.lower().startswith("validated")
        assert len(plan.components) >= 7
        assert sum(1 for component in plan.components if "hole" in component.id) == 4
        result = builder.build_product(plan)
        assembly = result["assembly"]
        validation = result["validation"]
        assert len(result["commands"]) == len(plan.components)
        assert validation["passed"]
        assert assembly["components"][0]["command"]["type"].startswith("shape.")
        return {"name": "bracket_product_plan_build_validate", "passed": True, "components": len(plan.components), "score": validation["score"]}


def test_drone_product_plan_and_iteration() -> dict:
    with tempfile.TemporaryDirectory() as raw:
        builder = ProductBuilder(Path(raw) / "products.json")
        plan = builder.plan_product("Design a compact quadcopter drone frame with motor mounts, landing gear, and battery bay")
        names = " ".join(component.name.lower() for component in plan.components)
        assert "motor mount" in names
        assert "landing gear" in names
        assert "battery" in names
        assembly = builder.assemble(plan)
        iterated = builder.iterate(assembly, "make it lighter while retaining arm stiffness")
        assert len(iterated.components) > len(assembly.components)
        assert iterated.validation["score"] >= 0.75
        return {"name": "drone_product_plan_and_iteration", "passed": True, "components": len(plan.components), "iteration_components": len(iterated.components)}


def test_product_builder_gui_and_orchestrator_hooks() -> dict:
    panel = (GUI / "src" / "panels" / "product-builder-panel.js").read_text(encoding="utf-8")
    service = (GUI / "src" / "services" / "product-builder-client.js").read_text(encoding="utf-8")
    app_js = (GUI / "src" / "app.js").read_text(encoding="utf-8")
    css = read_gui_css()
    orchestrator = (AI_BRIDGE / "ai_orchestrator.py").read_text(encoding="utf-8")

    for token in ["createProductBuilderPanel", "Plan Product", "Build Product", "Validate", "Iterate"]:
        assert token in panel
    for token in ["product_plan", "product_build", "product_validate", "product_iterate"]:
        assert token in service
    for token in ["data-module=\"product-builder\"", "product_builder_result", "sendProductBuild"]:
        assert token in app_js
    for token in ["PRODUCT_BUILDER", "product_plan", "product_build", "product_validate", "product_iterate"]:
        assert token in orchestrator
    for token in [".product-builder-panel", ".advanced-component-list", ".advanced-builder-grid"]:
        assert token in css
    return {"name": "product_builder_gui_and_orchestrator_hooks", "passed": True}


def run() -> list[dict]:
    return [
        test_bracket_product_plan_build_validate(),
        test_drone_product_plan_and_iteration(),
        test_product_builder_gui_and_orchestrator_hooks(),
    ]


if __name__ == "__main__":
    checks = run()
    write_report({"product_builder_checks": checks, "checks": checks})
    print(json.dumps({"passed": True, "checks": checks}, indent=2))
