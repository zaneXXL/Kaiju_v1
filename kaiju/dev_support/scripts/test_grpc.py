import sys
from pathlib import Path
import json

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CASPIAN_ROOT = PROJECT_ROOT / "caspian"
sys.path.insert(0, str(CASPIAN_ROOT))
from tools.kaiju_cad_tool import kaiju_geometry_send

command = {
    "type": "shape.sphere",
    "params": {"radius_mm": 50, "label": "test_sphere"}
}

result = kaiju_geometry_send(command)
print(json.dumps(result, indent=2))
