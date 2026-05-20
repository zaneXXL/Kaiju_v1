import sys
from pathlib import Path
import json

sys.path.insert(0, r"c:\Users\DELL\Videos\Kaiju\kaiju\eros\tools")
from kaiju_cad_tool import kaiju_geometry_send

command = {
    "type": "shape.sphere",
    "params": {"radius_mm": 50, "label": "test_sphere"}
}

result = kaiju_geometry_send(command)
print(json.dumps(result, indent=2))
