from __future__ import annotations

import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "reconstruction_phase4_report.json"


def _read(relative: str) -> str:
    return (PROJECT_ROOT / relative).read_text(encoding="utf-8")


def run_test() -> dict:
    app_js = _read("gui/src/app.js")
    shell_js = _read("gui/src/layout/shell.js")
    settings_js = _read("gui/src/pages/settings.js")
    node_graph_js = _read("gui/src/panels/node-graph.js")
    ai_bar_js = _read("gui/src/panels/ai-bar.js")
    index_css = _read("gui/index.css")
    phase4_css = _read("gui/src/styles/12-reconstruction-phase4.css")

    layout_files = [
        PROJECT_ROOT / "gui/src/layout/shell.js",
        PROJECT_ROOT / "gui/src/layout/sidebar.js",
        PROJECT_ROOT / "gui/src/layout/topbar.js",
        PROJECT_ROOT / "gui/src/layout/workspace.js",
        PROJECT_ROOT / "gui/src/layout/panels/index.js",
    ]

    checks = {
        "layout_modules_created": all(path.exists() for path in layout_files),
        "app_uses_router_shell": "renderModuleNav" in app_js and "renderBackgroundPanelRegistry" in app_js,
        "background_modules_removed_from_main_nav": all(token not in shell_js.split("BACKGROUND_WORKSPACE_MODULES")[0] for token in ["scheduler", "self-improvement", "context"]),
        "background_panels_hidden_registry": "BACKGROUND_PANEL_IDS" in shell_js and "background-panel-registry" in phase4_css,
        "settings_restructured": "accountProfilePanel" in settings_js and '"account-profile"' in settings_js and "Knowledge & Memory" in _read("gui/src/panels/settings/phase4-sections.js"),
        "node_categories_expanded": "NODE_CATEGORIES" in node_graph_js and "Geometry Input" in node_graph_js and "Field-Driven Lattice" in node_graph_js,
        "node_graph_has_advanced_ux": all(token in node_graph_js for token in ['data-role="node-search"', 'data-role="workflow-file"', "kaiju-workflow", "contextmenu", "data-validation", "node-mini-preview"]),
        "workflow_runner_safely_stages_non_geometry": "expect === \"advisory\"" in app_js and "expect === \"phase5\"" in app_js and "solve_fea" in app_js,
        "node_graph_import_replace_wired": "onReplaceWorkflow" in app_js and "workflowHistory" in app_js and "onUndo" in app_js,
        "ai_bar_spec_mode": all(token in ai_bar_js for token in ["detectSpecMode", "Physics Spec Mode", 'data-role="spec-card"', 'data-role="mode-chip"', 'data-role="solver-progress"', "Spec Card"]),
        "phase4_css_imported": "12-reconstruction-phase4.css" in index_css,
    }
    result = {"passed": all(bool(value) for value in checks.values()), "checks": checks}
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
