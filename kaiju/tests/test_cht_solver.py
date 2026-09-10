from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from simulation.su2_bridge import SU2Bridge


def run_test() -> dict:
    with tempfile.TemporaryDirectory(prefix="kaiju_cht_") as tmp:
        bridge = SU2Bridge(executable=Path(tmp) / "missing_su2.exe", work_root=tmp)
        result = bridge.solve_cht_coupled(
            job_name="cht_probe",
            inlet_temperature_c=22.0,
            solid_initial_temperature_c=95.0,
            heat_flux_w_m2=3000.0,
            max_iterations=30,
            convergence_tol_c=0.35,
        )
        assert Path(result.config_path).exists()
        assert Path(result.iteration_log_path).exists()
        assert Path(result.interface_field_path).exists()
        payload = json.loads(Path(result.iteration_log_path).read_text(encoding="utf-8"))
        assert len(payload["iterations"]) == result.iterations
        assert result.wall_temperature_c > 22.0
        return {
            "passed": True,
            "converged": result.converged,
            "iterations": result.iterations,
            "interface_field_path": result.interface_field_path,
        }


if __name__ == "__main__":
    print(json.dumps(run_test(), indent=2))
