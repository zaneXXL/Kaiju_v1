from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE = PROJECT_ROOT / "ai_bridge"
REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "ai_command_routing_report.json"
if str(AI_BRIDGE) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE))

from ai_orchestrator import (  # noqa: E402
    SERVER_GEOMETRY_COMMAND_TYPES,
    _dispatch_caspian_runtime_command,
    _is_server_geometry_command_type,
    _looks_like_geometry_command_type,
    _normalize_ai_command_envelope,
    run_command_sequence,
)


RUNTIME_COMMANDS = [
    {"type": "ai_command", "command": "smart_tools_catalog", "params": {}},
    {"type": "ai_command", "command": "context_graph_visualize", "params": {"depth": 1}},
    {"type": "ai_command", "command": "assembly_bill_of_materials", "params": {}},
    {"type": "ai_command", "command": "pattern_list", "params": {}},
]


def _dispatcher_command_types() -> set[str]:
    dispatcher = PROJECT_ROOT / "core" / "engine" / "CommandDispatcher.cs"
    text = dispatcher.read_text(encoding="utf-8")
    return set(re.findall(r'case\s+"([^"]+)":', text))


async def _collect_runtime_payloads() -> tuple[list[bool], list[dict]]:
    payloads: list[dict] = []

    async def send_fe(payload: dict) -> None:
        payloads.append(payload)

    handled = [
        await _dispatch_caspian_runtime_command(command, send_fe)
        for command in RUNTIME_COMMANDS
    ]
    return handled, payloads


async def _route_runtime_inside_sequence() -> tuple[dict, list[dict]]:
    payloads: list[dict] = []

    async def send_fe(payload: dict) -> None:
        payloads.append(payload)

    result = await run_command_sequence([RUNTIME_COMMANDS[0]], send_fe)
    return result, payloads


def run_test() -> dict:
    dispatcher_types = _dispatcher_command_types()
    handled, payloads = asyncio.run(_collect_runtime_payloads())
    routed, routed_payloads = asyncio.run(_route_runtime_inside_sequence())
    payload_types = {payload.get("type") for payload in payloads}

    checks = {
        "all_csharp_geometry_commands_whitelisted": dispatcher_types <= SERVER_GEOMETRY_COMMAND_TYPES,
        "runtime_commands_are_not_geometry": all(
            not _is_server_geometry_command_type(_normalize_ai_command_envelope(command)["type"])
            for command in RUNTIME_COMMANDS
        ),
        "runtime_commands_all_handled": all(handled),
        "smart_tools_payload_returned": "smart_tools_catalog" in payload_types,
        "context_graph_payload_returned": "context_graph_visualization" in payload_types,
        "bom_payload_returned": "bom_result" in payload_types,
        "pattern_payload_returned": "pattern_library_result" in payload_types,
        "geometry_prefix_still_detected": _looks_like_geometry_command_type("shape.pipe"),
        "runtime_sequence_routes_without_grpc": routed.get("ok") is True
        and routed.get("error") is None
        and routed.get("id_map") == [],
        "runtime_sequence_emits_payload": any(
            payload.get("type") == "smart_tools_catalog"
            for payload in routed_payloads
        ),
    }

    result = {
        "passed": all(checks.values()),
        "checks": checks,
        "dispatcher_command_count": len(dispatcher_types),
        "runtime_payload_types": sorted(str(item) for item in payload_types),
        "missing_whitelist_types": sorted(dispatcher_types - SERVER_GEOMETRY_COMMAND_TYPES),
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
