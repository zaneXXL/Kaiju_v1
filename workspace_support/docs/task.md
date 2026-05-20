# Task: Integrate browser-harness into eros-agent

## Goal
Move the `browser-harness-main/` directory INTO `eros-agent/` as a subpackage, wire it into Eros's tool system so the AI agent can call browser-harness functions directly, and ensure full functionality on Windows.

---

## Current State

```
c:\Users\DELL\Videos\Kaiju\
├── eros-agent/                    # Eros AI agent (rebranded Hermes)
│   ├── tools/                     # Tool modules (browser_tool.py, etc.)
│   ├── skills/                    # Skill files
│   ├── eros_cli/                  # CLI modules
│   ├── agent/                     # Agent core
│   ├── run_agent.py               # Main agent runner
│   └── pyproject.toml             # Dependencies
├── browser-harness-main/          # Standalone browser harness
│   ├── helpers.py                 # CDP helper functions (~226 lines)
│   ├── daemon.py                  # CDP WebSocket daemon (~253 lines)
│   ├── admin.py                   # Daemon management (~587 lines)
│   ├── run.py                     # Entry point (~68 lines)
│   ├── SKILL.md                   # Usage documentation
│   ├── install.md                 # Installation guide
│   ├── pyproject.toml             # Dependencies: cdp-use==1.4.5, fetch-use==0.4.0, websockets==16.0
│   ├── domain-skills/             # 68 site-specific skills (github, amazon, etc.)
│   └── interaction-skills/        # 17 UI mechanic skills (dialogs, tabs, etc.)
└── kaiju/                         # Kaiju geometry engine
```

---

## Step-by-Step Instructions

### Step 1: Move browser-harness into eros-agent

Copy the entire `browser-harness-main/` directory into `eros-agent/` as `browser_harness/` (with underscore for Python import compatibility).

```
eros-agent/
├── browser_harness/               # ← NEW: moved from browser-harness-main/
│   ├── __init__.py                # ← NEW: create this
│   ├── helpers.py                 # Existing file, moved
│   ├── daemon.py                  # Existing file, moved
│   ├── admin.py                   # Existing file, moved
│   ├── run.py                     # Existing file, moved
│   ├── SKILL.md                   # Existing file, moved
│   ├── install.md                 # Existing file, moved
│   ├── .env.example               # Existing file, moved
│   ├── pyproject.toml             # Keep for reference
│   ├── domain-skills/             # All 68 domain skill dirs, moved
│   └── interaction-skills/        # All 17 interaction skills, moved
```

**Action:** Run this PowerShell command:
```powershell
Copy-Item -Path "c:\Users\DELL\Videos\Kaiju\browser-harness-main" -Destination "c:\Users\DELL\Videos\Kaiju\eros-agent\browser_harness" -Recurse
```

### Step 2: Create `__init__.py` for browser_harness package

Create `eros-agent/browser_harness/__init__.py`:

```python
"""
Browser Harness — CDP-based browser automation for Eros Agent.

Provides direct browser control via Chrome DevTools Protocol.
All helpers from helpers.py are available at package level.

Usage from within Eros tools:
    from browser_harness.helpers import screenshot, goto, click, page_info
    from browser_harness.admin import ensure_daemon, restart_daemon
"""

from pathlib import Path

HARNESS_DIR = Path(__file__).parent
DOMAIN_SKILLS_DIR = HARNESS_DIR / "domain-skills"
INTERACTION_SKILLS_DIR = HARNESS_DIR / "interaction-skills"
```

### Step 3: Fix Windows Compatibility in daemon.py

The daemon uses Unix sockets (`socket.AF_UNIX`) which don't exist on Windows. We need to convert it to TCP localhost sockets.

**Edit `eros-agent/browser_harness/daemon.py`:**

Replace these lines at the top:
```python
# OLD:
NAME = os.environ.get("BU_NAME", "default")
SOCK = f"/tmp/bu-{NAME}.sock"
LOG = f"/tmp/bu-{NAME}.log"
PID = f"/tmp/bu-{NAME}.pid"
```

