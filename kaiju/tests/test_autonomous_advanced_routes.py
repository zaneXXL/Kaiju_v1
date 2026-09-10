from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "autonomous_advanced_routes_report.json"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from autonomous_design import _route_prompt, should_autoroute_autonomous  # noqa: E402


PROMPTS = {
    "aircraft": "build a full airplane with lattice infill and run CFD and FEA simulation visuals",
    "rocket_nozzle": "create a 3500 newton rocket nozzle with thermal stress simulation visuals",
    "electric_motor": "create a 12 Nm 3200 rpm electric motor with thermal magnetic simulation visuals",
}


def run_test() -> dict:
    routes = {name: _route_prompt(prompt) for name, prompt in PROMPTS.items()}
    autoroute = {name: should_autoroute_autonomous(prompt) for name, prompt in PROMPTS.items()}
    checks = {
        "aircraft_prompt_routes_to_aircraft_cem": routes["aircraft"] == "aircraft",
        "rocket_prompt_routes_to_nozzle_cem": routes["rocket_nozzle"] == "rocket_nozzle",
        "motor_prompt_routes_to_motor_cem": routes["electric_motor"] == "electric_motor",
        "all_advanced_prompts_autoroute": all(autoroute.values()),
    }
    result = {"passed": all(checks.values()), "checks": checks, "routes": routes, "autoroute": autoroute}
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
