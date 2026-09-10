from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_bridge.assembly_manager import AssemblyManager
from ai_bridge.error_handler import KaijuUserError, frontend_error_payload
from ai_bridge.performance_audit import audit_file_budgets, write_performance_audit
from simulation.topology_optimizer import TopologyOptimizer


def _assert_phase7_files() -> None:
    required = [
        "ai_bridge/error_handler.py",
        "ai_bridge/performance_audit.py",
        "core/engine/ErrorRegistry.cs",
        "gui/src/runtime/production-guard.js",
        "gui/src/styles/13-production-readiness.css",
        "data/standards/MaterialCostDatabase.json",
        "tests/fixtures/README.md",
        "tests/artifacts/README.md",
    ]
    missing = [path for path in required if not (ROOT / path).exists()]
    if missing:
        raise AssertionError(f"Missing Phase 7 files: {missing}")


def _assert_topology_requires_real_data() -> None:
    source = (ROOT / "simulation" / "topology_optimizer.py").read_text(encoding="utf-8")
    assert "_synthetic_stress_samples" not in source
    with tempfile.TemporaryDirectory(prefix="kaiju_phase7_topology_") as tmp:
        optimizer = TopologyOptimizer(tmp)
        try:
            optimizer.optimize_from_stress_field({"samples": []})
        except ValueError as exc:
            assert "requires a real stress scalar field" in str(exc)
        else:
            raise AssertionError("Topology optimizer accepted empty stress data.")


def _assert_error_handler_logs() -> dict:
    payload = frontend_error_payload(
        KaijuUserError("Solver input is missing.", code="KAIJU_SOLVER_INPUT_REQUIRED"),
        context={"api_key": "secret", "shape_id": "shape_001"},
    )
    assert payload["type"] == "error"
    assert payload["code"] == "KAIJU_SOLVER_INPUT_REQUIRED"
    assert "Traceback" not in payload["message"]
    assert payload["context"]["api_key"] == "***"
    log_path = Path(payload["log_path"])
    assert log_path.exists()
    return payload


def _assert_bom_costs_are_live() -> dict:
    with tempfile.TemporaryDirectory(prefix="kaiju_phase7_bom_") as tmp:
        manager = AssemblyManager(Path(tmp) / "assemblies.json")
        assembly = manager.create_assembly("Phase 7 BOM")
        manager.add_component({
            "id": "component_001",
            "name": "Live Cost Bracket",
            "metadata": {
                "quantity": 2,
                "mass_g": 500,
                "material": "ti6al4v",
            },
        }, assembly.id)
        bom = manager.active().bill_of_materials()
        assert bom["summary"]["total_cost_usd"] > 0.0
        assert bom["rows"][0]["cost_usd"] > 0.0
        return bom["summary"]


def _assert_frontend_guard() -> None:
    app = (ROOT / "gui" / "src" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "gui" / "index.css").read_text(encoding="utf-8")
    assert "installProductionGuards" in app
    assert "showProductionToast" in app
    assert "13-production-readiness.css" in css


def main() -> None:
    _assert_phase7_files()
    _assert_topology_requires_real_data()
    error_payload = _assert_error_handler_logs()
    bom_summary = _assert_bom_costs_are_live()
    _assert_frontend_guard()
    perf = audit_file_budgets()
    assert perf["status"] == "pass", perf
    perf_path = write_performance_audit()
    report = {
        "phase": "reconstruction_phase_7",
        "status": "pass",
        "error_code": error_payload["code"],
        "bom_total_cost_usd": bom_summary["total_cost_usd"],
        "performance_status": perf["status"],
        "performance_report": perf_path,
    }
    out = ROOT / "tests" / "reports" / "reconstruction_phase7_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