With:
```python
import platform
import tempfile

NAME = os.environ.get("BU_NAME", "default")
_IS_WINDOWS = platform.system() == "Windows"
_TEMP = Path(tempfile.gettempdir())
SOCK = str(_TEMP / f"bu-{NAME}.sock") if not _IS_WINDOWS else None
LOG = str(_TEMP / f"bu-{NAME}.log")
PID = str(_TEMP / f"bu-{NAME}.pid")

# Windows: use TCP localhost instead of Unix sockets
# Port is derived deterministically from the daemon name
_TCP_BASE_PORT = 19222
def _name_to_port(name: str) -> int:
    return _TCP_BASE_PORT + sum(ord(c) for c in name) % 100

TCP_PORT = _name_to_port(NAME)
TCP_HOST = "127.0.0.1"
```

Replace the `serve()` function to support both Unix sockets (Linux/Mac) and TCP (Windows):
```python
async def serve(d):
    if _IS_WINDOWS:
        # TCP mode for Windows
        server = await asyncio.start_server(handler, TCP_HOST, TCP_PORT)
        log(f"listening on {TCP_HOST}:{TCP_PORT} (name={NAME}, remote={REMOTE_ID or 'local'})")
    else:
        if os.path.exists(SOCK):
            os.unlink(SOCK)
        server = await asyncio.start_unix_server(handler, path=SOCK)
        os.chmod(SOCK, 0o600)
        log(f"listening on {SOCK} (name={NAME}, remote={REMOTE_ID or 'local'})")

    async with server:
        await d.stop.wait()
```

**Edit `eros-agent/browser_harness/helpers.py`:**

Replace the `_send()` function to support TCP on Windows:
```python
import platform

_IS_WINDOWS = platform.system() == "Windows"
_TCP_BASE_PORT = 19222

def _name_to_port(name: str) -> int:
    return _TCP_BASE_PORT + sum(ord(c) for c in name) % 100

if _IS_WINDOWS:
    TCP_PORT = _name_to_port(NAME)
    TCP_HOST = "127.0.0.1"

def _send(req):
    if _IS_WINDOWS:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.connect((TCP_HOST, TCP_PORT))
    else:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(SOCK)
    s.sendall((json.dumps(req) + "\n").encode())
    data = b""
    while not data.endswith(b"\n"):
        chunk = s.recv(1 << 20)
        if not chunk: break
        data += chunk
    s.close()
    r = json.loads(data)
    if "error" in r: raise RuntimeError(r["error"])
    return r
```

Also fix the `screenshot()` function default path for Windows:
```python
def screenshot(path=None, full=False):
    if path is None:
        import tempfile
        path = os.path.join(tempfile.gettempdir(), "shot.png")
    r = cdp("Page.captureScreenshot", format="png", captureBeyondViewport=full)
    open(path, "wb").write(base64.b64decode(r["data"]))
    return path
```

**Edit `eros-agent/browser_harness/admin.py`:**

Apply the same TCP/Unix socket duality to `daemon_alive()`, `ensure_daemon()`, and `restart_daemon()`. Replace Unix socket checks with TCP connect checks on Windows:

```python
import platform
_IS_WINDOWS = platform.system() == "Windows"
_TCP_BASE_PORT = 19222

def _name_to_port(name: str) -> int:
    return _TCP_BASE_PORT + sum(ord(c) for c in name) % 100

def daemon_alive(name=None):
    n = name or NAME
    if _IS_WINDOWS:
        port = _name_to_port(n)
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(1)
            s.connect(("127.0.0.1", port))
            s.close()
            return True
        except (ConnectionRefusedError, socket.timeout, OSError):
            return False
    else:
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(1)
            s.connect(_paths(name)[0])
            s.close()
            return True
        except (FileNotFoundError, ConnectionRefusedError, socket.timeout):
            return False
```

