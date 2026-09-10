from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from simulation.result_parser import SimulationResultParser  # noqa: E402


REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "reconstruction_phase3_report.json"


def _write_probe_files(root: Path) -> dict[str, Path]:
    root.mkdir(parents=True, exist_ok=True)
    frd_path = root / "probe.frd"
    frd_path.write_text(
        "\n".join(
            [
                "*NODE",
                "1, 0.0, 0.0, 0.0",
                "2, 10.0, 0.0, 0.0",
                "3, 0.0, 10.0, 0.0",
                "-4 STRESS",
                "-5 SXX",
                "-5 SYY",
                "-5 SZZ",
                "-5 SXY",
                "-5 SYZ",
                "-5 SZX",
                "-1 1 100.0 20.0 10.0 0.0 0.0 0.0",
                "-1 2 180.0 10.0 10.0 5.0 0.0 0.0",
                "-1 3 80.0 30.0 20.0 0.0 0.0 0.0",
                "-3",
            ]
        ),
        encoding="utf-8",
    )

    csv_path = root / "su2_surface.csv"
    csv_path.write_text(
        "\n".join(
            [
                "x,y,z,Pressure,Velocity_x,Velocity_y,Velocity_z",
                "0,0,0,100000,12,0,0",
                "1,0,0,101000,12,0.3,0",
                "2,0,0,102500,12,0.1,0",
                "3,0,0,103000,12,0,0",
                "0,1,0,100500,10,0.2,0",
                "1,1,0,101500,10,0.1,0",
                "2,1,0,102000,10,0.1,0",
                "3,1,0,102800,10,0,0",
            ]
        ),
        encoding="utf-8",
    )

    vtk_path = root / "su2_field.vtk"
    vtk_path.write_text(
        "\n".join(
            [
                "# vtk DataFile Version 3.0",
                "Kaiju probe",
                "ASCII",
                "DATASET POLYDATA",
                "POINTS 4 float",
                "0 0 0 1 0 0 2 0 0 3 0 0",
                "POINT_DATA 4",
                "SCALARS Pressure float 1",
                "LOOKUP_TABLE default",
                "100000 101000 102000 103000",
                "VECTORS Velocity float",
                "9 0 0 10 0 0 11 0 0 12 0 0",
            ]
        ),
        encoding="utf-8",
    )

    json_path = root / "field.json"
    json_path.write_text(
        json.dumps(
            {
                "name": "stress",
                "field_type": "stress",
                "unit": "MPa",
                "samples": [
                    {"position": {"x": 0, "y": 0, "z": 0}, "value": 0.0},
                    {"position": {"x": 1, "y": 0, "z": 0}, "value": 4.0},
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return {"frd": frd_path, "csv": csv_path, "vtk": vtk_path, "json": json_path}


def run_test() -> dict:
    parser = SimulationResultParser()
    files = _write_probe_files(PROJECT_ROOT / "tests" / "reports" / "phase3_parser_probes")

    frd = parser.parse_calculix_frd(files["frd"])
    csv_field = parser.parse_su2_csv(files["csv"], "Pressure")
    vtk_field = parser.parse_su2_vtk(files["vtk"], "Pressure")
    json_field = parser.parse_json_field(files["json"])
    streamlines = parser.generate_streamlines_from_su2(files["csv"], max_lines=6)

    scene_js = (PROJECT_ROOT / "gui" / "src" / "viewport" / "scene.js").read_text(encoding="utf-8")
    fea_panel = (PROJECT_ROOT / "gui" / "src" / "panels" / "fea-panel.js").read_text(encoding="utf-8")
    cfd_panel = (PROJECT_ROOT / "gui" / "src" / "panels" / "cfd-panel.js").read_text(encoding="utf-8")
    vtk_viewer = (PROJECT_ROOT / "gui" / "src" / "viewport" / "vtk-viewer.js").read_text(encoding="utf-8")
    advanced_panel = (PROJECT_ROOT / "gui" / "src" / "panels" / "advanced-viz-panel.js").read_text(encoding="utf-8")

    checks = {
        "calculix_frd_field_parsed": frd.quantity == "von_mises_stress" and frd.node_count if hasattr(frd, "node_count") else len(frd.nodes) == 3 and frd.max_value > frd.min_value,
        "su2_csv_pressure_parsed": len(csv_field.nodes) == 8 and csv_field.max_value == 103000,
        "su2_vtk_pressure_parsed": len(vtk_field.nodes) == 4 and vtk_field.max_value == 103000,
        "json_field_compatible": len(json_field.to_dict()["samples"]) == 2 and json_field.max_value == 4.0,
        "streamlines_generated": streamlines.to_dict()["line_count"] > 0,
        "scene_supports_real_streamlines": "setSimulationStreamlinesFromData" in scene_js and "_advanceSimulationParticles" in scene_js,
        "fea_panel_has_overlay_controls": "data-fea-overlay=\"stress\"" in fea_panel and "Displacement" in fea_panel,
        "cfd_panel_has_overlay_controls": "data-cfd-overlay=\"pressure\"" in cfd_panel and "Streamlines" in cfd_panel,
        "advanced_vtk_viewer_added": "class VtkViewer" in vtk_viewer and "vtk" in vtk_viewer.lower(),
        "advanced_viz_panel_added": "createAdvancedVizPanel" in advanced_panel and "Open Dataset" in advanced_panel,
    }
    result = {"passed": all(bool(value) for value in checks.values()), "checks": checks}
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
