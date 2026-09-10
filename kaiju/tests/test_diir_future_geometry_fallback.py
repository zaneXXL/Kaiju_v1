from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "diir_future_geometry_fallback_report.json"
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from ai_orchestrator import _expand_future_geometry_command  # noqa: E402
from diir import compile_diir_ex  # noqa: E402


FUTURE_TYPES = {
    "ai.import.external",
    "ai.reconstruct.analyze",
    "ai.reconstruct.feature_recognition",
    "ai.reconstruct.parametric_rebuild",
    "ai.assembly.auto_fit",
}


def _airplane_lattice_payload() -> dict:
    return {
        "diir": {
            "class": "component_graph",
            "label": "Airplane with Lattice Infill Structure",
            "geometry_type": "hybrid",
            "p": {
                "components": [
                    {
                        "id": "airplane",
                        "type": "external_cad_import",
                        "params": {"model_id": "sys_ext_8841"},
                    },
                    {
                        "id": "lattice",
                        "type": "lattice_gyroid",
                        "params": {
                            "cell_size_mm": 10,
                            "beam_radius_mm": 1.5,
                            "node_count": 30,
                        },
                    },
                ],
                "relations": [
                    {"type": "boolean_intersect", "a": "lattice", "b": "airplane_structure"},
                    {"type": "boolean_union", "a": "lattice", "b": "airplane_structure"},
                ],
                "nozzle_size_mm": 0.4,
                "layer_height_mm": 0.2,
            },
        }
    }


async def _collect_future_expansion() -> dict:
    import_commands = _expand_future_geometry_command(
        {"type": "ai.import.external", "params": {"model_id": "sys_ext_8841"}}
    )
    noop_commands = [
        _expand_future_geometry_command({"type": command_type, "params": {}})
        for command_type in sorted(FUTURE_TYPES - {"ai.import.external"})
    ]
    return {
        "import_command_types": [cmd.get("type") for cmd in (import_commands or [])],
        "noops_all_empty": all(commands == [] for commands in noop_commands),
    }


def run_test() -> dict:
    cmds, warnings, errors, _gtype, meta = compile_diir_ex(_airplane_lattice_payload())
    cmd_types = [str(cmd.get("type", "")) for cmd in cmds]
    unsupported = meta.get("execution_profile", {}).get("unsupported_types", [])
    expansion = asyncio.run(_collect_future_expansion())

    checks = {
        "compile_has_no_errors": not errors,
        "compile_has_commands": len(cmds) >= 6,
        "future_commands_removed": not (set(cmd_types) & FUTURE_TYPES),
        "execution_profile_supported": not unsupported,
        "external_proxy_created": {"shape.cylinder", "shape.box", "mesh.shell"} <= set(cmd_types),
        "gyroid_lattice_preserved": "ai.lattice.gyroid" in cmd_types,
        "boolean_relations_compiled": "bool.intersect" in cmd_types and "bool.union" in cmd_types,
        "airplane_structure_alias_resolved": not any("unknown component id" in warning for warning in warnings),
        "orchestrator_expands_import": bool(expansion["import_command_types"])
        and "ai.import.external" not in expansion["import_command_types"],
        "orchestrator_noops_future_reconstruct": expansion["noops_all_empty"],
    }

    result = {
        "passed": all(checks.values()),
        "checks": checks,
        "command_types": cmd_types,
        "warnings": warnings,
        "errors": errors,
        "unsupported_types": unsupported,
        "future_expansion": expansion,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
