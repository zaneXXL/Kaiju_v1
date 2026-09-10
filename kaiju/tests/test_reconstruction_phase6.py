from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_bridge.phase6_feature_registry import COMMAND_TO_FEATURE, PHASE6_FEATURES, phase6_catalog_payload, run_phase6_feature


REQUIRED_FILES = [
    "simulation/adjoint_optimizer.py",
    "simulation/modal_analyzer.py",
    "simulation/fatigue_analyzer.py",
    "simulation/acoustic_bridge.py",
    "simulation/em_bridge.py",
    "simulation/distortion_predictor.py",
    "cem_library/metamaterials/shape_memory.py",
    "cem_library/heat_exchangers/conformal_cooling.py",
    "cem_library/lattices/bio_mimicry.py",
    "cem_library/heat_exchangers/channel_router.py",
    "ai_bridge/compliance_checker.py",
    "ai_bridge/material_ai.py",
    "ai_bridge/report_generator.py",
    "ai_bridge/digital_twin.py",
    "ai_bridge/collaboration_server.py",
    "ai_bridge/design_vcs.py",
    "ai_bridge/phase6_feature_registry.py",
    "kaiju_cli.py",
    "core/engine/AdjointField.cs",
    "core/engine/CollisionDetector.cs",
    "core/engine/DesignHistory.cs",
    "core/engine/SectionAnalyzer.cs",
    "core/engine/MeshDiff.cs",
    "core/engine/DesignVersionControl.cs",
    "core/engine/MultiMaterialStore.cs",
    "gui/src/viewport/animation-player.js",
    "gui/src/viewport/xr-controller.js",
    "gui/src/services/iot-client.js",
    "gui/src/services/collaboration-client.js",
    "gui/src/panels/history-panel.js",
    "gui/src/panels/cross-section-panel.js",
    "gui/src/panels/comparison-panel.js",
]


def _assert_required_files() -> list[str]:
    missing = [path for path in REQUIRED_FILES if not (ROOT / path).exists()]
    if missing:
        raise AssertionError(f"Missing Phase 6 files: {missing}")
    return REQUIRED_FILES


def _exercise_feature_catalog() -> dict:
    catalog = phase6_catalog_payload()
    assert catalog["feature_count"] == 38, catalog
    assert len(PHASE6_FEATURES) == 38
    assert len(COMMAND_TO_FEATURE) == 38
    by_batch = {}
    results = {}
    for key, meta in PHASE6_FEATURES.items():
        by_batch[meta["batch"]] = by_batch.get(meta["batch"], 0) + 1
        result = run_phase6_feature(key, {})
        assert result["id"] == meta["id"], result
        assert result["result"], result
        by_command = run_phase6_feature(meta["command"], {})
        assert by_command["feature"] == key
        results[key] = {
            "id": result["id"],
            "batch": result["batch"],
            "summary": result["result"].get("summary", ""),
        }
    assert by_batch == {"physics": 8, "geometry": 8, "ai": 6, "platform": 8, "bonus": 8}, by_batch
    return {"catalog": catalog, "batch_counts": by_batch, "sample_results": results}


def _exercise_cli() -> dict:
    completed = subprocess.run(
        [sys.executable, str(ROOT / "kaiju_cli.py"), "run-feature", "modal_resonance", "--params", "{\"num_modes\":3}"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    payload = json.loads(completed.stdout)
    assert payload["feature"] == "modal_resonance_analysis"
    assert payload["result"]["natural_frequencies_hz"]
    return {"cli_feature": payload["feature"], "stdout_bytes": len(completed.stdout)}


def main() -> None:
    files = _assert_required_files()
    catalog_report = _exercise_feature_catalog()
    cli_report = _exercise_cli()
    report = {
        "phase": "reconstruction_phase_6",
        "status": "pass",
        "required_file_count": len(files),
        "feature_count": catalog_report["catalog"]["feature_count"],
        "batch_counts": catalog_report["batch_counts"],
        "cli": cli_report,
    }
    out = ROOT / "tests" / "reports" / "reconstruction_phase6_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
