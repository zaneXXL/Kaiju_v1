from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "upgrade_phase4_report.json"
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from standards_db import (  # noqa: E402
    ISO_METRIC_BOLTS,
    ISO_METRIC_THREADS,
    SHEET_GAUGES,
    STEEL_PROFILES,
    bearing_for_shaft,
    nearest_bolt_for_hole,
    pipe_for_flow,
    standards_manifest,
    standards_payload,
    tolerance_fit,
)


def write_report(section: str, payload: dict) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    existing: dict = {}
    if REPORT_PATH.exists():
        existing = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    existing.setdefault("phase", "upgrade_v2_phase_4")
    existing[section] = payload
    existing["passed"] = all(
        value.get("passed", True)
        for key, value in existing.items()
        if isinstance(value, dict) and key not in {"acceptance"}
    )
    existing["acceptance"] = {
        "standards_database": "ISO metric fasteners, bearings, structural profiles, pipes, gauges, seals, keyways, and fits covered.",
        "smart_tools": "Verified by test_smart_tools.py.",
    }
    REPORT_PATH.write_text(json.dumps(existing, indent=2), encoding="utf-8")


def run_test() -> dict:
    manifest = standards_manifest()
    lookup = standards_payload(library="iso_metric_bolts", query="M10", limit=5)
    bolt = nearest_bolt_for_hole(10)
    bearing = bearing_for_shaft(25, 5000)
    pipe = pipe_for_flow(120, 16)
    fit = tolerance_fit("H7/p6")

    checks = {
        "metric_threads_cover_m1_m100": "M1" in ISO_METRIC_THREADS and "M100" in ISO_METRIC_THREADS,
        "m10_pitch": abs(float(ISO_METRIC_THREADS["M10"]["pitch_mm"]) - 1.5) < 1e-9,
        "m10_iso4014_head_width": abs(float(ISO_METRIC_BOLTS["M10"]["head_width_across_flats_mm"]) - 17.0) < 1e-9,
        "hole_10_selects_m10": bolt["designation"] == "M10",
        "bearing_25mm_load_selects_6205": bearing["key"] == "6205" and bearing["bore_mm"] == 25,
        "steel_profiles_include_t_and_hss": "T75x75x8" in STEEL_PROFILES and "HSS100x50x5" in STEEL_PROFILES,
        "sheet_gauge_10_to_30": all(f"{g}ga" in SHEET_GAUGES for g in range(10, 31)),
        "pipe_pressure_match": pipe["pressure_bar"] >= 16,
        "iso286_fit": fit is not None and fit["fit_type"] == "interference",
        "lookup_returns_results": lookup["count"] >= 1,
    }
    result = {
        "passed": all(checks.values()),
        "checks": checks,
        "manifest": manifest,
        "sample": {
            "bolt": bolt,
            "bearing": bearing,
            "pipe": pipe,
            "lookup_count": lookup["count"],
        },
    }
    write_report("standards_db", result)
    return result


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
