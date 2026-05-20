# EROS → KAIJU Integration Plan
## Move Eros Inside Kaiju, Rewire the AI Orchestrator, Delete Redundancies

> **Goal**: Move the entire `eros-agent/` tree into `kaiju/eros/`, connect the Kaiju-specific modules (DIIR, Knowledge Graph, prompts, WebSocket geometry bridge) to the Eros agent infrastructure, and delete the redundant AI provider code that Eros already handles natively.

---

## Current File Layout

```
Kaiju/
├── kaiju/
│   ├── ai_bridge/                    # ← CURRENT AI (standalone, custom)
│   │   ├── ai_orchestrator.py        # 2893 lines — WebSocket server + custom multi-provider AI
│   │   ├── diir.py                   # DIIR compiler (KEEP — Kaiju-specific)
│   │   ├── knowledge_graph.py        # Component knowledge graph (KEEP)
│   │   ├── hybrid_cad_prompt.py      # Hybrid CAD prompt builder (KEEP)
│   │   ├── procedural_design_prompt.py # Procedural design prompt (KEEP)
│   │   ├── eng_shape_prompt.py       # Engineering shape library prompt (KEEP)
│   │   ├── ai_system_prompt_extension.py # CAD feature tool catalogue (KEEP)
│   │   ├── patch_orchestrator.py     # One-time patch script (DELETE)
│   │   └── requirements.txt          # Standalone deps (DELETE — use Eros pyproject.toml)
│   ├── Voxel/                        # PicoGK voxel engine (C#)
│   ├── GeoShape/                     # ShapeKernel (C#)
│   ├── native/                       # OpenCASCADE bindings (C++)
│   └── Kaiju.csproj
├── eros-agent/                       # ← EROS (full AI agent platform)
│   ├── agent/                        # Multi-LLM adapters (Anthropic, Gemini, OpenAI, Groq, Bedrock...)
│   ├── tools/                        # 60+ tools including browser_harness_tool.py
│   ├── browser_harness/              # CDP browser automation
│   ├── providers/                    # Provider backends
│   ├── run_agent.py                  # Main Eros entrypoint
│   ├── cli.py                        # Interactive CLI
│   ├── model_tools.py                # Tool orchestration
│   ├── toolsets.py                   # Toolset definitions
│   └── pyproject.toml                # All dependencies
```

## Target File Layout (After Integration)

```
Kaiju/
├── kaiju/
│   ├── eros/                         # ← EROS MOVED HERE (entire eros-agent tree)
│   │   ├── agent/
│   │   ├── tools/
│   │   ├── browser_harness/
│   │   ├── providers/
│   │   ├── run_agent.py
│   │   ├── cli.py
│   │   ├── model_tools.py
│   │   ├── toolsets.py
│   │   ├── pyproject.toml
│   │   └── ...
│   ├── ai_bridge/                    # ← KAIJU-SPECIFIC AI MODULES (refactored)
│   │   ├── ai_orchestrator.py        # REFACTORED — stripped of provider code, uses Eros
│   │   ├── diir.py                   # UNCHANGED
│   │   ├── knowledge_graph.py        # UNCHANGED
│   │   ├── hybrid_cad_prompt.py      # UNCHANGED
│   │   ├── procedural_design_prompt.py # UNCHANGED
│   │   ├── eng_shape_prompt.py       # UNCHANGED
│   │   └── ai_system_prompt_extension.py # UNCHANGED
│   ├── Voxel/
│   ├── GeoShape/
│   └── native/
```

---

## Step-by-Step Instructions

### STEP 1: Move `eros-agent/` into `kaiju/eros/`

**Action**: Copy the entire `eros-agent/` directory into `kaiju/eros/`.

```powershell
# From the Kaiju root directory
Copy-Item -Path ".\eros-agent" -Destination ".\kaiju\eros" -Recurse
```

After confirming the copy is correct:
```powershell
Remove-Item -Path ".\eros-agent" -Recurse -Force
```

