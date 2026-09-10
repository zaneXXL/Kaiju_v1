from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from autonomous_design import OvernightOptimizer
from scheduler import DesignScheduler


REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "upgrade_phase6_report.json"


def read_gui_css() -> str:
    gui_root = PROJECT_ROOT / "gui"
    chunks = sorted((gui_root / "src" / "styles").glob("*.css"))
    return "\n".join([
        (gui_root / "index.css").read_text(encoding="utf-8"),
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
    existing["phase"] = "upgrade_v2_phase6"
    existing["passed"] = all(item.get("passed", False) for item in checks)
    REPORT_PATH.write_text(json.dumps(existing, indent=2), encoding="utf-8")


def test_scheduler_creates_and_improves_job() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        scheduler = DesignScheduler(Path(tmp) / "jobs.json")
        job = scheduler.schedule_optimization(
            "Build a lightweight square that withstands 500 pounds",
            deadline_hours=6,
            target_metric="minimize_mass",
            constraints={"max_stress_mpa": 345, "load_lbf": 500},
            iterations=10,
            improvement_threshold=0.001,
            test_mode=True,
        )
        assert job.status == "complete"
        assert len(job.convergence) >= 3
        assert job.best_design_id
        assert job.convergence[-1].objective_value < job.convergence[0].objective_value
        status = scheduler.get_job_status(job.job_id)
        assert status.progress > 0
        return {"name": "scheduler_creates_and_improves_job", "passed": True, "iterations": len(job.convergence), "best": job.best_design_id}


def test_scheduler_pause_resume_cancel() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        scheduler = DesignScheduler(Path(tmp) / "jobs.json")
        job = scheduler.schedule_optimization(
            "Optimize a bracket overnight",
            deadline_hours=8,
            target_metric="minimize_mass",
            constraints={"max_stress_mpa": 345, "load_lbf": 650},
            iterations=24,
            test_mode=False,
        )
        assert job.status in {"running", "complete"}
        if job.status == "running":
            paused = scheduler.pause_job(job.job_id)
            assert paused.status == "paused"
            resumed = scheduler.resume_job(job.job_id, steps=3)
            assert resumed.status in {"running", "complete"}
        cancelled = scheduler.cancel_job(job.job_id)
        assert cancelled.status == "cancelled"
        return {"name": "scheduler_pause_resume_cancel", "passed": True, "status": cancelled.status}


def test_overnight_optimizer_iterations() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        optimizer = OvernightOptimizer(Path(tmp) / "overnight.json")
        job = optimizer.start_exploration(
            base_design_id="shape_001",
            parameter_ranges={
                "wall_thickness": [0.8, 4.2],
                "lattice_type": ["gyroid", "diamond", "octet"],
                "rib_count": [2, 4, 6],
            },
            objective="minimize_mass",
            constraints={"max_stress_mpa": 360},
            strategy="bayesian",
            max_hours=8,
            max_iterations=10,
        )
        assert job.status == "complete"
        assert len(job.results) >= 10
        assert job.best_design_id
        payload = optimizer.get_results(job.job_id)
        assert payload["best_design_id"] == job.best_design_id
        return {"name": "overnight_optimizer_iterations", "passed": True, "iterations": len(job.results), "best": job.best_design_id}


def test_scheduler_gui_hooks() -> dict:
    panel = (PROJECT_ROOT / "gui" / "src" / "panels" / "scheduler-panel.js").read_text(encoding="utf-8")
    selector = (PROJECT_ROOT / "gui" / "src" / "viewport" / "ai-selector.js").read_text(encoding="utf-8")
    app_js = (PROJECT_ROOT / "gui" / "src" / "app.js").read_text(encoding="utf-8")
    css = read_gui_css()
    orchestrator = (PROJECT_ROOT / "ai_bridge" / "ai_orchestrator.py").read_text(encoding="utf-8")

    for token in ["createSchedulerPanel", "data-schedule-new", "scheduler-convergence", "scheduler-heatmap"]:
        assert token in panel
    for token in ["class AISelector", "ai-selector-command", "command"]:
        assert token in selector
    for token in ["data-module=\"scheduler\"", "scheduler_result", "overnight_result", "schedule_optimization"]:
        assert token in app_js
    for token in ["schedule_optimization", "schedule_status", "overnight_explore", "DESIGN_SCHEDULER", "OVERNIGHT_OPTIMIZER"]:
        assert token in orchestrator
    for token in [".scheduler-panel", ".ai-selector-cursor", ".scheduler-convergence"]:
        assert token in css
    return {"name": "scheduler_gui_hooks", "passed": True}


def run() -> list[dict]:
    return [
        test_scheduler_creates_and_improves_job(),
        test_scheduler_pause_resume_cancel(),
        test_overnight_optimizer_iterations(),
        test_scheduler_gui_hooks(),
    ]


if __name__ == "__main__":
    checks = run()
    write_report({"scheduler_checks": checks, "checks": checks})
    print(json.dumps({"passed": True, "checks": checks}, indent=2))
