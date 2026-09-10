from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from task_automator import TaskAutomator


REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "upgrade_phase6_report.json"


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
    existing["phase"] = "upgrade_v2_phase6"
    existing["passed"] = all(item.get("passed", False) for item in checks)
    REPORT_PATH.write_text(json.dumps(existing, indent=2), encoding="utf-8")


def test_macro_record_playback() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        automator = TaskAutomator(Path(tmp) / "macros.json")
        macro = automator.record_macro("Fillet pass", "Replay a fillet on selected targets.")
        automator.record_action({"type": "mesh.fillet", "params": {"radius_mm": 2.0}, "target_id": "shape_a"})
        automator.record_action({"type": "mesh.smooth", "params": {"distance_mm": 0.4}, "target_id": "shape_a"})
        saved = automator.stop_recording()
        assert saved is not None
        assert saved.id == macro.id
        assert len(automator.list_macros()) == 1

        playback = automator.play_macro(saved.id, ["shape_b", "shape_c"])
        assert len(playback["commands"]) == 4
        assert playback["commands"][0]["params"]["shape_id"] == "shape_b"
        return {"name": "macro_record_playback", "passed": True, "command_count": len(playback["commands"])}


def test_pattern_detection_and_batch() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        automator = TaskAutomator(Path(tmp) / "macros.json")
        history = [
            {"type": "mesh.fillet", "params": {"radius_mm": 1.0, "shape_id": "a"}},
            {"type": "mesh.fillet", "params": {"radius_mm": 1.0, "shape_id": "b"}},
            {"type": "mesh.smooth", "params": {"distance_mm": 0.2, "shape_id": "c"}},
        ]
        detected = automator.detect_pattern(history)
        assert detected is not None
        assert detected["count"] == 2
        batch = automator.batch_apply("mesh.smooth", ["a", "b", "c"], {"distance_mm": 0.5})
        assert len(batch) == 3
        assert all(item.command["params"]["distance_mm"] == 0.5 for item in batch)
        return {"name": "pattern_detection_and_batch", "passed": True, "batch_count": len(batch)}


def test_task_gui_and_orchestrator_hooks() -> dict:
    ai_bar = (PROJECT_ROOT / "gui" / "src" / "panels" / "ai-bar.js").read_text(encoding="utf-8")
    toolbar = (PROJECT_ROOT / "gui" / "src" / "panels" / "toolbar.js").read_text(encoding="utf-8")
    app_js = (PROJECT_ROOT / "gui" / "src" / "app.js").read_text(encoding="utf-8")
    orchestrator = (PROJECT_ROOT / "ai_bridge" / "ai_orchestrator.py").read_text(encoding="utf-8")

    for token in ["commandHistory", "favorites", "data-role=\"voice\"", "setDraft"]:
        assert token in ai_bar
    for token in ["AI Automation", "ai_selector", "schedule_jobs", "data-tool-badge"]:
        assert token in toolbar
    for token in ["AISelector", "ai_click_command", "task_automation_result"]:
        assert token in app_js
    for token in ["task_record_macro", "task_play_macro", "TASK_AUTOMATOR"]:
        assert token in orchestrator
    return {"name": "task_gui_and_orchestrator_hooks", "passed": True}


def run() -> list[dict]:
    return [
        test_macro_record_playback(),
        test_pattern_detection_and_batch(),
        test_task_gui_and_orchestrator_hooks(),
    ]


if __name__ == "__main__":
    checks = run()
    write_report({"task_automation_checks": checks, "checks": checks})
    print(json.dumps({"passed": True, "checks": checks}, indent=2))