> [!IMPORTANT]
> Do NOT delete `eros-agent/` until you have verified `kaiju/eros/` contains everything. Check that `kaiju/eros/run_agent.py`, `kaiju/eros/tools/`, `kaiju/eros/agent/`, and `kaiju/eros/browser_harness/` all exist.

---

### STEP 2: Register Kaiju-Specific Tools in Eros

**Action**: Create `kaiju/eros/tools/kaiju_cad_tool.py` — this is how Eros calls the Kaiju geometry engine.

This file must:

1. Import from `../../ai_bridge/` (the DIIR compiler, prompts, knowledge graph)
2. Register tools using `registry.register()` in the same pattern as `browser_harness_tool.py`
3. Expose these tools to the Eros agent:

```python
#!/usr/bin/env python3
"""
Kaiju CAD tools for the Eros agent.

Bridges the DIIR compiler, design critic, auto-explore, scene composer,
part search, and geometry WebSocket relay into Eros tool surface.
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from tools.registry import registry, tool_error, tool_result

logger = logging.getLogger(__name__)

# ── Make ai_bridge importable ──────────────────────────────────────────────
_AI_BRIDGE_DIR = Path(__file__).resolve().parent.parent.parent / "ai_bridge"
if str(_AI_BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(_AI_BRIDGE_DIR))


def _check_kaiju() -> bool:
    """Check that the Kaiju ai_bridge modules are importable."""
    try:
        from diir import compile_diir
        return True
    except ImportError:
        return False


# ── Tool: kaiju_diir_compile ───────────────────────────────────────────────
def kaiju_diir_compile(diir_class: str, label: str, params: dict,
                       geometry_type: str = "auto") -> str:
    """Compile a DIIR envelope into geometry commands."""
    try:
        from diir import compile_diir_ex
        envelope = {
            "diir": {
                "class": diir_class,
                "label": label,
                "p": params,
            }
        }
        if geometry_type != "auto":
            envelope["diir"]["geometry_type"] = geometry_type

        cmds, warnings_list, errors, gtype, meta = compile_diir_ex(envelope)
        if errors:
            return tool_error(f"DIIR compilation errors: {'; '.join(errors)}")
        return tool_result(
            success=True,
            commands=cmds,
            warnings=list(warnings_list),
            geometry_type=gtype,
            meta=meta,
        )
    except Exception as exc:
        return tool_error(f"DIIR compile error: {type(exc).__name__}: {exc}")


# ── Tool: kaiju_diir_catalogue ──────────────────────────────────────────────
def kaiju_diir_catalogue() -> str:
    """Return the full DIIR class catalogue (available design templates)."""
    try:
        from diir import diir_prompt_catalogue
        return tool_result(success=True, catalogue=diir_prompt_catalogue())
    except Exception as exc:
        return tool_error(f"Catalogue error: {exc}")


# ── Tool: kaiju_knowledge_graph ─────────────────────────────────────────────
def kaiju_knowledge_graph(component: str = "") -> str:
    """Query the mechanical component knowledge graph."""
    try:
        from knowledge_graph import load_knowledge_graph
        kg = load_knowledge_graph()
        if component:
            comps, edges = kg.expand_requires(component, depth=3)
            return tool_result(
                success=True,
                component=component,
                requires=sorted(comps - {component.lower()}),
                edges=[{"src": e.src, "rel": e.rel, "dst": e.dst, "note": e.note}
                       for e in edges],
            )
        return tool_result(success=True, prompt_block=kg.to_prompt_block())
    except Exception as exc:
        return tool_error(f"Knowledge graph error: {exc}")


# ── Tool: kaiju_geometry_send ───────────────────────────────────────────────
def kaiju_geometry_send(command: dict, geometry_port: int = 5050) -> str:
    """Send a geometry command to the Kaiju C#/C++ geometry server via WebSocket."""
    import websockets  # already an eros dep

    async def _send():
        uri = f"ws://localhost:{geometry_port}/ws"
        async with websockets.connect(uri, max_size=None) as ws:
            await ws.send(json.dumps(command))
            resp = await asyncio.wait_for(ws.recv(), timeout=30.0)
            return json.loads(resp)

    try:
        result = asyncio.get_event_loop().run_until_complete(_send())
        return tool_result(success=True, response=result)
    except Exception as exc:
        return tool_error(f"Geometry server error: {exc}")


# ── Schemas ─────────────────────────────────────────────────────────────────

KAIJU_DIIR_COMPILE_SCHEMA = {
    "name": "kaiju_diir_compile",
    "description": (
        "Compile a DIIR (Design Intent IR) envelope into executable geometry commands. "
        "Provide the DIIR class name (e.g. 'bracket', 'gear', 'hollow_sphere_with_lattice'), "
        "a label, and the numeric parameters."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "diir_class": {"type": "string", "description": "DIIR class name"},
            "label": {"type": "string", "description": "Human-readable label"},
            "params": {"type": "object", "description": "Numeric parameters (mm/deg)"},
            "geometry_type": {
                "type": "string",
                "enum": ["auto", "parametric", "voxel", "hybrid"],
                "default": "auto",
            },
        },
        "required": ["diir_class", "label", "params"],
    },
}

KAIJU_DIIR_CATALOGUE_SCHEMA = {
    "name": "kaiju_diir_catalogue",
    "description": "Return the full catalogue of available DIIR design templates and their parameters.",
    "parameters": {"type": "object", "properties": {}},
}

KAIJU_KNOWLEDGE_GRAPH_SCHEMA = {
    "name": "kaiju_knowledge_graph",
    "description": (
        "Query the mechanical component knowledge graph. "
        "Pass a component name (e.g. 'gearbox') to expand its dependencies, "
        "or call with no arguments for the full graph."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "component": {"type": "string", "description": "Component to expand", "default": ""},
        },
    },
}

KAIJU_GEOMETRY_SEND_SCHEMA = {
    "name": "kaiju_geometry_send",
    "description": (
        "Send a geometry command to the Kaiju C#/C++ geometry server. "
        "The command is a JSON object with 'type' and 'params' fields."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "command": {"type": "object", "description": "Geometry command JSON"},
            "geometry_port": {"type": "integer", "default": 5050},
        },
        "required": ["command"],
    },
}


# ── Register ────────────────────────────────────────────────────────────────

registry.register(
    name="kaiju_diir_compile",
    toolset="kaiju-cad",
    schema=KAIJU_DIIR_COMPILE_SCHEMA,
    handler=lambda args, **kw: kaiju_diir_compile(
        diir_class=args.get("diir_class", ""),
        label=args.get("label", ""),
        params=args.get("params", {}),
        geometry_type=args.get("geometry_type", "auto"),
    ),
    check_fn=_check_kaiju,
    emoji="🔧",
)

registry.register(
    name="kaiju_diir_catalogue",
    toolset="kaiju-cad",
    schema=KAIJU_DIIR_CATALOGUE_SCHEMA,
    handler=lambda args, **kw: kaiju_diir_catalogue(),
    check_fn=_check_kaiju,
    emoji="📋",
)

registry.register(
    name="kaiju_knowledge_graph",
    toolset="kaiju-cad",
    schema=KAIJU_KNOWLEDGE_GRAPH_SCHEMA,
    handler=lambda args, **kw: kaiju_knowledge_graph(
        component=args.get("component", ""),
    ),
    check_fn=_check_kaiju,
    emoji="🧠",
)

registry.register(
    name="kaiju_geometry_send",
    toolset="kaiju-cad",
    schema=KAIJU_GEOMETRY_SEND_SCHEMA,
    handler=lambda args, **kw: kaiju_geometry_send(
        command=args.get("command", {}),
        geometry_port=args.get("geometry_port", 5050),
    ),
    check_fn=_check_kaiju,
    emoji="⚡",
)
```

