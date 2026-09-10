from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import importlib.util
import sys
import threading
from typing import Any, Callable

import yaml

from diir import register_plugin_compiler, register_plugin_rule


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = PROJECT_ROOT / "plugins"


@dataclass
class PluginManifest:
    name: str
    version: str
    description: str
    module: str
    entrypoint: str = "register"
    toolset: str = "kaiju-cad"
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "module": self.module,
            "entrypoint": self.entrypoint,
            "toolset": self.toolset,
            "raw": dict(self.raw),
        }


@dataclass
class LoadedPlugin:
    manifest: PluginManifest
    plugin_dir: str
    status: str = "loaded"
    error: str = ""
    diir_classes: list[str] = field(default_factory=list)
    rule_patterns: list[str] = field(default_factory=list)
    tpms_types: list[str] = field(default_factory=list)
    cems: list[str] = field(default_factory=list)
    simulation_bridges: list[str] = field(default_factory=list)
    caspian_tools: list[str] = field(default_factory=list)
    pending_caspian_tools: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "manifest": self.manifest.to_dict(),
            "plugin_dir": self.plugin_dir,
            "status": self.status,
            "error": self.error,
            "diir_classes": list(self.diir_classes),
            "rule_patterns": list(self.rule_patterns),
            "tpms_types": list(self.tpms_types),
            "cems": list(self.cems),
            "simulation_bridges": list(self.simulation_bridges),
            "caspian_tools": list(self.caspian_tools),
            "pending_caspian_tools": [
                {
                    "name": item.get("name", ""),
                    "toolset": item.get("toolset", ""),
                }
                for item in self.pending_caspian_tools
            ],
        }


class PluginContext:
    def __init__(self, loaded_plugin: LoadedPlugin, caspian_registry: Any | None = None) -> None:
        self.plugin = loaded_plugin
        self.caspian_registry = caspian_registry

    @property
    def manifest(self) -> PluginManifest:
        return self.plugin.manifest

    def register_diir_compiler(
        self,
        cls_name: str,
        compiler: Callable[..., list[dict[str, Any]]],
        *,
        aliases: list[str] | tuple[str, ...] | None = None,
        description: str = "",
    ) -> None:
        register_plugin_compiler(cls_name, compiler, aliases=aliases, description=description)
        names = [cls_name, *(aliases or ())]
        for name in names:
            normalized = str(name or "").strip()
            if normalized and normalized not in self.plugin.diir_classes:
                self.plugin.diir_classes.append(normalized)

    def register_rule(self, pattern: str, rule: Callable[..., None]) -> None:
        register_plugin_rule(pattern, rule)
        normalized = str(pattern or "").strip() or "*"
        if normalized not in self.plugin.rule_patterns:
            self.plugin.rule_patterns.append(normalized)

    def register_tpms_type(
        self,
        name: str,
        *,
        description: str = "",
        implementation: Callable[..., Any] | None = None,
    ) -> None:
        normalized = str(name or "").strip()
        if not normalized:
            raise ValueError("TPMS type name cannot be empty.")
        _PLUGIN_TPMS_TYPES[normalized] = {
            "plugin": self.manifest.name,
            "description": description,
            "implementation": implementation,
        }
        if normalized not in self.plugin.tpms_types:
            self.plugin.tpms_types.append(normalized)

    def register_cem(
        self,
        name: str,
        runner: Callable[..., Any],
        *,
        description: str = "",
    ) -> None:
        normalized = str(name or "").strip()
        if not normalized:
            raise ValueError("CEM name cannot be empty.")
        _PLUGIN_CEMS[normalized] = {
            "plugin": self.manifest.name,
            "description": description,
            "runner": runner,
        }
        if normalized not in self.plugin.cems:
            self.plugin.cems.append(normalized)

    def register_simulation_bridge(
        self,
        name: str,
        bridge: Callable[..., Any],
        *,
        description: str = "",
    ) -> None:
        normalized = str(name or "").strip()
        if not normalized:
            raise ValueError("Simulation bridge name cannot be empty.")
        _PLUGIN_SIMULATION_BRIDGES[normalized] = {
            "plugin": self.manifest.name,
            "description": description,
            "bridge": bridge,
        }
        if normalized not in self.plugin.simulation_bridges:
            self.plugin.simulation_bridges.append(normalized)

    def register_caspian_tool(
        self,
        *,
        name: str,
        schema: dict[str, Any],
        handler: Callable[..., Any],
        toolset: str | None = None,
        check_fn: Callable[..., bool] | None = None,
        is_async: bool = False,
        description: str = "",
        emoji: str = "CAD",
        max_result_size_chars: int | float | None = None,
    ) -> None:
        if self.caspian_registry is None:
            self.plugin.pending_caspian_tools.append(
                {
                    "name": name,
                    "schema": schema,
                    "handler": handler,
                    "toolset": toolset or self.manifest.toolset or "kaiju-cad",
                    "check_fn": check_fn,
                    "is_async": is_async,
                    "description": description,
                    "emoji": emoji,
                    "max_result_size_chars": max_result_size_chars,
                }
            )
            return
        self.caspian_registry.register(
            name=name,
            toolset=toolset or self.manifest.toolset or "kaiju-cad",
            schema=schema,
            handler=handler,
            check_fn=check_fn,
            is_async=is_async,
            description=description,
            emoji=emoji,
            max_result_size_chars=max_result_size_chars,
        )
        if name not in self.plugin.caspian_tools:
            self.plugin.caspian_tools.append(name)


