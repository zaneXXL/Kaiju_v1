from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "reconstruction_phase5_report.json"
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))


from event_bus import (  # noqa: E402
    CASPIAN_AUTONOMY,
    KAIJU_EVENT_BUS,
    CaspianAutonomousActionEngine,
    KaijuEventBus,
    KaijuEventTypes,
    build_caspian_workflow,
    normalize_context_snapshot,
)


def _read(relative: str) -> str:
    return (PROJECT_ROOT / relative).read_text(encoding="utf-8")


def _exercise_event_bus() -> dict:
    bus = KaijuEventBus()
    event = bus.publish(
        KaijuEventTypes.SHAPE_CREATED,
        {
            "objectId": "shape_101",
            "label": "Structural Bracket",
            "bounds": {"x": 90, "y": 50, "z": 30},
            "material": "aluminum_6061",
        },
        source="test",
    )
    bus.publish(KaijuEventTypes.SHAPE_SELECTED, {"shape_id": "shape_101"}, source="test")
    bus.publish(KaijuEventTypes.FEA_COMPLETED, {"shape_id": "shape_101", "result": {"safety_factor": 1.2}}, source="test")
    snapshot = bus.snapshot()
    engine = CaspianAutonomousActionEngine()
    actions = engine.process(event, snapshot)
    suggestion = engine.process(
        bus.publish(KaijuEventTypes.FEA_COMPLETED, {"shape_id": "shape_101", "safety_factor": 1.15}, source="test"),
        bus.snapshot(),
    )

    return {
        "shape_indexed": "shape_101" in snapshot["shapes"],
        "selected_synced": snapshot["selected_shape_id"] == "shape_101",
        "fea_synced": snapshot["last_fea"]["shape_id"] == "shape_101",
        "autonomous_fea_action": bool(actions and actions[0]["action"] == "queue_fea"),
        "low_safety_suggestion": bool(suggestion and suggestion[0]["type"] == "caspian_suggestion"),
    }


def run_test() -> dict:
    app_js = _read("gui/src/app.js")
    orchestrator = _read("ai_bridge/ai_orchestrator.py")
    event_bus_py = _read("ai_bridge/event_bus.py")

    workflow = build_caspian_workflow("Build me a workflow for a gyroid heat exchanger")
    snapshot = normalize_context_snapshot({
        "selectedId": "shape_200",
        "objects": [{"objectId": "shape_200", "label": "Nozzle", "material": "inconel"}],
        "workflow": {"nodes": [{"id": "node_a", "type": "sphere"}]},
        "reports": {"feaResult": {"shape_id": "shape_200", "safety_factor": 2.4}},
    })
    bus_checks = _exercise_event_bus()

    static_checks = {
        "event_bus_file_created": "class KaijuEventBus" in event_bus_py and "CASPIAN_SUGGEST" in event_bus_py,
        "required_event_types_declared": all(token in event_bus_py for token in [
            "shape.created",
            "shape.selected",
            "simulation.fea.completed",
            "simulation.cfd.completed",
            "node_graph.connection.made",
            "viewport.hover",
            "export.triggered",
            "caspian.shape.command",
            "caspian.spec.ready",
            "caspian.correction.apply",
            "caspian.annotate",
            "caspian.suggestion",
        ]),
        "orchestrator_imports_event_bus": "from event_bus import" in orchestrator and "KAIJU_EVENT_BUS" in orchestrator,
        "orchestrator_handles_gui_events": all(token in orchestrator for token in [
            "kaiju_event",
            "kaiju_context_snapshot",
            "caspian_context_request",
            "_phase5_capture_outbound",
        ]),
        "orchestrator_supports_autonomy": all(token in orchestrator for token in [
            "caspian_autonomy_apply",
            "queue_fea",
            "build_caspian_workflow",
            "caspian_build_workflow",
        ]),
        "gui_emits_context": all(token in app_js for token in [
            "buildCaspianContextSnapshot",
            "emitCaspianEvent",
            "emitCaspianContextSnapshot",
            "scheduleCaspianContextSync",
        ]),
        "gui_emits_required_events": all(token in app_js for token in [
            "shape.created",
            "shape.selected",
            "simulation.fea.completed",
            "simulation.cfd.completed",
            "node_graph.connection.made",
            "viewport.hover",
            "export.triggered",
        ]),
        "gui_consumes_caspian_events": all(token in app_js for token in [
            "caspian_context_updated",
            "caspian_suggestion",
            "caspian_autonomous_action",
            "caspian_node_graph",
        ]),
        "workflow_builder_returns_nodes": bool(workflow and workflow["type"] == "caspian_node_graph" and len(workflow["nodes"]) >= 5),
        "workflow_contains_gyroid_and_cfd": bool(workflow and {"gyroid", "run_cfd"}.issubset({node["type"] for node in workflow["nodes"]})),
        "context_normalizer_tracks_scene": snapshot["selected_shape_id"] == "shape_200" and "shape_200" in snapshot["shapes"],
        "global_bus_available": KAIJU_EVENT_BUS is not None and CASPIAN_AUTONOMY is not None,
    }

    checks = {**static_checks, **bus_checks}
    result = {"passed": all(bool(value) for value in checks.values()), "checks": checks}
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