---

### STEP 3: Register `kaiju-cad` Toolset in `toolsets.py`

**File**: `kaiju/eros/toolsets.py`

**Action**: Add the `kaiju-cad` toolset to the `TOOLSETS` dict (right after the `browser-harness` entry around line 139):

```python
    "kaiju-cad": {
        "description": "Kaiju CAD engineering tools - DIIR compiler, knowledge graph, geometry server bridge",
        "tools": ["kaiju_diir_compile", "kaiju_diir_catalogue", "kaiju_knowledge_graph", "kaiju_geometry_send"],
        "includes": []
    },
```

**Also**: Add the `kaiju-cad` tools to the `_EROS_CORE_TOOLS` list (around line 31-68). Append these 4 lines before the closing `]`:

```python
    # Kaiju CAD engineering
    "kaiju_diir_compile", "kaiju_diir_catalogue", "kaiju_knowledge_graph", "kaiju_geometry_send",
```

---

### STEP 4: Refactor `ai_orchestrator.py` — Remove Redundant AI Provider Code

The orchestrator currently has its own multi-provider system (lines 1004-1210). Eros already handles this natively with 200+ models. We need to **replace** the custom provider code with a thin bridge to Eros.

**File**: `kaiju/ai_bridge/ai_orchestrator.py`

