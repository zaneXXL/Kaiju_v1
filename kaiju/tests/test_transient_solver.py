from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
for path in (PROJECT_ROOT, PROJECT_ROOT / "ai_bridge"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from simulation.calculix_bridge import CalculiXBridge
from simulation.gmsh_bridge import MeshDataset


def run_test() -> dict:
    with tempfile.TemporaryDirectory(prefix="kaiju_transient_") as tmp:
        root = Path(tmp)
        bridge = CalculiXBridge(executable=root / "missing_ccx.exe", work_root=root)
        dataset = MeshDataset(
            nodes={
                1: (0.0, 0.0, 0.0),
                2: (10.0, 0.0, 0.0),
                3: (0.0, 10.0, 0.0),
                4: (0.0, 0.0, 10.0),
            },
            tetrahedra=[(1, 1, 2, 3, 4)],
        )
        inp_path = root / "transient.inp"
        amplitude = bridge._normalize_amplitude_points([(0.0, 0.0), (0.05, 1.0), (0.1, 0.0)], 0.1)
        bridge._write_transient_dynamic_inp(
            inp_path,
            dataset,
            fixed_nodes=[1],
            loaded_nodes=[2, 3],
            material={
                "youngs_modulus_mpa": 69000.0,
                "density_g_cm3": 2.7,
                "conductivity_w_mk": 167.0,
                "expansion_coefficient": 2.3e-5,
            },
            load_direction="z",
            peak_load_n=-500.0,
            total_time_s=0.1,
            time_step_s=0.01,
            amplitude_points=amplitude,
            poisson_ratio=0.33,
            damping_alpha=0.01,
            damping_beta=0.002,
        )
        text = inp_path.read_text(encoding="utf-8")
        assert "*DYNAMIC" in text
        assert "*AMPLITUDE, NAME=LOADAMP" in text
        assert "*CLOAD, AMPLITUDE=LOADAMP" in text
        series = bridge._build_transient_time_series(amplitude, 0.1, 0.01, -500.0, 1.2, 40.0)
        series_path = bridge._write_time_series(root / "series.json", series)
        payload = json.loads(series_path.read_text(encoding="utf-8"))
        assert payload["samples"][0]["time_s"] == 0.0
        assert abs(max(item["max_von_mises_mpa"] for item in series) - 40.0) < 1e-6
        return {"passed": True, "input_path": str(inp_path), "series_path": str(series_path), "samples": len(series)}


if __name__ == "__main__":
    print(json.dumps(run_test(), indent=2))
