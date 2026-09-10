from __future__ import annotations

import argparse
import base64
import html
import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


THIS_DIR = Path(__file__).resolve().parent
KAIJU_ROOT = THIS_DIR.parents[1]
REPO_ROOT = KAIJU_ROOT.parent
OUTPUT_DIR = THIS_DIR

DOC_TITLE = "KAIJU - LARGE COMPUTATIONAL ENGINEERING MODEL (LCEM)"
DOC_SUBTITLE = "Official Technical Reference & Vision Document"
DOC_VERSION = "Version 3.0 - 2026"

SOURCE_EXTENSIONS = {
    ".cs",
    ".py",
    ".js",
    ".css",
    ".html",
    ".proto",
    ".md",
    ".json",
    ".ps1",
}

EXCLUDED_PARTS = {
    ".git",
    ".venv",
    "__pycache__",
    "bin",
    "obj",
    "node_modules",
    "dist",
    "logs",
    "outputs",
    "simulation_work",
    "import_cache",
    "scan_cache",
    "_delete_bin",
    "vendor",
    "test-results",
    "playwright-report",
    "reports",
    "artifacts",
}

GENERATED_REFERENCE_NAMES = {
    "kaiju_master_reference.md",
    "kaiju_master_reference.html",
    "kaiju_master_reference_manifest.json",
    "source_inventory.json",
}

MODULE_DESCRIPTIONS = {
    "core": "C# geometry engine, specification objects, rule engine, PicoGK kernel wrappers, and advanced solvers.",
    "ai_bridge": "Python AI orchestration layer for Caspian, DIIR routing, deterministic design loops, memory, and subsystem control.",
    "caspian": "Caspian AI runtime package and engineering-agent integration surface.",
    "simulation": "FEA, CFD, CHT, topology, modal, transient, acoustic, EM, and kinematics solver bridges.",
    "gui": "Vite, Three.js, VTK.js, panels, services, routing, and visualization UI.",
    "cem_library": "Computational Engineering Model templates for propulsion, motors, heat exchangers, lattices, and structures.",
    "reference_libraries": "Imported technical reference projects and reusable CEM source libraries.",
    "manufacturing": "Toolpath, export, manufacturability, and process-estimation helpers.",
    "proto": "gRPC geometry protocol definitions shared by C# and Python clients.",
    "plugins": "Kaiju extension plugins and optional feature modules.",
    "tests": "Phase validation, unit, integration, E2E, and Playwright smoke-test assets.",
    "docs": "Architecture, API, solver, GUI, and generated master documentation.",
}


@dataclass
class SourceFile:
    path: str
    module: str
    suffix: str
    bytes: int
    lines: int
    symbols: list[str]
    dependencies: list[str]
    description: str


def _is_excluded(path: Path) -> bool:
    return any(part in EXCLUDED_PARTS for part in path.parts)


def _safe_read(path: Path, limit: int = 160_000) -> str:
    try:
        data = path.read_bytes()
    except OSError:
        return ""
    if b"\x00" in data[:4096]:
        return ""
    text = data[:limit].decode("utf-8", errors="replace")
    return text


def _line_count(text: str) -> int:
    if not text:
        return 0
    return text.count("\n") + 1


def _extract_symbols(path: Path, text: str) -> list[str]:
    patterns: list[str]
    if path.suffix == ".py":
        patterns = [r"^\s*(?:async\s+)?def\s+([A-Za-z_][\w]*)", r"^\s*class\s+([A-Za-z_][\w]*)"]
    elif path.suffix == ".js":
        patterns = [r"^\s*export\s+function\s+([A-Za-z_][\w]*)", r"^\s*function\s+([A-Za-z_][\w]*)", r"^\s*export\s+class\s+([A-Za-z_][\w]*)", r"^\s*class\s+([A-Za-z_][\w]*)"]
    elif path.suffix == ".cs":
        patterns = [r"\b(?:class|record|interface|enum|struct)\s+([A-Za-z_][\w]*)"]
    elif path.suffix == ".proto":
        patterns = [r"^\s*(?:service|message|enum|rpc)\s+([A-Za-z_][\w]*)"]
    else:
        patterns = [r"^#\s+(.+)$"]
    symbols: list[str] = []
    for pattern in patterns:
        for match in re.finditer(pattern, text, re.MULTILINE):
            value = str(match.group(1)).strip()
            if value and value not in symbols:
                symbols.append(value)
            if len(symbols) >= 10:
                return symbols
    return symbols


def _extract_dependencies(path: Path, text: str) -> list[str]:
    deps: list[str] = []
    patterns = [
        r"^\s*from\s+([A-Za-z_][\w.]*)\s+import",
        r"^\s*import\s+([A-Za-z_][\w.]*)",
        r"^\s*import\s+.*?from\s+[\"']([^\"']+)[\"']",
        r"^\s*using\s+([A-Za-z_][\w.]*)\s*;",
        r"<PackageReference\s+Include=\"([^\"]+)\"",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, text, re.MULTILINE):
            dep = str(match.group(1)).strip()
            if dep and dep not in deps:
                deps.append(dep)
            if len(deps) >= 8:
                return deps
    return deps


