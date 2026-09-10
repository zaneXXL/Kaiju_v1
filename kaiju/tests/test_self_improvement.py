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

from pattern_library import PatternLibrary
from performance_predictor import PerformancePredictor
from self_improvement import SelfImprovementEngine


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


def make_engine(tmp: Path) -> SelfImprovementEngine:
    predictor = PerformancePredictor(tmp / "observations.json")
    library = PatternLibrary(tmp / "patterns.json")
    return SelfImprovementEngine(
        history_path=tmp / "history.json",
        predictor=predictor,
        pattern_library=library,
        context_graph_path=tmp / "context_graph.json",
    )


def test_learning_records_simulation_and_prediction() -> dict:
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        engine = make_engine(tmp)
        for index in range(10):
            load = 900 + index * 140
            wall = 2.0 + index * 0.18
            safety = 1.05 + index * 0.13
            result = engine.learn_from_result(
                f"bracket_{index:02d}",
                {
                    "type": "fea_result",
                    "design_params": {
                        "length_mm": 100 + index * 2,
                        "width_mm": 62,
                        "height_mm": 18,
                        "wall_thickness_mm": wall,
                        "load_n": load,
                        "rib_count": index % 4,
                        "hole_count": 4,
                    },
                    "max_stress_mpa": 255 - index * 7,
                    "displacement_mm": 1.8 - index * 0.08,
                    "safety_factor": safety,
                    "mass_g": 190 + wall * 30,
                },
            )
            assert result["observation"]["targets"]["safety_factor"] == safety

        prediction = engine.predict_performance({
            "length_mm": 112,
            "width_mm": 62,
            "height_mm": 18,
            "wall_thickness_mm": 3.1,
            "load_n": 1500,
            "rib_count": 2,
            "hole_count": 4,
        })
        envelope = prediction["prediction"]
        assert engine.sample_count == 10
        assert envelope["confidence"] > 0.55
        assert "max_stress_mpa" in envelope["predictions"]
        assert envelope["intervals"]["max_stress_mpa"]["high"] >= envelope["intervals"]["max_stress_mpa"]["low"]
        return {"name": "learning_records_simulation_and_prediction", "passed": True, "confidence": envelope["confidence"], "samples": engine.sample_count}


def test_suggestions_patterns_and_fail_warnings() -> dict:
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        engine = make_engine(tmp)
        engine.learn_from_result(
            "safe_bracket",
            {
                "type": "fea_result",
                "design_params": {"length_mm": 120, "width_mm": 72, "height_mm": 18, "wall_thickness_mm": 4, "load_n": 1200, "rib_count": 4, "hole_count": 4},
                "max_stress_mpa": 120,
                "displacement_mm": 0.4,
                "safety_factor": 2.2,
                "mass_g": 280,
            },
        )
        risky = engine.predict_performance({
            "length_mm": 160,
            "width_mm": 55,
            "height_mm": 10,
            "wall_thickness_mm": 0.8,
            "load_n": 9000,
            "hole_count": 8,
            "allowable_stress_mpa": 10,
        })
        suggestions = engine.suggest_improvements("risky_bracket", {"prompt": "lightweight bracket with holes", **risky["features"]})
        patterns = engine.pattern_library.find_applicable({"prompt": "lightweight bracket", "safety_factor": 2.0})
        assert risky["prediction"]["warnings"]
        assert suggestions["suggestions"]
        assert patterns
        assert any(pattern["category"] in {"structural", "lightweight"} for pattern in patterns)
        return {"name": "suggestions_patterns_and_fail_warnings", "passed": True, "warnings": len(risky["prediction"]["warnings"]), "patterns": len(patterns)}


def test_self_improvement_gui_and_orchestrator_hooks() -> dict:
    panel = (GUI / "src" / "panels" / "self-improvement-panel.js").read_text(encoding="utf-8")
    service = (GUI / "src" / "services" / "self-improvement-client.js").read_text(encoding="utf-8")
    app_js = (GUI / "src" / "app.js").read_text(encoding="utf-8")
    css = read_gui_css()
    orchestrator = (AI_BRIDGE / "ai_orchestrator.py").read_text(encoding="utf-8")

    for token in ["createSelfImprovementPanel", "Predict Before FEA", "Find Patterns", "advanced-panel"]:
        assert token in panel
    for token in ["self_improve_predict", "self_improve_suggest", "pattern_find", "pattern_list"]:
        assert token in service
    for token in ["data-module=\"self-improvement\"", "self_improvement_result", "pattern_library_result", "sendSelfImprovePredict"]:
        assert token in app_js
    for token in ["self_improve_learn", "self_improve_predict", "SELF_IMPROVEMENT_ENGINE", "_phase7_learn_from_simulation"]:
        assert token in orchestrator
    for token in [".advanced-panel", ".advanced-pattern-grid", ".self-improvement-panel"]:
        assert token in css
    return {"name": "self_improvement_gui_and_orchestrator_hooks", "passed": True}


def run() -> list[dict]:
    return [
        test_learning_records_simulation_and_prediction(),
        test_suggestions_patterns_and_fail_warnings(),
        test_self_improvement_gui_and_orchestrator_hooks(),
    ]


if __name__ == "__main__":
    checks = run()
    write_report({"self_improvement_checks": checks, "checks": checks})
    print(json.dumps({"passed": True, "checks": checks}, indent=2))
