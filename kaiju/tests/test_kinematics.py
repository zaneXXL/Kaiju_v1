from __future__ import annotations

import json
import math
import sys
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from simulation.kinematics_bridge import JointDefinition, KinematicsBridge


def run_test() -> dict:
    with tempfile.TemporaryDirectory(prefix="kaiju_kinematics_") as tmp:
        bridge = KinematicsBridge(tmp)
        forward = bridge.solve_forward(
            [
                JointDefinition("j1", "revolute", value=math.pi / 2.0, link_length_mm=10.0),
                JointDefinition("j2", "prismatic", axis=(0.0, 0.0, 1.0), value=5.0, limit_min=0.0, limit_max=10.0),
            ],
            job_name="forward_probe",
        )
        assert abs(forward.end_effector["x"]) < 1e-6
        assert abs(forward.end_effector["y"] - 10.0) < 1e-6
        assert abs(forward.end_effector["z"] - 5.0) < 1e-6
        assert Path(forward.keyframe_path).exists()

        inverse = bridge.solve_inverse_planar({"x": 10.0, "y": 10.0, "z": 2.0}, (10.0, 10.0))
        assert abs(inverse.end_effector["x"] - 10.0) < 1e-5
        assert abs(inverse.end_effector["y"] - 10.0) < 1e-5
        assert abs(inverse.end_effector["z"] - 2.0) < 1e-5
        return {
            "passed": True,
            "forward_end_effector": forward.end_effector,
            "inverse_end_effector": inverse.end_effector,
            "keyframe_path": forward.keyframe_path,
        }


if __name__ == "__main__":
    print(json.dumps(run_test(), indent=2))