#### 4A. Delete these sections (they are now redundant):

| Lines | What | Why Delete |
|---|---|---|
| 1-41 | `.env` loader, API key loading | Eros handles this via `python-dotenv` |
| 43-47 | `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, etc. | Eros has its own key management |
| 52-56 | `ai_backend`, `ai_client`, `ai_model` globals | Eros manages model routing |
| 1004-1151 | `init_ai()` — entire 150-line function | Eros has multi-LLM adapters in `agent/` |
| 1154-1220 | `_call_ai()` — provider-specific call routing | Eros handles this |

#### 4B. Replace with Eros bridge

Replace the deleted `init_ai()` and `_call_ai()` with this:

```python
import sys
from pathlib import Path

# Make eros importable
_EROS_DIR = Path(__file__).resolve().parent.parent / "eros"
if str(_EROS_DIR) not in sys.path:
    sys.path.insert(0, str(_EROS_DIR))

# ── Eros AI Bridge ────────────────────────────────────────────────────────
_eros_initialized = False

def init_ai():
    """Initialize the Eros agent's LLM backend."""
    global _eros_initialized
    try:
        # Import eros model infrastructure
        from agent.auxiliary_client import get_auxiliary_client
        _eros_initialized = True
        print("✓  Eros AI engine initialized (multi-LLM via eros-agent)")
    except ImportError as e:
        print(f"  WARNING: Eros import failed: {e}")
        print("  Falling back to keyword-only mode.")
    except Exception as e:
        print(f"  WARNING: Eros init error: {e}")


async def _call_ai(system: str, user: str, max_tokens: int = 512) -> str:
    """Call the AI through Eros agent's unified LLM interface."""
    if not _eros_initialized:
        raise RuntimeError("Eros AI not initialized — no LLM available")

    from agent.auxiliary_client import get_auxiliary_client
    client = get_auxiliary_client()

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]

    response = await client.chat(
        messages=messages,
        max_tokens=max_tokens,
        temperature=0.1,
    )
    return response.strip()