Update `ensure_daemon()` to use `python` instead of `uv run` since we're inside the eros-agent environment:
```python
def ensure_daemon(wait=60.0, name=None, env=None):
    if daemon_alive(name):
        return
    import subprocess, sys
    e = {**os.environ, **({"BU_NAME": name} if name else {}), **(env or {})}
    p = subprocess.Popen(
        [sys.executable, str(Path(__file__).parent / "daemon.py")],
        cwd=str(Path(__file__).parent),
        env=e,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if _IS_WINDOWS else 0,
        start_new_session=not _IS_WINDOWS,
    )
    deadline = time.time() + wait
    while time.time() < deadline:
        if daemon_alive(name):
            return
        if p.poll() is not None:
            break
        time.sleep(0.2)
    msg = _log_tail(name)
    raise RuntimeError(msg or f"daemon {name or NAME} didn't come up")
```

### Step 4: Add browser-harness dependencies to eros-agent's pyproject.toml

**Edit `eros-agent/pyproject.toml`:**

Find the `dependencies` list and add these three packages:
```toml
"cdp-use==1.4.5",
"fetch-use==0.4.0",
```

Note: `websockets` is likely already a dependency of eros-agent. Check first. If not, add `"websockets>=16.0"`.

### Step 5: Create the Eros Tool Wrapper

Create a new file `eros-agent/tools/browser_harness_tool.py` that registers browser-harness functions as Eros tools:

