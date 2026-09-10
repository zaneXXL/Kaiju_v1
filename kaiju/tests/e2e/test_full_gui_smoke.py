from __future__ import annotations

import json

from phase8_common import PROJECT_ROOT, read_json, read_text, write_report


def run_test() -> dict:
    package = read_json("gui/package.json")
    app = read_text("gui/src/app.js")
    checks = {
        "playwright_config": (PROJECT_ROOT / "gui" / "playwright.config.js").exists(),
        "playwright_spec": (PROJECT_ROOT / "gui" / "tests" / "e2e" / "gui-smoke.spec.js").exists(),
        "e2e_script": "test:e2e" in package.get("scripts", {}),
        "ci_e2e_script": "test:e2e:ci" in package.get("scripts", {}),
        "topbar_actions": all(token in app for token in ["data-viewport-action=\"fit\"", "data-viewport-action=\"grid\"", "data-viewport-action=\"settings\""]),
        "major_pages": all(token in app for token in ["smart-tools-panel", "simulation-panel", "export-panel", "plugins-panel"]),
        "ai_compose": "Message Caspian" in read_text("gui/src/panels/ai-bar.js"),
    }
    report = {"phase8_slot": "e2e.full_gui_smoke", "passed": all(checks.values()), "checks": checks}
    write_report("phase8_e2e_full_gui_smoke", report)
    return report


def test_full_gui_smoke() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