```

> [!IMPORTANT]
> The exact import path for Eros's LLM client may need adjustment. Check `kaiju/eros/agent/auxiliary_client.py` for the actual function signature. The function `get_auxiliary_client()` returns an async-capable chat client. If the API is different, adapt the `_call_ai` bridge accordingly. The key point: **one function, no provider switching, Eros handles everything**.

#### 4C. Keep everything else in `ai_orchestrator.py` UNCHANGED

These must stay exactly as they are — they are Kaiju-specific CAD logic:

- `SYSTEM_PROMPT` / `DIIR_ONLY_SYSTEM_PROMPT` / prompt building (lines 331-393)
- `DIIR_EDIT_PROMPT` (lines 397-429)
- `SCENE_COMPOSE_PROMPT` (lines 432-488)
- `PART_SEARCH_PROMPT` (line 598+)
- `DESIGN_CRITIC_PROMPT` (lines 766-817)
- `AUTO_EXPLORE_PROMPT` (lines 891-923)
- `CONSTRAINT_PROMPT` (lines 992-1001)
- All `translate_*` functions (scene compose, design critique, auto-explore, etc.)
- All `_*_fallback` functions
- `run_command`, `run_command_sequence`, `handle_client`, `main()`
- The WebSocket server at the bottom

#### 4D. Update the imports at the top of `ai_orchestrator.py`

The current imports (line 9-16):
```python
import asyncio, json, os, re, warnings
from typing import Any, List, Dict, Union, Optional, cast
import websockets
from websockets.exceptions import ConnectionClosed
from diir import compile_diir, compile_diir_ex, parse_diir, diir_prompt_catalogue
from knowledge_graph import knowledge_graph_prompt_block
from hybrid_cad_prompt import build_hybrid_diir_prompt
from procedural_design_prompt import build_procedural_design_prompt
```

Keep all of these. Just **add** the Eros path setup right after them (the code from 4B above).

---

### STEP 5: Delete Redundant Files

**Delete these files** — they served the standalone ai_bridge and are now redundant:

| File | Reason |
|---|---|
| `kaiju/ai_bridge/requirements.txt` | Eros's `pyproject.toml` manages all deps |
| `kaiju/ai_bridge/patch_orchestrator.py` | One-time migration script, already applied |

```powershell
Remove-Item "kaiju\ai_bridge\requirements.txt"
Remove-Item "kaiju\ai_bridge\patch_orchestrator.py"
```

---

### STEP 6: Add Kaiju DIIR System Prompt to Eros Agent Prompt

**File**: `kaiju/eros/agent/prompt_builder.py`

The Eros agent's `prompt_builder.py` builds the system prompt sent to the LLM. We need to inject the Kaiju DIIR prompt so the Eros agent knows about CAD capabilities.

**Action**: Find the function that builds the system prompt (likely `build_system_prompt()` or similar). At the end of the prompt construction, append:

```python
# ── Kaiju CAD context ──────────────────────────────────────────────
try:
    import sys
    from pathlib import Path
    _ai_bridge = str(Path(__file__).resolve().parent.parent.parent / "ai_bridge")
    if _ai_bridge not in sys.path:
        sys.path.insert(0, _ai_bridge)
    from diir import diir_prompt_catalogue
    from knowledge_graph import knowledge_graph_prompt_block
    from hybrid_cad_prompt import HYBRID_CAD_MISSION_PROMPT
    kaiju_context = (
        "\n\n## KAIJU CAD CAPABILITIES\n"
        "You have access to the Kaiju CAD engine via the kaiju_* tools.\n"
        "Use kaiju_diir_compile to generate geometry from design intent.\n"
        "Use kaiju_knowledge_graph to understand component relationships.\n\n"
        + "AVAILABLE DIIR CLASSES:\n" + diir_prompt_catalogue() + "\n\n"
        + knowledge_graph_prompt_block() + "\n"
        + HYBRID_CAD_MISSION_PROMPT
    )
    system_prompt += kaiju_context
except ImportError:
    pass  # Kaiju ai_bridge not available — skip CAD context
