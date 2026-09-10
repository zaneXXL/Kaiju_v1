from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GUI_ROOT = PROJECT_ROOT / "gui"
GUI_SRC = GUI_ROOT / "src"
REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "upgrade_phase8_report.json"
LIGHTHOUSE_PATH = PROJECT_ROOT / "tests" / "reports" / "upgrade_phase8_lighthouse.json"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def read_css_bundle() -> str:
    css = [read_text(GUI_ROOT / "index.css")]
    css.extend(read_text(path) for path in sorted((GUI_SRC / "styles").glob("*.css")))
    return "\n".join(css)


def token_checks(text: str, tokens: list[str]) -> dict[str, bool]:
    return {token: token in text for token in tokens}


def lighthouse_summary() -> dict:
    if not LIGHTHOUSE_PATH.exists():
      return {"exists": False, "scores": {}, "requested_url": ""}
    try:
        payload = json.loads(LIGHTHOUSE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"exists": True, "valid_json": False, "scores": {}, "requested_url": ""}
    categories = payload.get("categories") or {}
    return {
        "exists": True,
        "valid_json": True,
        "requested_url": payload.get("requestedUrl", ""),
        "final_url": payload.get("finalDisplayedUrl", "") or payload.get("finalUrl", ""),
        "scores": {
            key: round(float(value.get("score", 0)) * 100, 1)
            for key, value in categories.items()
            if isinstance(value, dict) and value.get("score") is not None
        },
    }


def run_test() -> dict:
    index_css = read_text(GUI_ROOT / "index.css")
    css = read_css_bundle()
    main_js = read_text(GUI_SRC / "main.js")
    app_js = read_text(GUI_SRC / "app.js")
    keybindings_js = read_text(GUI_SRC / "utils" / "keybindings.js")
    scene_js = read_text(GUI_SRC / "viewport" / "scene.js")
    splash_js = read_text(GUI_SRC / "pages" / "splash.js")
    shortcuts_js = read_text(GUI_SRC / "panels" / "shortcuts-panel.js")
    ai_bar_js = read_text(GUI_SRC / "panels" / "ai-bar.js")

    lighthouse = lighthouse_summary()
    checks = {
        "css_manifest_imports_phase8": "./src/styles/09-workspace-polish.css" in index_css,
        "phase8_css_exists": (GUI_SRC / "styles" / "09-workspace-polish.css").exists(),
        "splash_screen_created": "createSplashScreen" in splash_js and "kaiju-splash" in splash_js,
        "splash_wired_in_router": "createSplashScreen" in main_js and "splash.complete()" in main_js,
        "shortcuts_panel_created": "createShortcutsPanel" in shortcuts_js and "shortcuts-overlay" in shortcuts_js,
        "shortcuts_wired_in_workspace": "createShortcutsPanel" in app_js and "shortcutsPanel.toggle()" in app_js,
        "shortcut_keybinding": "showShortcuts" in keybindings_js and 'event.key === "?"' in keybindings_js,
        "viewport_chrome_polished": all(
            token in scene_js
            for token in [
                "ACESFilmicToneMapping",
                "toneMappingExposure",
                "FogExp2",
                "farGrid",
                "rimLight",
            ]
        ),
        "ai_feed_highlights_engineering_values": "highlightEngineeringValues" in ai_bar_js
        and "eng-value" in ai_bar_js,
        "lighthouse_report_available": lighthouse.get("exists") is True and lighthouse.get("valid_json") is not False,
    }

    css_checks = {
        "phase_tokens": token_checks(
            css,
            [
                "--workspace-navy",
                "--workspace-blue",
                "--workspace-amber",
                "--font-mono: \"JetBrains Mono\"",
            ],
        ),
        "splash_styles": token_checks(
            css,
            [".kaiju-splash", ".splash-card", ".splash-progress", "@keyframes workspace-splash-in"],
        ),
        "shortcut_styles": token_checks(
            css,
            [".shortcuts-overlay", ".shortcuts-dialog", ".shortcuts-card", ".shortcut-row"],
        ),
        "workspace_polish": token_checks(
            css,
            [".viewport-stage::after", ".workspace-page-pane", ".tree-row", ".feed-item", ".statusbar"],
        ),
        "route_polish": token_checks(
            css,
            [
                ".settings-overview-card",
                ".settings-sidebar-card",
                ".provider-card",
                ".gateway-platform-card",
                ".auth-workbench",
            ],
        ),
        "responsive_and_accessibility": token_checks(
            css,
            ["@media (max-width: 980px)", "@media (prefers-reduced-motion: reduce)", "backdrop-filter"],
        ),
        "micro_interactions": token_checks(
            css,
            [
                "@keyframes workspace-type-in",
                "@keyframes workspace-shimmer",
                "@keyframes workspace-error-pulse",
                ".eng-value",
                "[title]:hover::after",
            ],
        ),
    }

    checks["css_phase8_tokens_present"] = all(all(group.values()) for group in css_checks.values())

    report = {
        "phase": "mega_upgrade_v2_phase_8_gui_visual_overhaul",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "passed": all(checks.values()),
        "checks": checks,
        "css_checks": css_checks,
        "lighthouse": lighthouse,
        "files": {
            "stylesheet_manifest": str((GUI_ROOT / "index.css").relative_to(PROJECT_ROOT)),
            "phase8_styles": str((GUI_SRC / "styles" / "09-workspace-polish.css").relative_to(PROJECT_ROOT)),
            "splash": str((GUI_SRC / "pages" / "splash.js").relative_to(PROJECT_ROOT)),
            "shortcuts": str((GUI_SRC / "panels" / "shortcuts-panel.js").relative_to(PROJECT_ROOT)),
            "ai_bar": str((GUI_SRC / "panels" / "ai-bar.js").relative_to(PROJECT_ROOT)),
            "keybindings": str((GUI_SRC / "utils" / "keybindings.js").relative_to(PROJECT_ROOT)),
            "viewport_scene": str((GUI_SRC / "viewport" / "scene.js").relative_to(PROJECT_ROOT)),
            "lighthouse": str(LIGHTHOUSE_PATH.relative_to(PROJECT_ROOT)),
        },
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    result = run_test()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
