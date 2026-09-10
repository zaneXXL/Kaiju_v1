from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from manufacturing.toolpath_generator import ToolpathGenerator


ASCII_STL = """solid cube
facet normal 0 0 1
outer loop
vertex 0 0 0
vertex 20 0 0
vertex 20 20 10
endloop
endfacet
facet normal 0 0 1
outer loop
vertex 0 0 0
vertex 20 20 10
vertex 0 20 10
endloop
endfacet
endsolid cube
"""


def run_test() -> dict:
    with tempfile.TemporaryDirectory(prefix="kaiju_toolpath_") as tmp:
        root = Path(tmp)
        stl_path = root / "cube.stl"
        stl_path.write_text(ASCII_STL, encoding="utf-8")
        generator = ToolpathGenerator(root)
        additive = generator.generate(stl_path, job_name="cube_additive", mode="printer", infill="gyroid", infill_density=0.3)
        cnc = generator.generate(stl_path, job_name="cube_cnc", mode="cnc", infill="grid")
        additive_gcode = Path(additive.gcode_path).read_text(encoding="utf-8")
        cnc_gcode = Path(cnc.gcode_path).read_text(encoding="utf-8")
        assert "G1" in additive_gcode
        assert "M3 S12000" in cnc_gcode
        assert additive.layer_count > 1
        assert additive.material_usage_cm3 > 0.0
        assert cnc.estimated_time_min > 0.0
        return {
            "passed": True,
            "additive_gcode": additive.gcode_path,
            "cnc_gcode": cnc.gcode_path,
            "additive_layers": additive.layer_count,
            "cnc_passes": cnc.layer_count,
        }


if __name__ == "__main__":
    print(json.dumps(run_test(), indent=2))