```

> [!WARNING]
> Read `prompt_builder.py` first to find the exact insertion point. The variable holding the prompt may be named differently. Do NOT break Eros's existing prompt flow — append at the end.

---

### STEP 7: Update `.env` Configuration

**File**: `kaiju/.env` (already exists)

Eros reads its config from `.env`. Ensure the existing `.env` in `kaiju/` is either:
- Symlinked to `kaiju/eros/.env`, OR
- Copied there

The `.env` must contain at minimum one LLM API key:
```
ANTHROPIC_API_KEY=sk-ant-...
# or
GROQ_API_KEY=gsk_...
# or
GEMINI_API_KEY=AIza...
# or
OPENAI_API_KEY=sk-...
```

```powershell
Copy-Item "kaiju\.env" "kaiju\eros\.env"
```

---

## Files Changed Summary

| Action | File | What |
|---|---|---|
| **MOVE** | `eros-agent/` → `kaiju/eros/` | Entire Eros tree moves inside Kaiju |
| **CREATE** | `kaiju/eros/tools/kaiju_cad_tool.py` | Bridge: DIIR + KG + geometry server as Eros tools |
| **MODIFY** | `kaiju/eros/toolsets.py` | Add `kaiju-cad` toolset + add tools to `_EROS_CORE_TOOLS` |
| **MODIFY** | `kaiju/ai_bridge/ai_orchestrator.py` | Strip provider code, bridge to Eros LLM |
| **MODIFY** | `kaiju/eros/agent/prompt_builder.py` | Inject Kaiju DIIR/KG context into Eros system prompt |
| **DELETE** | `kaiju/ai_bridge/requirements.txt` | Redundant — Eros pyproject.toml |
| **DELETE** | `kaiju/ai_bridge/patch_orchestrator.py` | One-time script, already applied |
| **COPY** | `kaiju/.env` → `kaiju/eros/.env` | Eros needs API keys |

---

## What NOT to Touch

These files must remain UNCHANGED — they are Kaiju-specific CAD logic:

- `kaiju/ai_bridge/diir.py` (116KB DIIR compiler — the core of Kaiju)
- `kaiju/ai_bridge/knowledge_graph.py` (component relationship graph)
- `kaiju/ai_bridge/hybrid_cad_prompt.py` (hybrid CAD mission + rules)
- `kaiju/ai_bridge/procedural_design_prompt.py` (procedural design guide)
- `kaiju/ai_bridge/eng_shape_prompt.py` (100+ engineering shape catalogue)
- `kaiju/ai_bridge/ai_system_prompt_extension.py` (cad.feature.* tool catalogue)
- `kaiju/Voxel/` (entire C# voxel engine)
- `kaiju/GeoShape/` (entire C# shape kernel)
- `kaiju/native/` (OpenCASCADE bindings)
- `kaiju/Kaiju.csproj` (C# project file)

---

## Verification Checklist

After completing all steps, verify:

1. **`kaiju/eros/` exists** with all files from the former `eros-agent/`
2. **`eros-agent/` is deleted** from the Kaiju root
3. **`kaiju/eros/tools/kaiju_cad_tool.py`** exists and imports correctly:
   ```powershell
   cd kaiju\eros
   python -c "from tools.kaiju_cad_tool import _check_kaiju; print(_check_kaiju())"
   # Should print: True
   ```
4. **`kaiju/ai_bridge/ai_orchestrator.py`** no longer contains `init_ai()` with the 4-provider fallback chain
5. **`kaiju/ai_bridge/ai_orchestrator.py`** still contains all `translate_*` functions, all `*_PROMPT` constants, and the WebSocket `main()` function
6. **`kaiju/ai_bridge/requirements.txt`** is deleted
7. **`kaiju/ai_bridge/patch_orchestrator.py`** is deleted
8. **`kaiju/eros/toolsets.py`** contains both `kaiju-cad` in `TOOLSETS` and the tools in `_EROS_CORE_TOOLS`
9. **`kaiju/eros/.env`** exists with at least one API key

---

## Architecture After Integration

```
User types "design a bracket with 4 bolt holes"
  → Kaiju WebSocket frontend → ai_orchestrator.py
    → _call_ai() → Eros LLM (Anthropic/Gemini/Groq/OpenAI/200+ models)
      → Returns DIIR envelope
        → compile_diir_ex() → geometry commands
          → WebSocket → C#/C++ geometry engine → 3D viewport

User types "search for NEMA 17 mount on GrabCAD"
  → Eros agent recognizes harness_search_cad tool
    → browser_harness daemon → CDP → Chrome → GrabCAD
      → Returns screenshot + page info
```

The AI orchestrator's WebSocket server stays as the Kaiju GUI ↔ AI bridge.
Eros provides the LLM backbone, tools, memory, skills, and browser automation.
The DIIR compiler, knowledge graph, and prompts stay in `ai_bridge/` as Kaiju-specific modules.