def _describe_file(relative_path: str, module: str, symbols: list[str]) -> str:
    name = Path(relative_path).name.lower()
    joined = relative_path.lower()
    if "orchestrator" in name:
        return "Master AI/WebSocket orchestrator that normalizes user intent and dispatches Caspian, geometry, and simulation actions."
    if "diir" in name:
        return "Design Intent Interpretation and Routing component that converts natural language into executable command plans."
    if "geometryserver" in name:
        return "C# gRPC and mesh-streaming host for PicoGK-backed geometry operations."
    if "commanddispatcher" in name:
        return "Geometry command router that maps normalized commands to engine operations and output payloads."
    if "geometrystore" in name:
        return "Shape registry, mesh metadata, and geometric state management layer."
    if "ruleengine" in joined:
        return "Engineering rule validation and constraint-checking module for deterministic design decisions."
    if "specificationobjects" in joined:
        return "Typed engineering specification object used to formalize deterministic geometry and simulation requirements."
    if "simulation" in module or "bridge" in name or "solver" in name:
        return "Solver bridge or simulation helper used to prepare inputs, launch analyses, parse results, or create visualization payloads."
    if "panel" in name or module == "gui":
        return "Frontend GUI module for panels, controls, routing, services, viewport visualization, or user workflow surfaces."
    if "test_" in name or module == "tests":
        return "Automated validation file used by the reconstruction test matrix."
    if "lattice" in name:
        return "Lattice, TPMS, or implicit-structure generation support."
    if "material" in name:
        return "Material database, material selection, or material intelligence support."
    if "assembly" in name:
        return "Assembly, bill-of-materials, component loading, or joint-management support."
    if symbols:
        return f"Source module exposing {', '.join(symbols[:3])}."
    return MODULE_DESCRIPTIONS.get(module, "Project source file included in the master technical reference.")


