#!/usr/bin/env python3
"""Phase 3 crosscheck for the Caspian WebSocket bridge."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
KAIJU_ROOT = ROOT / "kaiju"
AI_BRIDGE = KAIJU_ROOT / "ai_bridge"
CASPIAN_ROOT = KAIJU_ROOT / "caspian"
REPORT_PATH = KAIJU_ROOT / "tests" / "reports" / "phase3_integration_report.json"


def _insert_path(path: Path) -> None:
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)


async def _run_probe() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="kaiju_phase3_") as home:
        os.environ["CASPIAN_HOME"] = home
        _insert_path(AI_BRIDGE)
        _insert_path(CASPIAN_ROOT)

        import ai_orchestrator as orchestrator

        context: dict[str, Any] = {}
        results: list[dict[str, Any]] = []
        failures: list[str] = []

        async def call(message: dict[str, Any], expected_type: str, *, require_ok: bool = True) -> dict[str, Any]:
            response = await orchestrator._phase3_dispatch(message, context)
            passed = isinstance(response, dict) and response.get("type") == expected_type
            if require_ok:
                passed = passed and response.get("ok") is True
            if not passed:
                failures.append(
                    f"{message.get('type')} expected {expected_type}/ok={require_ok}, got {response}"
                )
            results.append({
                "message_type": message.get("type"),
                "expected_type": expected_type,
                "ok": bool(isinstance(response, dict) and response.get("ok")),
                "passed": bool(passed),
                "response_keys": sorted(response.keys()) if isinstance(response, dict) else [],
            })
            return response if isinstance(response, dict) else {}

        data_url = "data:text/html," + urllib.parse.quote(
            "<title>Phase3</title><main>KAIJU Caspian browser scrape bridge</main>"
        )

        await call({"type": "browser_action", "action": "navigate", "url": data_url}, "browser_result")
        await call({"type": "browser_action", "action": "scrape", "url": data_url}, "browser_result")
        await call({"type": "browser_action", "action": "screenshot", "url": data_url}, "browser_result")

        await call({
            "type": "memory_store",
            "content": "Phase 3 remembers the Caspian bridge is wired.",
            "tags": ["phase3", "caspian"],
        }, "memory_result")
        await call({"type": "memory_recall", "query": "Caspian bridge"}, "memory_result")
        await call({"type": "memory_list"}, "memory_result")

        await call({"type": "voice_transcribe", "text": "phase three voice bridge"}, "voice_result")
        await call({"type": "voice_synthesize", "text": "Phase three voice path is wired."}, "voice_result")

        await call({"type": "web_search", "query": "large computational engineering model", "offline": True}, "web_result")
        await call({
            "type": "web_read",
            "content": "<article><h1>KAIJU</h1><p>Phase 3 web read bridge.</p></article>",
        }, "web_result")

        await call({"type": "generate_image", "prompt": "wireframe blue engineering ring"}, "image_result")

        checkpoint = await call({"type": "checkpoint_save", "label": "phase3 probe"}, "checkpoint_result")
        await call({"type": "checkpoint_list"}, "checkpoint_result")
        checkpoint_id = ((checkpoint.get("checkpoint") or {}).get("id") or "")
        await call({"type": "checkpoint_restore", "checkpoint_id": checkpoint_id}, "checkpoint_result")

        await call({"type": "todo_add", "todo_id": "phase3_probe", "content": "Verify Phase 3 bridge"}, "todo_result")
        await call({"type": "todo_list"}, "todo_result")
        await call({"type": "todo_complete", "todo_id": "phase3_probe"}, "todo_result")

        optional = await call({"type": "optional_skills_list"}, "optional_skills_result")
        first_skill = None
        for category in optional.get("skills", []):
            for skill in category.get("skills", []):
                first_skill = skill.get("id")
                break
            if first_skill:
                break
        if first_skill:
            await call({"type": "optional_skill_activate", "skill_id": first_skill}, "optional_skills_result")
        else:
            results.append({
                "message_type": "optional_skill_activate",
                "expected_type": "optional_skills_result",
                "ok": True,
                "passed": True,
                "response_keys": [],
                "skipped": "No optional skills were present to activate.",
            })

        status = await call({"type": "caspian_subsystem_status"}, "caspian_subsystem_result")
        subsystem_status = status.get("subsystems", {}) if isinstance(status, dict) else {}
        missing = [
            name for name, entry in subsystem_status.items()
            if not entry.get("present")
        ]
        if missing:
            failures.append(f"Missing Caspian subsystem paths: {', '.join(sorted(missing))}")

        return {
            "phase": "mega_phase_3",
            "status": "passed" if not failures else "failed",
            "generated_at": orchestrator._phase3_now(),
            "handler_count": len(orchestrator._PHASE3_WS_RESULT_TYPES),
            "probe_count": len(results),
            "failures": failures,
            "results": results,
            "subsystems": subsystem_status,
            "state_scope": "Temporary CASPIAN_HOME used for this crosscheck run.",
        }


def main() -> int:
    report = asyncio.run(_run_probe())
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if report["status"] != "passed":
        print(json.dumps(report, indent=2))
        return 1
    print(f"Phase 3 integration crosscheck passed: {report['probe_count']} probes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