```python
#!/usr/bin/env python3
"""
Browser Harness Tool — bridges browser-harness CDP functions into Eros's tool registry.

Provides:
  - harness_browse: Navigate, screenshot, click, type — full browser control
  - harness_search_cad: Search CAD reference sites (GrabCAD, McMaster-Carr, Thingiverse)
"""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from tools.registry import registry, tool_error

logger = logging.getLogger(__name__)

# Ensure browser_harness is importable
_HARNESS_DIR = Path(__file__).resolve().parent.parent / "browser_harness"
if str(_HARNESS_DIR.parent) not in sys.path:
    sys.path.insert(0, str(_HARNESS_DIR.parent))


def _ensure_harness():
    """Ensure the browser harness daemon is running."""
    try:
        from browser_harness.admin import ensure_daemon
        ensure_daemon(wait=30.0)
        return True
    except Exception as e:
        logger.error(f"Failed to start browser harness daemon: {e}")
        return False


def harness_browse(
    action: str,
    url: Optional[str] = None,
    x: Optional[int] = None,
    y: Optional[int] = None,
    text: Optional[str] = None,
    selector: Optional[str] = None,
    expression: Optional[str] = None,
    full_page: bool = False,
    **kwargs,
) -> str:
    """Execute a browser harness action.

    Actions:
      - navigate: Open a URL in a new tab
      - screenshot: Take a screenshot (returns file path)
      - click: Click at coordinates (x, y)
      - type: Type text into the focused element
      - page_info: Get current page URL, title, dimensions
      - js: Execute JavaScript expression
      - scroll: Scroll the page
      - list_tabs: List open browser tabs
      - press_key: Press a keyboard key
      - wait_for_load: Wait for page to finish loading
    """
    if not _ensure_harness():
        return tool_error("Browser harness daemon is not running. Ensure Chrome is open with remote debugging enabled.")

    try:
        from browser_harness.helpers import (
            goto, new_tab, screenshot, click as bh_click,
            type_text, page_info, js, scroll, list_tabs,
            press_key, wait_for_load, ensure_real_tab,
            current_tab, upload_file, http_get,
        )

        if action == "navigate":
            if not url:
                return tool_error("'url' is required for navigate action")
            result = new_tab(url)
            wait_for_load()
            info = page_info()
            return json.dumps({"success": True, "action": "navigate", "url": url, "page": info})

        elif action == "screenshot":
            path = screenshot(full=full_page)
            return json.dumps({"success": True, "action": "screenshot", "path": path})

        elif action == "click":
            if x is None or y is None:
                return tool_error("'x' and 'y' coordinates required for click action")
            bh_click(x, y)
            return json.dumps({"success": True, "action": "click", "x": x, "y": y})

        elif action == "type":
            if not text:
                return tool_error("'text' required for type action")
            type_text(text)
            return json.dumps({"success": True, "action": "type", "text": text})

        elif action == "page_info":
            info = page_info()
            return json.dumps({"success": True, "action": "page_info", **info})

        elif action == "js":
            if not expression:
                return tool_error("'expression' required for js action")
            result = js(expression)
            return json.dumps({"success": True, "action": "js", "result": result})

        elif action == "scroll":
            scroll(x or 0, y or 0, dy=kwargs.get("dy", -300))
            return json.dumps({"success": True, "action": "scroll"})

        elif action == "list_tabs":
            tabs = list_tabs(include_chrome=False)
            return json.dumps({"success": True, "action": "list_tabs", "tabs": tabs})

        elif action == "press_key":
            key = kwargs.get("key", "Enter")
            press_key(key)
            return json.dumps({"success": True, "action": "press_key", "key": key})

        elif action == "wait_for_load":
            ok = wait_for_load(timeout=kwargs.get("timeout", 15.0))
            return json.dumps({"success": True, "action": "wait_for_load", "loaded": ok})

        elif action == "http_get":
            if not url:
                return tool_error("'url' required for http_get action")
            content = http_get(url)
            # Truncate to 50KB to avoid blowing context
            if len(content) > 50000:
                content = content[:50000] + "\n...[truncated]"
            return json.dumps({"success": True, "action": "http_get", "content": content})

        else:
            return tool_error(f"Unknown action: {action}. Valid: navigate, screenshot, click, type, page_info, js, scroll, list_tabs, press_key, wait_for_load, http_get")

    except Exception as e:
        return tool_error(f"Browser harness error: {type(e).__name__}: {e}")


# ── CAD-specific search tool ──────────────────────────────────

CAD_SEARCH_SITES = {
    "grabcad": "https://grabcad.com/library?query={query}",
    "thingiverse": "https://www.thingiverse.com/search?q={query}",
    "mcmaster": "https://www.mcmaster.com/{query}",
    "3dfindit": "https://www.3dfindit.com/en/search/?q={query}",
    "tracepartsonline": "https://www.traceparts.com/en/search/traceparts?s={query}",
}


def harness_search_cad(
    query: str,
    site: str = "grabcad",
    download: bool = False,
) -> str:
    """Search CAD reference sites for engineering parts and designs.

    Sites: grabcad, thingiverse, mcmaster, 3dfindit, tracepartsonline
    """
    if site not in CAD_SEARCH_SITES:
        return tool_error(f"Unknown site: {site}. Valid: {', '.join(CAD_SEARCH_SITES.keys())}")

    url = CAD_SEARCH_SITES[site].format(query=query.replace(" ", "+"))

    if not _ensure_harness():
        return tool_error("Browser harness daemon is not running.")

    try:
        from browser_harness.helpers import new_tab, wait_for_load, page_info, screenshot

        new_tab(url)
        wait_for_load(timeout=20.0)
        info = page_info()
        shot_path = screenshot()

        return json.dumps({
            "success": True,
            "site": site,
            "query": query,
            "url": info.get("url", url),
            "title": info.get("title", ""),
            "screenshot": shot_path,
        })
    except Exception as e:
        return tool_error(f"CAD search error: {e}")


# ── Tool Registration ─────────────────────────────────────────

HARNESS_BROWSE_SCHEMA = {
    "name": "harness_browse",
    "description": (
        "Control the browser via CDP (Chrome DevTools Protocol). "
        "Actions: navigate, screenshot, click, type, page_info, js, scroll, "
        "list_tabs, press_key, wait_for_load, http_get. "
        "Use for web research, downloading CAD files, reference searching."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "Action to perform",
                "enum": ["navigate", "screenshot", "click", "type", "page_info",
                         "js", "scroll", "list_tabs", "press_key", "wait_for_load", "http_get"],
            },
            "url": {"type": "string", "description": "URL for navigate/http_get"},
            "x": {"type": "integer", "description": "X coordinate for click/scroll"},
            "y": {"type": "integer", "description": "Y coordinate for click/scroll"},
            "text": {"type": "string", "description": "Text for type action"},
            "expression": {"type": "string", "description": "JS expression for js action"},
            "full_page": {"type": "boolean", "description": "Full page screenshot", "default": False},
        },
        "required": ["action"],
    },
}

HARNESS_SEARCH_CAD_SCHEMA = {
    "name": "harness_search_cad",
    "description": (
        "Search engineering CAD reference sites (GrabCAD, Thingiverse, McMaster-Carr, "
        "3Dfindit, TraceParts) for parts, designs, and references. "
        "Returns page info and a screenshot of search results."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query (e.g. 'NEMA 17 motor mount')"},
            "site": {
                "type": "string",
                "description": "Site to search",
                "enum": ["grabcad", "thingiverse", "mcmaster", "3dfindit", "tracepartsonline"],
                "default": "grabcad",
            },
        },
        "required": ["query"],
    },
}


def _harness_check() -> bool:
    """Check if browser harness is available."""
    try:
        from browser_harness import helpers
        return True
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
    ),
    check_fn=_harness_check,
    emoji="🌐",
)

registry.register(
    name="harness_search_cad",
    toolset="browser-harness",
    schema=HARNESS_SEARCH_CAD_SCHEMA,
    handler=lambda args, **kw: harness_search_cad(
        query=args.get("query", ""),
        site=args.get("site", "grabcad"),
    ),
    check_fn=_harness_check,
    emoji="🔍",
)
```

