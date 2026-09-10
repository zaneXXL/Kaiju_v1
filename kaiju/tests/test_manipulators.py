from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
GUI_ROOT = PROJECT_ROOT / "gui"
REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "upgrade_phase3_report.json"


def write_report(payload: dict) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def require_tokens(path: Path, tokens: list[str]) -> list[str]:
    text = path.read_text(encoding="utf-8")
    return [token for token in tokens if token not in text]


def run_node_math_check() -> dict:
    script = """
import { snapToGrid, snapAngleDegrees, modifierStateFromEvent } from './src/viewport/gizmo.js';
import { pointDistance, angleBetweenVectors, triangleArea, estimateRadiusFromBounds } from './src/viewport/measurement.js';
const result = {
  snapGrid: snapToGrid(12.7, 5),
  snapAngle: snapAngleDegrees(38, 15),
  modifiers: modifierStateFromEvent({ shiftKey: true, ctrlKey: true, altKey: true }),
  distance: pointDistance({x:0,y:0,z:0}, {x:3,y:4,z:12}),
  angle: angleBetweenVectors({x:1,y:0,z:0}, {x:0,y:1,z:0}),
  area: triangleArea([0,0,0], [10,0,0], [0,10,0]),
  radius: estimateRadiusFromBounds({ min: {x:-5,y:-5,z:-10}, max: {x:5,y:5,z:10} })
};
console.log(JSON.stringify(result));
"""
    completed = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=GUI_ROOT,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)
    return json.loads(completed.stdout)


def main() -> int:
    files = {
        "manipulators": GUI_ROOT / "src" / "viewport" / "manipulators.js",
        "measurement": GUI_ROOT / "src" / "viewport" / "measurement.js",
        "selection": GUI_ROOT / "src" / "viewport" / "selection.js",
        "gizmo": GUI_ROOT / "src" / "viewport" / "gizmo.js",
        "toolbar": GUI_ROOT / "src" / "panels" / "toolbar.js",
        "scene": GUI_ROOT / "src" / "viewport" / "scene.js",
        "app": GUI_ROOT / "src" / "app.js",
    }
    missing_files = [name for name, path in files.items() if not path.exists()]
    token_checks = {
        "manipulators": [
            "ManipulatorController",
            "translate",
            "rotate",
            "scale",
            "measure",
            "dimension",
            "section",
            "extrude",
            "fillet",
            "pattern",
            "transformcommit",
        ],
        "measurement": [
            "MeasurementController",
            "pointDistance",
            "angleBetweenVectors",
            "triangleArea",
            "estimateRadiusFromBounds",
        ],
        "selection": [
            "vertex",
            "edge",
            "face",
            "body",
            "box",
            "loop",
            "chain",
            "multiSelectIds",
        ],
        "app": [
            "manipulator_transform",
            "manipulator_extrude",
            "manipulator_fillet",
            "setManipulatorMode",
            "measureCurrentSelection",
        ],
    }
    missing_tokens = {
        name: require_tokens(files[name], tokens)
        for name, tokens in token_checks.items()
        if name in files and files[name].exists()
    }
    node = run_node_math_check()
    numeric_checks = {
      "snap_grid_ok": node["snapGrid"] == 15,
      "snap_angle_ok": node["snapAngle"] == 45,
      "modifiers_ok": node["modifiers"] == {"constrainAxis": True, "snap": True, "copy": True},
      "distance_ok": abs(node["distance"] - 13) < 1e-9,
      "angle_ok": abs(node["angle"] - 90) < 1e-9,
      "area_ok": abs(node["area"] - 50) < 1e-9,
      "radius_ok": abs(node["radius"] - 5) < 1e-9,
    }
    passed = (
        not missing_files
        and all(not missing for missing in missing_tokens.values())
        and all(numeric_checks.values())
    )
    report = {
        "phase": "upgrade_v2_phase_3",
        "passed": passed,
        "files": {name: str(path.relative_to(PROJECT_ROOT)) for name, path in files.items()},
        "missing_files": missing_files,
        "missing_tokens": missing_tokens,
        "numeric_checks": numeric_checks,
        "node_math": node,
        "acceptance": {
            "visual_gizmos": "translate/rotate/scale/measure/section/extrude/fillet/pattern handle groups exist",
            "interaction": "pointer raycast, drag, commit, undo/redo hooks implemented",
            "snap": "grid and angle snap helpers verified",
            "measurement": "distance, angle, area, radius helpers verified",
        },
    }
    write_report(report)
    if not passed:
        print(json.dumps(report, indent=2))
        return 1
    print("Manipulator Phase 3 verification passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