def scan_source_files() -> list[SourceFile]:
    files: list[SourceFile] = []
    for path in sorted(KAIJU_ROOT.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(KAIJU_ROOT)
        if len(relative.parts) >= 3 and relative.parts[0] == "docs" and relative.parts[1] == "master_reference" and relative.name in GENERATED_REFERENCE_NAMES:
            continue
        if _is_excluded(relative):
            continue
        if path.suffix.lower() not in SOURCE_EXTENSIONS:
            continue
        text = _safe_read(path)
        module = relative.parts[0] if relative.parts else "."
        symbols = _extract_symbols(path, text)
        deps = _extract_dependencies(path, text)
        files.append(
            SourceFile(
                path=relative.as_posix(),
                module=module,
                suffix=path.suffix.lower(),
                bytes=path.stat().st_size,
                lines=_line_count(text),
                symbols=symbols,
                dependencies=deps,
                description=_describe_file(relative.as_posix(), module, symbols),
            )
        )
    return files


def read_existing_docs() -> dict[str, str]:
    docs: dict[str, str] = {}
    for name in ("architecture.md", "api_reference.md", "gui_panels.md", "solver_reference.md", "vision.txt"):
        path = KAIJU_ROOT / "docs" / name
        if path.exists():
            docs[name] = _safe_read(path, 90_000)
    return docs


def extract_rpc_names(proto_text: str) -> list[str]:
    return re.findall(r"^\s*rpc\s+([A-Za-z_][\w]*)", proto_text, flags=re.MULTILINE)


def extract_command_names(texts: Iterable[str]) -> list[str]:
    prefixes = (
        "shape.",
        "bool.",
        "mesh.",
        "ai.",
        "lattice.",
        "geo.",
        "cad.",
        "solve_",
        "schedule_",
        "assembly_",
        "context_graph_",
        "smart_tool_",
        "reference_cem",
        "cem_",
        "materials_",
        "task_",
        "overnight_",
    )
    commands: set[str] = set()
    for text in texts:
        for match in re.finditer(r"[\"']([A-Za-z_][A-Za-z0-9_.-]+)[\"']", text):
            value = match.group(1)
            if value.startswith(prefixes):
                commands.add(value)
    return sorted(commands)


def group_by_module(files: list[SourceFile]) -> dict[str, list[SourceFile]]:
    grouped: dict[str, list[SourceFile]] = {}
    for file in files:
        grouped.setdefault(file.module, []).append(file)
    return dict(sorted(grouped.items()))


def build_tree(files: list[SourceFile], max_lines: int = 850) -> str:
    root: dict[str, dict] = {}
    for file in files:
        node = root
        for part in file.path.split("/"):
            node = node.setdefault(part, {})

    lines: list[str] = ["kaiju/"]

    def walk(node: dict[str, dict], prefix: str = "", depth: int = 0) -> None:
        if len(lines) >= max_lines:
            return
        items = sorted(node.items(), key=lambda item: (bool(item[1]), item[0].lower()))
        for index, (name, child) in enumerate(items):
            connector = "`-- " if index == len(items) - 1 else "|-- "
            lines.append(prefix + connector + name)
            if child and depth < 7:
                extension = "    " if index == len(items) - 1 else "|   "
                walk(child, prefix + extension, depth + 1)

    walk(root)
    if len(lines) >= max_lines:
        lines.append("... tree truncated in the rendered overview; full inventory cards follow.")
    return "\n".join(lines)


def _size_label(byte_count: int) -> str:
    if byte_count >= 1024 * 1024:
        return f"{byte_count / 1024 / 1024:.1f} MB"
    if byte_count >= 1024:
        return f"{byte_count / 1024:.1f} KB"
    return f"{byte_count} B"


def _logo_data_uri() -> str:
    logo = KAIJU_ROOT / "assets" / "Kaiju-logo.png"
    if not logo.exists():
        return ""
    encoded = base64.b64encode(logo.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _paragraphs(text: str) -> str:
    out: list[str] = []
    buffer: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            if buffer:
                out.append(f"<p>{html.escape(' '.join(buffer))}</p>")
                buffer = []
            continue
        if line.startswith("#"):
            if buffer:
                out.append(f"<p>{html.escape(' '.join(buffer))}</p>")
                buffer = []
            level = min(4, max(2, len(line) - len(line.lstrip("#")) + 1))
            out.append(f"<h{level}>{html.escape(line.lstrip('# ').strip())}</h{level}>")
        elif line.startswith("- "):
            if buffer:
                out.append(f"<p>{html.escape(' '.join(buffer))}</p>")
                buffer = []
            out.append(f"<p class=\"doc-bullet\">{html.escape(line[2:])}</p>")
        else:
            buffer.append(line)
    if buffer:
        out.append(f"<p>{html.escape(' '.join(buffer))}</p>")
    return "\n".join(out)


def architecture_svg() -> str:
    return """
<svg class="diagram" viewBox="0 0 1100 560" role="img" aria-label="Kaiju architecture diagram">
  <defs>
    <linearGradient id="g1" x1="0" x2="1"><stop offset="0" stop-color="#0f5bff"/><stop offset="1" stop-color="#18d6ff"/></linearGradient>
    <filter id="glow"><feGaussianBlur stdDeviation="3.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  </defs>
  <rect x="20" y="30" width="1060" height="500" rx="26" fill="#071324" stroke="#24578d"/>
  <rect x="70" y="90" width="260" height="130" rx="20" fill="#0b1f38" stroke="#2a79ff"/>
  <text x="100" y="135" class="svg-title">GUI Layer</text>
  <text x="100" y="166" class="svg-copy">Vite + Three.js + VTK.js</text>
  <text x="100" y="193" class="svg-copy">Panels, viewport, node graph</text>
  <rect x="420" y="90" width="260" height="130" rx="20" fill="#0b1f38" stroke="#2a79ff"/>
  <text x="450" y="135" class="svg-title">AI Brain</text>
  <text x="450" y="166" class="svg-copy">Caspian + DIIR + memory</text>
  <text x="450" y="193" class="svg-copy">Deterministic design loop</text>
  <rect x="770" y="90" width="260" height="130" rx="20" fill="#0b1f38" stroke="#2a79ff"/>
  <text x="800" y="135" class="svg-title">Geometry Engine</text>
  <text x="800" y="166" class="svg-copy">.NET 8 + PicoGK</text>
  <text x="800" y="193" class="svg-copy">gRPC + mesh preview</text>
  <rect x="220" y="330" width="260" height="120" rx="20" fill="#081827" stroke="#19d192"/>
  <text x="250" y="374" class="svg-title">Simulation</text>
  <text x="250" y="405" class="svg-copy">CalculiX, SU2, Gmsh</text>
  <rect x="620" y="330" width="260" height="120" rx="20" fill="#081827" stroke="#19d192"/>
  <text x="650" y="374" class="svg-title">CEM Libraries</text>
  <text x="650" y="405" class="svg-copy">Nozzles, motors, lattices</text>
  <path d="M330 155 L420 155" stroke="url(#g1)" stroke-width="5" marker-end="url(#arrow)" filter="url(#glow)"/>
  <path d="M680 155 L770 155" stroke="url(#g1)" stroke-width="5" filter="url(#glow)"/>
  <path d="M550 220 C520 290 430 300 360 330" stroke="#18d6ff" stroke-width="4" fill="none"/>
  <path d="M900 220 C880 290 810 300 760 330" stroke="#18d6ff" stroke-width="4" fill="none"/>
</svg>
"""


def dataflow_svg() -> str:
    return """
<svg class="diagram" viewBox="0 0 1100 390" role="img" aria-label="Kaiju data flow diagram">
  <rect x="25" y="25" width="1050" height="340" rx="24" fill="#061222" stroke="#244c7a"/>
  <g class="flow-card"><rect x="70" y="110" width="180" height="100" rx="18"/><text x="100" y="152">Prompt</text><text x="100" y="182">User intent</text></g>
  <g class="flow-card"><rect x="310" y="110" width="180" height="100" rx="18"/><text x="340" y="152">DIIR</text><text x="340" y="182">Spec plan</text></g>
  <g class="flow-card"><rect x="550" y="110" width="180" height="100" rx="18"/><text x="580" y="152">Geometry</text><text x="580" y="182">Mesh/fields</text></g>
  <g class="flow-card"><rect x="790" y="110" width="180" height="100" rx="18"/><text x="820" y="152">Validation</text><text x="820" y="182">FEA/CFD/rules</text></g>
  <path d="M250 160 L310 160 M490 160 L550 160 M730 160 L790 160" stroke="#2a79ff" stroke-width="5"/>
  <path d="M880 220 C770 315 430 315 210 220" stroke="#19d192" stroke-width="4" fill="none"/>
  <text x="424" y="308" class="svg-copy">feedback loop: revise - rebuild - simulate - verify</text>
</svg>
"""


def simulation_svg() -> str:
    return """
<svg class="diagram" viewBox="0 0 1100 430" role="img" aria-label="Simulation visualization pipeline">
  <rect x="25" y="25" width="1050" height="380" rx="24" fill="#061222" stroke="#244c7a"/>
  <text x="62" y="78" class="svg-title">Simulation visualization pipeline</text>
  <rect x="70" y="125" width="210" height="180" rx="18" fill="#07192d" stroke="#2a79ff"/>
  <text x="95" y="168" class="svg-title">Solver Field</text>
  <text x="95" y="201" class="svg-copy">stress, displacement, pressure</text>
  <rect x="330" y="125" width="210" height="180" rx="18" fill="#07192d" stroke="#2a79ff"/>
  <text x="355" y="168" class="svg-title">Parser</text>
  <text x="355" y="201" class="svg-copy">normalize scalar/vector data</text>
  <rect x="590" y="125" width="210" height="180" rx="18" fill="#07192d" stroke="#2a79ff"/>
  <text x="615" y="168" class="svg-title">Overlay</text>
  <text x="615" y="201" class="svg-copy">heatmaps + streamlines</text>
  <rect x="850" y="125" width="180" height="180" rx="18" fill="#07192d" stroke="#19d192"/>
  <text x="875" y="168" class="svg-title">Decision</text>
  <text x="875" y="201" class="svg-copy">rules and redesign</text>
  <path d="M280 215 L330 215 M540 215 L590 215 M800 215 L850 215" stroke="#19d192" stroke-width="5"/>
</svg>
"""


def make_html(files: list[SourceFile], docs: dict[str, str], manifest: dict[str, object]) -> str:
    grouped = group_by_module(files)
    proto_text = _safe_read(KAIJU_ROOT / "proto" / "kaiju.proto")
    all_texts = list(docs.values()) + [_safe_read(KAIJU_ROOT / "ai_bridge" / "ai_orchestrator.py", 240_000), _safe_read(KAIJU_ROOT / "core" / "engine" / "CommandDispatcher.cs", 180_000)]
    rpcs = extract_rpc_names(proto_text)
    commands = extract_command_names(all_texts)
    logo = _logo_data_uri()
    generated_at = str(manifest["generated_at"])

    module_cards = []
    for module, module_files in grouped.items():
        total_lines = sum(file.lines for file in module_files)
        module_cards.append(
            f"""
            <article class="metric-card">
              <h3>{html.escape(module)}</h3>
              <p>{html.escape(MODULE_DESCRIPTIONS.get(module, "Kaiju project module."))}</p>
              <strong>{len(module_files)} files</strong><span>{total_lines:,} lines scanned</span>
            </article>
            """
        )

    file_cards = []
    for index, file in enumerate(files, start=1):
        symbols = ", ".join(file.symbols[:7]) or "documented by file role"
        deps = ", ".join(file.dependencies[:6]) or "self-contained or runtime-resolved"
        file_cards.append(
            f"""
            <article class="inventory-card">
              <div class="inventory-index">{index:03d}</div>
              <h3>{html.escape(file.path)}</h3>
              <p>{html.escape(file.description)}</p>
              <dl>
                <dt>Module</dt><dd>{html.escape(file.module)}</dd>
                <dt>Size</dt><dd>{_size_label(file.bytes)} / {file.lines:,} lines</dd>
                <dt>Symbols</dt><dd>{html.escape(symbols)}</dd>
                <dt>Dependencies</dt><dd>{html.escape(deps)}</dd>
              </dl>
            </article>
            """
        )

    command_rows = "\n".join(
        f"<tr><td>{idx:03d}</td><td><code>{html.escape(command)}</code></td><td>{html.escape(_command_family(command))}</td></tr>"
        for idx, command in enumerate(commands, start=1)
    )
    rpc_rows = "\n".join(
        f"<tr><td>{idx:02d}</td><td><code>{html.escape(name)}</code></td><td>{html.escape(_rpc_description(name))}</td></tr>"
        for idx, name in enumerate(rpcs, start=1)
    )
    test_rows = "\n".join(
        f"<tr><td>{html.escape(file.path)}</td><td>{html.escape(file.description)}</td></tr>"
        for file in files
        if file.module == "tests" or file.path.startswith("gui/tests")
    )

    css = """
    @page { size: A4; margin: 12mm 11mm; }
    * { box-sizing: border-box; }
    body { margin: 0; background: #06101e; color: #dceeff; font-family: Verdana, Geneva, sans-serif; font-size: 12px; line-height: 1.55; }
    .page { min-height: 270mm; break-after: page; padding: 28px 34px; position: relative; background:
      radial-gradient(circle at 10% 10%, rgba(42,121,255,.16), transparent 32%),
      linear-gradient(135deg, #071322 0%, #07111e 48%, #040a12 100%); }
    .page::after { content: "KAIJU LCEM"; position: absolute; right: 28px; bottom: 18px; color: rgba(133,184,255,.28); font-size: 10px; letter-spacing: 3px; }
    .cover { display: flex; flex-direction: column; justify-content: center; align-items: center; text-align: center; gap: 24px; }
    .cover-logo { max-width: 330px; max-height: 190px; object-fit: contain; filter: drop-shadow(0 0 26px rgba(58,133,255,.45)); }
    .cover h1 { margin: 0; max-width: 760px; font-size: 38px; line-height: 1.05; letter-spacing: 3px; color: #ffffff; }
    .cover h2 { margin: 0; color: #82c1ff; font-size: 18px; letter-spacing: 4px; text-transform: uppercase; }
    .cover .version { color: #19d192; letter-spacing: 3px; font-size: 14px; }
    .hero-line { width: 74%; height: 2px; background: linear-gradient(90deg, transparent, #2a79ff, #19d192, transparent); box-shadow: 0 0 18px #2a79ff; }
    h1, h2, h3 { color: #f5fbff; line-height: 1.18; }
    h1 { font-size: 25px; letter-spacing: 2px; text-transform: uppercase; margin: 0 0 18px; }
    h2 { font-size: 18px; margin: 22px 0 10px; color: #7fbaff; }
    h3 { font-size: 13px; margin: 12px 0 6px; }
    p { color: #c7ddf7; margin: 6px 0 10px; }
    code, pre { font-family: Consolas, "Courier New", monospace; }
    pre { white-space: pre-wrap; background: #030a13; border: 1px solid #1d4168; border-radius: 14px; padding: 16px; color: #a9d1ff; font-size: 9px; }
    table { width: 100%; border-collapse: collapse; margin: 12px 0 18px; background: rgba(3,10,19,.7); border: 1px solid #1d4168; }
    th, td { border-bottom: 1px solid rgba(87,145,209,.22); padding: 7px 8px; vertical-align: top; }
    th { color: #80bdff; text-align: left; text-transform: uppercase; letter-spacing: 1px; font-size: 10px; }
    td { color: #dceeff; }
    .toc { columns: 2; column-gap: 42px; }
    .toc a { display: block; color: #dceeff; text-decoration: none; padding: 5px 0; border-bottom: 1px solid rgba(95,150,214,.16); }
    .grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin: 16px 0; }
    .grid.three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .metric-card, .note-card { break-inside: avoid; background: rgba(8,27,48,.86); border: 1px solid #255d95; border-radius: 18px; padding: 16px; box-shadow: 0 0 18px rgba(42,121,255,.12); }
    .metric-card strong { display: block; margin-top: 12px; color: #19d192; font-size: 20px; }
    .metric-card span { color: #82c1ff; font-size: 10px; text-transform: uppercase; letter-spacing: 1px; }
    .diagram { width: 100%; margin: 14px 0 20px; border-radius: 20px; background: #06101e; }
    .svg-title { fill: #fff; font: bold 26px Verdana, sans-serif; }
    .svg-copy { fill: #a9d1ff; font: 18px Verdana, sans-serif; }
    .flow-card rect { fill: #081b30; stroke: #2a79ff; }
    .flow-card text:first-of-type { fill: #fff; font: bold 22px Verdana, sans-serif; }
    .flow-card text:last-of-type { fill: #a9d1ff; font: 16px Verdana, sans-serif; }
    .inventory-section { break-before: page; }
    .inventory-card { break-inside: avoid; min-height: 205px; margin: 0 0 14px; padding: 16px 18px 14px 72px; border-radius: 16px; border: 1px solid #214c79; background: linear-gradient(135deg, rgba(8,25,44,.95), rgba(4,12,22,.95)); position: relative; }
    .inventory-card h3 { margin-top: 0; color: #87c3ff; word-break: break-word; }
    .inventory-index { position: absolute; left: 18px; top: 18px; color: #19d192; font-weight: 700; font-size: 16px; }
    dl { display: grid; grid-template-columns: 96px 1fr; gap: 4px 10px; margin: 10px 0 0; }
    dt { color: #80bdff; text-transform: uppercase; font-size: 9px; letter-spacing: 1px; }
    dd { margin: 0; color: #dceeff; }
    .callout { border-left: 4px solid #19d192; background: rgba(25,209,146,.08); padding: 12px 16px; border-radius: 12px; margin: 12px 0; }
    .badge { display: inline-block; border: 1px solid #2a79ff; color: #8fc7ff; border-radius: 999px; padding: 4px 9px; margin: 3px; background: rgba(42,121,255,.12); }
    .doc-bullet::before { content: "- "; color: #19d192; }
    .muted { color: #8aa5c4; }
    """

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{html.escape(DOC_TITLE)}</title>
  <style>{css}</style>
</head>
<body>
  <section class="page cover">
    {f'<img class="cover-logo" src="{logo}" alt="Kaiju logo">' if logo else '<div class="cover-logo"></div>'}
    <div class="hero-line"></div>
    <h1>{html.escape(DOC_TITLE)}</h1>
    <h2>{html.escape(DOC_SUBTITLE)}</h2>
    <div class="version">{html.escape(DOC_VERSION)}</div>
    <p>Generated {html.escape(generated_at)} from the live Kaiju workspace.</p>
    <p>Creator: ZaneOmotoye. Creative development and branding: Mantiz.</p>
  </section>

  <section class="page">
    <h1>Table Of Contents</h1>
    <div class="toc">
      <a href="#executive">1. Executive Overview</a>
      <a href="#architecture">2. System Architecture</a>
      <a href="#folders">3. Complete Folder Structure</a>
      <a href="#modules">4. Modules Reference</a>
      <a href="#physics">5. Physics Engine</a>
      <a href="#simulation">6. Simulation Capabilities</a>
      <a href="#ai">7. AI Capabilities</a>
      <a href="#guide">8. User Guide</a>
      <a href="#roadmap">9. Future Capabilities Roadmap</a>
      <a href="#technical">10. Technical Specifications</a>
      <a href="#appendix-a">Appendix A. Full File Tree</a>
      <a href="#appendix-b">Appendix B. API Endpoint Reference</a>
      <a href="#appendix-c">Appendix C. CEM Command Reference</a>
      <a href="#appendix-d">Appendix D. Material Database Reference</a>
      <a href="#appendix-e">Appendix E. Engineering Standards Reference</a>
      <a href="#appendix-f">Appendix F. Test Matrix</a>
    </div>
    <div class="grid three">
      <article class="metric-card"><h3>Source files scanned</h3><strong>{len(files):,}</strong><span>tracked technical inventory</span></article>
      <article class="metric-card"><h3>Commands documented</h3><strong>{len(commands):,}</strong><span>AI, geometry, solver, platform</span></article>
      <article class="metric-card"><h3>gRPC methods</h3><strong>{len(rpcs):,}</strong><span>geometry protocol</span></article>
    </div>
  </section>

  <section id="executive" class="page">
    <h1>1. Executive Overview</h1>
    <h2>1.1 What Is Kaiju?</h2>
    <p>Kaiju is a Large Computational Engineering Model: an AI-fronted computational engineering workspace where natural-language intent is converted into deterministic geometry, simulation, manufacturing, and validation workflows.</p>
    <p>The platform combines a Python AI brain, a .NET geometry engine, a modern WebGL GUI, solver bridges, CEM libraries, and persistent engineering memory. Its goal is not only to make shapes, but to make design decisions that can survive physical validation.</p>
    <h2>1.2 Creator Vision</h2>
    <p>ZaneOmotoye's vision is an autonomous engineering platform: a workspace where a designer can describe an aerospace bracket, nozzle, impeller, heat exchanger, vehicle body, motor, or medical lattice, and Kaiju can plan, build, simulate, inspect, iterate, and document the result.</p>
    <h2>1.3 Mantiz Development And Branding</h2>
    <p>Mantiz provides the creative development and branding layer: the futuristic CAD identity, Caspian-facing workflow, and engineering-workspace presentation language.</p>
    <h2>1.4 Contact Information</h2>
    <p>Contact details are intentionally not hard-coded into this generated document. Use the project owner metadata, repository contact, or official release package when publishing externally.</p>
    <h2>1.5 Branding And Identity</h2>
    <p>The Kaiju infinity-knot mark represents continuous engineering iteration: design intent, geometry, simulation, feedback, and refinement looping until the part is ready for the real world.</p>
    <div class="callout">Phase 9 turns Kaiju itself into a documented engineering product: architecture, files, commands, physics, user workflows, and future roadmap are compiled into a single reference artifact.</div>
  </section>

  <section id="architecture" class="page">
    <h1>2. System Architecture</h1>
    {architecture_svg()}
    <h2>2.1 Three-Layer Stack</h2>
    <p>The stack is deliberately decoupled: Python handles intelligence and orchestration, .NET handles deterministic geometry and voxel operations, and JavaScript handles the user-facing workspace and visual feedback.</p>
    <h2>2.2 Communication Protocols</h2>
    <p>Geometry uses gRPC on port 5050. Mesh previews and generated data are exposed through HTTP/REST streams. Caspian and the GUI exchange intent, command, progress, and result messages over WebSocket and REST services.</p>
    <h2>2.3 Deterministic Design Loop</h2>
    <p>The deterministic loop formalizes intent into specification objects, checks engineering rules, builds geometry, runs simulation, writes memory, and chooses whether to iterate or accept the design.</p>
  </section>

  <section class="page">
    <h1>2.4 Data Flow Diagram</h1>
    {dataflow_svg()}
    <h2>2.5 Existing Architecture Notes</h2>
    {_paragraphs(docs.get("architecture.md", ""))}
  </section>

  <section id="folders" class="page">
    <h1>3. Complete Folder Structure</h1>
    <p>The project is organized around engine, AI, GUI, simulation, CEM, manufacturing, tests, and documentation domains. The generated tree below is derived from source files scanned during this build.</p>
    <div class="grid">
      {''.join(module_cards)}
    </div>
  </section>

  <section class="page">
    <h1>3.1 Top-Level Directory Map</h1>
    <pre>{html.escape(build_tree(files, 260))}</pre>
  </section>

  <section id="modules" class="page">
    <h1>4. Modules Reference</h1>
    <h2>4.1 C# Geometry Engine</h2>
    <p>The engine contains GeometryServer, GeometryStore, CommandDispatcher, FieldEngine, specification objects, and advanced lattice/SDF solvers. It compiles under .NET 8 and wraps PicoGK native geometry operations.</p>
    <h2>4.2 AI Bridge</h2>
    <p>The AI bridge is the Caspian-facing Python layer. It handles DIIR, routing, scheduling, design memory, smart tools, simulation dispatch, references, and self-improvement surfaces.</p>
    <h2>4.3 Caspian AI</h2>
    <p>Caspian acts as the engineering conversational brain: it receives prompts, sees context, reasons about design tradeoffs, and triggers deterministic workflows rather than free-floating geometry guesses.</p>
    <h2>4.4 Simulation</h2>
    <p>Simulation modules bridge CalculiX, SU2, Gmsh, topology optimization, modal analysis, transient response, acoustics, electromagnetics, kinematics, and result visualization.</p>
    <h2>4.5 GUI</h2>
    <p>The GUI is a futuristic CAD workspace with a Three.js viewport, AI panel, route pages, model tree, smart tools, simulation panels, export surfaces, context graph, and settings/auth pages.</p>
    <h2>4.6 Reference Libraries And CEM Library</h2>
    <p>Reference libraries and the CEM library seed Kaiju with reusable engineering design patterns: HelixHeatX, propulsion, advanced lattices, quasi-crystals, wheels, motors, metamaterials, and structural templates.</p>
  </section>

  <section id="physics" class="page">
    <h1>5. The Physics Engine</h1>
    <h2>5.1 Implicit Modeling And SDFs</h2>
    <p>Implicit modeling lets Kaiju represent shapes as fields rather than only boundary surfaces. This enables shells, offsets, smooth booleans, TPMS surfaces, lattices, and field-driven design operations.</p>
    <h2>5.2 Voxel Operations</h2>
    <p>The geometry stack supports additive, subtractive, intersecting, offset, shell, fillet, and smooth operations that return shape IDs and mesh previews to the GUI.</p>
    <h2>5.3 TPMS Surfaces</h2>
    <p>Gyroid, Schwarz-P, Diamond, Lidinoid, Neovius, IWP, and related periodic surfaces provide lightweight, high-area structures for heat transfer, filtration, energy absorption, and medical osseointegration.</p>
    <h2>5.4 Lattice Systems</h2>
    <p>Voronoi, stochastic, BCC, FCC, conformal, and advanced cell-array lattices are documented as first-class design primitives and infill strategies.</p>
    <h2>5.5 Field-Driven Design</h2>
    <p>Stress, pressure, velocity, density, or temperature fields can drive shell thickness, lattice grading, reinforcement ribs, and topology optimization decisions.</p>
  </section>

  <section id="simulation" class="page">
    <h1>6. Simulation Capabilities</h1>
    {simulation_svg()}
    {_paragraphs(docs.get("solver_reference.md", ""))}
  </section>

  <section id="ai" class="page">
    <h1>7. AI Capabilities</h1>
    <h2>7.1 Caspian AI</h2>
    <p>Caspian is the engineering agent layer. It interacts with the user naturally, but the build path remains deterministic: intent becomes a plan, the plan becomes commands, commands become geometry, and geometry is verified.</p>
    <h2>7.2 Natural Language To Physics Specification</h2>
    <p>DIIR identifies object type, requirements, constraints, units, material assumptions, simulation targets, and missing questions. This keeps AI creativity tied to engineering facts.</p>
    <h2>7.3 Memory And Knowledge Graph</h2>
    <p>Kaiju records geometry, simulation, material, and design-decision data so successful designs can inform later work.</p>
    <h2>7.4 Autonomous Design And Self-Improvement</h2>
    <p>Schedulers and exploration loops can run design variants, compare metrics, and propose improvements. The workflow is designed to evolve toward overnight autonomous engineering exploration.</p>
    <h2>7.5 Multimodal Design</h2>
    <p>Images, sketches, scans, external CAD imports, and typed prompts can all become part of the same design context.</p>
  </section>

  <section id="guide" class="page">
    <h1>8. User Guide</h1>
    <h2>8.1 Getting Started</h2>
    <p>Run <code>./start-kaiju.ps1</code> from the repository root. The launcher verifies Python, .NET, and Node, starts geometry, AI, and GUI services, and reports service URLs.</p>
    <h2>8.2 AI Chat Interface</h2>
    <p>Use the Caspian panel to discuss a design, ask for constraints, inspect materials, or press Build when the prompt should become geometry.</p>
    <h2>8.3 3D Viewport</h2>
    <p>The viewport shows mesh previews, wire/solid/xray modes, grid controls, selection state, scalar overlays, and model-tree linked objects.</p>
    <h2>8.4 Simulation Workflows</h2>
    <p>FEA, CFD, CHT, topology, modal, transient, and toolpath workflows start from selected geometry and emit visualization-ready data.</p>
    <h2>8.5 Node Graph</h2>
    <p>The node graph composes command sequences, templates, geometry steps, simulation steps, exports, and iterative workflows.</p>
    <h2>8.6 Exporting Designs</h2>
    <p>Export tools prepare STL, OpenVDB, G-code, reports, and downstream handoff artifacts.</p>
    <h2>8.7 Settings And Configuration</h2>
    <p>Settings pages manage auth providers, models, tools, voice, memory, manufacturing, terminal behavior, and platform integrations.</p>
  </section>

  <section id="roadmap" class="page">
    <h1>9. Future Capabilities Roadmap</h1>
    {_paragraphs(docs.get("vision.txt", ""))}
  </section>

  <section id="technical" class="page">
    <h1>10. Technical Specifications</h1>
    <h2>10.1 System Requirements</h2>
    <p>Windows development environment, Python 3.x, .NET SDK 8.x, Node.js, npm, PicoGK native runtime DLLs, and optional external solver installations.</p>
    <h2>10.2 Dependencies</h2>
    <p>Major dependencies include Grpc.AspNetCore, Google.Protobuf, Grpc.Tools, Three.js, Vite, Playwright, CalculiX, SU2, Gmsh, PicoGK native libraries, and CEM/reference libraries.</p>
    <h2>10.3 Ports</h2>
    <p><span class="badge">3000 GUI</span><span class="badge">5050 geometry gRPC</span><span class="badge">5051 AI WebSocket</span><span class="badge">5052 mesh preview</span><span class="badge">5053 auth/config REST</span></p>
    <h2>10.4 File Formats</h2>
    <p>Kaiju supports STL, OpenVDB, JSON specifications, generated simulation fields, G-code, KJMS-style mesh streams, and internal shape/session state.</p>
  </section>

  <section id="appendix-a" class="page">
    <h1>Appendix A. Full File Tree</h1>
    <pre>{html.escape(build_tree(files, 850))}</pre>
  </section>

  <section id="appendix-b" class="page">
    <h1>Appendix B. API Endpoint Reference</h1>
    {_paragraphs(docs.get("api_reference.md", ""))}
    <h2>gRPC Methods</h2>
    <table><thead><tr><th>#</th><th>Method</th><th>Purpose</th></tr></thead><tbody>{rpc_rows}</tbody></table>
  </section>

  <section id="appendix-c" class="page">
    <h1>Appendix C. CEM And Command Reference</h1>
    <p>The command reference is extracted from the AI bridge, geometry dispatcher, API docs, and proto definitions. It includes geometry, solver, assembly, scheduling, context graph, smart tool, reference CEM, and automation commands.</p>
    <table><thead><tr><th>#</th><th>Command</th><th>Family</th></tr></thead><tbody>{command_rows}</tbody></table>
  </section>

  <section id="appendix-d" class="page">
    <h1>Appendix D. Material Database Reference</h1>
    <p>Material intelligence is centered on density, elastic modulus, yield strength, thermal conductivity, corrosion resistance, printability, cost, and solver compatibility. Use <code>materials_list</code>, <code>materials_compare</code>, and material-aware rule checks to select candidates.</p>
    <div class="grid">
      <article class="note-card"><h3>Aerospace</h3><p>Titanium, aluminum, nickel superalloys, CFRP, and high-performance polymers.</p></article>
      <article class="note-card"><h3>Thermal</h3><p>Copper, aluminum alloys, ceramics, and high-conductivity composites for heat transfer.</p></article>
      <article class="note-card"><h3>Medical</h3><p>Biocompatible titanium, PEEK, porous TPMS lattices, and osseointegration surfaces.</p></article>
      <article class="note-card"><h3>Additive</h3><p>FDM, SLS, DMLS, SLA, and hybrid manufacturing constraints.</p></article>
    </div>
  </section>

  <section id="appendix-e" class="page">
    <h1>Appendix E. Engineering Standards Reference</h1>
    <p>Compliance checking is designed to connect geometric evidence, material evidence, simulation evidence, and manufacturing evidence to standards such as ISO, ASTM, ASME, aerospace safety factors, medical traceability, and additive-manufacturing process rules.</p>
    <div class="callout">Standards validation should be treated as a deterministic gate: unresolved standards, missing load cases, missing material properties, or failed solver convergence must block final release.</div>
  </section>

  <section id="appendix-f" class="page">
    <h1>Appendix F. Test Matrix</h1>
    <p>Phase 8 introduced a full reconstruction test suite covering unit, integration, E2E, fixture, and Playwright GUI paths.</p>
    <table><thead><tr><th>Test File</th><th>Purpose</th></tr></thead><tbody>{test_rows}</tbody></table>
  </section>

  <section class="page inventory-section">
    <h1>Appendix G. Significant File Inventory</h1>
    <p>Every source file below is scanned from the active workspace and summarized with symbols, dependencies, size, and role. This appendix deliberately expands across many pages so the PDF can function as a complete project reference.</p>
  </section>
  {''.join(file_cards)}
</body>
</html>
"""
    return html_doc


def _command_family(command: str) -> str:
    if command.startswith("shape."):
        return "Primitive or parametric geometry"
    if command.startswith("bool."):
        return "Boolean or topology operation"
    if command.startswith("ai.lattice") or command.startswith("lattice."):
        return "Lattice, TPMS, or infill generation"
    if command.startswith("solve_"):
        return "Simulation solver workflow"
    if command.startswith("assembly_"):
        return "Assembly, BOM, constraint, or selective loading"
    if command.startswith("context_graph_"):
        return "Design memory and knowledge graph"
    if command.startswith("smart_tool_"):
        return "Smart engineering tool"
    if command.startswith("schedule_") or command.startswith("overnight_"):
        return "Autonomous optimization and scheduling"
    if command.startswith("reference_cem") or command.startswith("cem_"):
        return "Reference CEM design library"
    return "AI/platform command"


def _rpc_description(name: str) -> str:
    words = re.sub(r"(?<!^)([A-Z])", r" \1", name).strip().lower()
    if name.startswith("Create"):
        return f"Create geometry: {words}."
    if name.startswith("Bool"):
        return f"Perform boolean operation: {words}."
    if name.startswith("Export"):
        return f"Export current shape data: {words}."
    if name == "ExecuteCommandSequence":
        return "Run a placeholder-aware sequence of geometry commands."
    return f"Geometry service method for {words}."


def make_markdown(files: list[SourceFile], docs: dict[str, str], manifest: dict[str, object]) -> str:
    grouped = group_by_module(files)
    lines = [
        f"# {DOC_TITLE}",
        "",
        DOC_SUBTITLE,
        DOC_VERSION,
        "",
        f"Generated: {manifest['generated_at']}",
        "",
        "## Executive Overview",
        "",
        "Kaiju is a Large Computational Engineering Model: an AI-fronted computational engineering workspace that turns natural language, specifications, and simulation feedback into deterministic geometry and manufacturable design artifacts.",
        "",
        "## Architecture",
        "",
        docs.get("architecture.md", "").strip(),
        "",
        "## Module Inventory",
        "",
    ]
    for module, module_files in grouped.items():
        lines.extend(
            [
                f"### {module}",
                "",
                MODULE_DESCRIPTIONS.get(module, "Kaiju project module."),
                "",
                f"- Files: {len(module_files)}",
                f"- Lines scanned: {sum(file.lines for file in module_files):,}",
                "",
            ]
        )
    lines.extend(
        [
            "## Full File Tree",
            "",
            "```text",
            build_tree(files, 1200),
            "```",
            "",
            "## API Reference",
            "",
            docs.get("api_reference.md", "").strip(),
            "",
            "## GUI Reference",
            "",
            docs.get("gui_panels.md", "").strip(),
            "",
            "## Solver Reference",
            "",
            docs.get("solver_reference.md", "").strip(),
            "",
            "## Vision And Roadmap",
            "",
            docs.get("vision.txt", "").strip(),
            "",
            "## Significant File Inventory",
            "",
        ]
    )
    for file in files:
        lines.extend(
            [
                f"### {file.path}",
                "",
                file.description,
                "",
                f"- Module: {file.module}",
                f"- Size: {_size_label(file.bytes)}",
                f"- Lines: {file.lines:,}",
                f"- Symbols: {', '.join(file.symbols) if file.symbols else 'None detected'}",
                f"- Dependencies: {', '.join(file.dependencies) if file.dependencies else 'None detected'}",
                "",
            ]
        )
    return "\n".join(lines)


def count_pdf_pages(pdf_path: Path) -> int:
    if not pdf_path.exists():
        return 0
    data = pdf_path.read_bytes()
    # Chromium PDFs expose page dictionaries even when streams are compressed.
    return len(re.findall(rb"/Type\s*/Page\b", data))


def generate_master_reference(render_pdf: bool = True) -> dict[str, object]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    files = scan_source_files()
    docs = read_existing_docs()
    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    manifest: dict[str, object] = {
        "phase": "reconstruction_phase_9",
        "title": DOC_TITLE,
        "subtitle": DOC_SUBTITLE,
        "version": DOC_VERSION,
        "generated_at": generated_at,
        "source_file_count": len(files),
        "modules": {module: len(module_files) for module, module_files in group_by_module(files).items()},
        "outputs": {},
        "pdf_page_count": 0,
        "complete": False,
    }

    inventory_path = OUTPUT_DIR / "source_inventory.json"
    markdown_path = OUTPUT_DIR / "kaiju_master_reference.md"
    html_path = OUTPUT_DIR / "kaiju_master_reference.html"
    pdf_path = OUTPUT_DIR / "kaiju_master_reference.pdf"
    manifest_path = OUTPUT_DIR / "kaiju_master_reference_manifest.json"

    inventory_path.write_text(json.dumps([asdict(file) for file in files], indent=2), encoding="utf-8")
    markdown_path.write_text(make_markdown(files, docs, manifest), encoding="utf-8")
    html_path.write_text(make_html(files, docs, manifest), encoding="utf-8")

    if render_pdf:
        renderer = OUTPUT_DIR / "render_master_reference_pdf.cjs"
        subprocess.run(
            ["node", str(renderer), str(html_path), str(pdf_path)],
            cwd=REPO_ROOT,
            check=True,
        )
        manifest["pdf_page_count"] = count_pdf_pages(pdf_path)
    elif pdf_path.exists():
        manifest["pdf_page_count"] = count_pdf_pages(pdf_path)

    manifest["outputs"] = {
        "inventory": str(inventory_path.relative_to(KAIJU_ROOT).as_posix()),
        "markdown": str(markdown_path.relative_to(KAIJU_ROOT).as_posix()),
        "html": str(html_path.relative_to(KAIJU_ROOT).as_posix()),
        "pdf": str(pdf_path.relative_to(KAIJU_ROOT).as_posix()) if pdf_path.exists() else "",
        "manifest": str(manifest_path.relative_to(KAIJU_ROOT).as_posix()),
    }
    manifest["complete"] = bool(markdown_path.exists() and html_path.exists() and inventory_path.exists() and (not render_pdf or manifest["pdf_page_count"]))
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the Phase 9 Kaiju master documentation reference.")
    parser.add_argument("--no-pdf", action="store_true", help="Generate Markdown/HTML/manifest only.")
    parser.add_argument("--json", action="store_true", help="Print manifest JSON instead of a short summary.")
    args = parser.parse_args(argv)
    manifest = generate_master_reference(render_pdf=not args.no_pdf)
    if args.json:
        print(json.dumps(manifest, indent=2))
    else:
        print(f"Phase 9 master reference generated: {manifest['outputs']}")
        if manifest.get("pdf_page_count"):
            print(f"PDF pages: {manifest['pdf_page_count']}")
    return 0 if manifest.get("complete") else 1


if __name__ == "__main__":
    raise SystemExit(main())
