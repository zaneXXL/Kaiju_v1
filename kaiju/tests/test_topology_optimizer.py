from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from simulation.topology_optimizer import TopologyOptimizer


def run_test() -> dict:
    with tempfile.TemporaryDirectory(prefix="kaiju_topology_") as tmp:
        root = Path(tmp)
        stress_field = {
            "samples": [
                {"position": {"x": float(i), "y": 0.0, "z": 0.0}, "value": float(i * 10 + 5)}
                for i in range(20)
            ]
        }
        optimizer = TopologyOptimizer(root)
        result = optimizer.optimize_from_stress_field(
            stress_field,
            job_name="topology_probe",
            volume_fraction=0.4,
            iterations=16,
        )
        payload = json.loads(Path(result.density_field_path).read_text(encoding="utf-8"))
        densities = [sample["density"] for sample in payload["samples"]]
        assert payload["field_type"] == "density"
        assert len(result.iterations) == 16
        assert abs(result.final_volume_fraction - 0.4) < 0.03
        assert densities[-1] > densities[0]
        return {
            "passed": True,
            "density_field_path": result.density_field_path,
            "final_volume_fraction": result.final_volume_fraction,
            "sample_count": len(densities),
        }


if __name__ == "__main__":
    print(json.dumps(run_test(), indent=2))