def _materialize_pending_caspian_tools(plugin: LoadedPlugin, caspian_registry: Any) -> None:
    for item in list(plugin.pending_caspian_tools):
        caspian_registry.register(
            name=item["name"],
            toolset=item["toolset"],
            schema=item["schema"],
            handler=item["handler"],
            check_fn=item.get("check_fn"),
            is_async=bool(item.get("is_async", False)),
            description=item.get("description", ""),
            emoji=item.get("emoji", "CAD"),
            max_result_size_chars=item.get("max_result_size_chars"),
        )
        if item["name"] not in plugin.caspian_tools:
            plugin.caspian_tools.append(item["name"])
    plugin.pending_caspian_tools.clear()

    def register_toolset_alias(self, alias: str, toolset: str) -> None:
        if self.caspian_registry is None:
            raise RuntimeError("Caspian registry is not available while loading Kaiju plugins.")
        self.caspian_registry.register_toolset_alias(alias, toolset)


_PLUGIN_LOCK = threading.Lock()
_PLUGIN_LOAD_COMPLETE = False
_LOADED_PLUGINS: dict[str, LoadedPlugin] = {}
_PLUGIN_CEMS: dict[str, dict[str, Any]] = {}
_PLUGIN_SIMULATION_BRIDGES: dict[str, dict[str, Any]] = {}
_PLUGIN_TPMS_TYPES: dict[str, dict[str, Any]] = {}


def _manifest_paths(plugin_root: Path) -> list[Path]:
    manifests = list(plugin_root.glob("*/plugin.yaml"))
    manifests.extend(plugin_root.glob("*/plugin.yml"))
    return sorted(manifests)


def _read_manifest(manifest_path: Path) -> PluginManifest:
    payload = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
    if not isinstance(payload, dict):
        raise ValueError(f"Plugin manifest '{manifest_path}' must decode to a mapping.")

    name = str(payload.get("name", manifest_path.parent.name)).strip()
    version = str(payload.get("version", "0.0.0")).strip()
    description = str(payload.get("description", "")).strip()
    module = str(payload.get("module", "__init__.py")).strip()
    entrypoint = str(payload.get("entrypoint", "register")).strip() or "register"
    toolset = str(payload.get("toolset", "kaiju-cad")).strip() or "kaiju-cad"
    return PluginManifest(
        name=name,
        version=version,
        description=description,
        module=module,
        entrypoint=entrypoint,
        toolset=toolset,
        raw=payload,
    )


