#!/usr/bin/env python3
"""
Browser Harness tool bridge for caspian-agent.

Exposes a small, direct tool surface on top of browser_harness so the agent
can drive the user's Chrome via the local CDP daemon.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from tools.registry import registry, tool_error

logger = logging.getLogger(__name__)

_HARNESS_DIR = Path(__file__).resolve().parent.parent / "browser_harness"
if str(_HARNESS_DIR.parent) not in sys.path:
    sys.path.insert(0, str(_HARNESS_DIR.parent))


def _ensure_harness() -> bool:
    """Ensure the harness daemon is up before we make helper calls."""
    try:
        from browser_harness.admin import ensure_daemon

        ensure_daemon(wait=30.0)
        return True
    except Exception as exc:
        logger.error("Failed to start browser harness daemon: %s", exc)
        return False


def harness_browse(
    action: str,
    url: Optional[str] = None,
    x: Optional[int] = None,
    y: Optional[int] = None,
    text: Optional[str] = None,
    expression: Optional[str] = None,
    full_page: bool = False,
    key: Optional[str] = None,
    timeout: Optional[float] = None,
    dy: Optional[int] = None,
    **kwargs: Any,
) -> str:
    """Execute a Browser Harness action."""
    if not _ensure_harness():
        return tool_error(
            "Browser harness daemon is not running. Ensure Chrome is open with remote debugging enabled."
        )

    try:
        from browser_harness.helpers import (
            http_get,
            js,
            list_tabs,
            new_tab,
            page_info,
            press_key,
            screenshot,
            scroll,
            type_text,
            wait_for_load,
            click as bh_click,
        )

        if action == "navigate":
            if not url:
                return tool_error("'url' is required for navigate action")
            tab = new_tab(url)
            loaded = wait_for_load(timeout=timeout or 15.0)
            info = page_info()
            return json.dumps(
                {
                    "success": True,
                    "action": "navigate",
                    "url": url,
                    "loaded": loaded,
                    "tab": tab,
                    "page": info,
                },
                ensure_ascii=False,
            )

        if action == "screenshot":
            path = screenshot(full=full_page)
            return json.dumps(
                {"success": True, "action": "screenshot", "path": path},
                ensure_ascii=False,
            )

        if action == "click":
            if x is None or y is None:
                return tool_error("'x' and 'y' are required for click action")
            bh_click(x, y)
            return json.dumps(
                {"success": True, "action": "click", "x": x, "y": y},
                ensure_ascii=False,
            )

        if action == "type":
            if text is None:
                return tool_error("'text' is required for type action")
            type_text(text)
            return json.dumps(
                {"success": True, "action": "type", "text": text},
                ensure_ascii=False,
            )

        if action == "page_info":
            return json.dumps(
                {"success": True, "action": "page_info", **page_info()},
                ensure_ascii=False,
            )

        if action == "js":
            if not expression:
                return tool_error("'expression' is required for js action")
            result = js(expression)
            return json.dumps(
                {"success": True, "action": "js", "result": result},
                ensure_ascii=False,
            )

        if action == "scroll":
            scroll(x or 0, y or 0, dy=dy if dy is not None else -300)
            return json.dumps(
                {
                    "success": True,
                    "action": "scroll",
                    "x": x or 0,
                    "y": y or 0,
                    "dy": dy if dy is not None else -300,
                },
                ensure_ascii=False,
            )

        if action == "list_tabs":
            tabs = list_tabs(include_chrome=bool(kwargs.get("include_chrome", False)))
            return json.dumps(
                {"success": True, "action": "list_tabs", "tabs": tabs},
                ensure_ascii=False,
            )

        if action == "press_key":
            actual_key = key or "Enter"
            press_key(actual_key)
            return json.dumps(
                {"success": True, "action": "press_key", "key": actual_key},
                ensure_ascii=False,
            )

        if action == "wait_for_load":
            loaded = wait_for_load(timeout=timeout or 15.0)
            return json.dumps(
                {"success": True, "action": "wait_for_load", "loaded": loaded},
                ensure_ascii=False,
            )

        if action == "http_get":
            if not url:
                return tool_error("'url' is required for http_get action")
            content = http_get(url)
            if len(content) > 50000:
                content = content[:50000] + "\n...[truncated]"
            return json.dumps(
                {"success": True, "action": "http_get", "content": content},
                ensure_ascii=False,
            )

        return tool_error(
            "Unknown action: "
            f"{action}. Valid: navigate, screenshot, click, type, page_info, js, "
            "scroll, list_tabs, press_key, wait_for_load, http_get"
        )
    except Exception as exc:
        return tool_error(f"Browser harness error: {type(exc).__name__}: {exc}")


CAD_SEARCH_SITES = {
    "grabcad": "https://grabcad.com/library?query={query}",
    "thingiverse": "https://www.thingiverse.com/search?q={query}",
    "mcmaster": "https://www.mcmaster.com/{query}",
    "3dfindit": "https://www.3dfindit.com/en/search/?q={query}",
    "tracepartsonline": "https://www.traceparts.com/en/search/traceparts?s={query}",
}


def harness_search_cad(query: str, site: str = "grabcad", download: bool = False) -> str:
    """Search common CAD reference sites and return page info plus screenshot."""
    del download

    if site not in CAD_SEARCH_SITES:
        return tool_error(
            f"Unknown site: {site}. Valid: {', '.join(CAD_SEARCH_SITES.keys())}"
        )
    if not _ensure_harness():
        return tool_error("Browser harness daemon is not running.")

    url = CAD_SEARCH_SITES[site].format(query=query.replace(" ", "+"))
    try:
        from browser_harness.helpers import new_tab, page_info, screenshot, wait_for_load

        tab = new_tab(url)
        loaded = wait_for_load(timeout=20.0)
        info = page_info()
        shot_path = screenshot()
        return json.dumps(
            {
                "success": True,
                "site": site,
                "query": query,
                "loaded": loaded,
                "tab": tab,
                "url": info.get("url", url),
                "title": info.get("title", ""),
                "screenshot": shot_path,
            },
            ensure_ascii=False,
        )
    except Exception as exc:
        return tool_error(f"CAD search error: {type(exc).__name__}: {exc}")


HARNESS_BROWSE_SCHEMA: Dict[str, Any] = {
    "name": "harness_browse",
    "description": (
        "Control the browser via the Browser Harness CDP daemon. "
        "Actions: navigate, screenshot, click, type, page_info, js, scroll, "
        "list_tabs, press_key, wait_for_load, http_get."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "Action to perform",
                "enum": [
                    "navigate",
                    "screenshot",
                    "click",
                    "type",
                    "page_info",
                    "js",
                    "scroll",
                    "list_tabs",
                    "press_key",
                    "wait_for_load",
                    "http_get",
                ],
            },
            "url": {"type": "string", "description": "URL for navigate or http_get"},
            "x": {"type": "integer", "description": "X coordinate for click or scroll"},
            "y": {"type": "integer", "description": "Y coordinate for click or scroll"},
            "text": {"type": "string", "description": "Text for type action"},
            "expression": {
                "type": "string",
                "description": "JavaScript expression for js action",
            },
            "full_page": {
                "type": "boolean",
                "description": "Capture a full-page screenshot",
                "default": False,
            },
            "key": {
                "type": "string",
                "description": "Key for press_key action",
            },
            "timeout": {
                "type": "number",
                "description": "Timeout in seconds for wait actions",
            },
            "dy": {
                "type": "integer",
                "description": "Vertical scroll delta for scroll action",
            },
        },
        "required": ["action"],
    },
}


HARNESS_SEARCH_CAD_SCHEMA: Dict[str, Any] = {
    "name": "harness_search_cad",
    "description": (
        "Search engineering CAD reference sites such as GrabCAD, Thingiverse, "
        "McMaster-Carr, 3Dfindit, and TraceParts. Returns page info and a screenshot."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search query, for example 'NEMA 17 motor mount'",
            },
            "site": {
                "type": "string",
                "description": "Site to search",
                "enum": [
                    "grabcad",
                    "thingiverse",
                    "mcmaster",
                    "3dfindit",
                    "tracepartsonline",
                ],
                "default": "grabcad",
            },
        },
        "required": ["query"],
    },
}


def _harness_check() -> bool:
    """Check that the harness package is importable."""
    try:
        from browser_harness import helpers

        return bool(helpers)
    except ImportError:
        return False


registry.register(
    name="harness_browse",
    toolset="browser-harness",
    schema=HARNESS_BROWSE_SCHEMA,
    handler=lambda args, **kw: harness_browse(
        action=args.get("action", ""),
        url=args.get("url"),
        x=args.get("x"),
        y=args.get("y"),
        text=args.get("text"),
        expression=args.get("expression"),
        full_page=args.get("full_page", False),
        key=args.get("key"),
        timeout=args.get("timeout"),
        dy=args.get("dy"),
    ),
    check_fn=_harness_check,
    emoji="BH",
)

registry.register(
    name="harness_search_cad",
    toolset="browser-harness",
    schema=HARNESS_SEARCH_CAD_SCHEMA,
    handler=lambda args, **kw: harness_search_cad(
        query=args.get("query", ""),
        site=args.get("site", "grabcad"),
        download=args.get("download", False),
    ),
    check_fn=_harness_check,
    emoji="BH",
)
