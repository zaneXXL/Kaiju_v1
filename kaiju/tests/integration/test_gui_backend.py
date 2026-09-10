"""Phase 5 GUI sector crosscheck.

This verifies the visual-sector files, app wiring, viewport hooks, settings tabs,
and build health for the mega-upgrade Phase 5 work.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GUI_ROOT = PROJECT_ROOT / "gui"
GUI_SRC = GUI_ROOT / "src"
REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "phase5_gui_report.json"

PANEL_EXPORTS = {
    "modal-panel.js": "createModalPanel",
    "coupled-panel.js": "createCoupledPanel",
    "topology-panel.js": "createTopologyPanel",
    "toolpath-panel.js": "createToolpathPanel",
    "memory-panel.js": "createMemoryPanel",
    "browser-panel.js": "createBrowserPanel",
    "voice-panel.js": "createVoicePanel",
    "web-search-panel.js": "createWebSearchPanel",
    "checkpoint-panel.js": "createCheckpointPanel",
    "todo-panel.js": "createTodoPanel",
    "assembly-panel.js": "createAssemblyPanel",
    "material-browser.js": "createMaterialBrowserPanel",
    "image-gen-panel.js": "createImageGenPanel",
}

SERVICE_EXPORTS = {
    "voice-client.js": ["sendVoiceTranscribe", "sendVoiceSynthesize"],
    "memory-client.js": ["sendMemoryStore", "sendMemoryRecall", "sendMemoryList"],
    "checkpoint-client.js": ["sendCheckpointSave", "sendCheckpointList", "sendCheckpointRestore"],
    "browser-client.js": ["sendBrowserNavigate", "sendBrowserScrape", "sendBrowserScreenshot", "sendWebSearch", "sendWebRead"],
    "manufacturing-client.js": ["sendToolpathRequest"],
}

SETTINGS_EXPORTS = {
    "voice.js": "voicePanel",
    "memory.js": "memoryPanel",
    "manufacturing.js": "manufacturingPanel",
}

VIEWPORT_TOKENS = {
    "scene.js": ["applyScalarField", "setTransientAnimation", "setAssemblyJoints"],
    "mesh-loader.js": ["scalarToColor", "applyScalarColors", "setWireframeOverlay"],
    "gizmo.js": ["createMeasurementRulerGizmo", "createAngularMeasurementArc"],
    "selection.js": ["setMode", "multiSelectIds", "faceIndex"],
}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def read_gui_css() -> str:
    chunks = sorted((GUI_SRC / "styles").glob("*.css"))
    return "\n".join([read_text(GUI_ROOT / "index.css"), *(read_text(path) for path in chunks)])


def check_panels() -> list[dict]:
    rows: list[dict] = []
    for file_name, export_name in PANEL_EXPORTS.items():
        path = GUI_SRC / "panels" / file_name
        text = read_text(path) if path.exists() else ""
        rows.append(
            {
                "file": str(path.relative_to(PROJECT_ROOT)),
                "exists": path.exists(),
                "export": export_name in text,
                "renders_html": "container.innerHTML" in text,
                "has_update": "update(state)" in text,
                "uses_websocket_callback": "callbacks." in text,
            }
        )
    return rows


def check_services() -> list[dict]:
    rows: list[dict] = []
    for file_name, exports in SERVICE_EXPORTS.items():
        path = GUI_SRC / "services" / file_name
        text = read_text(path) if path.exists() else ""
        rows.append(
            {
                "file": str(path.relative_to(PROJECT_ROOT)),
                "exists": path.exists(),
                "exports": {name: name in text for name in exports},
                "sends_websocket": ".send(" in text,
            }
        )
    return rows


def check_settings() -> list[dict]:
    rows: list[dict] = []
    settings_page = read_text(GUI_SRC / "pages" / "settings.js")
    for file_name, export_name in SETTINGS_EXPORTS.items():
        path = GUI_SRC / "panels" / "settings" / file_name
        text = read_text(path) if path.exists() else ""
        rows.append(
            {
                "file": str(path.relative_to(PROJECT_ROOT)),
                "exists": path.exists(),
                "export": export_name in text,
                "registered_in_settings_page": export_name in settings_page,
            }
        )
    return rows


def check_app_css_viewport() -> dict:
    app = read_text(GUI_SRC / "app.js")
    css = read_gui_css()
    viewport = {}
    for file_name, tokens in VIEWPORT_TOKENS.items():
        text = read_text(GUI_SRC / "viewport" / file_name)
        viewport[file_name] = {token: token in text for token in tokens}

    return {
        "app": {
            "sectors_tab": 'data-rtab="sectors"' in app and 'id="sectors-panel"' in app,
            "imports_all_new_panels": all(export_name in app for export_name in PANEL_EXPORTS.values()),
            "result_handlers": all(
                token in app
                for token in [
                    "modal_result",
                    "coupled_result",
                    "transient_result",
                    "topology_result",
                    "toolpath_result",
                    "materials_result",
                    "checkpoint_result",
                ]
            ),
            "keyboard_shortcut": "focusSectors" in app,
        },
        "css": {
            "phase5_sector_board": ".panel-sector-board" in css,
            "waveform_keyframes": "@keyframes panel-wave" in css,
            "infill_preview": ".panel-infill-preview" in css,
            "settings_fallback": ".panel-settings-fallback" in css,
        },
        "viewport": viewport,
    }


def run_build(skip_build: bool) -> dict:
    if skip_build:
        return {"skipped": True}
    proc = subprocess.run(
        "npm run build",
        cwd=GUI_ROOT,
        shell=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=180,
    )
    return {
        "skipped": False,
        "returncode": proc.returncode,
        "stdout_tail": proc.stdout[-2000:],
        "stderr_tail": proc.stderr[-2000:],
    }


def all_passed(report: dict) -> bool:
    panel_ok = all(row["exists"] and row["export"] and row["renders_html"] and row["has_update"] and row["uses_websocket_callback"] for row in report["panels"])
    service_ok = all(row["exists"] and all(row["exports"].values()) and row["sends_websocket"] for row in report["services"])
    settings_ok = all(row["exists"] and row["export"] and row["registered_in_settings_page"] for row in report["settings"])
    app_css = report["app_css_viewport"]
    app_ok = all(app_css["app"].values()) and all(app_css["css"].values())
    viewport_ok = all(all(tokens.values()) for tokens in app_css["viewport"].values())
    build_ok = report["build"].get("skipped") or report["build"].get("returncode") == 0
    return bool(panel_ok and service_ok and settings_ok and app_ok and viewport_ok and build_ok)


def main() -> int:
    parser = argparse.ArgumentParser(description="Kaiju mega-upgrade Phase 5 GUI crosscheck")
    parser.add_argument("--skip-build", action="store_true", help="Do not run npm run build.")
    args = parser.parse_args()

    report = {
        "phase": "mega_phase_5_gui_panels_visual_sectors",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "panels": check_panels(),
        "services": check_services(),
        "settings": check_settings(),
        "app_css_viewport": check_app_css_viewport(),
        "build": run_build(args.skip_build),
    }
    report["status"] = "passed" if all_passed(report) else "failed"

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Phase 5 GUI crosscheck {report['status']}: {REPORT_PATH}")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