def _import_plugin_module(plugin_name: str, module_path: Path):
    import_name = f"kaiju_plugin_{plugin_name.replace('-', '_')}"
    if import_name in sys.modules:
        return sys.modules[import_name]

    spec = importlib.util.spec_from_file_location(import_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not build import spec for plugin module '{module_path}'.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[import_name] = module
    spec.loader.exec_module(module)
    return module


def load_kaiju_plugins(
    plugin_root: str | Path | None = None,
    *,
    caspian_registry: Any | None = None,
) -> dict[str, Any]:
    global _PLUGIN_LOAD_COMPLETE

    root = Path(plugin_root or PLUGIN_ROOT).resolve()
    root.mkdir(parents=True, exist_ok=True)

    with _PLUGIN_LOCK:
        if _PLUGIN_LOAD_COMPLETE and _LOADED_PLUGINS:
            if caspian_registry is not None:
                for plugin in _LOADED_PLUGINS.values():
                    if plugin.status != "loaded":
                        continue
                    if plugin.pending_caspian_tools:
                        _materialize_pending_caspian_tools(plugin, caspian_registry)
                    if plugin.caspian_tools:
                        continue
                    module_path = Path(plugin.plugin_dir) / plugin.manifest.module
                    try:
                        module = _import_plugin_module(plugin.manifest.name, module_path)
                        register_fn = getattr(module, plugin.manifest.entrypoint, None)
                        if callable(register_fn):
                            register_fn(PluginContext(plugin, caspian_registry=caspian_registry))
                    except Exception as exc:
                        plugin.status = "error"
                        plugin.error = f"{type(exc).__name__}: {exc}"
            return plugin_inventory()

        for manifest_path in _manifest_paths(root):
            manifest = _read_manifest(manifest_path)
            key = manifest.name.lower()
            if key in _LOADED_PLUGINS:
                continue

            plugin = LoadedPlugin(manifest=manifest, plugin_dir=str(manifest_path.parent))
            _LOADED_PLUGINS[key] = plugin

            if manifest.raw.get("enabled", True) is False:
                plugin.status = "disabled"
                continue

            module_path = (manifest_path.parent / manifest.module).resolve()
            try:
                if not module_path.exists():
                    raise FileNotFoundError(f"Plugin entry module '{module_path}' was not found.")

                module = _import_plugin_module(manifest.name, module_path)
                register_fn = getattr(module, manifest.entrypoint, None)
                if not callable(register_fn):
                    raise AttributeError(
                        f"Plugin '{manifest.name}' does not expose callable entrypoint '{manifest.entrypoint}'."
                    )
                register_fn(PluginContext(plugin, caspian_registry=caspian_registry))
                plugin.status = "loaded"
            except Exception as exc:
                plugin.status = "error"
                plugin.error = f"{type(exc).__name__}: {exc}"

        _PLUGIN_LOAD_COMPLETE = True
        return plugin_inventory()


def plugin_inventory() -> dict[str, Any]:
    return {
        "plugin_root": str(PLUGIN_ROOT),
        "loaded_count": sum(1 for plugin in _LOADED_PLUGINS.values() if plugin.status == "loaded"),
        "plugins": [plugin.to_dict() for plugin in sorted(_LOADED_PLUGINS.values(), key=lambda item: item.manifest.name.lower())],
        "tpms_types": {
            name: {
                "plugin": payload.get("plugin", ""),
                "description": payload.get("description", ""),
            }
            for name, payload in sorted(_PLUGIN_TPMS_TYPES.items())
        },
        "cems": {
            name: {
                "plugin": payload.get("plugin", ""),
                "description": payload.get("description", ""),
            }
            for name, payload in sorted(_PLUGIN_CEMS.items())
        },
        "simulation_bridges": {
            name: {
                "plugin": payload.get("plugin", ""),
                "description": payload.get("description", ""),
            }
            for name, payload in sorted(_PLUGIN_SIMULATION_BRIDGES.items())
        },
    }


def get_plugin_cem(name: str) -> Callable[..., Any] | None:
    payload = _PLUGIN_CEMS.get(str(name or "").strip())
    return payload.get("runner") if payload else None


def get_plugin_simulation_bridge(name: str) -> Callable[..., Any] | None:
    payload = _PLUGIN_SIMULATION_BRIDGES.get(str(name or "").strip())
    return payload.get("bridge") if payload else None


def list_plugin_tpms_types() -> list[str]:
    return sorted(_PLUGIN_TPMS_TYPES.keys())


def reload_kaiju_plugins(
    plugin_root: str | Path | None = None,
    *,
    caspian_registry: Any | None = None,
) -> dict[str, Any]:
    global _PLUGIN_LOAD_COMPLETE
    with _PLUGIN_LOCK:
        _PLUGIN_CEMS.clear()
        _PLUGIN_SIMULATION_BRIDGES.clear()
        _PLUGIN_TPMS_TYPES.clear()
        
        for key, plugin in list(_LOADED_PLUGINS.items()):
            import_name = f"kaiju_plugin_{plugin.manifest.name.replace('-', '_')}"
            if import_name in sys.modules:
                del sys.modules[import_name]
        
        _LOADED_PLUGINS.clear()
        _PLUGIN_LOAD_COMPLETE = False
    
    return load_kaiju_plugins(plugin_root, caspian_registry=caspian_registry)


import os

_LAST_WATCH_TIME = 0.0
_WATCHER_THREAD = None

def _watch_plugins_loop(root: Path, caspian_registry: Any | None):
    global _LAST_WATCH_TIME
    import time
    while True:
        try:
            time.sleep(2.0)
            max_mtime = 0.0
            for p in root.rglob("*"):
                if p.is_file() and p.suffix in [".py", ".yaml", ".yml"]:
                    try:
                        max_mtime = max(max_mtime, p.stat().st_mtime)
                    except Exception:
                        pass
            if max_mtime > _LAST_WATCH_TIME:
                _LAST_WATCH_TIME = max_mtime
                print(f"[PluginSystem] Mod detected. Hot-reloading plugins...")
                reload_kaiju_plugins(root, caspian_registry=caspian_registry)
        except Exception:
            pass

def start_plugins_watcher(plugin_root: str | Path | None = None, *, caspian_registry: Any | None = None):
    global _WATCHER_THREAD, _LAST_WATCH_TIME
    root = Path(plugin_root or PLUGIN_ROOT).resolve()
    if _WATCHER_THREAD is not None:
        return
    
    max_mtime = 0.0
    for p in root.rglob("*"):
        if p.is_file() and p.suffix in [".py", ".yaml", ".yml"]:
            try:
                max_mtime = max(max_mtime, p.stat().st_mtime)
            except Exception:
                pass
    _LAST_WATCH_TIME = max_mtime
    
    _WATCHER_THREAD = threading.Thread(target=_watch_plugins_loop, args=(root, caspian_registry), daemon=True)
    _WATCHER_THREAD.start()


def create_plugin_boilerplate(plugin_name: str, target_dir: Path | None = None) -> bool:
    name_clean = str(plugin_name or "").strip().lower().replace(" ", "_").replace("-", "_")
    if not name_clean:
        return False
    
    p_dir = Path(target_dir or PLUGIN_ROOT) / name_clean
    p_dir.mkdir(parents=True, exist_ok=True)
    
    manifest_content = f"""name: {name_clean}
version: 0.1.0
description: Community template for {name_clean} custom computational engineering tools.
module: __init__.py
entrypoint: register
toolset: kaiju-cad
enabled: true
"""
    (p_dir / "plugin.yaml").write_text(manifest_content, encoding="utf-8")
    
    init_content = f"""\"\"\"
Boilerplate template for community plugins.
\"\"\"
from typing import Any

def _custom_compiler(di) -> list[dict[str, Any]]:
    thickness = di.getf("thickness", 3.0)
    label = di.label or "Boilerplate Part"
    return [
        {{
            "type": "shape.box",
            "params": {{
                "length_mm": 50.0,
                "width_mm": 50.0,
                "depth_mm": thickness,
                "center": {{"x": 0, "y": 0, "z": thickness / 2.0}},
                "label": label
            }}
        }}
    ]

def register(ctx) -> None:
    ctx.register_diir_compiler(
        "{name_clean}_component",
        _custom_compiler,
        aliases=["{name_clean}"],
        description="A template component generated by {name_clean} plugin."
    )
    
    ctx.register_tpms_type(
        "{name_clean}_tpms",
        description="Boilerplate TPMS structure."
    )
    
    ctx.register_cem(
        "{name_clean}_cem",
        lambda **kw: {{"success": True, "status": "completed"}},
        description="Specialized Computational Engineering Model template."
    )
"""
    (p_dir / "__init__.py").write_text(init_content, encoding="utf-8")
    
    readme_content = f"""# {name_clean} Plugin

Community computational engineering extension for the Kaiju LCEM.

## Registered Extensions
- **DIIR Compiler**: `{name_clean}_component` (procedural box recipe)
- **TPMS Family**: `{name_clean}_tpms`
- **CEM Module**: `{name_clean}_cem`
"""
    (p_dir / "README.md").write_text(readme_content, encoding="utf-8")
    return True


import base64
import io
import zipfile

def install_plugin_from_zip_b64(b64_str: str, target_dir: Path | None = None) -> bool:
    try:
        raw_bytes = base64.b64decode(b64_str)
        zip_mem = io.BytesIO(raw_bytes)
        dest = Path(target_dir or PLUGIN_ROOT).resolve()
        
        with zipfile.ZipFile(zip_mem) as z:
            has_manifest = any(
                name.endswith("plugin.yaml") or name.endswith("plugin.yml")
                for name in z.namelist()
            )
            if not has_manifest:
                raise ValueError("Missing plugin.yaml manifest in zip package.")
            
            z.extractall(dest)
        return True
    except Exception as exc:
        print(f"[PluginSystem] Install failed: {exc}")
        return False


def plugin_sdk_manifest(name: str = "kaiju_plugin", capabilities: list[str] | None = None) -> dict[str, Any]:
    clean = str(name or "kaiju_plugin").strip().lower().replace(" ", "_").replace("-", "_")
    return {
        "schema": "kaiju.plugin.sdk.v2",
        "name": clean,
        "version": "0.1.0",
        "entry": "plugin.py",
        "capabilities": capabilities or ["diir_compiler", "cem_template", "simulation_bridge", "material_database"],
        "files": ["plugin.yaml", "plugin.py", "README.md"],
        "summary": f"Plugin SDK manifest ready for {clean}.",
    }
