from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
GUI_ROOT = PROJECT_ROOT / "gui"
REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "upgrade_phase4_report.json"
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from smart_tools import SUPPORTED_GEOMETRY_COMMANDS, SMART_TOOL_REGISTRY, smart_tool_auto_size, smart_tool_payload  # noqa: E402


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
        "tool_types": "At least six smart tool types produce executable command sequences.",
        "geometry_integration": "Generated commands are limited to the current GeometryServer dispatcher vocabulary.",
        "gui_palette": "Smart tools page includes tabs, lookup, auto-size, generate, and drag-to-place metadata.",
    }
    REPORT_PATH.write_text(json.dumps(existing, indent=2), encoding="utf-8")


def commands_supported(payload: dict) -> bool:
    commands = payload.get("commands", [])
    return bool(commands) and all(cmd.get("type") in SUPPORTED_GEOMETRY_COMMANDS for cmd in commands)


def run_test() -> dict:
    contexts = {
        "bolt": {"hole_diameter_mm": 10, "length_mm": 45},
        "fastener": {"hole_diameter_mm": 8, "length_mm": 40},
        "bearing": {"shaft_diameter_mm": 25, "radial_load_n": 5000},
        "beam": {"span_m": 3, "load_kn": 10},
        "pipe": {"flow_lpm": 120, "pressure_bar": 16, "length_mm": 250},
        "thread": {"major_diameter_mm": 10, "engagement_length_mm": 24},
        "spring": {"load_n": 100, "travel_mm": 20, "mean_diameter_mm": 25},
    }
    payloads = {name: smart_tool_payload(name, context) for name, context in contexts.items()}
    autos = {name: smart_tool_auto_size(name, context) for name, context in contexts.items()}
    gui_path = GUI_ROOT / "src" / "panels" / "smart-tools-panel.js"
    gui_text = gui_path.read_text(encoding="utf-8")

    checks = {
        "seven_tools_registered": len(SMART_TOOL_REGISTRY) >= 7,
        "six_tool_types_functional": sum(commands_supported(payload) for payload in payloads.values()) >= 6,
        "all_commands_supported": all(commands_supported(payload) for payload in payloads.values()),
        "bolt_matches_iso_4014": payloads["bolt"]["selection"]["designation"] == "M10"
        and payloads["bolt"]["selection"]["head_width_across_flats_mm"] == 17.0,
        "bearing_returns_6205": payloads["bearing"]["selection"]["key"] == "6205",
        "fastener_has_washer_nut_booleans": len(payloads["fastener"]["commands"]) >= 9
        and any(cmd["type"] == "bool.subtract" for cmd in payloads["fastener"]["commands"]),
        "thread_uses_helix": payloads["thread"]["commands"][0]["type"] == "ai.sweep.helix",
        "spring_uses_helix": payloads["spring"]["commands"][0]["type"] == "ai.sweep.helix",
        "autos_have_alternatives": all(isinstance(item.get("alternatives"), list) for item in autos.values()),
        "gui_palette_renders": gui_path.exists()
        and "createSmartToolsPanel" in gui_text
        and "data-smart-tab" in gui_text
        and "data-smart-action=\"auto\"" in gui_text,
        "drag_to_place_hook": "draggable=\"true\"" in gui_text and "dragstart" in gui_text and "application/json" in gui_text,
    }
    result = {
        "passed": all(checks.values()),
        "checks": checks,
        "tools": {
            name: {
                "summary": payload["summary"],
                "standard": payload["standard"],
                "command_types": [cmd["type"] for cmd in payload["commands"]],
                "warnings": payload["warnings"],
            }
            for name, payload in payloads.items()
        },
    }
    write_report("smart_tools", result)
    return result


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