### Step 6: Register the toolset in toolsets.py

**Edit `eros-agent/toolsets.py`:**

Find the dictionary or list where toolsets are registered and add:
```python
"browser-harness": {
    "description": "Browser Harness — direct CDP browser control for web research and CAD file search",
    "tools": ["harness_browse", "harness_search_cad"],
    "default_enabled": True,
},
```

The exact location depends on how toolsets are structured in the file. Search for other toolset registrations like `"browser-cdp"` and add `"browser-harness"` next to it.

### Step 7: Add browser-harness SKILL.md to Eros skills

Create a symlink or copy the SKILL.md so Eros can load it as a skill:

```powershell
Copy-Item -Path "c:\Users\DELL\Videos\Kaiju\eros-agent\browser_harness\SKILL.md" -Destination "c:\Users\DELL\Videos\Kaiju\eros-agent\skills\domain\browser-harness.md"
```

If `skills/domain/` doesn't exist, create it or put it in whichever skills subdirectory exists.

---

## Verification Checklist

After completing all steps, verify:

- [ ] `eros-agent/browser_harness/` directory exists with all files
- [ ] `eros-agent/browser_harness/__init__.py` exists and is importable
- [ ] `eros-agent/browser_harness/helpers.py` has Windows TCP socket support
- [ ] `eros-agent/browser_harness/daemon.py` has Windows TCP socket support
- [ ] `eros-agent/browser_harness/admin.py` has Windows TCP socket support and uses `sys.executable` instead of `uv run`
- [ ] `eros-agent/browser_harness/helpers.py` screenshot() default path works on Windows
- [ ] `eros-agent/tools/browser_harness_tool.py` exists with two registered tools
- [ ] `eros-agent/pyproject.toml` includes `cdp-use` and `fetch-use` dependencies
- [ ] `eros-agent/toolsets.py` includes `browser-harness` toolset
- [ ] Running `python -c "from browser_harness.helpers import page_info; print('OK')"` from `eros-agent/` succeeds
- [ ] Running `python -c "from tools.browser_harness_tool import harness_browse; print('OK')"` from `eros-agent/` succeeds
- [ ] Domain skills exist at `eros-agent/browser_harness/domain-skills/` (68 directories)
- [ ] Interaction skills exist at `eros-agent/browser_harness/interaction-skills/` (17 files)

---

## File Summary

| File | Action | Purpose |
|---|---|---|
| `browser_harness/` | COPY from browser-harness-main | Move entire harness into eros |
| `browser_harness/__init__.py` | CREATE | Make it a Python package |
| `browser_harness/helpers.py` | MODIFY | Add Windows TCP socket support |
| `browser_harness/daemon.py` | MODIFY | Add Windows TCP server support |
| `browser_harness/admin.py` | MODIFY | Windows compat + use sys.executable |
| `tools/browser_harness_tool.py` | CREATE | Eros tool wrapper (2 tools) |
| `toolsets.py` | MODIFY | Register browser-harness toolset |
| `pyproject.toml` | MODIFY | Add cdp-use, fetch-use deps |
| `skills/domain/browser-harness.md` | COPY | Make SKILL.md available as skill |
