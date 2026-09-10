"""Phase 6 final codebase crosscheck.

Runs the final hardening gates requested by the mega upgrade plan:
- Python syntax compile for active Python modules.
- C# GeometryServer build.
- GUI Vite build.
- Import grep for legacy `from caspian` / `import caspian` forms.
- Lightweight dead-code and stale-artifact inventory.
"""

from __future__ import annotations

import json
import py_compile
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "final_crosscheck_report.json"

PYTHON_DIRS = [
    "ai_bridge",
    "simulation",
    "cem",
    "caspian",
    "plugins",
    "tests",
    "manufacturing",
]

SKIP_PARTS = {
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "vendor",
    ".git",
}


def should_skip(path: Path) -> bool:
    return any(part in SKIP_PARTS for part in path.parts)


def compile_python() -> dict[str, Any]:
    files: list[Path] = []
    for rel in PYTHON_DIRS:
        root = PROJECT_ROOT / rel
        if root.exists():
            files.extend(path for path in root.rglob("*.py") if not should_skip(path))

    errors: list[dict[str, str]] = []
    for path in sorted(files):
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append({"file": str(path.relative_to(PROJECT_ROOT)), "error": str(exc)})

    return {
        "checked": len(files),
        "passed": not errors,
        "errors": errors,
    }


def run_command(name: str, command: str, cwd: Path, timeout_s: int = 240) -> dict[str, Any]:
    proc = subprocess.run(
        command,
        cwd=cwd,
        shell=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout_s,
    )
    return {
        "name": name,
        "command": command,
        "cwd": str(cwd),
        "returncode": proc.returncode,
        "passed": proc.returncode == 0,
        "stdout_tail": proc.stdout[-3000:],
        "stderr_tail": proc.stderr[-3000:],
    }


def grep_imports() -> dict[str, Any]:
    pattern = re.compile(r"^\s*(from\s+caspian(\.|\s+import)|import\s+caspian(\s|$))")
    matches: list[dict[str, Any]] = []
    for path in PROJECT_ROOT.rglob("*"):
        if should_skip(path) or not path.is_file() or path.suffix.lower() not in {".py", ".js", ".ts", ".cs", ".ps1", ".md"}:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if pattern.search(line):
                matches.append({"file": str(path.relative_to(PROJECT_ROOT)), "line": lineno, "text": line.strip()})

    return {
        "pattern": r"^\s*(from caspian|import caspian)",
        "matches": matches,
        "passed": not matches,
    }


def dead_code_inventory() -> dict[str, Any]:
    stale_paths = []
    for rel in ["eros", "ai_bridge/phase6_report.json", "ai_bridge/phase7_report.json", "ai_bridge/phase8_report.json"]:
        path = PROJECT_ROOT / rel
        if path.exists():
            stale_paths.append(str(path.relative_to(PROJECT_ROOT)))

    empty_python = [
        str(path.relative_to(PROJECT_ROOT))
        for path in PROJECT_ROOT.rglob("*.py")
        if not should_skip(path) and path.is_file() and path.stat().st_size == 0
    ]

    return {
        "stale_legacy_paths": stale_paths,
        "empty_python_files": empty_python,
        "notes": [
            "Legacy Eros paths are treated as stale if present; active agent code should live under kaiju/caspian.",
            "This is an inventory gate, not automatic deletion.",
        ],
    }


def main() -> int:
    report: dict[str, Any] = {
        "phase": "mega_phase_6_system_hardening",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "python_compile": compile_python(),
        "dotnet_build": run_command("dotnet_build", "dotnet build Kaiju.csproj", PROJECT_ROOT, 300),
        "gui_build": run_command("gui_build", "npm run build", PROJECT_ROOT / "gui", 240),
        "legacy_import_grep": grep_imports(),
        "dead_code_inventory": dead_code_inventory(),
    }

    report["passed"] = all(
        [
            report["python_compile"]["passed"],
            report["dotnet_build"]["passed"],
            report["gui_build"]["passed"],
            report["legacy_import_grep"]["passed"],
        ]
    )

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Final crosscheck {'passed' if report['passed'] else 'failed'}: {REPORT_PATH}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
