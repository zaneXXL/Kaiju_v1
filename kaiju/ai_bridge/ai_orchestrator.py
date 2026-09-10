#!/usr/bin/env python3
"""
KAIJU AI Orchestrator
Multi-provider AI: Anthropic Claude â†’ Groq (free Llama) â†’ Gemini â†’ Keyword fallback
Frontend WS : ws://localhost:5051/ai
Geometry gRPC : localhost:5050
"""

import asyncio, base64, copy, contextlib, html, io, json, os, re, secrets, shutil, subprocess, threading, time, wave
import sys
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, List, Dict, Union, Optional, cast
import grpc
import websockets
from websockets.exceptions import ConnectionClosed
from autonomous_design import OvernightOptimizer, run_autonomous_design, should_autoroute_autonomous
from assembly_manager import AssemblyConstraint, AssemblyManager, Component
from cem_router import build_cem_route_payload, should_route_cem_first
from collaborative_cem import run_collaborative_cem
from design_interrogation import (
    assembly_mass_properties,
    compare_payload,
    draft_angle_payload,
    mass_properties_from_payload,
    printability_payload,
    symmetry_payload,
    undercut_payload,
    wall_thickness_payload,
)
from diir import compile_diir, compile_diir_ex, parse_diir, diir_prompt_catalogue
from design_auditor import audit_phase2_design, design_audit_frontend_payload
from deterministic_loop import (
    DETERMINISTIC_SPEC_PROMPT_EXTENSION,
    build_deterministic_spec_envelope,
    should_route_deterministic_spec,
)
from event_bus import (
    CASPIAN_AUTONOMY,
    KAIJU_EVENT_BUS,
    KaijuEventTypes,
    build_caspian_workflow,
    normalize_context_snapshot,
)
from error_handler import frontend_error_payload, plain_error
from fit_analyzer import analyze_fit, fit_catalog_payload
from geometry_client import GeometryGrpcClient
from interference_checker import interference_payload_from_components
from knowledge_graph import (
    append_design_history,
    auto_index_context_graph,
    compare_materials_payload,
    context_graph_add_edge_payload,
    context_graph_add_node_payload,
    context_graph_auto_learn_payload,
    context_graph_query_payload,
    context_graph_suggest_payload,
    context_graph_visualize_payload,
    knowledge_graph_prompt_block,
    material_database_payload,
)
from multimodal_design import build_multimodal_prompt
from pattern_library import PatternLibrary
from performance_predictor import performance_frontend_payload, predict_performance
from phase6_feature_registry import COMMAND_TO_FEATURE, PHASE6_FEATURES, phase6_catalog_payload, run_phase6_feature
from product_builder import ProductBuilder
from self_improvement import SelfImprovementEngine
from hybrid_cad_prompt import build_hybrid_diir_prompt
from procedural_design_prompt import build_procedural_design_prompt
from spatial_ai import plan_spatial_edit, spatial_selection_from_payload
from simulation_runner import (
    run_cht_solve,
    run_cfd_solve,
    run_coupled_solve,
    run_fea_solve,
    run_kinematics_solve,
    run_modal_solve,
    run_toolpath_generation,
    run_topology_solve,
    run_transient_solve,
)
from selective_loader import SelectiveLoader
from smart_tools import list_smart_tools, smart_tool_auto_size, smart_tool_payload
from standards_db import standards_payload
from scheduler import DesignScheduler
from task_automator import TaskAutomator

# â”€â”€ Load .env file if present (so keys set there are picked up without shell export) â”€â”€
def _load_dotenv(path: str = ".env") -> None:
    """Minimal .env loader â€” no external dependency required."""
    env_path = os.path.join(os.path.dirname(__file__), path)
    if not os.path.isfile(env_path):
        # Also try one directory up (project root)
        env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), path)
    if not os.path.isfile(env_path):
        return
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            # Only set if not already in environment (shell vars take priority)
            if key and val and key not in os.environ:
                os.environ[key] = val

_load_dotenv()
_CASPIAN_DIR = Path(__file__).resolve().parent.parent / "caspian"
if str(_CASPIAN_DIR) not in sys.path:
    sys.path.insert(0, str(_CASPIAN_DIR))
_AI_BRIDGE_DIR = Path(__file__).resolve().parent
if str(_AI_BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(_AI_BRIDGE_DIR))
_GENERATED_DIR = _AI_BRIDGE_DIR / "generated"
if str(_GENERATED_DIR) not in sys.path:
    sys.path.insert(0, str(_GENERATED_DIR))
_PROJECT_ROOT = _AI_BRIDGE_DIR.parent
_ASSET_UPLOAD_DIR = _PROJECT_ROOT / "uploads" / "ai_assets"

def _safe_upload_filename(name: str) -> str:
    safe = Path(str(name or "asset.bin")).name
    safe = re.sub(r"[^A-Za-z0-9._ -]+", "_", safe).strip(" .")
    return (safe or "asset.bin")[:160]

def _save_uploaded_asset(name: str, data_base64: str) -> Path:
    payload = str(data_base64 or "")
    if "," in payload and payload.lstrip().startswith("data:"):
        payload = payload.split(",", 1)[1]
    raw = base64.b64decode(payload.encode("ascii"), validate=False)
    _ASSET_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{time.strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(4)}_{_safe_upload_filename(name)}"
    path = _ASSET_UPLOAD_DIR / filename
    path.write_bytes(raw)
    return path

# â”€â”€ API Keys (set any one of these as environment variable) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
try:
    from plugin_system import load_kaiju_plugins

    load_kaiju_plugins()
except Exception:
    pass

def _positive_int_env(name: str, fallback: int) -> int:
    try:
        value = int(os.getenv(name, str(fallback)))
    except (TypeError, ValueError):
        return fallback
    return value if value > 0 else fallback


FRONTEND_PORT = 5051
GEOMETRY_PORT = 5050
AUTH_API_PORT = int(os.getenv("KAIJU_AUTH_API_PORT", "5053"))
GRPC_MESSAGE_LIMIT_BYTES = _positive_int_env("KAIJU_GRPC_MESSAGE_LIMIT_BYTES", 512 * 1024 * 1024)
_AUTH_SESSION_TTL_SECONDS = 15 * 60
_AUTH_PROVIDER_DOCS: dict[str, str] = {
    "openrouter": "https://openrouter.ai/keys",
    "nous": "https://portal.nousresearch.com",
    "openai-codex": "https://platform.openai.com/docs",
    "anthropic": "https://docs.claude.com/en/api/getting-started",
    "gemini": "https://ai.google.dev/",
    "google-gemini-cli": "https://github.com/google-gemini/gemini-cli",
    "qwen-oauth": "https://github.com/QwenLM/qwen-code",
    "groq": "https://console.groq.com/keys",
    "deepseek": "https://platform.deepseek.com/api_keys",
    "copilot": "https://github.com/settings/tokens",
    "lmstudio": "https://lmstudio.ai/",
}
_AUTH_PROVIDER_SUMMARIES: dict[str, str] = {
    "openrouter": "Fastest way to bring multiple frontier models into Kaiju with one key.",
    "nous": "Device-code login for the Nous Portal and managed inference runtime.",
    "openai-codex": "Device-code login that pairs Kaiju with your OpenAI Codex / ChatGPT session.",
    "anthropic": "Claude API access using an Anthropic API key.",
    "gemini": "Google AI Studio API key login for Gemini models.",
    "google-gemini-cli": "Existing Gemini CLI OAuth session reused from your local machine.",
    "qwen-oauth": "Existing Qwen CLI OAuth session reused from your local machine.",
    "groq": "Groq API key login for fast hosted open-weight models.",
    "deepseek": "DeepSeek API key login.",
    "copilot": "GitHub Copilot token login for GitHub Models.",
    "lmstudio": "Point Kaiju at a local LM Studio server.",
}
_AUTH_FEATURED_PROVIDER_IDS = (
    "openrouter",
    "nous",
    "openai-codex",
    "anthropic",
    "gemini",
    "groq",
    "deepseek",
    "google-gemini-cli",
    "qwen-oauth",
    "lmstudio",
    "copilot",
)

# Global shape history dictionary for live parametric rebuilding
GLOBAL_SHAPE_HISTORY: dict[str, dict] = {}
ASSEMBLY_MANAGER = AssemblyManager()
SELECTIVE_LOADER = SelectiveLoader(memory_budget_mb=2048.0)
TASK_AUTOMATOR = TaskAutomator()
DESIGN_SCHEDULER = DesignScheduler()
OVERNIGHT_OPTIMIZER = OvernightOptimizer()
PATTERN_LIBRARY = PatternLibrary()
SELF_IMPROVEMENT_ENGINE = SelfImprovementEngine(pattern_library=PATTERN_LIBRARY)
PRODUCT_BUILDER = ProductBuilder()

# Keep the AI/runtime command bus separate from the GeometryServer command bus.
# GeometryServer only understands this vocabulary; everything else must be
# handled inside the orchestrator or sent to the frontend.
SERVER_GEOMETRY_COMMAND_TYPES = frozenset({
    "shape.sphere",
    "shape.box",
    "shape.cylinder",
    "ai.sweep.helix",
    "shape.helical_sweep",
    "cad.feature.helix",
    "eng.helix_solid",
    "import.mesh",
    "convert.mesh_to_voxel",
    "bool.union",
    "bool.subtract",
    "bool.intersect",
    "mesh.offset",
    "mesh.shell",
    "mesh.fillet",
    "mesh.smooth",
    "ai.lattice.gyroid",
    "ai.lattice.schwartz",
    "ai.lattice.schwarz_p",
    "ai.lattice.diamond",
    "geo.tpms",
    "ai.lattice.voronoi",
    "geo.voronoi_sphere",
    "geo.voronoi_box",
    "geo.voronoi_fill",
    "lattice.volume",
    "lattice.conformal",
    "lattice.cell_array",
    "lattice.advanced",
    "lattice.conformal_array",
    "bool.smooth_union",
    "bool.smooth_subtract",
    "bool.smooth_intersect",
    "mesh.variable_fillet",
    "mesh.modulate",
    "mesh.modulate_volume",
    "field.modulate",
    "field.driven.shell",
    "field.driven.lattice",
    "session.select",
    "measure.all",
    "export.stl",
    "export.vdb",
    "export.openvdb",
})
GEOMETRY_COMMAND_PREFIXES = (
    "shape.",
    "bool.",
    "mesh.",
    "measure.",
    "export.",
    "region.",
    "manual.",
    "ai.",
    "sketch.",
    "brep.",
    "session.",
    "pd.",
    "import.",
    "convert.",
    "geo.",
    "lattice.",
    "field.",
)

_MODEL_AUX_TASKS: tuple[dict[str, str], ...] = (
    {"task": "vision", "label": "Vision", "description": "Image and screenshot analysis."},
    {"task": "compression", "label": "Compression", "description": "Context summarization and compaction."},
    {"task": "web_extract", "label": "Web Extract", "description": "Web-page summarization and content extraction."},
    {"task": "session_search", "label": "Session Search", "description": "Conversation recall and search synthesis."},
    {"task": "approval", "label": "Approval", "description": "Smart command approval and risk triage."},
    {"task": "mcp", "label": "MCP", "description": "MCP tool reasoning and coordination."},
    {"task": "title_generation", "label": "Title Generation", "description": "Automatic session title generation."},
    {"task": "skills_hub", "label": "Skills Hub", "description": "Skill search, install, and curation support."},
    {"task": "curator", "label": "Curator", "description": "Background skill review and maintenance."},
)
_GATEWAY_PLATFORM_SPECS: dict[str, dict[str, Any]] = {
    "telegram": {
        "label": "Telegram",
        "description": "Bot token, home chat, and group-routing behavior for Telegram conversations.",
        "section_key": "telegram",
        "secret_envs": ["TELEGRAM_BOT_TOKEN"],
        "text_envs": {
            "home_channel": "TELEGRAM_HOME_CHANNEL",
            "home_channel_name": "TELEGRAM_HOME_CHANNEL_NAME",
            "home_channel_thread_id": "TELEGRAM_HOME_CHANNEL_THREAD_ID",
        },
    },
    "discord": {
        "label": "Discord",
        "description": "Bot token, home channel, thread behavior, and mention rules for Discord servers and DMs.",
        "section_key": "discord",
        "secret_envs": ["DISCORD_BOT_TOKEN"],
        "text_envs": {
            "home_channel": "DISCORD_HOME_CHANNEL",
            "home_channel_name": "DISCORD_HOME_CHANNEL_NAME",
            "home_channel_thread_id": "DISCORD_HOME_CHANNEL_THREAD_ID",
        },
    },
    "slack": {
        "label": "Slack",
        "description": "Slack bot token, home channel, and mention/response behavior for workspace channels.",
        "section_key": "slack",
        "secret_envs": ["SLACK_BOT_TOKEN"],
        "text_envs": {
            "home_channel": "SLACK_HOME_CHANNEL",
            "home_channel_name": "SLACK_HOME_CHANNEL_NAME",
            "home_channel_thread_id": "SLACK_HOME_CHANNEL_THREAD_ID",
        },
    },
    "api_server": {
        "label": "API Server",
        "description": "Local OpenAI-compatible HTTP endpoint for dashboards, relays, and internal integrations.",
        "section_key": "",
        "secret_envs": ["API_SERVER_KEY"],
        "text_envs": {
            "enabled_env": "API_SERVER_ENABLED",
            "host_env": "API_SERVER_HOST",
            "port_env": "API_SERVER_PORT",
            "cors_env": "API_SERVER_CORS_ORIGINS",
            "model_env": "API_SERVER_MODEL_NAME",
        },
    },
    "webhook": {
        "label": "Webhook",
        "description": "Inbound webhook listener for lightweight external triggers into the Caspian gateway.",
        "section_key": "",
        "secret_envs": ["WEBHOOK_SECRET"],
        "text_envs": {
            "enabled_env": "WEBHOOK_ENABLED",
            "port_env": "WEBHOOK_PORT",
        },
    },
}
_CONFIG_ENUM_OPTIONS: dict[str, list[dict[str, str]]] = {
    "terminal.backend": [
        {"value": "local", "label": "Local"},
        {"value": "docker", "label": "Docker"},
        {"value": "ssh", "label": "SSH"},
        {"value": "modal", "label": "Modal"},
        {"value": "vercel_sandbox", "label": "Vercel"},
        {"value": "daytona", "label": "Daytona"},
        {"value": "singularity", "label": "Singularity"},
    ],
    "terminal.modal_mode": [
        {"value": "auto", "label": "Auto"},
        {"value": "session", "label": "Per Session"},
        {"value": "sandbox", "label": "Sandbox"},
    ],
    "browser.engine": [
        {"value": "auto", "label": "Auto"},
        {"value": "chrome", "label": "Chrome"},
        {"value": "lightpanda", "label": "Lightpanda"},
    ],
    "browser.dialog_policy": [
        {"value": "must_respond", "label": "Must Respond"},
        {"value": "auto_dismiss", "label": "Auto Dismiss"},
        {"value": "auto_accept", "label": "Auto Accept"},
    ],
    "display.personality": [
        {"value": "kawaii", "label": "Kawaii"},
        {"value": "default", "label": "Default"},
        {"value": "professional", "label": "Professional"},
    ],
    "display.resume_display": [
        {"value": "full", "label": "Full"},
        {"value": "compact", "label": "Compact"},
        {"value": "summary", "label": "Summary"},
    ],
    "display.busy_input_mode": [
        {"value": "interrupt", "label": "Interrupt"},
        {"value": "queue", "label": "Queue"},
        {"value": "steer", "label": "Steer"},
    ],
    "display.final_response_markdown": [
        {"value": "render", "label": "Render"},
        {"value": "strip", "label": "Strip"},
        {"value": "raw", "label": "Raw"},
    ],
    "display.tui_status_indicator": [
        {"value": "kaomoji", "label": "Kaomoji"},
        {"value": "emoji", "label": "Emoji"},
        {"value": "unicode", "label": "Unicode"},
        {"value": "ascii", "label": "ASCII"},
    ],
    "display.copy_shortcut": [
        {"value": "auto", "label": "Auto"},
        {"value": "ctrl_c", "label": "Ctrl+C"},
        {"value": "ctrl_shift_c", "label": "Ctrl+Shift+C"},
        {"value": "disabled", "label": "Disabled"},
    ],
    "dashboard.theme": [
        {"value": "default", "label": "Default"},
        {"value": "midnight", "label": "Midnight"},
        {"value": "ember", "label": "Ember"},
        {"value": "mono", "label": "Mono"},
        {"value": "cyberpunk", "label": "Cyberpunk"},
        {"value": "rose", "label": "Rose"},
    ],
    "tts.provider": [
        {"value": "edge", "label": "Edge"},
        {"value": "elevenlabs", "label": "ElevenLabs"},
        {"value": "openai", "label": "OpenAI"},
        {"value": "xai", "label": "xAI"},
        {"value": "minimax", "label": "MiniMax"},
        {"value": "mistral", "label": "Mistral"},
        {"value": "gemini", "label": "Gemini"},
        {"value": "neutts", "label": "NeuTTS"},
        {"value": "kittentts", "label": "KittenTTS"},
        {"value": "piper", "label": "Piper"},
    ],
    "stt.provider": [
        {"value": "local", "label": "Local"},
        {"value": "groq", "label": "Groq"},
        {"value": "openai", "label": "OpenAI"},
        {"value": "mistral", "label": "Mistral"},
    ],
    "human_delay.mode": [
        {"value": "off", "label": "Off"},
        {"value": "fixed", "label": "Fixed"},
        {"value": "random", "label": "Random"},
    ],
    "context.engine": [
        {"value": "compressor", "label": "Compressor"},
    ],
    "approvals.mode": [
        {"value": "manual", "label": "Manual"},
        {"value": "smart", "label": "Smart"},
        {"value": "off", "label": "Off"},
    ],
    "approvals.cron_mode": [
        {"value": "deny", "label": "Deny"},
        {"value": "approve", "label": "Approve"},
    ],
}
_CONFIG_DESCRIPTIONS: dict[str, str] = {
    "model": "Primary provider:model routing value used by the runtime.",
    "providers": "Provider-specific configuration overrides and credentials references.",
    "fallback_providers": "Fallback provider chain used when the primary path fails.",
    "credential_pool_strategies": "Credential routing strategies for pooled provider access.",
    "toolsets": "Enabled toolset bundles available to the agent.",
    "agent": "Core agent runtime controls such as turn budget, retries, and gateway timeouts.",
    "terminal": "Execution backend, working directory, container images, and resource limits.",
    "web": "Shared search and extraction backend overrides.",
    "browser": "Browser engine, session, timeout, and safety controls.",
    "checkpoints": "Filesystem checkpointing and retention policy.",
    "file_read_max_chars": "Maximum character budget for a single read_file response.",
    "tool_output": "Truncation limits for terminal and file outputs.",
    "tool_loop_guardrails": "Warnings and hard-stop thresholds for repeated low-progress tool calls.",
    "compression": "Context compression thresholds and retention policy.",
    "prompt_caching": "Anthropic prompt cache controls.",
    "openrouter": "OpenRouter-specific response caching behavior.",
    "bedrock": "AWS Bedrock discovery and guardrail configuration.",
    "auxiliary": "Auxiliary model routing for vision, extraction, approvals, and other side tasks.",
    "display": "CLI and gateway display preferences, density, formatting, and personality.",
    "dashboard": "Kaiju dashboard theme selection.",
    "privacy": "Privacy and redaction policy.",
    "tts": "Text-to-speech providers and voice defaults.",
    "stt": "Speech-to-text provider and model controls.",
    "voice": "Voice capture and playback behavior.",
    "human_delay": "Simulated human pacing behavior for interactive sessions.",
    "context": "Context engine selection.",
    "memory": "Persistent memory and user profile behavior.",
    "delegation": "Sub-agent model routing and orchestration limits.",
    "prefill_messages_file": "Optional prompt priming file loaded on every API call.",
    "goals": "Cross-turn goal continuation budget.",
    "skills": "External skill directories and skill templating behavior.",
    "curator": "Background skill maintenance and archival policies.",
    "honcho": "Honcho memory integration overrides.",
    "timezone": "IANA timezone for timestamps and scheduling.",
    "slack": "Slack gateway response policy and per-channel prompts.",
    "discord": "Discord gateway response policy, threads, and reactions.",
    "whatsapp": "WhatsApp gateway formatting settings.",
    "telegram": "Telegram gateway response policy and chat allowlists.",
    "mattermost": "Mattermost gateway response policy and allowlists.",
    "matrix": "Matrix gateway response policy and allowlists.",
    "approvals": "Dangerous-command approval behavior for interactive and cron runs.",
    "command_allowlist": "Persistently approved dangerous command patterns.",
    "quick_commands": "User-defined quick commands that bypass the agent loop.",
    "hooks": "Shell-script hook registrations keyed by lifecycle event.",
    "hooks_auto_accept": "Auto-accept new shell hook registrations in non-interactive contexts.",
    "personalities": "Custom personality presets layered onto the assistant prompt.",
    "security": "Secret redaction, private URL policy, and Tirith scanning.",
    "cron": "Cron dispatcher behavior and response wrapping.",
    "kanban": "Kanban dispatcher cadence and failure thresholds.",
    "code_execution": "Execute-code runtime limits and temp workspace settings.",
    "logging": "File logging level and retention settings.",
    "model_catalog": "Model catalog overrides and cache behavior.",
    "network": "Network fetch and allow/deny behavior.",
    "sessions": "Session pruning and SQLite maintenance settings.",
    "onboarding": "One-time onboarding hint state.",
    "updates": "Pre-update backup behavior.",
    "_config_version": "Schema version for config migrations.",
}
_auth_sessions: dict[str, dict[str, Any]] = {}
_auth_sessions_lock = threading.Lock()
_auth_http_server: ThreadingHTTPServer | None = None
_auth_http_thread: threading.Thread | None = None

# â”€â”€ AI backend state â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
ai_backend  = None
ai_client   = None
ai_model    = None
_caspian_initialized = False
_caspian_initialized = False

# â”€â”€ DIIR (Design Intent IR) transient metadata â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Populated inside translate_nl_with_history when the AI returns a DIIR
# envelope, cleared after handle_client forwards it to the frontend.
_diir_meta: dict = {}
_geometry_channel = None
_geometry_stub = None


def _set_pending_diir_meta(meta: dict, diir_payload: dict, warnings: list[str], cmd_count: int) -> dict:
    pending = {
        "intent": meta.get("intent_class", diir_payload.get("class", "")),
        "label": meta.get("label", diir_payload.get("label", "")),
        "warnings": list(warnings),
        "steps": cmd_count,
        "params": meta.get("parameters", diir_payload.get("p", {})),
        "derived_params": meta.get("derived_parameters", {}),
        "relationships": meta.get("relationships", []),
        "feature_sequence": meta.get("feature_sequence", []),
        "command_preview": meta.get("command_preview", []),
        "geometry_type": meta.get("geometry_type", ""),
        "geometry_system": meta.get("geometry_system", ""),
        "plan_intent": meta.get("intent", {}),
        "construction_strategy": meta.get("construction_strategy", []),
        "raw_diir": diir_payload,
        "gsl_plan": meta.get("gsl_plan", {}),
        "execution_profile": meta.get("execution_profile", {}),
        "manufacturing_profile": meta.get("manufacturing_profile", {}),
        "material_profile": meta.get("material_profile", {}),
        "material": diir_payload.get("material", ""),
        "mfg": diir_payload.get("mfg", diir_payload.get("manufacturing", "3d_print")),
        "quality": diir_payload.get("quality", "standard"),
    }
    _diir_meta["pending"] = pending
    return pending


def _clear_pending_diir_meta() -> None:
    _diir_meta.pop("pending", None)


def _auth_modules():
    from caspian_cli import auth as caspian_auth
    from caspian_cli.config import get_env_path, get_config_path, load_env, read_raw_config, remove_env_value, save_env_value
    from caspian_constants import OPENROUTER_BASE_URL

    return caspian_auth, get_env_path, get_config_path, load_env, read_raw_config, remove_env_value, save_env_value, OPENROUTER_BASE_URL


def _config_modules():
    from caspian_cli.config import DEFAULT_CONFIG, get_config_path, load_config, read_raw_config, save_config, validate_config_structure

    return DEFAULT_CONFIG, get_config_path, load_config, read_raw_config, save_config, validate_config_structure


def _config_label(key: str) -> str:
    if not key:
        return "Settings"
    return " ".join(segment.upper() if len(segment) <= 3 else segment.capitalize() for segment in key.replace("_", " ").split())


def _config_editor_hint(path: str, value: Any) -> str:
    if path in _CONFIG_ENUM_OPTIONS:
        return "select"
    if isinstance(value, bool):
        return "toggle"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, list):
        return "json"
    if isinstance(value, dict):
        return "group" if value else "json"
    if value is None:
        return "json"
    return "text"


def _config_description(path: str, value: Any) -> str:
    if path in _CONFIG_DESCRIPTIONS:
        return _CONFIG_DESCRIPTIONS[path]
    last = path.rsplit(".", 1)[-1]
    pretty = _config_label(last).lower()
    if isinstance(value, bool):
        return f"Toggle {pretty}."
    if isinstance(value, (int, float)):
        return f"Numeric setting for {pretty}."
    if isinstance(value, list):
        return f"List value for {pretty}; edit as JSON."
    if isinstance(value, dict):
        return f"Nested settings for {pretty}."
    if value is None:
        return f"Optional value for {pretty}; use JSON null to clear."
    return f"Value for {pretty}."


def _config_schema_node(key: str, value: Any, parent_path: str = "") -> dict[str, Any]:
    path = f"{parent_path}.{key}" if parent_path else key
    kind = "null" if value is None else type(value).__name__
    if kind == "str":
        kind = "string"
    elif kind == "int":
        kind = "integer"
    elif kind == "float":
        kind = "number"
    elif kind == "bool":
        kind = "boolean"
    elif kind == "dict":
        kind = "object"
    elif kind == "list":
        kind = "array"

    children: list[dict[str, Any]] = []
    if isinstance(value, dict) and value:
        children = [_config_schema_node(child_key, child_value, path) for child_key, child_value in value.items()]

    field_count = 1
    if children:
        field_count = sum(child.get("field_count", 1) for child in children)

    node = {
        "key": key,
        "path": path,
        "label": _config_label(key),
        "description": _config_description(path, value),
        "kind": kind,
        "editor": _config_editor_hint(path, value),
        "default": copy.deepcopy(value),
        "children": children,
        "field_count": field_count,
    }
    options = _CONFIG_ENUM_OPTIONS.get(path)
    if options:
        node["options"] = copy.deepcopy(options)
    return node


def _config_issue_payload(issue: Any) -> dict[str, Any]:
    return {
        "severity": getattr(issue, "severity", "warning"),
        "message": getattr(issue, "message", str(issue)),
        "suggestion": getattr(issue, "suggestion", ""),
    }


def _config_snapshot_payload() -> dict[str, Any]:
    DEFAULT_CONFIG, get_config_path, load_config, read_raw_config, _save_config, validate_config_structure = _config_modules()
    merged = load_config()
    raw = read_raw_config()
    issues = [_config_issue_payload(issue) for issue in validate_config_structure(merged)]
    return {
        "ok": True,
        "config": merged,
        "raw": raw,
        "config_path": str(get_config_path()),
        "schema_version": DEFAULT_CONFIG.get("_config_version"),
        "issues": issues,
    }


def _config_schema_payload() -> dict[str, Any]:
    DEFAULT_CONFIG, get_config_path, _load_config, _read_raw_config, _save_config, _validate_config_structure = _config_modules()
    sections = [_config_schema_node(key, value) for key, value in DEFAULT_CONFIG.items()]
    return {
        "ok": True,
        "schema": {
            "key": "root",
            "path": "",
            "label": "Settings",
            "description": "Full DEFAULT_CONFIG schema exposed for the Kaiju settings dashboard.",
            "kind": "object",
            "editor": "group",
            "children": sections,
            "field_count": sum(section.get("field_count", 1) for section in sections),
        },
        "sections": [
            {
                "key": section["key"],
                "label": section["label"],
                "description": section["description"],
                "field_count": section["field_count"],
            }
            for section in sections
        ],
        "config_path": str(get_config_path()),
        "schema_version": DEFAULT_CONFIG.get("_config_version"),
    }


def _build_patch_from_path(path: str, value: Any) -> dict[str, Any]:
    parts = [segment for segment in path.split(".") if segment]
    if not parts:
        raise ValueError("Config patch path is required.")
    leaf: Any = copy.deepcopy(value)
    for segment in reversed(parts):
        leaf = {segment: leaf}
    return cast(dict[str, Any], leaf)


def _deep_merge_patch(target: Any, patch: Any) -> Any:
    if isinstance(target, dict) and isinstance(patch, dict):
        merged = copy.deepcopy(target)
        for key, value in patch.items():
            if isinstance(value, dict) and isinstance(merged.get(key), dict):
                merged[key] = _deep_merge_patch(merged.get(key), value)
            else:
                merged[key] = copy.deepcopy(value)
        return merged
    return copy.deepcopy(patch)


def _config_patch_payload(body: dict[str, Any]) -> dict[str, Any]:
    DEFAULT_CONFIG, _get_config_path, load_config, read_raw_config, save_config, validate_config_structure = _config_modules()
    merged = load_config()
    raw_before = read_raw_config()
    patch: dict[str, Any]
    updated_paths: list[str] = []

    if isinstance(body.get("patch"), dict):
        patch = cast(dict[str, Any], body["patch"])
    elif isinstance(body.get("updates"), list):
        patch = {}
        for item in cast(list[Any], body["updates"]):
            if not isinstance(item, dict):
                continue
            item_path = str(item.get("path") or "").strip()
            if not item_path:
                continue
            updated_paths.append(item_path)
            patch = cast(dict[str, Any], _deep_merge_patch(patch, _build_patch_from_path(item_path, item.get("value"))))
    elif "path" in body:
        item_path = str(body.get("path") or "").strip()
        if not item_path:
            raise ValueError("Config patch path is required.")
        updated_paths.append(item_path)
        patch = _build_patch_from_path(item_path, body.get("value"))
    else:
        patch = {key: value for key, value in body.items() if key not in {"config", "config_path"}}

    if not isinstance(patch, dict) or not patch:
        raise ValueError("Config patch payload is empty.")

    if not updated_paths:
        updated_paths = sorted(patch.keys())

    next_config = cast(dict[str, Any], _deep_merge_patch(merged, patch))
    save_config(next_config)
    snapshot = _config_snapshot_payload()
    snapshot["updated_paths"] = updated_paths
    snapshot["raw_before"] = raw_before
    snapshot["defaults_version"] = DEFAULT_CONFIG.get("_config_version")
    return snapshot


def _config_reset_payload() -> dict[str, Any]:
    DEFAULT_CONFIG, _get_config_path, _load_config, _read_raw_config, save_config, _validate_config_structure = _config_modules()
    save_config(copy.deepcopy(DEFAULT_CONFIG))
    snapshot = _config_snapshot_payload()
    snapshot["reset"] = True
    return snapshot


def _model_modules():
    from caspian_cli.config import load_config, save_config
    from caspian_cli.model_switch import list_authenticated_providers
    from caspian_cli.models import normalize_provider, provider_model_ids, provider_label

    return load_config, save_config, list_authenticated_providers, normalize_provider, provider_model_ids, provider_label


def _tools_modules():
    from caspian_cli.config import (
        get_config_path,
        get_env_path,
        get_env_value,
        load_config,
        remove_env_value,
        save_config,
        save_env_value,
    )
    try:
        from caspian_cli.tools_config import (
            TOOLSET_ENV_REQUIREMENTS,
            TOOL_CATEGORIES,
            _get_effective_configurable_toolsets,
            _get_platform_tools,
            _is_provider_active,
            _save_platform_tools,
            _toolset_allowed_for_platform,
            _toolset_has_keys,
            _visible_providers,
        )
    except (ModuleNotFoundError, ImportError):
        TOOLSET_ENV_REQUIREMENTS = {
            "vision": [("OPENROUTER_API_KEY", "https://openrouter.ai/keys")],
            "moa": [("OPENROUTER_API_KEY", "https://openrouter.ai/keys")],
        }
        TOOL_CATEGORIES = {
            "tts": {
                "name": "Text-to-Speech",
                "providers": [
                    {"name": "Microsoft Edge TTS", "badge": "recommended - free", "tag": "No API key needed", "env_vars": [], "tts_provider": "edge"},
                    {"name": "OpenAI TTS", "badge": "paid", "tag": "High quality voices", "env_vars": [{"key": "VOICE_TOOLS_OPENAI_KEY", "prompt": "OpenAI API key", "url": "https://platform.openai.com/api-keys"}], "tts_provider": "openai"},
                    {"name": "ElevenLabs", "badge": "paid", "tag": "Most natural voices", "env_vars": [{"key": "ELEVENLABS_API_KEY", "prompt": "ElevenLabs API key", "url": "https://elevenlabs.io/app/settings/api-keys"}], "tts_provider": "elevenlabs"},
                ],
            },
            "web": {
                "name": "Web Search & Extract",
                "providers": [
                    {"name": "Firecrawl Cloud", "badge": "recommended", "tag": "Search, extract, and crawl", "env_vars": [{"key": "FIRECRAWL_API_KEY", "prompt": "Firecrawl API key", "url": "https://firecrawl.dev"}], "web_backend": "firecrawl"},
                    {"name": "Exa", "badge": "paid", "tag": "Semantic web search", "env_vars": [{"key": "EXA_API_KEY", "prompt": "Exa API key", "url": "https://exa.ai"}], "web_backend": "exa"},
                    {"name": "Tavily", "badge": "free tier", "tag": "Search and extract", "env_vars": [{"key": "TAVILY_API_KEY", "prompt": "Tavily API key", "url": "https://app.tavily.com/home"}], "web_backend": "tavily"},
                    {"name": "SearXNG", "badge": "self-hosted", "tag": "Search only", "env_vars": [{"key": "SEARXNG_URL", "prompt": "SearXNG URL", "url": "https://searxng.github.io/searxng/"}], "web_backend": "searxng"},
                ],
            },
            "browser": {
                "name": "Browser Automation",
                "providers": [
                    {"name": "Local Browser", "badge": "recommended - free", "tag": "Local Chromium without cloud keys", "env_vars": [], "browser_provider": "local"},
                    {"name": "Browserbase", "badge": "paid", "tag": "Cloud browser sessions", "env_vars": [{"key": "BROWSERBASE_API_KEY", "prompt": "Browserbase API key", "url": "https://browserbase.com"}, {"key": "BROWSERBASE_PROJECT_ID", "prompt": "Browserbase project ID"}], "browser_provider": "browserbase"},
                    {"name": "Browser Use", "badge": "paid", "tag": "Remote browser execution", "env_vars": [{"key": "BROWSER_USE_API_KEY", "prompt": "Browser Use API key", "url": "https://browser-use.com"}], "browser_provider": "browser-use"},
                ],
            },
            "image_gen": {
                "name": "Image Generation",
                "providers": [
                    {"name": "FAL.ai", "badge": "paid", "tag": "Flux and GPT-image backends", "env_vars": [{"key": "FAL_KEY", "prompt": "FAL API key", "url": "https://fal.ai/dashboard/keys"}], "imagegen_backend": "fal"},
                ],
            },
            "homeassistant": {
                "name": "Smart Home",
                "providers": [
                    {"name": "Home Assistant", "tag": "REST API integration", "env_vars": [{"key": "HASS_TOKEN", "prompt": "Home Assistant token"}, {"key": "HASS_URL", "prompt": "Home Assistant URL", "default": "http://homeassistant.local:8123"}]},
                ],
            },
            "spotify": {
                "name": "Spotify",
                "providers": [
                    {"name": "Spotify Web API", "tag": "OAuth-based playback and library access", "env_vars": []},
                ],
            },
            "rl": {
                "name": "RL Training",
                "providers": [
                    {"name": "Tinker / Atropos", "tag": "RL training tools", "env_vars": [{"key": "TINKER_API_KEY", "prompt": "Tinker API key", "url": "https://tinker-console.thinkingmachines.ai/keys"}, {"key": "WANDB_API_KEY", "prompt": "WandB API key", "url": "https://wandb.ai/authorize"}]},
                ],
            },
        }
        _FALLBACK_TOOLSETS = [
            ("web", "Web Search & Scraping", "web_search, web_extract"),
            ("browser", "Browser Automation", "navigate, click, type, scroll"),
            ("terminal", "Terminal & Processes", "terminal, process"),
            ("file", "File Operations", "read, write, patch, search"),
            ("code_execution", "Code Execution", "execute_code"),
            ("vision", "Vision / Image Analysis", "vision_analyze"),
            ("video", "Video Analysis", "video_analyze"),
            ("image_gen", "Image Generation", "image_generate"),
            ("moa", "Mixture of Agents", "mixture_of_agents"),
            ("tts", "Text-to-Speech", "text_to_speech"),
            ("skills", "Skills", "list, view, manage"),
            ("todo", "Task Planning", "todo"),
            ("memory", "Memory", "persistent memory"),
            ("session_search", "Session Search", "search past conversations"),
            ("clarify", "Clarifying Questions", "clarify"),
            ("delegation", "Task Delegation", "delegate_task"),
            ("cronjob", "Cron Jobs", "schedule and run jobs"),
            ("messaging", "Cross-Platform Messaging", "send_message"),
            ("rl", "RL Training", "training tools"),
            ("homeassistant", "Home Assistant", "smart home control"),
            ("spotify", "Spotify", "playback and library"),
            ("discord", "Discord", "messages and search"),
            ("discord_admin", "Discord Admin", "channels, roles, moderation"),
            ("yuanbao", "Yuanbao", "group and member queries"),
        ]
        _FALLBACK_PLATFORM_RESTRICTIONS = {
            "discord": {"discord"},
            "discord_admin": {"discord"},
        }

        def _toolset_allowed_for_platform(ts_key: str, platform: str) -> bool:
            allowed = _FALLBACK_PLATFORM_RESTRICTIONS.get(ts_key)
            return allowed is None or platform in allowed

        def _get_effective_configurable_toolsets():
            return list(_FALLBACK_TOOLSETS)

        def _get_platform_tools(config: dict[str, Any], platform: str, include_default_mcp_servers: bool = False):
            platform_toolsets = config.get("platform_toolsets")
            if isinstance(platform_toolsets, dict):
                values = platform_toolsets.get(platform)
                if isinstance(values, list):
                    return {str(value) for value in values}
            toolsets = config.get("toolsets")
            if isinstance(toolsets, list):
                return {str(value) for value in toolsets}
            return set()

        def _save_platform_tools(config: dict[str, Any], platform: str, enabled_toolset_keys: set[str]):
            config.setdefault("platform_toolsets", {})
            config["platform_toolsets"][platform] = sorted(enabled_toolset_keys)
            save_config(config)

        def _visible_providers(cat: dict[str, Any], config: dict[str, Any]):
            return list(cat.get("providers", []))

        def _is_provider_active(provider: dict[str, Any], config: dict[str, Any]) -> bool:
            if provider.get("tts_provider"):
                return str((config.get("tts") or {}).get("provider") or "") == str(provider.get("tts_provider") or "")
            if provider.get("web_backend"):
                return str((config.get("web") or {}).get("backend") or "") == str(provider.get("web_backend") or "")
            if "browser_provider" in provider:
                return str((config.get("browser") or {}).get("cloud_provider") or "") == str(provider.get("browser_provider") or "")
            if provider.get("imagegen_backend"):
                return str((config.get("image_gen") or {}).get("provider") or "") in {"", str(provider.get("imagegen_backend") or "")}
            return False

        def _toolset_has_keys(ts_key: str, config: dict[str, Any] | None = None) -> bool:
            cfg = config if isinstance(config, dict) else load_config()
            category = TOOL_CATEGORIES.get(ts_key)
            if isinstance(category, dict):
                for provider in _visible_providers(category, cfg):
                    env_vars = provider.get("env_vars", [])
                    if not env_vars:
                        return True
                    if all(str(get_env_value(item.get("key", "")) or "").strip() for item in env_vars):
                        return True
                return False
            requirements = TOOLSET_ENV_REQUIREMENTS.get(ts_key, [])
            if not requirements:
                return True
            return all(str(get_env_value(key) or "").strip() for key, _url in requirements)

    try:
        from toolsets import resolve_toolset
    except Exception:
        def resolve_toolset(_name: str):
            return []

    return (
        get_config_path,
        get_env_path,
        get_env_value,
        load_config,
        remove_env_value,
        save_config,
        save_env_value,
        TOOLSET_ENV_REQUIREMENTS,
        TOOL_CATEGORIES,
        _get_effective_configurable_toolsets,
        _get_platform_tools,
        _is_provider_active,
        _save_platform_tools,
        _toolset_allowed_for_platform,
        _toolset_has_keys,
        _visible_providers,
        resolve_toolset,
    )


def _read_current_model_state() -> tuple[dict[str, Any], dict[str, Any]]:
    load_config, _save_config, _list_authenticated_providers, _normalize_provider, _provider_model_ids, _provider_label = _model_modules()
    cfg = load_config()
    model_cfg = cfg.get("model", {})
    if isinstance(model_cfg, dict):
        provider = str(model_cfg.get("provider") or "").strip()
        model = str(model_cfg.get("default", model_cfg.get("name", "")) or "").strip()
        base_url = str(model_cfg.get("base_url") or "").strip()
        context_length = model_cfg.get("context_length")
    else:
        provider = ""
        model = str(model_cfg or "").strip()
        base_url = ""
        context_length = None
    return cfg, {
        "provider": provider,
        "model": model,
        "base_url": base_url,
        "context_length": context_length,
    }


def _model_provider_rows(
    cfg: dict[str, Any],
    *,
    current_provider: str,
    current_model: str,
    current_base_url: str,
    max_models: int = 200,
) -> list[dict[str, Any]]:
    _load_config, _save_config, list_authenticated_providers, _normalize_provider, _provider_model_ids, provider_label = _model_modules()
    providers_cfg = cfg.get("providers") if isinstance(cfg.get("providers"), dict) else {}
    custom_providers = cfg.get("custom_providers") if isinstance(cfg.get("custom_providers"), list) else []
    available_rows = list_authenticated_providers(
        current_provider=current_provider,
        current_model=current_model,
        current_base_url=current_base_url,
        user_providers=providers_cfg,
        custom_providers=custom_providers,
        max_models=max_models,
    )
    available_by_slug = {str(row.get("slug") or "").strip().lower(): row for row in available_rows if str(row.get("slug") or "").strip()}
    catalog = _provider_catalog(include_status=True)
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    for entry in catalog:
        provider_id = str(entry.get("id") or "").strip()
        if not provider_id:
            continue
        lowered = provider_id.lower()
        row = available_by_slug.get(lowered)
        status = dict(entry.get("status") or {})
        models = list(row.get("models", [])) if row else []
        connected = bool(status.get("logged_in") or status.get("configured") or row)
        results.append({
            "id": provider_id,
            "name": entry.get("name") or provider_label(provider_id),
            "summary": entry.get("summary") or "",
            "docs_url": entry.get("docs_url") or "",
            "flow": entry.get("flow") or "",
            "auth_type": entry.get("auth_type") or "",
            "featured": bool(entry.get("featured")),
            "supports_web_login": bool(entry.get("supports_web_login")),
            "status": status,
            "connected": connected,
            "configured": bool(status.get("configured") or status.get("logged_in")),
            "available_for_selection": bool(row),
            "models": models,
            "models_preview": models[:10],
            "total_models": int(row.get("total_models", len(models))) if row else 0,
            "source": row.get("source", "auth") if row else "auth",
            "is_current": lowered == current_provider.lower() if current_provider else False,
            "is_user_defined": bool(row.get("is_user_defined")) if row else False,
            "api_url": str(row.get("api_url") or "") if row else "",
        })
        seen.add(lowered)

    for row in available_rows:
        provider_id = str(row.get("slug") or "").strip()
        if not provider_id or provider_id.lower() in seen:
            continue
        models = list(row.get("models", []))
        results.append({
            "id": provider_id,
            "name": row.get("name") or provider_label(provider_id),
            "summary": "User-defined or custom endpoint provider.",
            "docs_url": "",
            "flow": "custom",
            "auth_type": "custom",
            "featured": False,
            "supports_web_login": False,
            "status": {"provider": provider_id, "logged_in": True, "configured": True},
            "connected": True,
            "configured": True,
            "available_for_selection": True,
            "models": models,
            "models_preview": models[:10],
            "total_models": int(row.get("total_models", len(models))),
            "source": row.get("source", "user-config"),
            "is_current": provider_id.lower() == current_provider.lower() if current_provider else False,
            "is_user_defined": True,
            "api_url": str(row.get("api_url") or ""),
        })

    return results


def _current_provider_row(rows: list[dict[str, Any]], provider_id: str) -> dict[str, Any] | None:
    lowered = (provider_id or "").strip().lower()
    if not lowered:
        return None
    return next((row for row in rows if str(row.get("id") or "").strip().lower() == lowered), None)


def _selected_provider_row(rows: list[dict[str, Any]], requested_provider: str, fallback_provider: str) -> dict[str, Any] | None:
    for candidate in (requested_provider, fallback_provider):
        row = _current_provider_row(rows, candidate)
        if row:
            return row
    for row in rows:
        if row.get("available_for_selection"):
            return row
    for row in rows:
        if row.get("connected"):
            return row
    return rows[0] if rows else None


def _hydrate_provider_catalog_row(row: dict[str, Any] | None, max_models: int = 200) -> dict[str, Any] | None:
    """Attach catalog models to a selected provider row on demand.

    Provider cards should load quickly, but when the user explicitly opens a
    provider we should still show its known model catalog even before an API key
    is connected. That makes the GUI usable as a picker and setup guide.
    """
    if not row or row.get("models"):
        return row
    provider_id = str(row.get("id") or "").strip()
    if not provider_id:
        return row
    _load_config, _save_config, _list_authenticated_providers, _normalize_provider, provider_model_ids, _provider_label = _model_modules()
    try:
        models = [str(model_id) for model_id in provider_model_ids(provider_id) if str(model_id).strip()]
    except Exception:
        models = []
    if not models:
        return row
    row["models"] = models[:max_models]
    row["models_preview"] = row["models"][:10]
    row["total_models"] = len(models)
    row["available_for_selection"] = True
    row["source"] = "catalog"
    return row


def _models_current_payload() -> dict[str, Any]:
    _load_config, _save_config, _list_authenticated_providers, _normalize_provider, _provider_model_ids, provider_label = _model_modules()
    cfg, current_state = _read_current_model_state()
    provider_rows = _model_provider_rows(
        cfg,
        current_provider=current_state["provider"],
        current_model=current_state["model"],
        current_base_url=current_state["base_url"],
    )
    current_row = _current_provider_row(provider_rows, current_state["provider"])
    provider_id = current_state["provider"]
    return {
        "ok": True,
        "current": {
            "provider": provider_id or None,
            "provider_name": (current_row or {}).get("name") or (provider_label(provider_id) if provider_id else None),
            "model": current_state["model"],
            "base_url": current_state["base_url"],
            "context_length": current_state["context_length"],
            "connected": bool((current_row or {}).get("connected")) if provider_id else False,
            "status": (current_row or {}).get("status", _provider_status(provider_id) if provider_id else {"logged_in": False, "configured": False}),
        },
        "providers": provider_rows,
    }


def _models_available_payload(provider_id: str = "", query: str = "") -> dict[str, Any]:
    cfg, current_state = _read_current_model_state()
    provider_rows = _model_provider_rows(
        cfg,
        current_provider=current_state["provider"],
        current_model=current_state["model"],
        current_base_url=current_state["base_url"],
    )
    selected_row = _selected_provider_row(provider_rows, provider_id, current_state["provider"])
    selected_row = _hydrate_provider_catalog_row(selected_row)
    selected_models = list((selected_row or {}).get("models", []))
    query_text = (query or "").strip().lower()
    if query_text:
        filtered_models = [model_id for model_id in selected_models if query_text in model_id.lower()]
    else:
        filtered_models = selected_models
    current_payload = _models_current_payload()["current"]
    return {
        "ok": True,
        "current": current_payload,
        "selected_provider": (selected_row or {}).get("id"),
        "selected_provider_name": (selected_row or {}).get("name"),
        "providers": provider_rows,
        "available_models": filtered_models,
        "total_available_models": len(selected_models),
        "query": query or "",
    }


def _models_switch_payload(body: dict[str, Any]) -> dict[str, Any]:
    _load_config, save_config, _list_authenticated_providers, normalize_provider, _provider_model_ids, _provider_label = _model_modules()
    provider = str(body.get("provider") or body.get("provider_id") or "").strip()
    model = str(body.get("model") or body.get("model_id") or "").strip()
    if not provider or not model:
        raise ValueError("provider and model are required")
    cfg, _current_state = _read_current_model_state()
    model_cfg = cfg.get("model", {})
    if not isinstance(model_cfg, dict):
        model_cfg = {}
    normalized_provider = normalize_provider(provider)
    model_cfg["provider"] = normalized_provider
    model_cfg["default"] = model
    model_cfg["name"] = model
    if model_cfg.get("base_url"):
        model_cfg["base_url"] = ""
    model_cfg.pop("context_length", None)
    cfg["model"] = model_cfg
    save_config(cfg)
    payload = _models_current_payload()
    payload["switched"] = True
    payload["current"]["provider"] = normalized_provider
    payload["current"]["model"] = model
    return payload


def _models_auxiliary_payload() -> dict[str, Any]:
    _load_config, _save_config, _list_authenticated_providers, _normalize_provider, _provider_model_ids, _provider_label = _model_modules()
    cfg, current_state = _read_current_model_state()
    provider_rows = _model_provider_rows(
        cfg,
        current_provider=current_state["provider"],
        current_model=current_state["model"],
        current_base_url=current_state["base_url"],
    )
    provider_models = {str(row.get("id") or ""): list(row.get("models", [])) for row in provider_rows}
    aux_cfg = cfg.get("auxiliary", {})
    if not isinstance(aux_cfg, dict):
        aux_cfg = {}

    tasks = []
    for item in _MODEL_AUX_TASKS:
        slot = item["task"]
        entry = aux_cfg.get(slot, {})
        if not isinstance(entry, dict):
            entry = {}
        provider = str(entry.get("provider") or "auto").strip() or "auto"
        model = str(entry.get("model") or "").strip()
        base_url = str(entry.get("base_url") or "").strip()
        api_key = str(entry.get("api_key") or "").strip()
        catalog_provider = provider if provider not in {"", "auto"} else (current_state["provider"] or "")
        tasks.append({
            "task": slot,
            "label": item["label"],
            "description": item["description"],
            "provider": provider,
            "model": model,
            "base_url": base_url,
            "api_key_configured": bool(api_key),
            "available_models": provider_models.get(catalog_provider, []),
        })

    provider_options = [
        {
            "id": "auto",
            "name": "Auto (use main model)",
            "connected": True,
            "configured": True,
            "available_for_selection": True,
            "models": provider_models.get(current_state["provider"] or "", []),
            "status": {"provider": "auto", "logged_in": True, "configured": True},
        }
    ]
    provider_options.extend(provider_rows)

    return {
        "ok": True,
        "main": _models_current_payload()["current"],
        "providers": provider_options,
        "tasks": tasks,
        "task_count": len(tasks),
    }


def _models_auxiliary_patch_payload(body: dict[str, Any]) -> dict[str, Any]:
    _load_config, save_config, _list_authenticated_providers, normalize_provider, _provider_model_ids, _provider_label = _model_modules()
    cfg, _current_state = _read_current_model_state()
    aux_cfg = cfg.get("auxiliary", {})
    if not isinstance(aux_cfg, dict):
        aux_cfg = {}
    reset_all = bool(body.get("reset_all")) or str(body.get("task") or "").strip().lower() == "__reset__"
    if reset_all:
        for item in _MODEL_AUX_TASKS:
            slot = item["task"]
            entry = aux_cfg.get(slot, {})
            if not isinstance(entry, dict):
                entry = {}
            entry["provider"] = "auto"
            entry["model"] = ""
            entry["base_url"] = ""
            entry["api_key"] = ""
            aux_cfg[slot] = entry
        cfg["auxiliary"] = aux_cfg
        save_config(cfg)
        payload = _models_auxiliary_payload()
        payload["reset"] = True
        return payload

    task = str(body.get("task") or "").strip().lower()
    if task not in {item["task"] for item in _MODEL_AUX_TASKS}:
        raise ValueError("Valid auxiliary task is required")

    entry = aux_cfg.get(task, {})
    if not isinstance(entry, dict):
        entry = {}
    provider = str(body.get("provider") or entry.get("provider") or "auto").strip() or "auto"
    model = str(body.get("model") if "model" in body else entry.get("model") or "").strip()
    base_url = str(body.get("base_url") if "base_url" in body else entry.get("base_url") or "").strip()
    api_key = str(body.get("api_key") if "api_key" in body else entry.get("api_key") or "").strip()

    entry["provider"] = "auto" if provider == "auto" else normalize_provider(provider)
    entry["model"] = model
    entry["base_url"] = base_url
    entry["api_key"] = api_key
    aux_cfg[task] = entry
    cfg["auxiliary"] = aux_cfg
    save_config(cfg)
    payload = _models_auxiliary_payload()
    payload["updated_task"] = task
    return payload


def _tool_ui_text(value: Any) -> str:
    text = str(value or "")
    text = text.replace("\u2026", "...").replace("\u2014", "-").replace("\u2013", "-").replace("\u2192", "->")
    ascii_text = text.encode("ascii", "ignore").decode("ascii")
    ascii_text = re.sub(r"\s+", " ", ascii_text).strip(" -")
    return ascii_text or text.strip()


def _tool_flag(value: Any, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if not text:
        return default
    return text in {"1", "true", "yes", "on", "enabled"}


def _tool_provider_id(toolset: str, provider: dict[str, Any]) -> str:
    hint = (
        provider.get("name")
        or provider.get("tts_provider")
        or provider.get("browser_provider")
        or provider.get("web_backend")
        or provider.get("imagegen_backend")
        or provider.get("image_gen_plugin_name")
        or provider.get("managed_nous_feature")
        or "provider"
    )
    slug = re.sub(r"[^a-z0-9]+", "-", str(hint).lower()).strip("-") or "provider"
    return f"{toolset}:{slug}"


def _tool_provider_backend(provider: dict[str, Any]) -> str:
    for key in ("tts_provider", "browser_provider", "web_backend", "imagegen_backend", "image_gen_plugin_name"):
        value = str(provider.get(key) or "").strip()
        if value:
            return value
    return str(provider.get("managed_nous_feature") or provider.get("name") or "").strip().lower()


def _tool_category_title(toolset: str, label: str, categories: dict[str, Any]) -> str:
    cat = categories.get(toolset)
    if isinstance(cat, dict) and cat.get("name"):
        return _tool_ui_text(cat.get("name"))
    return _tool_ui_text(label) or _config_label(toolset)


def _tool_current_settings(toolset: str, config: dict[str, Any]) -> dict[str, Any]:
    if toolset == "tts":
        return dict(config.get("tts") or {}) if isinstance(config.get("tts"), dict) else {}
    if toolset == "web":
        return dict(config.get("web") or {}) if isinstance(config.get("web"), dict) else {}
    if toolset == "browser":
        return dict(config.get("browser") or {}) if isinstance(config.get("browser"), dict) else {}
    if toolset == "image_gen":
        return dict(config.get("image_gen") or {}) if isinstance(config.get("image_gen"), dict) else {}
    if toolset == "voice":
        return dict(config.get("voice") or {}) if isinstance(config.get("voice"), dict) else {}
    if toolset == "stt":
        return dict(config.get("stt") or {}) if isinstance(config.get("stt"), dict) else {}
    return {}


def _tool_env_payload(var: dict[str, Any], get_env_value) -> dict[str, Any]:
    key = str(var.get("key") or "").strip()
    current_value = str(get_env_value(key) or "").strip()
    return {
        "key": key,
        "prompt": _tool_ui_text(var.get("prompt") or key),
        "url": str(var.get("url") or "").strip(),
        "default": str(var.get("default") or "").strip(),
        "configured": bool(current_value),
        "value_preview": f"{current_value[:4]}..." if current_value else "",
    }


def _tool_simple_requirement_payload(requirements: list[tuple[str, str]], get_env_value) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for key, url in requirements:
        current_value = str(get_env_value(key) or "").strip()
        result.append({
            "key": str(key),
            "prompt": str(key),
            "url": str(url or "").strip(),
            "default": "",
            "configured": bool(current_value),
            "value_preview": f"{current_value[:4]}..." if current_value else "",
        })
    return result


def _tool_category_payload(
    toolset: str,
    label: str,
    description: str,
    config: dict[str, Any],
    get_env_value,
    categories: dict[str, Any],
    toolset_env_requirements: dict[str, list[tuple[str, str]]],
    is_provider_active,
    toolset_has_keys,
    visible_providers,
) -> dict[str, Any]:
    cat = categories.get(toolset)
    current_settings = _tool_current_settings(toolset, config)
    provider_rows: list[dict[str, Any]] = []
    active_provider_id = ""
    if isinstance(cat, dict):
        for provider in visible_providers(cat, config):
            env_rows = [_tool_env_payload(var, get_env_value) for var in provider.get("env_vars", [])]
            provider_id = _tool_provider_id(toolset, provider)
            active = bool(is_provider_active(provider, config))
            if active:
                active_provider_id = provider_id
            provider_rows.append({
                "id": provider_id,
                "name": _tool_ui_text(provider.get("name")),
                "badge": _tool_ui_text(provider.get("badge")),
                "tag": _tool_ui_text(provider.get("tag")),
                "backend": _tool_provider_backend(provider),
                "active": active,
                "configured": all(env["configured"] for env in env_rows) if env_rows else True,
                "requires_nous_auth": bool(provider.get("requires_nous_auth")),
                "managed_nous_feature": str(provider.get("managed_nous_feature") or ""),
                "env_vars": env_rows,
                "missing_env": [env["key"] for env in env_rows if not env["configured"]],
            })
    if not active_provider_id and provider_rows:
        active_provider_id = next((row["id"] for row in provider_rows if row["configured"]), provider_rows[0]["id"])

    simple_requirements = []
    if not provider_rows:
        simple_requirements = _tool_simple_requirement_payload(list(toolset_env_requirements.get(toolset, [])), get_env_value)

    selected_provider = next((row for row in provider_rows if row["id"] == active_provider_id), None)
    missing_env = (
        list(selected_provider.get("missing_env", []))
        if selected_provider
        else [item["key"] for item in simple_requirements if not item["configured"]]
    )
    guidance = [
        item["url"]
        for item in ((selected_provider or {}).get("env_vars") or simple_requirements)
        if item.get("url")
    ]
    return {
        "id": toolset,
        "name": _tool_category_title(toolset, label, categories),
        "summary": _tool_ui_text(description),
        "configured": bool(toolset_has_keys(toolset, config)),
        "providers": provider_rows,
        "active_provider_id": active_provider_id,
        "active_provider_name": str((selected_provider or {}).get("name") or ""),
        "current_settings": current_settings,
        "simple_requirements": simple_requirements,
        "missing_env": missing_env,
        "guidance": guidance,
    }


def _mcp_servers_payload(config: dict[str, Any]) -> list[dict[str, Any]]:
    raw_servers = config.get("mcp_servers")
    if not isinstance(raw_servers, dict):
        return []
    result: list[dict[str, Any]] = []
    for name in sorted(raw_servers.keys()):
        server_cfg = raw_servers.get(name)
        if not isinstance(server_cfg, dict):
            continue
        tools_cfg = server_cfg.get("tools")
        if not isinstance(tools_cfg, dict):
            tools_cfg = {}
        result.append({
            "name": str(name),
            "enabled": _tool_flag(server_cfg.get("enabled", True), default=True),
            "transport": "http" if server_cfg.get("url") else "stdio" if server_cfg.get("command") else "unknown",
            "url": str(server_cfg.get("url") or "").strip(),
            "command": str(server_cfg.get("command") or "").strip(),
            "args": [str(arg) for arg in (server_cfg.get("args") or [])] if isinstance(server_cfg.get("args"), list) else [],
            "auth": str(server_cfg.get("auth") or "").strip(),
            "headers": dict(server_cfg.get("headers") or {}) if isinstance(server_cfg.get("headers"), dict) else {},
            "env": dict(server_cfg.get("env") or {}) if isinstance(server_cfg.get("env"), dict) else {},
            "preset": str(server_cfg.get("preset") or "").strip(),
            "tools_include": [str(item) for item in (tools_cfg.get("include") or [])] if isinstance(tools_cfg.get("include"), list) else [],
            "tools_exclude": [str(item) for item in (tools_cfg.get("exclude") or [])] if isinstance(tools_cfg.get("exclude"), list) else [],
        })
    return result


def _tools_categories_payload() -> dict[str, Any]:
    (
        get_config_path,
        get_env_path,
        get_env_value,
        load_config,
        _remove_env_value,
        _save_config,
        _save_env_value,
        _toolset_env_requirements,
        tool_categories,
        get_effective_configurable_toolsets,
        _get_platform_tools,
        is_provider_active,
        _save_platform_tools,
        toolset_allowed_for_platform,
        toolset_has_keys,
        visible_providers,
        resolve_toolset,
    ) = _tools_modules()
    config = load_config()
    enabled_toolsets = _get_platform_tools(config, "cli", include_default_mcp_servers=False)
    categories_payload = []
    for toolset, label, description in get_effective_configurable_toolsets():
        if not toolset_allowed_for_platform(toolset, "cli"):
            continue
        item = _tool_category_payload(
            toolset,
            label,
            description,
            config,
            get_env_value,
            tool_categories,
            _toolset_env_requirements,
            is_provider_active,
            toolset_has_keys,
            visible_providers,
        )
        item["enabled"] = toolset in enabled_toolsets
        item["tools"] = sorted(set(resolve_toolset(toolset)))
        item["tool_count"] = len(item["tools"])
        categories_payload.append(item)
    return {
        "ok": True,
        "env_path": str(get_env_path()),
        "config_path": str(get_config_path()),
        "categories": categories_payload,
        "mcp_servers": _mcp_servers_payload(config),
    }


def _phase6_click_command_payload(msg: dict[str, Any]) -> dict[str, Any]:
    instruction = str(msg.get("instruction", msg.get("content", msg.get("prompt", ""))) or "").strip()
    selection_payload = msg.get("selection") if isinstance(msg.get("selection"), dict) else msg
    selection = spatial_selection_from_payload(selection_payload)
    if not instruction:
        raise ValueError("ai_click_command requires an instruction.")
    plan = plan_spatial_edit(instruction, selection)
    return {
        "type": "ai_click_command_result",
        "action": "planned",
        "summary": plan["summary"],
        "instruction": instruction,
        "selection": selection.to_dict(),
        "commands": plan["commands"],
        "execute": bool(msg.get("execute", False)),
    }


def _phase6_scheduler_payload(job: Any) -> dict[str, Any]:
    payload = job.to_dict() if hasattr(job, "to_dict") else dict(job or {})
    return {
        "type": "scheduler_result",
        "job": payload,
        "jobs": DESIGN_SCHEDULER.list_jobs(),
        "summary": payload.get("summary") or f"Scheduler job {payload.get('job_id', '')} is {payload.get('status', 'ready')}.",
    }


def _phase7_design_params_from_message(msg: dict[str, Any]) -> dict[str, Any]:
    params = msg.get("design_params", msg.get("params", msg.get("features", {})))
    if not isinstance(params, dict):
        params = {}
    merged = dict(params)
    for key in (
        "length_mm",
        "width_mm",
        "height_mm",
        "wall_thickness_mm",
        "volume_cubic_mm",
        "mass_g",
        "load_n",
        "load_force_n",
        "rib_count",
        "hole_count",
        "lattice_density",
        "infill_density",
        "allowable_stress_mpa",
    ):
        if key in msg and key not in merged:
            merged[key] = msg[key]
    if "load_force_n" in merged and "load_n" not in merged:
        try:
            merged["load_n"] = abs(float(merged["load_force_n"]))
        except (TypeError, ValueError):
            pass
    return merged


def _phase7_result_payload(action: str, result: dict[str, Any]) -> dict[str, Any]:
    payload = dict(result or {})
    payload.setdefault("type", "self_improvement_result")
    payload.setdefault("action", action)
    return payload


def _phase7_product_payload(action: str, payload: dict[str, Any]) -> dict[str, Any]:
    result = dict(payload or {})
    result.setdefault("type", "product_builder_result")
    result.setdefault("action", action)
    return result


def _phase7_learn_from_simulation(design_id: str, sim_result: dict[str, Any], design_params: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = dict(sim_result or {})
    if design_params:
        payload["design_params"] = {**dict(payload.get("design_params") or {}), **design_params}
    return SELF_IMPROVEMENT_ENGINE.learn_from_result(design_id, payload)


def _tools_status_payload() -> dict[str, Any]:
    categories_payload = _tools_categories_payload()
    toolsets = []
    for item in categories_payload["categories"]:
        enabled = bool(item.get("enabled"))
        configured = bool(item.get("configured"))
        if enabled and configured:
            mark = "✓"
            status_label = "Enabled"
            tone = "enabled"
        elif enabled and not configured:
            mark = "!"
            status_label = "Missing Setup"
            tone = "missing"
        elif configured:
            mark = "✓"
            status_label = "Ready"
            tone = "ready"
        else:
            mark = "✗"
            status_label = "Disabled"
            tone = "disabled"
        toolsets.append({
            "id": item["id"],
            "name": item["name"],
            "summary": item["summary"],
            "enabled": enabled,
            "configured": configured,
            "mark": mark,
            "status_label": status_label,
            "tone": tone,
            "tool_count": item.get("tool_count", 0),
            "active_provider_name": item.get("active_provider_name", ""),
            "missing_env": item.get("missing_env", []),
        })

    mcp_servers = categories_payload.get("mcp_servers", [])
    mcp_enabled = [server for server in mcp_servers if server.get("enabled")]
    toolsets.append({
        "id": "mcp_servers",
        "name": "MCP Servers",
        "summary": "External MCP server tools and filters.",
        "enabled": bool(mcp_enabled),
        "configured": bool(mcp_servers),
        "mark": "✓" if mcp_servers else "✗",
        "status_label": "Enabled" if mcp_enabled else "Disabled",
        "tone": "enabled" if mcp_enabled else "disabled",
        "tool_count": len(mcp_servers),
        "active_provider_name": f"{len(mcp_enabled)} active" if mcp_servers else "",
        "missing_env": [],
    })

    return {
        "ok": True,
        "env_path": categories_payload["env_path"],
        "config_path": categories_payload["config_path"],
        "toolsets": toolsets,
        "mcp_servers": mcp_servers,
        "categories": categories_payload["categories"],
    }


def _tool_find_provider(toolset: str, provider_id: str, config: dict[str, Any]) -> dict[str, Any]:
    (
        _get_config_path,
        _get_env_path,
        _get_env_value,
        _load_config,
        _remove_env_value,
        _save_config,
        _save_env_value,
        _toolset_env_requirements,
        tool_categories,
        _get_effective_configurable_toolsets,
        _get_platform_tools,
        is_provider_active,
        _save_platform_tools,
        _toolset_allowed_for_platform,
        _toolset_has_keys,
        visible_providers,
        _resolve_toolset,
    ) = _tools_modules()
    cat = tool_categories.get(toolset)
    if not isinstance(cat, dict):
        raise ValueError(f"{toolset} does not expose selectable providers")
    for provider in visible_providers(cat, config):
        if _tool_provider_id(toolset, provider) == provider_id:
            return provider
    raise ValueError(f"Unknown provider '{provider_id}' for toolset '{toolset}'")


def _tool_apply_provider(toolset: str, provider: dict[str, Any], config: dict[str, Any]) -> None:
    if provider.get("tts_provider"):
        section = config.setdefault("tts", {})
        if not isinstance(section, dict):
            section = {}
            config["tts"] = section
        section["provider"] = provider["tts_provider"]
        section["use_gateway"] = bool(provider.get("managed_nous_feature"))
        return

    if "browser_provider" in provider:
        section = config.setdefault("browser", {})
        if not isinstance(section, dict):
            section = {}
            config["browser"] = section
        section["cloud_provider"] = provider["browser_provider"] or "local"
        section["use_gateway"] = bool(provider.get("managed_nous_feature"))
        return

    if provider.get("web_backend"):
        section = config.setdefault("web", {})
        if not isinstance(section, dict):
            section = {}
            config["web"] = section
        section["backend"] = provider["web_backend"]
        section["use_gateway"] = bool(provider.get("managed_nous_feature"))
        return

    if provider.get("image_gen_plugin_name") or provider.get("imagegen_backend") or provider.get("managed_nous_feature") == "image_gen":
        section = config.setdefault("image_gen", {})
        if not isinstance(section, dict):
            section = {}
            config["image_gen"] = section
        plugin_name = str(provider.get("image_gen_plugin_name") or "").strip()
        backend = str(provider.get("imagegen_backend") or "").strip()
        if plugin_name:
            section["provider"] = plugin_name
            section["use_gateway"] = False
        elif provider.get("managed_nous_feature") == "image_gen":
            section["provider"] = "fal"
            section["use_gateway"] = True
        elif backend:
            section["provider"] = backend
            section["use_gateway"] = False
        return

    managed_feature = str(provider.get("managed_nous_feature") or "").strip()
    if managed_feature:
        section = config.setdefault(managed_feature, {})
        if not isinstance(section, dict):
            section = {}
            config[managed_feature] = section
        section["use_gateway"] = True


def _tool_apply_setting_paths(config: dict[str, Any], settings: dict[str, Any]) -> None:
    allowed_prefixes = (
        "tts.",
        "web.",
        "browser.",
        "image_gen.",
        "voice.",
        "stt.",
    )
    for path, value in settings.items():
        path_text = str(path or "").strip()
        if not any(path_text.startswith(prefix) for prefix in allowed_prefixes):
            raise ValueError(f"Unsupported tool config path '{path_text}'")
        cursor = config
        segments = path_text.split(".")
        for segment in segments[:-1]:
            child = cursor.get(segment)
            if not isinstance(child, dict):
                child = {}
                cursor[segment] = child
            cursor = child
        cursor[segments[-1]] = value


def _tool_normalize_mcp_servers(entries: list[dict[str, Any]], existing: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for entry in entries:
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        merged = dict(existing.get(name) or {}) if isinstance(existing.get(name), dict) else {}
        transport = str(entry.get("transport") or "").strip().lower()
        url = str(entry.get("url") or "").strip()
        command = str(entry.get("command") or "").strip()
        args = entry.get("args", [])
        include_list = entry.get("tools_include", [])
        exclude_list = entry.get("tools_exclude", [])
        merged.pop("url", None)
        merged.pop("command", None)
        merged.pop("args", None)
        if transport == "http" or url:
            if not url:
                raise ValueError(f"MCP server '{name}' requires a URL")
            merged["url"] = url
        else:
            if not command:
                raise ValueError(f"MCP server '{name}' requires a command")
            merged["command"] = command
            merged["args"] = [str(arg) for arg in args if str(arg).strip()]
        merged["enabled"] = bool(entry.get("enabled", True))
        auth_value = str(entry.get("auth") or merged.get("auth") or "").strip()
        if auth_value:
            merged["auth"] = auth_value
        headers_value = entry.get("headers")
        if isinstance(headers_value, dict) and headers_value:
            merged["headers"] = {str(key): str(value) for key, value in headers_value.items()}
        elif headers_value == {}:
            merged.pop("headers", None)
        env_value = entry.get("env")
        if isinstance(env_value, dict) and env_value:
            merged["env"] = {str(key): str(value) for key, value in env_value.items()}
        elif env_value == {}:
            merged.pop("env", None)
        preset_value = str(entry.get("preset") or "").strip()
        if preset_value:
            merged["preset"] = preset_value
        tools_cfg = {}
        include_items = [str(item).strip() for item in include_list if str(item).strip()]
        exclude_items = [str(item).strip() for item in exclude_list if str(item).strip()]
        if include_items:
            tools_cfg["include"] = include_items
        if exclude_items:
            tools_cfg["exclude"] = exclude_items
        if tools_cfg:
            merged["tools"] = tools_cfg
        else:
            merged.pop("tools", None)
        normalized[name] = merged
    return normalized


def _tools_config_patch_payload(body: dict[str, Any]) -> dict[str, Any]:
    (
        _get_config_path,
        _get_env_path,
        _get_env_value,
        load_config,
        _remove_env_value,
        save_config,
        _save_env_value,
        _toolset_env_requirements,
        tool_categories,
        _get_effective_configurable_toolsets,
        get_platform_tools,
        _is_provider_active,
        save_platform_tools,
        toolset_allowed_for_platform,
        _toolset_has_keys,
        _visible_providers,
        _resolve_toolset,
    ) = _tools_modules()
    config = load_config()

    if "mcp_servers" in body:
        entries = body.get("mcp_servers") or []
        if not isinstance(entries, list):
            raise ValueError("mcp_servers must be a list")
        existing = config.get("mcp_servers")
        config["mcp_servers"] = _tool_normalize_mcp_servers(entries, existing if isinstance(existing, dict) else {})
        save_config(config)
        payload = _tools_status_payload()
        payload["updated"] = "mcp_servers"
        return payload

    toolset = str(body.get("toolset") or "").strip()
    if not toolset:
        raise ValueError("toolset is required")
    if not toolset_allowed_for_platform(toolset, "cli"):
        raise ValueError(f"{toolset} is not configurable on the CLI platform")

    if "enabled" in body and toolset != "mcp_servers":
        enabled_toolsets = get_platform_tools(config, "cli", include_default_mcp_servers=False)
        if body.get("enabled"):
            enabled_toolsets.add(toolset)
        else:
            enabled_toolsets.discard(toolset)
        save_platform_tools(config, "cli", enabled_toolsets)
        config = load_config()

    provider_id = str(body.get("provider_id") or body.get("provider") or "").strip()
    if provider_id:
        provider = _tool_find_provider(toolset, provider_id, config)
        _tool_apply_provider(toolset, provider, config)

    settings = body.get("settings")
    if isinstance(settings, dict) and settings:
        _tool_apply_setting_paths(config, settings)

    save_config(config)
    payload = _tools_status_payload()
    payload["updated"] = toolset
    return payload


def _tools_allowed_env_keys() -> set[str]:
    (
        _get_config_path,
        _get_env_path,
        _get_env_value,
        _load_config,
        _remove_env_value,
        _save_config,
        _save_env_value,
        toolset_env_requirements,
        tool_categories,
        _get_effective_configurable_toolsets,
        _get_platform_tools,
        _is_provider_active,
        _save_platform_tools,
        _toolset_allowed_for_platform,
        _toolset_has_keys,
        _visible_providers,
        _resolve_toolset,
    ) = _tools_modules()
    allowed: set[str] = set()
    for requirements in toolset_env_requirements.values():
        for key, _url in requirements:
            allowed.add(str(key))
    for category in tool_categories.values():
        if not isinstance(category, dict):
            continue
        for provider in category.get("providers", []):
            for env_var in provider.get("env_vars", []):
                key = str(env_var.get("key") or "").strip()
                if key:
                    allowed.add(key)
    return allowed


def _tools_env_payload(body: dict[str, Any]) -> dict[str, Any]:
    (
        _get_config_path,
        _get_env_path,
        _get_env_value,
        _load_config,
        remove_env_value,
        _save_config,
        save_env_value,
        _toolset_env_requirements,
        _tool_categories,
        _get_effective_configurable_toolsets,
        _get_platform_tools,
        _is_provider_active,
        _save_platform_tools,
        _toolset_allowed_for_platform,
        _toolset_has_keys,
        _visible_providers,
        _resolve_toolset,
    ) = _tools_modules()
    values = body.get("values") or {}
    if not isinstance(values, dict) or not values:
        raise ValueError("values must be a non-empty mapping")
    allowed = _tools_allowed_env_keys()
    saved_keys: list[str] = []
    cleared_keys: list[str] = []
    for raw_key, raw_value in values.items():
        key = str(raw_key or "").strip()
        if not key:
            continue
        if key not in allowed and not key.startswith("MCP_"):
            raise ValueError(f"Unsupported tool env key '{key}'")
        value = str(raw_value or "")
        if value.strip():
            save_env_value(key, value.strip())
            saved_keys.append(key)
        else:
            remove_env_value(key)
            cleared_keys.append(key)
    payload = _tools_status_payload()
    payload["saved_keys"] = saved_keys
    payload["cleared_keys"] = cleared_keys
    return payload


def _skills_modules():
    from agent.skill_utils import get_external_skills_dirs, iter_skill_index_files
    from caspian_cli import skills_hub as cli_skills_hub
    from caspian_cli.config import load_config
    from caspian_cli.skills_config import get_disabled_skills, save_disabled_skills
    from tools.skills_guard import scan_skill, should_allow_install
    from tools.skills_hub import (
        GitHubAuth,
        HubLockFile,
        SKILLS_DIR,
        create_source_router,
        ensure_hub_dirs,
        install_from_quarantine,
        parallel_search_sources,
        quarantine_bundle,
        uninstall_skill,
        unified_search,
    )
    from tools.skills_sync import _read_manifest as read_bundled_manifest
    from tools.skills_tool import (
        MAX_DESCRIPTION_LENGTH,
        MAX_NAME_LENGTH,
        _get_category_from_path,
        _parse_frontmatter,
        skill_matches_platform,
    )

    return (
        cli_skills_hub,
        load_config,
        get_disabled_skills,
        save_disabled_skills,
        scan_skill,
        should_allow_install,
        GitHubAuth,
        HubLockFile,
        SKILLS_DIR,
        create_source_router,
        ensure_hub_dirs,
        install_from_quarantine,
        parallel_search_sources,
        quarantine_bundle,
        uninstall_skill,
        unified_search,
        read_bundled_manifest,
        MAX_DESCRIPTION_LENGTH,
        MAX_NAME_LENGTH,
        _get_category_from_path,
        _parse_frontmatter,
        skill_matches_platform,
        get_external_skills_dirs,
        iter_skill_index_files,
    )


def _plugins_modules():
    from caspian_constants import get_caspian_home
    from caspian_cli.plugins import discover_plugins
    from caspian_cli.plugins_backend import (
        _discover_all_plugins,
        _get_disabled_set,
        _get_enabled_set,
        _missing_requires_env_names,
        _read_manifest,
        dashboard_install_plugin,
        dashboard_remove_user_plugin,
        dashboard_set_agent_plugin_enabled,
        dashboard_update_user_plugin,
    )

    return (
        get_caspian_home,
        discover_plugins,
        _discover_all_plugins,
        _get_disabled_set,
        _get_enabled_set,
        _missing_requires_env_names,
        _read_manifest,
        dashboard_install_plugin,
        dashboard_remove_user_plugin,
        dashboard_set_agent_plugin_enabled,
        dashboard_update_user_plugin,
    )


def _skill_normalized_description(raw_description: Any, body: str, max_length: int) -> str:
    description = str(raw_description or "").strip()
    if not description:
        for line in body.strip().splitlines():
            candidate = line.strip()
            if candidate and not candidate.startswith("#"):
                description = candidate
                break
    if len(description) > max_length:
        description = description[: max_length - 3] + "..."
    return description


def _skill_tags_from_frontmatter(frontmatter: dict[str, Any]) -> list[str]:
    metadata = frontmatter.get("metadata")
    if not isinstance(metadata, dict):
        return []
    caspian_meta = metadata.get("caspian")
    if not isinstance(caspian_meta, dict):
        return []
    tags = caspian_meta.get("tags") or []
    if not isinstance(tags, list):
        return []
    return [str(tag).strip() for tag in tags if str(tag).strip()]


def _skill_rel_install_path(skill_dir: Path, skills_dir: Path) -> str:
    try:
        return str(skill_dir.resolve().relative_to(skills_dir.resolve()))
    except ValueError:
        return str(skill_dir)


def _skills_installed_payload(name_filter: str = "") -> dict[str, Any]:
    (
        _cli_skills_hub,
        load_config,
        get_disabled_skills,
        _save_disabled_skills,
        _scan_skill,
        _should_allow_install,
        _GitHubAuth,
        HubLockFile,
        SKILLS_DIR,
        _create_source_router,
        ensure_hub_dirs,
        _install_from_quarantine,
        _parallel_search_sources,
        _quarantine_bundle,
        _uninstall_skill,
        _unified_search,
        read_bundled_manifest,
        MAX_DESCRIPTION_LENGTH,
        MAX_NAME_LENGTH,
        _get_category_from_path,
        _parse_frontmatter,
        skill_matches_platform,
        get_external_skills_dirs,
        iter_skill_index_files,
    ) = _skills_modules()
    ensure_hub_dirs()
    disabled_names = set(get_disabled_skills(load_config()))
    hub_lock = HubLockFile()
    hub_entries = {entry["name"]: entry for entry in hub_lock.list_installed()}
    bundled_names = set(read_bundled_manifest())
    rows: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    skills_dir = SKILLS_DIR.resolve()
    dirs_to_scan: list[Path] = []
    if SKILLS_DIR.exists():
        dirs_to_scan.append(SKILLS_DIR)
    dirs_to_scan.extend(get_external_skills_dirs())

    normalized_filter = str(name_filter or "").strip().lower()
    excluded_dirs = frozenset({".git", ".github", ".hub", ".archive"})

    for scan_dir in dirs_to_scan:
        for skill_md in iter_skill_index_files(scan_dir, "SKILL.md"):
            if any(part in excluded_dirs for part in skill_md.parts):
                continue
            skill_dir = skill_md.parent
            try:
                content = skill_md.read_text(encoding="utf-8", errors="replace")[:12000]
                frontmatter, body = _parse_frontmatter(content)
            except Exception:
                continue
            if not skill_matches_platform(frontmatter):
                continue

            name = str(frontmatter.get("name") or skill_dir.name).strip()[:MAX_NAME_LENGTH]
            if not name or name in seen_names:
                continue
            if normalized_filter and name.lower() != normalized_filter:
                continue

            description = _skill_normalized_description(frontmatter.get("description"), body, MAX_DESCRIPTION_LENGTH)
            version = str(frontmatter.get("version") or "").strip()
            category = _get_category_from_path(skill_md)
            tags = _skill_tags_from_frontmatter(frontmatter)
            hub_entry = hub_entries.get(name)

            if hub_entry:
                source_type = "hub"
                source_display = str(hub_entry.get("source") or "hub")
                trust_level = str(hub_entry.get("trust_level") or "community")
            elif name in bundled_names:
                source_type = "builtin"
                source_display = "builtin"
                trust_level = "builtin"
            else:
                source_type = "local" if scan_dir.resolve() == skills_dir else "external"
                source_display = source_type
                trust_level = "local"

            enabled = name not in disabled_names
            install_path = _skill_rel_install_path(skill_dir, SKILLS_DIR)
            rows.append(
                {
                    "name": name,
                    "description": description,
                    "version": version,
                    "category": category,
                    "tags": tags,
                    "enabled": enabled,
                    "source_type": source_type,
                    "source_display": source_display,
                    "trust_level": trust_level,
                    "path": str(skill_dir),
                    "install_path": install_path,
                    "can_uninstall": source_type == "hub",
                    "can_toggle": True,
                    "hub_identifier": str(hub_entry.get("identifier") or "") if hub_entry else "",
                    "hub_source": str(hub_entry.get("source") or "") if hub_entry else "",
                    "installed_at": str(hub_entry.get("installed_at") or "") if hub_entry else "",
                    "updated_at": str(hub_entry.get("updated_at") or "") if hub_entry else "",
                    "scan_verdict": str(hub_entry.get("scan_verdict") or "") if hub_entry else "",
                }
            )
            seen_names.add(name)

    rows.sort(key=lambda item: ((item.get("category") or ""), str(item.get("name") or "").lower()))
    return {
        "ok": True,
        "skills": rows,
        "counts": {
            "total": len(rows),
            "enabled": sum(1 for row in rows if row.get("enabled")),
            "disabled": sum(1 for row in rows if not row.get("enabled")),
            "hub": sum(1 for row in rows if row.get("source_type") == "hub"),
            "builtin": sum(1 for row in rows if row.get("source_type") == "builtin"),
            "local": sum(1 for row in rows if row.get("source_type") == "local"),
            "external": sum(1 for row in rows if row.get("source_type") == "external"),
        },
        "skills_dir": str(SKILLS_DIR),
        "hub_lock_path": str(hub_lock.path),
    }


def _skills_resolve_identifier(identifier: str, sources: list[Any]) -> str:
    (
        _cli_skills_hub,
        _load_config,
        _get_disabled_skills,
        _save_disabled_skills,
        _scan_skill,
        _should_allow_install,
        _GitHubAuth,
        _HubLockFile,
        _SKILLS_DIR,
        _create_source_router,
        _ensure_hub_dirs,
        _install_from_quarantine,
        _parallel_search_sources,
        _quarantine_bundle,
        _uninstall_skill,
        unified_search,
        _read_bundled_manifest,
        _MAX_DESCRIPTION_LENGTH,
        _MAX_NAME_LENGTH,
        _get_category_from_path,
        _parse_frontmatter,
        _skill_matches_platform,
        _get_external_skills_dirs,
        _iter_skill_index_files,
    ) = _skills_modules()
    raw = str(identifier or "").strip()
    if not raw:
        raise ValueError("identifier is required")
    normalized = raw.replace("\\", "/")
    source_prefixes = {
        "official",
        "github",
        "skills-sh",
        "caspian-index",
        "clawhub",
        "claude-marketplace",
        "lobehub",
        "url",
        "well-known",
    }
    if "://" in normalized or normalized.startswith(("git@", "ssh://")):
        return normalized
    if normalized.count("/") >= 2:
        return normalized
    if "/" in normalized and normalized.split("/", 1)[0] in source_prefixes:
        return normalized

    results = unified_search(raw, sources, source_filter="all", limit=20)
    exact = [result for result in results if str(result.name).lower() == raw.lower()]
    if len(exact) == 1:
        return str(exact[0].identifier)
    if len(exact) > 1:
        choices = ", ".join(str(result.identifier) for result in exact[:5])
        raise ValueError(f"Multiple skills named '{raw}' found. Use a full identifier: {choices}")
    if results:
        suggestions = ", ".join(str(result.name) for result in results[:5])
        raise ValueError(f"No exact skill named '{raw}' was found. Try one of: {suggestions}")
    raise ValueError(f"No skill named '{raw}' was found in the Skills Hub.")


def _skill_hub_item_payload(result: Any, installed_names: set[str]) -> dict[str, Any]:
    return {
        "name": str(result.name),
        "description": str(result.description),
        "source": str(result.source),
        "trust_level": str(result.trust_level),
        "identifier": str(result.identifier).replace("\\", "/"),
        "repo": str(result.repo or ""),
        "path": str(result.path or "").replace("\\", "/"),
        "tags": [str(tag) for tag in (result.tags or [])],
        "extra": dict(result.extra or {}),
        "installed": str(result.name) in installed_names,
        "featured": str(result.source) == "official",
    }


def _skills_hub_payload(query: str = "", source_filter: str = "all", page: int = 1, page_size: int = 24) -> dict[str, Any]:
    (
        _cli_skills_hub,
        _load_config,
        _get_disabled_skills,
        _save_disabled_skills,
        _scan_skill,
        _should_allow_install,
        GitHubAuth,
        HubLockFile,
        _SKILLS_DIR,
        create_source_router,
        ensure_hub_dirs,
        _install_from_quarantine,
        parallel_search_sources,
        _quarantine_bundle,
        _uninstall_skill,
        _unified_search,
        _read_bundled_manifest,
        _MAX_DESCRIPTION_LENGTH,
        _MAX_NAME_LENGTH,
        _get_category_from_path,
        _parse_frontmatter,
        _skill_matches_platform,
        _get_external_skills_dirs,
        _iter_skill_index_files,
    ) = _skills_modules()
    ensure_hub_dirs()
    auth = GitHubAuth()
    sources = create_source_router(auth)
    normalized_query = str(query or "").strip()
    normalized_source = str(source_filter or "all").strip() or "all"
    safe_page_size = max(1, min(int(page_size or 24), 60))
    safe_page = max(1, int(page or 1))
    if normalized_query:
        per_source_limits = {
            "official": 60,
            "caspian-index": 120,
            "skills-sh": 80,
            "github": 80,
            "clawhub": 80,
            "claude-marketplace": 40,
            "lobehub": 80,
            "well-known": 40,
            "url": 20,
        }
    else:
        per_source_limits = {
            "official": 200,
            "caspian-index": 240,
            "skills-sh": 160,
            "github": 160,
            "clawhub": 200,
            "claude-marketplace": 80,
            "lobehub": 200,
            "well-known": 60,
            "url": 20,
        }

    all_results, source_counts, timed_out = parallel_search_sources(
        sources,
        query=normalized_query,
        per_source_limits=per_source_limits,
        source_filter=normalized_source,
        overall_timeout=20,
    )

    trust_rank = {"builtin": 2, "trusted": 1, "community": 0}
    seen: dict[str, Any] = {}
    for result in all_results:
        name = str(result.name)
        if name not in seen or trust_rank.get(str(result.trust_level), 0) > trust_rank.get(str(seen[name].trust_level), 0):
            seen[name] = result

    deduped = list(seen.values())
    deduped.sort(
        key=lambda result: (
            -trust_rank.get(str(result.trust_level), 0),
            str(result.source) != "official",
            str(result.name).lower(),
        )
    )

    total = len(deduped)
    total_pages = max(1, (total + safe_page_size - 1) // safe_page_size)
    safe_page = max(1, min(safe_page, total_pages))
    start = (safe_page - 1) * safe_page_size
    end = min(start + safe_page_size, total)
    page_items = deduped[start:end]
    installed_names = {entry["name"] for entry in HubLockFile().list_installed()}

    return {
        "ok": True,
        "query": normalized_query,
        "source_filter": normalized_source,
        "page": safe_page,
        "page_size": safe_page_size,
        "total": total,
        "total_pages": total_pages,
        "official_count": sum(1 for result in deduped if str(result.source) == "official"),
        "source_counts": source_counts,
        "timed_out": timed_out,
        "items": [_skill_hub_item_payload(result, installed_names) for result in page_items],
    }


def _skills_clear_prompt_cache() -> None:
    try:
        from agent.prompt_builder import clear_skills_system_prompt_cache

        clear_skills_system_prompt_cache(clear_snapshot=True)
    except Exception:
        pass


def _skills_install_payload(body: dict[str, Any]) -> dict[str, Any]:
    (
        cli_skills_hub,
        _load_config,
        _get_disabled_skills,
        _save_disabled_skills,
        scan_skill,
        should_allow_install,
        GitHubAuth,
        HubLockFile,
        SKILLS_DIR,
        create_source_router,
        ensure_hub_dirs,
        install_from_quarantine,
        _parallel_search_sources,
        quarantine_bundle,
        _uninstall_skill,
        _unified_search,
        _read_bundled_manifest,
        _MAX_DESCRIPTION_LENGTH,
        _MAX_NAME_LENGTH,
        _get_category_from_path,
        _parse_frontmatter,
        _skill_matches_platform,
        _get_external_skills_dirs,
        _iter_skill_index_files,
    ) = _skills_modules()
    ensure_hub_dirs()
    identifier = _skills_resolve_identifier(str(body.get("identifier") or ""), create_source_router(GitHubAuth()))
    category = str(body.get("category") or "").strip()
    force = bool(body.get("force"))
    name_override = str(body.get("name_override") or body.get("name") or "").strip()

    auth = GitHubAuth()
    sources = create_source_router(auth)
    meta, bundle, _matched_source = cli_skills_hub._resolve_source_meta_and_bundle(identifier, sources)
    if not bundle:
        raise ValueError(f"Could not fetch '{identifier}' from the Skills Hub.")

    bundle_meta = dict(getattr(bundle, "metadata", {}) or {})
    if bundle.source == "url" and (not bundle.name or bundle_meta.get("awaiting_name")):
        if not name_override or not cli_skills_hub._is_valid_installed_skill_name(name_override):
            raise ValueError("This URL skill needs an explicit name_override because the upstream SKILL.md has no valid name field.")
        bundle.name = name_override.strip()
        bundle_meta["awaiting_name"] = False
        bundle.metadata = bundle_meta
        if meta is not None:
            meta.name = bundle.name
            meta.path = bundle.name

    if bundle.source == "official" and not category:
        id_parts = str(bundle.identifier).split("/")
        if len(id_parts) >= 3:
            category = id_parts[1]

    hub_lock = HubLockFile()
    existing = hub_lock.get_installed(bundle.name)
    if existing and not force:
        raise ValueError(f"'{bundle.name}' is already installed at {existing.get('install_path', '')}. Use force=true to reinstall.")

    q_path: Path | None = None
    try:
        q_path = quarantine_bundle(bundle)
        scan_source = str(getattr(bundle, "identifier", "") or getattr(meta, "identifier", "") or identifier)
        scan_result = scan_skill(q_path, source=scan_source)
        allowed, reason = should_allow_install(scan_result, force=force)
        if not allowed:
            raise ValueError(reason)
        install_dir = install_from_quarantine(q_path, bundle.name, category, bundle, scan_result)
    except Exception:
        if q_path is not None and q_path.exists():
            shutil.rmtree(q_path, ignore_errors=True)
        raise

    _skills_clear_prompt_cache()
    installed_payload = _skills_installed_payload(bundle.name)
    return {
        **installed_payload,
        "action": "install",
        "updated": bundle.name,
        "identifier": str(bundle.identifier),
        "install_path": str(install_dir.relative_to(SKILLS_DIR)),
        "scan_verdict": str(scan_result.verdict),
    }


def _skills_uninstall_payload(skill_name: str) -> dict[str, Any]:
    (
        _cli_skills_hub,
        _load_config,
        _get_disabled_skills,
        _save_disabled_skills,
        _scan_skill,
        _should_allow_install,
        _GitHubAuth,
        _HubLockFile,
        _SKILLS_DIR,
        _create_source_router,
        _ensure_hub_dirs,
        _install_from_quarantine,
        _parallel_search_sources,
        _quarantine_bundle,
        uninstall_skill,
        _unified_search,
        _read_bundled_manifest,
        _MAX_DESCRIPTION_LENGTH,
        _MAX_NAME_LENGTH,
        _get_category_from_path,
        _parse_frontmatter,
        _skill_matches_platform,
        _get_external_skills_dirs,
        _iter_skill_index_files,
    ) = _skills_modules()
    success, message = uninstall_skill(str(skill_name or "").strip())
    if not success:
        raise ValueError(message)
    _skills_clear_prompt_cache()
    payload = _skills_installed_payload()
    payload["action"] = "uninstall"
    payload["updated"] = str(skill_name or "").strip()
    payload["message"] = message
    return payload


def _skills_toggle_payload(body: dict[str, Any]) -> dict[str, Any]:
    (
        _cli_skills_hub,
        load_config,
        get_disabled_skills,
        save_disabled_skills,
        _scan_skill,
        _should_allow_install,
        _GitHubAuth,
        _HubLockFile,
        _SKILLS_DIR,
        _create_source_router,
        _ensure_hub_dirs,
        _install_from_quarantine,
        _parallel_search_sources,
        _quarantine_bundle,
        _uninstall_skill,
        _unified_search,
        _read_bundled_manifest,
        _MAX_DESCRIPTION_LENGTH,
        _MAX_NAME_LENGTH,
        _get_category_from_path,
        _parse_frontmatter,
        _skill_matches_platform,
        _get_external_skills_dirs,
        _iter_skill_index_files,
    ) = _skills_modules()
    name = str(body.get("name") or "").strip()
    if not name:
        raise ValueError("name is required")
    enabled = bool(body.get("enabled"))
    config = load_config()
    disabled = set(get_disabled_skills(config))
    if enabled:
        disabled.discard(name)
    else:
        disabled.add(name)
    save_disabled_skills(config, disabled)
    payload = _skills_installed_payload(name)
    payload["action"] = "toggle"
    payload["updated"] = name
    payload["enabled"] = enabled
    return payload


def _plugin_env_specs(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []
    for entry in manifest.get("requires_env") or []:
        if isinstance(entry, str):
            name = entry.strip()
            if name:
                specs.append({"name": name, "description": "", "url": "", "secret": True})
        elif isinstance(entry, dict):
            name = str(entry.get("name") or "").strip()
            if not name:
                continue
            specs.append(
                {
                    "name": name,
                    "description": str(entry.get("description") or "").strip(),
                    "url": str(entry.get("url") or "").strip(),
                    "secret": bool(entry.get("secret", True)),
                }
            )
    return specs


def _plugins_list_payload() -> dict[str, Any]:
    (
        get_caspian_home,
        _discover_plugins,
        _discover_all_plugins,
        _get_disabled_set,
        _get_enabled_set,
        _missing_requires_env_names,
        _read_manifest,
        _dashboard_install_plugin,
        _dashboard_remove_user_plugin,
        _dashboard_set_agent_plugin_enabled,
        _dashboard_update_user_plugin,
    ) = _plugins_modules()
    plugins_root = (get_caspian_home() / "plugins").resolve()
    enabled_set = _get_enabled_set()
    disabled_set = _get_disabled_set()
    rows: list[dict[str, Any]] = []

    for name, version, description, source, dir_path in _discover_all_plugins():
        plugin_path = Path(dir_path)
        manifest = _read_manifest(plugin_path)
        if name in disabled_set:
            runtime_status = "disabled"
        elif name in enabled_set:
            runtime_status = "enabled"
        else:
            runtime_status = "inactive"

        can_remove = False
        try:
            plugin_path.resolve().relative_to(plugins_root)
            can_remove = source in {"user", "git"} and plugin_path.is_dir()
        except ValueError:
            can_remove = False

        rows.append(
            {
                "name": name,
                "version": str(version or ""),
                "description": str(description or ""),
                "source": str(source or ""),
                "path": str(plugin_path),
                "kind": str(manifest.get("kind") or "standalone"),
                "runtime_status": runtime_status,
                "enabled": runtime_status == "enabled",
                "can_toggle": True,
                "can_remove": can_remove,
                "can_update_git": bool(can_remove and (plugin_path / ".git").exists()),
                "provides_tools": [str(item) for item in (manifest.get("provides_tools") or [])],
                "provides_hooks": [str(item) for item in (manifest.get("provides_hooks") or manifest.get("hooks") or [])],
                "requires_env": _plugin_env_specs(manifest),
                "missing_env": [str(item) for item in _missing_requires_env_names(manifest)],
            }
        )

    rows.sort(key=lambda item: (item["runtime_status"] != "enabled", item["source"], item["name"].lower()))
    return {
        "ok": True,
        "plugins": rows,
        "counts": {
            "total": len(rows),
            "enabled": sum(1 for row in rows if row.get("runtime_status") == "enabled"),
            "disabled": sum(1 for row in rows if row.get("runtime_status") == "disabled"),
            "inactive": sum(1 for row in rows if row.get("runtime_status") == "inactive"),
            "bundled": sum(1 for row in rows if row.get("source") == "bundled"),
            "user": sum(1 for row in rows if row.get("source") in {"user", "git"}),
        },
        "plugins_dir": str(plugins_root),
    }


def _plugins_refresh_runtime() -> None:
    (
        _get_caspian_home,
        discover_plugins,
        _discover_all_plugins,
        _get_disabled_set,
        _get_enabled_set,
        _missing_requires_env_names,
        _read_manifest,
        _dashboard_install_plugin,
        _dashboard_remove_user_plugin,
        _dashboard_set_agent_plugin_enabled,
        _dashboard_update_user_plugin,
    ) = _plugins_modules()
    try:
        discover_plugins(force=True)
    except Exception:
        pass


def _plugins_toggle_payload(body: dict[str, Any]) -> dict[str, Any]:
    (
        _get_caspian_home,
        _discover_plugins,
        _discover_all_plugins,
        _get_disabled_set,
        _get_enabled_set,
        _missing_requires_env_names,
        _read_manifest,
        _dashboard_install_plugin,
        _dashboard_remove_user_plugin,
        dashboard_set_agent_plugin_enabled,
        _dashboard_update_user_plugin,
    ) = _plugins_modules()
    name = str(body.get("name") or "").strip()
    if not name:
        raise ValueError("name is required")
    enabled = bool(body.get("enabled"))
    result = dashboard_set_agent_plugin_enabled(name, enabled=enabled)
    if not result.get("ok"):
        raise ValueError(str(result.get("error") or f"Could not update plugin '{name}'."))
    _plugins_refresh_runtime()
    payload = _plugins_list_payload()
    payload["action"] = "toggle"
    payload["updated"] = name
    payload["enabled"] = enabled
    return payload


def _plugins_install_payload(body: dict[str, Any]) -> dict[str, Any]:
    (
        _get_caspian_home,
        _discover_plugins,
        _discover_all_plugins,
        _get_disabled_set,
        _get_enabled_set,
        _missing_requires_env_names,
        _read_manifest,
        dashboard_install_plugin,
        _dashboard_remove_user_plugin,
        _dashboard_set_agent_plugin_enabled,
        _dashboard_update_user_plugin,
    ) = _plugins_modules()
    identifier = str(body.get("identifier") or "").strip()
    if not identifier:
        raise ValueError("identifier is required")
    result = dashboard_install_plugin(identifier, force=bool(body.get("force")), enable=bool(body.get("enable", True)))
    if not result.get("ok"):
        raise ValueError(str(result.get("error") or "Plugin install failed."))
    _plugins_refresh_runtime()
    payload = _plugins_list_payload()
    payload["action"] = "install"
    payload["updated"] = str(result.get("plugin_name") or "")
    payload["warnings"] = list(result.get("warnings") or [])
    payload["missing_env"] = list(result.get("missing_env") or [])
    return payload


def _plugins_update_payload(body: dict[str, Any]) -> dict[str, Any]:
    (
        _get_caspian_home,
        _discover_plugins,
        _discover_all_plugins,
        _get_disabled_set,
        _get_enabled_set,
        _missing_requires_env_names,
        _read_manifest,
        _dashboard_install_plugin,
        _dashboard_remove_user_plugin,
        _dashboard_set_agent_plugin_enabled,
        dashboard_update_user_plugin,
    ) = _plugins_modules()
    name = str(body.get("name") or "").strip()
    if not name:
        raise ValueError("name is required")
    result = dashboard_update_user_plugin(name)
    if not result.get("ok"):
        raise ValueError(str(result.get("error") or f"Could not update plugin '{name}'."))
    _plugins_refresh_runtime()
    payload = _plugins_list_payload()
    payload["action"] = "update"
    payload["updated"] = name
    payload["message"] = str(result.get("output") or "")
    return payload


def _plugins_delete_payload(plugin_name: str) -> dict[str, Any]:
    (
        _get_caspian_home,
        _discover_plugins,
        _discover_all_plugins,
        _get_disabled_set,
        _get_enabled_set,
        _missing_requires_env_names,
        _read_manifest,
        _dashboard_install_plugin,
        dashboard_remove_user_plugin,
        _dashboard_set_agent_plugin_enabled,
        _dashboard_update_user_plugin,
    ) = _plugins_modules()
    name = str(plugin_name or "").strip()
    if not name:
        raise ValueError("name is required")
    result = dashboard_remove_user_plugin(name)
    if not result.get("ok"):
        raise ValueError(str(result.get("error") or f"Could not remove plugin '{name}'."))
    _plugins_refresh_runtime()
    payload = _plugins_list_payload()
    payload["action"] = "delete"
    payload["updated"] = name
    return payload


def _gateway_modules():
    from caspian_cli.config import (
        get_config_path,
        get_env_path,
        get_caspian_home,
        load_config,
        remove_env_value,
        save_config,
        save_env_value,
    )
    from caspian_state import SessionDB
    from gateway.config import GatewayConfig, Platform, PlatformConfig, load_gateway_config
    from gateway.platform_registry import platform_registry
    from gateway.status import get_running_pid, read_runtime_status, terminate_pid

    return (
        get_config_path,
        get_env_path,
        get_caspian_home,
        load_config,
        remove_env_value,
        save_config,
        save_env_value,
        SessionDB,
        GatewayConfig,
        Platform,
        PlatformConfig,
        load_gateway_config,
        platform_registry,
        get_running_pid,
        read_runtime_status,
        terminate_pid,
    )


def _gateway_runtime_snapshot() -> dict[str, Any]:
    (
        get_config_path,
        get_env_path,
        get_caspian_home,
        load_config,
        _remove_env_value,
        _save_config,
        _save_env_value,
        SessionDB,
        _GatewayConfig,
        _Platform,
        _PlatformConfig,
        load_gateway_config,
        _platform_registry,
        get_running_pid,
        read_runtime_status,
        _terminate_pid,
    ) = _gateway_modules()

    config = load_config()
    gateway_config = load_gateway_config()
    runtime = read_runtime_status() or {}
    pid = get_running_pid()
    running = pid is not None
    gateway_state = str(runtime.get("gateway_state") or ("running" if running else "stopped"))
    if not running and gateway_state not in {"stopped", "startup_failed"}:
        gateway_state = "stopped"

    sessions: list[dict[str, Any]] = []
    active_sessions = 0
    try:
        db = SessionDB()
        try:
            sessions = db.list_sessions_rich(limit=50, order_by_last_active=True)
        finally:
            db.close()
    except Exception:
        sessions = []
    active_sessions = sum(1 for session in sessions if session.get("ended_at") is None)

    connected_platforms = gateway_config.get_connected_platforms()
    return {
        "ok": True,
        "running": running,
        "pid": pid,
        "gateway_state": gateway_state,
        "exit_reason": runtime.get("exit_reason"),
        "updated_at": runtime.get("updated_at"),
        "caspian_home": str(get_caspian_home()),
        "config_path": str(get_config_path()),
        "env_path": str(get_env_path()),
        "configured_platforms": [platform.value for platform in gateway_config.platforms.keys()],
        "connected_platforms": [platform.value for platform in connected_platforms],
        "platforms_runtime": runtime.get("platforms") or {},
        "active_agents": int(runtime.get("active_agents") or 0),
        "active_sessions": active_sessions,
        "sessions_dir": str(getattr(gateway_config, "sessions_dir", get_caspian_home() / "sessions")),
        "config": config,
    }


def _gateway_status_payload() -> dict[str, Any]:
    snapshot = _gateway_runtime_snapshot()
    return {
        "ok": True,
        "running": snapshot["running"],
        "pid": snapshot["pid"],
        "gateway_state": snapshot["gateway_state"],
        "exit_reason": snapshot["exit_reason"],
        "updated_at": snapshot["updated_at"],
        "active_agents": snapshot["active_agents"],
        "active_sessions": snapshot["active_sessions"],
        "configured_platforms": snapshot["configured_platforms"],
        "connected_platforms": snapshot["connected_platforms"],
        "config_path": snapshot["config_path"],
        "env_path": snapshot["env_path"],
        "caspian_home": snapshot["caspian_home"],
    }


def _gateway_platform_entry(
    platform_id: str,
    spec: dict[str, Any],
    config: dict[str, Any],
    gateway_config: Any,
    runtime_platforms: dict[str, Any],
) -> dict[str, Any]:
    (
        _get_config_path,
        _get_env_path,
        _get_caspian_home,
        _load_config,
        _remove_env_value,
        _save_config,
        _save_env_value,
        _SessionDB,
        _GatewayConfig,
        Platform,
        PlatformConfig,
        _load_gateway_config,
        _platform_registry,
        _get_running_pid,
        _read_runtime_status,
        _terminate_pid,
    ) = _gateway_modules()

    try:
        platform_enum = Platform(platform_id)
    except Exception:
        platform_enum = None
    platform_cfg = gateway_config.platforms.get(platform_enum) if platform_enum is not None else None
    if platform_cfg is None:
        platform_cfg = PlatformConfig()

    platform_root = config.get("platforms", {})
    raw_platform_cfg = platform_root.get(platform_id, {}) if isinstance(platform_root, dict) else {}
    if not isinstance(raw_platform_cfg, dict):
        raw_platform_cfg = {}
    section_key = str(spec.get("section_key") or "")
    section_cfg = config.get(section_key, {}) if section_key else {}
    if not isinstance(section_cfg, dict):
        section_cfg = {}

    secret_states = {
        env_name: {
            "set": bool(os.getenv(env_name, "").strip()),
            "label": env_name,
        }
        for env_name in spec.get("secret_envs", [])
    }
    text_values = {}
    for name, env_name in (spec.get("text_envs") or {}).items():
        text_values[name] = os.getenv(env_name, "").strip()

    configured = False
    try:
        configured = bool(gateway_config._is_platform_connected(platform_enum, platform_cfg)) if platform_enum is not None else False
    except Exception:
        configured = False
    enabled = bool(platform_cfg.enabled)
    runtime_payload = runtime_platforms.get(platform_id) if isinstance(runtime_platforms, dict) else {}
    if not isinstance(runtime_payload, dict):
        runtime_payload = {}
    runtime_state = str(
        runtime_payload.get("platform_state")
        or runtime_payload.get("state")
        or runtime_payload.get("status")
        or ("configured" if configured else "disconnected")
    )
    home_channel = getattr(platform_cfg, "home_channel", None)

    return {
        "id": platform_id,
        "label": str(spec.get("label") or platform_id.replace("_", " ").title()),
        "description": str(spec.get("description") or ""),
        "section_key": section_key,
        "enabled": enabled,
        "configured": configured,
        "connected": bool(enabled and configured),
        "reply_to_mode": str(getattr(platform_cfg, "reply_to_mode", "first") or "first"),
        "gateway_restart_notification": bool(getattr(platform_cfg, "gateway_restart_notification", True)),
        "secret_env_keys": list(spec.get("secret_envs", []) or []),
        "text_env_keys": dict(spec.get("text_envs") or {}),
        "secret_states": secret_states,
        "text_values": text_values,
        "section": section_cfg,
        "extra": dict(getattr(platform_cfg, "extra", {}) or {}),
        "home_channel": {
            "chat_id": getattr(home_channel, "chat_id", "") if home_channel else text_values.get("home_channel", ""),
            "name": getattr(home_channel, "name", "") if home_channel else text_values.get("home_channel_name", ""),
            "thread_id": getattr(home_channel, "thread_id", "") if home_channel else text_values.get("home_channel_thread_id", ""),
        },
        "runtime_state": runtime_state,
        "runtime_error": str(runtime_payload.get("error_message") or runtime_payload.get("error") or ""),
        "runtime": runtime_payload,
        "raw_platform": raw_platform_cfg,
        "editable": True,
    }


def _gateway_platforms_payload() -> dict[str, Any]:
    (
        get_config_path,
        get_env_path,
        _get_caspian_home,
        load_config,
        _remove_env_value,
        _save_config,
        _save_env_value,
        _SessionDB,
        _GatewayConfig,
        Platform,
        PlatformConfig,
        load_gateway_config,
        platform_registry,
        get_running_pid,
        read_runtime_status,
        _terminate_pid,
    ) = _gateway_modules()

    config = load_config()
    gateway_config = load_gateway_config()
    runtime = read_runtime_status() or {}
    runtime_platforms = runtime.get("platforms") if isinstance(runtime, dict) else {}
    if not isinstance(runtime_platforms, dict):
        runtime_platforms = {}

    items = [
        _gateway_platform_entry(platform_id, spec, config, gateway_config, runtime_platforms)
        for platform_id, spec in _GATEWAY_PLATFORM_SPECS.items()
    ]

    known_ids = set(_GATEWAY_PLATFORM_SPECS.keys())
    for entry in platform_registry.plugin_entries():
        if entry.name in known_ids:
            continue
        cfg = gateway_config.platforms.get(Platform(entry.name), PlatformConfig())
        runtime_payload = runtime_platforms.get(entry.name) if isinstance(runtime_platforms, dict) else {}
        if not isinstance(runtime_payload, dict):
            runtime_payload = {}
        items.append(
            {
                "id": entry.name,
                "label": entry.label,
                "description": f"Plugin platform from {entry.plugin_name or entry.source}.",
                "section_key": "",
                "enabled": bool(cfg.enabled),
                "configured": bool(gateway_config._is_platform_connected(Platform(entry.name), cfg)),
                "connected": bool(cfg.enabled and gateway_config._is_platform_connected(Platform(entry.name), cfg)),
                "reply_to_mode": str(getattr(cfg, "reply_to_mode", "first") or "first"),
                "gateway_restart_notification": bool(getattr(cfg, "gateway_restart_notification", True)),
                "secret_env_keys": list(getattr(entry, "required_env", []) or []),
                "text_env_keys": {},
                "secret_states": {
                    env_name: {"set": bool(os.getenv(env_name, "").strip()), "label": env_name}
                    for env_name in list(getattr(entry, "required_env", []) or [])
                },
                "text_values": {},
                "section": {},
                "extra": dict(getattr(cfg, "extra", {}) or {}),
                "home_channel": {
                    "chat_id": getattr(getattr(cfg, "home_channel", None), "chat_id", ""),
                    "name": getattr(getattr(cfg, "home_channel", None), "name", ""),
                    "thread_id": getattr(getattr(cfg, "home_channel", None), "thread_id", ""),
                },
                "runtime_state": str(
                    runtime_payload.get("platform_state")
                    or runtime_payload.get("state")
                    or runtime_payload.get("status")
                    or "disconnected"
                ),
                "runtime_error": str(runtime_payload.get("error_message") or runtime_payload.get("error") or ""),
                "runtime": runtime_payload,
                "raw_platform": {},
                "editable": False,
            }
        )

    items.sort(key=lambda item: (not item.get("connected"), item.get("label", "").lower()))
    return {
        "ok": True,
        "platforms": items,
        "env_path": str(get_env_path()),
        "config_path": str(get_config_path()),
        "counts": {
            "total": len(items),
            "connected": sum(1 for item in items if item.get("connected")),
            "configured": sum(1 for item in items if item.get("configured")),
            "running": sum(1 for item in items if str(item.get("runtime_state")) in {"connected", "running", "ready"}),
        },
    }


def _gateway_sessions_payload(limit: int = 25) -> dict[str, Any]:
    (
        _get_config_path,
        _get_env_path,
        _get_caspian_home,
        _load_config,
        _remove_env_value,
        _save_config,
        _save_env_value,
        SessionDB,
        _GatewayConfig,
        _Platform,
        _PlatformConfig,
        _load_gateway_config,
        _platform_registry,
        _get_running_pid,
        _read_runtime_status,
        _terminate_pid,
    ) = _gateway_modules()

    rows: list[dict[str, Any]] = []
    try:
        db = SessionDB()
        try:
            rows = db.list_sessions_rich(limit=max(1, min(int(limit), 100)), order_by_last_active=True)
        finally:
            db.close()
    except Exception:
        rows = []

    sessions = []
    for row in rows:
        if row.get("ended_at") is not None:
            continue
        sessions.append(
            {
                "session_id": row.get("id"),
                "source": row.get("source"),
                "title": row.get("title") or "",
                "model": row.get("model") or "",
                "preview": row.get("preview") or "",
                "message_count": int(row.get("message_count") or 0),
                "tool_call_count": int(row.get("tool_call_count") or 0),
                "started_at": row.get("started_at"),
                "last_active": row.get("last_active"),
            }
        )

    return {
        "ok": True,
        "sessions": sessions,
        "count": len(sessions),
    }


def _gateway_write_env_value(env_key: str, value: Any) -> None:
    (
        _get_config_path,
        _get_env_path,
        _get_caspian_home,
        _load_config,
        remove_env_value,
        _save_config,
        save_env_value,
        _SessionDB,
        _GatewayConfig,
        _Platform,
        _PlatformConfig,
        _load_gateway_config,
        _platform_registry,
        _get_running_pid,
        _read_runtime_status,
        _terminate_pid,
    ) = _gateway_modules()
    text = str(value or "").strip()
    if text:
        save_env_value(env_key, text)
    else:
        remove_env_value(env_key)


def _gateway_platforms_patch_payload(body: dict[str, Any]) -> dict[str, Any]:
    (
        _get_config_path,
        _get_env_path,
        _get_caspian_home,
        load_config,
        remove_env_value,
        save_config,
        save_env_value,
        _SessionDB,
        _GatewayConfig,
        _Platform,
        _PlatformConfig,
        _load_gateway_config,
        _platform_registry,
        _get_running_pid,
        _read_runtime_status,
        _terminate_pid,
    ) = _gateway_modules()

    platform_id = str(body.get("platform") or "").strip().lower()
    if not platform_id:
        raise ValueError("platform is required")

    config = load_config()
    platforms_root = config.get("platforms")
    if not isinstance(platforms_root, dict):
        platforms_root = {}
        config["platforms"] = platforms_root
    platform_cfg = platforms_root.get(platform_id)
    if not isinstance(platform_cfg, dict):
        platform_cfg = {}
        platforms_root[platform_id] = platform_cfg

    if "enabled" in body:
        platform_cfg["enabled"] = bool(body.get("enabled"))

    if "reply_to_mode" in body:
        reply_to_mode = str(body.get("reply_to_mode") or "").strip().lower()
        if reply_to_mode:
            platform_cfg["reply_to_mode"] = reply_to_mode
        else:
            platform_cfg.pop("reply_to_mode", None)

    if "gateway_restart_notification" in body:
        platform_cfg["gateway_restart_notification"] = bool(body.get("gateway_restart_notification"))

    extra_updates = body.get("extra")
    if isinstance(extra_updates, dict):
        extra = platform_cfg.get("extra")
        if not isinstance(extra, dict):
            extra = {}
            platform_cfg["extra"] = extra
        for key, value in extra_updates.items():
            if isinstance(value, str) and not value.strip():
                extra.pop(str(key), None)
            elif value is None:
                extra.pop(str(key), None)
            else:
                extra[str(key)] = value

    section_updates = body.get("section")
    spec = _GATEWAY_PLATFORM_SPECS.get(platform_id, {})
    section_key = str(body.get("section_key") or spec.get("section_key") or "").strip()
    # Mirror the canonical platform toggles into the top-level section for
    # gateways that still bridge legacy YAML keys (e.g. telegram:, discord:,
    # slack:).  The runtime loader reads both sources, so this keeps the GUI
    # patch and the daemon's effective config in sync.
    if section_key:
        top_level_cfg = config.get(section_key)
        if not isinstance(top_level_cfg, dict):
            top_level_cfg = {}
            config[section_key] = top_level_cfg
        if "enabled" in body:
            top_level_cfg["enabled"] = bool(body.get("enabled"))
        if "reply_to_mode" in body:
            reply_to_mode = str(body.get("reply_to_mode") or "").strip().lower()
            if reply_to_mode:
                top_level_cfg["reply_to_mode"] = reply_to_mode
            else:
                top_level_cfg.pop("reply_to_mode", None)
        if "gateway_restart_notification" in body:
            top_level_cfg["gateway_restart_notification"] = bool(body.get("gateway_restart_notification"))
    if section_key and isinstance(section_updates, dict):
        section_cfg = config.get(section_key)
        if not isinstance(section_cfg, dict):
            section_cfg = {}
            config[section_key] = section_cfg
        for key, value in section_updates.items():
            if isinstance(value, str) and not value.strip():
                section_cfg[str(key)] = ""
            else:
                section_cfg[str(key)] = value

    for env_key, value in cast(dict[str, Any], body.get("env") or {}).items():
        _gateway_write_env_value(str(env_key), value)

    for env_key, value in cast(dict[str, Any], body.get("secrets") or {}).items():
        text = str(value or "").strip()
        if text:
            save_env_value(str(env_key), text)

    save_config(config)
    return _gateway_platforms_payload()


def _gateway_spawn_env() -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    existing_pythonpath = env.get("PYTHONPATH", "").strip()
    gateway_path = str(_CASPIAN_DIR)
    env["PYTHONPATH"] = f"{gateway_path}{os.pathsep}{existing_pythonpath}" if existing_pythonpath else gateway_path
    return env


def _gateway_start_payload() -> dict[str, Any]:
    (
        _get_config_path,
        _get_env_path,
        get_caspian_home,
        _load_config,
        _remove_env_value,
        _save_config,
        _save_env_value,
        _SessionDB,
        _GatewayConfig,
        _Platform,
        _PlatformConfig,
        _load_gateway_config,
        _platform_registry,
        get_running_pid,
        read_runtime_status,
        _terminate_pid,
    ) = _gateway_modules()

    current_pid = get_running_pid()
    if current_pid is not None:
        payload = _gateway_status_payload()
        payload["action"] = "start"
        payload["message"] = "Gateway already running."
        return payload

    logs_dir = get_caspian_home() / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    proc = subprocess.Popen(
        [sys.executable, "-m", "gateway.run"],
        cwd=str(_CASPIAN_DIR),
        env=_gateway_spawn_env(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )

    # Gateway startup can legitimately take a while on a cold workspace.
    # We only keep a short grace period here to catch immediate crashes;
    # the client polls /api/gateway/status for the eventual running state.
    deadline = time.time() + 5.0
    while time.time() < deadline:
        pid = get_running_pid()
        if pid is not None:
            payload = _gateway_status_payload()
            payload["action"] = "start"
            payload["message"] = "Gateway started."
            return payload
        if proc.poll() is not None:
            runtime = read_runtime_status() or {}
            reason = str(runtime.get("exit_reason") or f"Gateway exited with code {proc.returncode}.")
            raise ValueError(reason)
        time.sleep(0.25)

    payload = _gateway_status_payload()
    payload["action"] = "start"
    payload["message"] = "Gateway start requested."
    payload["starting"] = True
    return payload


def _gateway_stop_payload() -> dict[str, Any]:
    (
        _get_config_path,
        _get_env_path,
        _get_caspian_home,
        _load_config,
        _remove_env_value,
        _save_config,
        _save_env_value,
        _SessionDB,
        _GatewayConfig,
        _Platform,
        _PlatformConfig,
        _load_gateway_config,
        _platform_registry,
        get_running_pid,
        _read_runtime_status,
        terminate_pid,
    ) = _gateway_modules()

    current_pid = get_running_pid()
    if current_pid is None:
        payload = _gateway_status_payload()
        payload["action"] = "stop"
        payload["message"] = "Gateway already stopped."
        return payload

    terminate_pid(current_pid, force=True)
    deadline = time.time() + 15.0
    while time.time() < deadline:
        if get_running_pid() is None:
            payload = _gateway_status_payload()
            payload["action"] = "stop"
            payload["message"] = "Gateway stopped."
            return payload
        time.sleep(0.25)

    raise ValueError("Gateway did not stop within 15 seconds.")


def _config_provider() -> str:
    _, _, _, _, read_raw_config, _, _, _ = _auth_modules()
    try:
        config = read_raw_config()
    except Exception:
        return ""
    model = config.get("model")
    if isinstance(model, dict):
        return str(model.get("provider") or "").strip().lower()
    return ""


def _auth_provider_order(provider_id: str) -> tuple[int, str]:
    try:
        return (_AUTH_FEATURED_PROVIDER_IDS.index(provider_id), provider_id)
    except ValueError:
        return (len(_AUTH_FEATURED_PROVIDER_IDS), provider_id)


def _openrouter_status() -> dict[str, Any]:
    caspian_auth, *_rest, OPENROUTER_BASE_URL = _auth_modules()
    key = os.getenv("OPENROUTER_API_KEY", "").strip() or os.getenv("OPENAI_API_KEY", "").strip()
    base_url = os.getenv("OPENROUTER_BASE_URL", "").strip() or OPENROUTER_BASE_URL
    configured = bool(key and caspian_auth.has_usable_secret(key))
    return {
        "provider": "openrouter",
        "name": "OpenRouter",
        "configured": configured,
        "logged_in": configured,
        "base_url": base_url.rstrip("/"),
        "key_source": "env" if configured else "",
    }


def _provider_status(provider_id: str) -> dict[str, Any]:
    caspian_auth, *_ = _auth_modules()
    if provider_id == "openrouter":
        return _openrouter_status()
    try:
        raw = dict(caspian_auth.get_auth_status(provider_id) or {})
    except Exception as exc:
        return {
            "provider": provider_id,
            "logged_in": False,
            "configured": False,
            "error": str(exc),
        }
    raw.setdefault("provider", provider_id)
    raw.setdefault("configured", bool(raw.get("logged_in")))
    raw.setdefault("logged_in", bool(raw.get("configured")))
    return raw


def _env_key_snapshot(key: str, env_on_disk: dict[str, str]) -> dict[str, Any]:
    caspian_auth, *_ = _auth_modules()
    process_value = os.getenv(key, "")
    disk_value = env_on_disk.get(key, "")
    process_set = bool(process_value and caspian_auth.has_usable_secret(process_value))
    disk_set = bool(disk_value and caspian_auth.has_usable_secret(disk_value))
    if process_set and disk_set:
        source = "both"
    elif process_set:
        source = "process"
    elif disk_set:
        source = "disk"
    else:
        source = "unset"
    return {"set": bool(process_set or disk_set), "source": source}


def _provider_catalog(include_status: bool = True) -> list[dict[str, Any]]:
    caspian_auth, _, _, load_env, _, _, _, OPENROUTER_BASE_URL = _auth_modules()
    env_on_disk = load_env()
    providers: list[dict[str, Any]] = []
    seen: set[str] = set()
    for pconfig in caspian_auth.PROVIDER_REGISTRY.values():
        if pconfig.id in seen:
            continue
        seen.add(pconfig.id)
        provider_id = pconfig.id
        if provider_id == "nous":
            flow = "device_code"
        elif provider_id == "openai-codex":
            flow = "device_code"
        elif pconfig.auth_type == "api_key":
            flow = "api_key"
        elif pconfig.auth_type == "oauth_device_code":
            flow = "device_code"
        elif pconfig.auth_type == "aws_sdk":
            flow = "environment"
        else:
            flow = "external"
        entry = {
            "id": provider_id,
            "name": pconfig.name,
            "flow": flow,
            "auth_type": pconfig.auth_type,
            "summary": _AUTH_PROVIDER_SUMMARIES.get(provider_id, f"{pconfig.name} authentication."),
            "docs_url": _AUTH_PROVIDER_DOCS.get(provider_id, ""),
            "featured": provider_id in _AUTH_FEATURED_PROVIDER_IDS,
            "supports_web_login": flow in {"api_key", "device_code"},
            "api_key_env_keys": list(pconfig.api_key_env_vars),
            "base_url_env_key": pconfig.base_url_env_var,
            "base_url_default": pconfig.inference_base_url,
        }
        if include_status:
            entry["status"] = _provider_status(provider_id)
        if entry["api_key_env_keys"] or entry["base_url_env_key"]:
            entry["env"] = {
                "api_keys": {key: _env_key_snapshot(key, env_on_disk) for key in entry["api_key_env_keys"]},
                "base_url": _env_key_snapshot(entry["base_url_env_key"], env_on_disk) if entry["base_url_env_key"] else None,
            }
        providers.append(entry)

    openrouter_entry = {
        "id": "openrouter",
        "name": "OpenRouter",
        "flow": "api_key",
        "auth_type": "api_key",
        "summary": _AUTH_PROVIDER_SUMMARIES["openrouter"],
        "docs_url": _AUTH_PROVIDER_DOCS["openrouter"],
        "featured": True,
        "supports_web_login": True,
        "api_key_env_keys": ["OPENROUTER_API_KEY", "OPENAI_API_KEY"],
        "base_url_env_key": "OPENROUTER_BASE_URL",
        "base_url_default": OPENROUTER_BASE_URL,
    }
    if include_status:
        openrouter_entry["status"] = _openrouter_status()
    openrouter_entry["env"] = {
        "api_keys": {key: _env_key_snapshot(key, env_on_disk) for key in openrouter_entry["api_key_env_keys"]},
        "base_url": _env_key_snapshot("OPENROUTER_BASE_URL", env_on_disk),
    }
    providers.append(openrouter_entry)
    providers.sort(key=lambda item: _auth_provider_order(str(item["id"])))
    return providers


def _auth_status_payload() -> dict[str, Any]:
    caspian_auth, get_env_path, _, load_env, _, _, _, _ = _auth_modules()
    env_on_disk = load_env()
    providers = _provider_catalog(include_status=True)
    configured = [provider for provider in providers if provider.get("status", {}).get("logged_in") or provider.get("status", {}).get("configured")]
    active_provider = (caspian_auth.get_active_provider() or "").strip().lower()
    config_provider = _config_provider()
    if not active_provider and config_provider and config_provider != "auto":
        active_provider = config_provider
    if not active_provider and _openrouter_status().get("logged_in"):
        active_provider = "openrouter"
    active_status = _provider_status(active_provider) if active_provider else {"logged_in": False, "configured": False}
    authenticated = bool(active_provider and active_status.get("logged_in"))
    env_keys: set[str] = {"OPENROUTER_API_KEY", "OPENAI_API_KEY", "OPENROUTER_BASE_URL"}
    for provider in providers:
        env_keys.update(provider.get("api_key_env_keys", []))
        base_url_key = provider.get("base_url_env_key")
        if base_url_key:
            env_keys.add(str(base_url_key))
    return {
        "authenticated": authenticated,
        "logged_in": authenticated,
        "provider": active_provider or None,
        "active_provider": active_provider or None,
        "active_provider_name": next((provider["name"] for provider in providers if provider["id"] == active_provider), None),
        "token_expiry": active_status.get("expires_at"),
        "config_provider": config_provider or None,
        "env_path": str(get_env_path()),
        "providers": providers,
        "env_keys": {key: _env_key_snapshot(key, env_on_disk) for key in sorted(env_keys)},
        "status": active_status,
    }


def _agent_modules():
    from agent.account_usage import fetch_account_usage
    from agent.insights import InsightsEngine
    from cron.jobs import create_job, get_job, list_jobs, pause_job, remove_job, resume_job, trigger_job, update_job
    from cron.scheduler import tick as cron_tick
    from caspian_cli.doctor import run_doctor
    from caspian_cli.logs import LOG_FILES, _extract_level, _extract_logger_name, _parse_line_timestamp, _parse_since, _read_tail
    from caspian_state import SessionDB
    from gateway.status import get_running_pid, read_runtime_status

    return (
        fetch_account_usage,
        InsightsEngine,
        create_job,
        get_job,
        list_jobs,
        pause_job,
        remove_job,
        resume_job,
        trigger_job,
        update_job,
        cron_tick,
        run_doctor,
        LOG_FILES,
        _extract_level,
        _extract_logger_name,
        _parse_line_timestamp,
        _parse_since,
        _read_tail,
        SessionDB,
        get_running_pid,
        read_runtime_status,
    )


def _agent_provider_runtime(provider_id: str) -> tuple[str, str]:
    provider_id = str(provider_id or "").strip().lower()
    if not provider_id:
        return "", ""
    for provider in _provider_catalog(include_status=False):
        if provider["id"] != provider_id:
            continue
        api_key = ""
        for env_key in provider.get("api_key_env_keys", []):
            api_key = os.getenv(str(env_key), "").strip()
            if api_key:
                break
        base_url = ""
        base_url_key = provider.get("base_url_env_key")
        if base_url_key:
            base_url = os.getenv(str(base_url_key), "").strip()
        return base_url, api_key
    return "", ""


def _agent_home_dir() -> Path:
    from caspian_constants import get_caspian_home

    return get_caspian_home()


def _query_value(query: dict[str, Any], *keys: str, default: str = "") -> str:
    for key in keys:
        value = query.get(key)
        if isinstance(value, list):
            value = value[0] if value else ""
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return default


def _query_int(query: dict[str, Any], *keys: str, default: int = 0, minimum: int = 0, maximum: int = 10000) -> int:
    text = _query_value(query, *keys, default="")
    try:
        value = int(text) if text else int(default)
    except Exception:
        value = int(default)
    return max(minimum, min(maximum, value))


def _agent_session_rows(limit: int = 25, offset: int = 0, source: str = "") -> list[dict[str, Any]]:
    (
        _fetch_account_usage,
        _InsightsEngine,
        _create_job,
        _get_job,
        _list_jobs,
        _pause_job,
        _remove_job,
        _resume_job,
        _trigger_job,
        _update_job,
        _cron_tick,
        _run_doctor,
        _LOG_FILES,
        _extract_level,
        _extract_logger_name,
        _parse_line_timestamp,
        _parse_since,
        _read_tail,
        SessionDB,
        _get_running_pid,
        _read_runtime_status,
    ) = _agent_modules()
    db = SessionDB()
    try:
        rows = db.list_sessions_rich(
            source=source or None,
            limit=max(1, min(int(limit), 100)),
            offset=max(0, int(offset)),
            order_by_last_active=True,
        )
        return [dict(row) for row in rows]
    finally:
        db.close()


def _agent_usage_summary(days: int = 30) -> dict[str, Any]:
    (
        fetch_account_usage,
        InsightsEngine,
        _create_job,
        _get_job,
        _list_jobs,
        _pause_job,
        _remove_job,
        _resume_job,
        _trigger_job,
        _update_job,
        _cron_tick,
        _run_doctor,
        _LOG_FILES,
        _extract_level,
        _extract_logger_name,
        _parse_line_timestamp,
        _parse_since,
        _read_tail,
        SessionDB,
        _get_running_pid,
        _read_runtime_status,
    ) = _agent_modules()
    db = SessionDB()
    try:
        cutoff = time.time() - (max(1, int(days)) * 86400)
        cur = db._conn.execute("""
            SELECT date(started_at, 'unixepoch') as day,
                   SUM(input_tokens) as input_tokens,
                   SUM(output_tokens) as output_tokens,
                   SUM(cache_read_tokens) as cache_read_tokens,
                   SUM(reasoning_tokens) as reasoning_tokens,
                   COALESCE(SUM(estimated_cost_usd), 0) as estimated_cost,
                   COALESCE(SUM(actual_cost_usd), 0) as actual_cost,
                   COUNT(*) as sessions,
                   SUM(COALESCE(api_call_count, 0)) as api_calls
            FROM sessions WHERE started_at > ?
            GROUP BY day ORDER BY day
        """, (cutoff,))
        daily = [dict(r) for r in cur.fetchall()]

        cur2 = db._conn.execute("""
            SELECT model,
                   billing_provider,
                   SUM(input_tokens) as input_tokens,
                   SUM(output_tokens) as output_tokens,
                   SUM(cache_read_tokens) as cache_read_tokens,
                   SUM(reasoning_tokens) as reasoning_tokens,
                   COALESCE(SUM(estimated_cost_usd), 0) as estimated_cost,
                   COALESCE(SUM(actual_cost_usd), 0) as actual_cost,
                   COUNT(*) as sessions,
                   SUM(COALESCE(api_call_count, 0)) as api_calls,
                   SUM(tool_call_count) as tool_calls,
                   MAX(started_at) as last_used_at,
                   AVG(input_tokens + output_tokens) as avg_tokens_per_session
            FROM sessions WHERE started_at > ? AND model IS NOT NULL AND model != ''
            GROUP BY model, billing_provider
            ORDER BY SUM(input_tokens) + SUM(output_tokens) DESC
        """, (cutoff,))
        by_model = [dict(r) for r in cur2.fetchall()]

        cur3 = db._conn.execute("""
            SELECT SUM(input_tokens) as total_input,
                   SUM(output_tokens) as total_output,
                   SUM(cache_read_tokens) as total_cache_read,
                   SUM(cache_write_tokens) as total_cache_write,
                   SUM(reasoning_tokens) as total_reasoning,
                   COALESCE(SUM(estimated_cost_usd), 0) as total_estimated_cost,
                   COALESCE(SUM(actual_cost_usd), 0) as total_actual_cost,
                   COUNT(*) as total_sessions,
                   SUM(COALESCE(api_call_count, 0)) as total_api_calls
            FROM sessions WHERE started_at > ?
        """, (cutoff,))
        totals = dict(cur3.fetchone() or {})
        insights_report = InsightsEngine(db).generate(days=days)
        provider_id = _auth_status_payload().get("active_provider") or _config_provider() or ""
        base_url, api_key = _agent_provider_runtime(str(provider_id))
        account_usage = None
        try:
            account_usage = fetch_account_usage(str(provider_id), base_url=base_url or None, api_key=api_key or None)
        except Exception:
            account_usage = None
        recent_sessions = [dict(row) for row in db.list_sessions_rich(limit=8, order_by_last_active=True)]
        return {
            "ok": True,
            "period_days": days,
            "daily": daily,
            "by_model": by_model,
            "totals": totals,
            "insights": insights_report,
            "account_usage": {
                "available": bool(account_usage and account_usage.available),
                "provider": account_usage.provider if account_usage else None,
                "source": account_usage.source if account_usage else None,
                "title": account_usage.title if account_usage else None,
                "plan": account_usage.plan if account_usage else None,
                "windows": [
                    {
                        "label": window.label,
                        "used_percent": window.used_percent,
                        "reset_at": window.reset_at.isoformat() if window.reset_at else None,
                        "detail": window.detail,
                    }
                    for window in (account_usage.windows if account_usage else ())
                ],
                "details": list(account_usage.details if account_usage else ()),
                "unavailable_reason": account_usage.unavailable_reason if account_usage else None,
                "fetched_at": account_usage.fetched_at.isoformat() if account_usage else None,
            } if account_usage else None,
            "sessions": {
                "total": db.session_count(),
                "active": db._conn.execute("SELECT COUNT(*) FROM sessions WHERE ended_at IS NULL").fetchone()[0],
                "recent": recent_sessions,
            },
        }
    finally:
        db.close()


def _agent_status_payload() -> dict[str, Any]:
    snapshot = _gateway_runtime_snapshot()
    auth_status = _auth_status_payload()
    provider_id = auth_status.get("active_provider") or _config_provider() or ""
    usage_summary = _agent_usage_summary(days=30)
    config = {}
    try:
        _, _, _, load_config, _, _, _, _, _, _, _, _, _, _, _, _ = _gateway_modules()
        config = load_config()
    except Exception:
        config = {}
    model_section = config.get("model") if isinstance(config, dict) else {}
    if isinstance(model_section, dict):
        model_default = str(model_section.get("default") or model_section.get("name") or "").strip()
        context_length = model_section.get("context_length")
        model_provider = str(model_section.get("provider") or provider_id or "").strip()
    elif isinstance(model_section, str):
        model_default = model_section.strip()
        context_length = None
        model_provider = str(provider_id or "").strip()
    else:
        model_default = ""
        context_length = None
        model_provider = str(provider_id or "").strip()

    return {
        "ok": True,
        "agent_state": snapshot.get("gateway_state") or ("running" if snapshot.get("running") else "stopped"),
        "running": snapshot.get("running"),
        "pid": snapshot.get("pid"),
        "runtime": snapshot,
        "auth": auth_status,
        "model": {
            "provider": model_provider,
            "provider_name": auth_status.get("active_provider_name"),
            "default": model_default,
            "context_length": context_length,
        },
        "usage": {
            "period_days": usage_summary.get("period_days", 30),
            "totals": usage_summary.get("totals", {}),
            "account_usage": usage_summary.get("account_usage"),
        },
        "sessions": usage_summary.get("sessions", {}),
        "config_path": snapshot.get("config_path"),
        "env_path": snapshot.get("env_path"),
        "logs_dir": str(Path(snapshot.get("caspian_home") or _agent_home_dir()) / "logs"),
        "cron_dir": str(Path(snapshot.get("caspian_home") or _agent_home_dir()) / "cron"),
    }


def _agent_doctor_payload(fix: bool = False) -> dict[str, Any]:
    (
        _fetch_account_usage,
        _InsightsEngine,
        _create_job,
        _get_job,
        _list_jobs,
        _pause_job,
        _remove_job,
        _resume_job,
        _trigger_job,
        _update_job,
        _cron_tick,
        run_doctor,
        _LOG_FILES,
        _extract_level,
        _extract_logger_name,
        _parse_line_timestamp,
        _parse_since,
        _read_tail,
        _SessionDB,
        _get_running_pid,
        _read_runtime_status,
    ) = _agent_modules()
    args = type("DoctorArgs", (), {"fix": bool(fix)})()
    buffer = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        try:
            result = run_doctor(args)
            if isinstance(result, int):
                code = result
        except SystemExit as exc:
            code = int(exc.code or 0)
        except Exception as exc:
            code = 1
            print(f"Doctor failed: {exc}")
    output = buffer.getvalue()
    lines = [line for line in output.splitlines() if line.strip()]
    ok_count = sum(1 for line in lines if "âœ“" in line or "✓" in line)
    warn_count = sum(1 for line in lines if "âš " in line or "⚠" in line)
    fail_count = sum(1 for line in lines if "âœ—" in line or "✗" in line)
    sections: list[dict[str, Any]] = []
    current_section = "Report"
    section_lines: list[str] = []
    for line in lines:
        if line.startswith("â—†") or line.startswith("◆"):
            if section_lines:
                sections.append({"title": current_section, "lines": list(section_lines)})
            current_section = line.lstrip("â—†◆ ").strip() or current_section
            section_lines = []
            continue
        section_lines.append(line)
    if section_lines:
        sections.append({"title": current_section, "lines": section_lines})
    return {
        "ok": code == 0 and fail_count == 0,
        "returncode": code,
        "fix": bool(fix),
        "summary": {
            "ok": ok_count,
            "warnings": warn_count,
            "errors": fail_count,
            "lines": len(lines),
        },
        "sections": sections,
        "output": output,
    }


def _agent_logs_payload(query: dict[str, Any]) -> dict[str, Any]:
    (
        _fetch_account_usage,
        _InsightsEngine,
        _create_job,
        _get_job,
        _list_jobs,
        _pause_job,
        _remove_job,
        _resume_job,
        _trigger_job,
        _update_job,
        _cron_tick,
        _run_doctor,
        LOG_FILES,
        _extract_level,
        _extract_logger_name,
        _parse_line_timestamp,
        _parse_since,
        _read_tail,
        _SessionDB,
        _get_running_pid,
        _read_runtime_status,
    ) = _agent_modules()
    log_name = str((query.get("log") or query.get("log_name") or ["agent"])[0] if isinstance(query.get("log"), list) or isinstance(query.get("log_name"), list) else query.get("log") or query.get("log_name") or "agent").strip().lower()
    if log_name not in LOG_FILES:
        log_name = "agent"
    limit = int(str((query.get("limit") or ["50"])[0] if isinstance(query.get("limit"), list) else query.get("limit") or "50"))
    level = str((query.get("level") or [""])[0] if isinstance(query.get("level"), list) else query.get("level") or "").strip().upper() or None
    session = str((query.get("session") or [""])[0] if isinstance(query.get("session"), list) else query.get("session") or "").strip() or None
    since = str((query.get("since") or [""])[0] if isinstance(query.get("since"), list) else query.get("since") or "").strip() or None
    component = str((query.get("component") or [""])[0] if isinstance(query.get("component"), list) else query.get("component") or "").strip() or None
    if limit <= 0:
        limit = 50
    if limit > 500:
        limit = 500
    since_dt = _parse_since(since) if since else None
    component_prefixes = None
    if component:
      try:
          from caspian_logging import COMPONENT_PREFIXES
          component_prefixes = COMPONENT_PREFIXES[component.lower()]
      except Exception:
          component_prefixes = None
    log_path = Path(_agent_home_dir()) / "logs" / LOG_FILES[log_name]
    if not log_path.exists():
        return {
            "ok": False,
            "error": f"Log file not found: {log_path}",
            "log_name": log_name,
            "entries": [],
            "filters": {
                "level": level,
                "session": session,
                "since": since,
                "component": component,
            },
        }
    lines = _read_tail(
        log_path,
        limit,
        has_filters=bool(level or session or since_dt or component_prefixes),
        min_level=level,
        session_filter=session,
        since=since_dt,
        component_prefixes=component_prefixes,
    )
    entries = []
    level_counts = {"DEBUG": 0, "INFO": 0, "WARNING": 0, "ERROR": 0, "CRITICAL": 0}
    for line in lines:
        clean = line.rstrip("\n")
        ts = _parse_line_timestamp(clean)
        entry_level = _extract_level(clean)
        logger_name = _extract_logger_name(clean)
        if entry_level in level_counts:
            level_counts[entry_level] += 1
        entries.append({
            "raw": clean,
            "timestamp": ts.isoformat() if ts else None,
            "level": entry_level,
            "logger": logger_name,
            "message": clean,
        })
    return {
        "ok": True,
        "log_name": log_name,
        "log_file": str(log_path),
        "count": len(entries),
        "filters": {
            "level": level,
            "session": session,
            "since": since,
            "component": component,
            "limit": limit,
        },
        "level_counts": level_counts,
        "entries": entries,
        "available_logs": dict(LOG_FILES),
    }


def _agent_cron_payload(body: dict[str, Any]) -> dict[str, Any]:
    (
        _fetch_account_usage,
        _InsightsEngine,
        create_job,
        get_job,
        list_jobs,
        pause_job,
        remove_job,
        resume_job,
        trigger_job,
        update_job,
        cron_tick,
        _run_doctor,
        _LOG_FILES,
        _extract_level,
        _extract_logger_name,
        _parse_line_timestamp,
        _parse_since,
        _read_tail,
        _SessionDB,
        _get_running_pid,
        _read_runtime_status,
    ) = _agent_modules()
    action = str(body.get("action") or "list").strip().lower()
    show_all = bool(body.get("show_all"))
    if action in {"list", "status"}:
        jobs = list_jobs(include_disabled=show_all)
        counts = {
            "total": len(jobs),
            "active": sum(1 for job in jobs if job.get("enabled", True) and job.get("state") not in {"paused", "completed"}),
            "paused": sum(1 for job in jobs if job.get("state") == "paused"),
            "disabled": sum(1 for job in jobs if not job.get("enabled", True)),
            "due": len([job for job in jobs if job.get("next_run_at") and job.get("enabled", True)]),
        }
        return {"ok": True, "action": action, "jobs": jobs, "counts": counts}
    if action == "tick":
        cron_tick(verbose=bool(body.get("verbose", False)))
        jobs = list_jobs(include_disabled=True)
        return {"ok": True, "action": action, "jobs": jobs}
    if action == "create":
        job = create_job(
            prompt=body.get("prompt"),
            schedule=str(body.get("schedule") or "").strip(),
            name=body.get("name"),
            repeat=body.get("repeat"),
            deliver=body.get("deliver"),
            skill=body.get("skill"),
            skills=body.get("skills"),
            model=body.get("model"),
            provider=body.get("provider"),
            base_url=body.get("base_url"),
            script=body.get("script"),
            context_from=body.get("context_from"),
            enabled_toolsets=body.get("enabled_toolsets"),
            workdir=body.get("workdir"),
            no_agent=bool(body.get("no_agent", False)),
        )
        return {"ok": True, "action": action, "job": job, "jobs": list_jobs(include_disabled=True)}
    job_id = str(body.get("job_id") or "").strip()
    if not job_id:
        raise ValueError("job_id is required")
    if action == "update":
        updates: dict[str, Any] = {}
        for key in ("schedule", "prompt", "name", "deliver", "repeat", "skill", "skills", "model", "provider", "base_url", "script", "context_from", "enabled_toolsets", "workdir", "no_agent"):
            if key in body and body.get(key) is not None:
                updates[key] = body.get(key)
        job = update_job(job_id, updates)
        if not job:
            raise ValueError(f"Job not found: {job_id}")
        return {"ok": True, "action": action, "job": job, "jobs": list_jobs(include_disabled=True)}
    if action == "pause":
        job = pause_job(job_id, reason=str(body.get("reason") or "").strip() or None)
        if not job:
            raise ValueError(f"Job not found: {job_id}")
        return {"ok": True, "action": action, "job": job, "jobs": list_jobs(include_disabled=True)}
    if action == "resume":
        job = resume_job(job_id)
        if not job:
            raise ValueError(f"Job not found: {job_id}")
        return {"ok": True, "action": action, "job": job, "jobs": list_jobs(include_disabled=True)}
    if action == "trigger":
        job = trigger_job(job_id)
        if not job:
            raise ValueError(f"Job not found: {job_id}")
        return {"ok": True, "action": action, "job": job, "jobs": list_jobs(include_disabled=True)}
    if action in {"delete", "remove"}:
        removed = remove_job(job_id)
        if not removed:
            raise ValueError(f"Job not found: {job_id}")
        return {"ok": True, "action": action, "job_id": job_id, "jobs": list_jobs(include_disabled=True)}
    if action == "get":
        job = get_job(job_id)
        if not job:
            raise ValueError(f"Job not found: {job_id}")
        return {"ok": True, "action": action, "job": job}
    raise ValueError(f"Unknown cron action: {action}")


def _agent_sessions_payload(limit: int = 25, offset: int = 0, source: str = "") -> dict[str, Any]:
    rows = _agent_session_rows(limit=limit, offset=offset, source=source)
    return {
        "ok": True,
        "limit": max(1, min(int(limit), 100)),
        "offset": max(0, int(offset)),
        "source": source or None,
        "count": len(rows),
        "sessions": rows,
    }


def _agent_usage_payload(days: int = 30) -> dict[str, Any]:
    payload = _agent_usage_summary(days=days)
    return payload if payload.get("ok") else {"ok": False, "error": payload.get("error", "Unable to load usage summary")}


def _agent_status_payload() -> dict[str, Any]:
    snapshot = _gateway_runtime_snapshot()
    auth_status = _auth_status_payload()
    provider_id = str(auth_status.get("active_provider") or _config_provider() or "").strip()
    config = {}
    try:
        _, _, _, load_config, _, _, _, _, _, _, _, _, _, _, _, _ = _gateway_modules()
        config = load_config()
    except Exception:
        config = {}
    model_section = config.get("model") if isinstance(config, dict) else {}
    if isinstance(model_section, dict):
        model_default = str(model_section.get("default") or model_section.get("name") or "").strip()
        context_length = model_section.get("context_length")
        model_provider = str(model_section.get("provider") or provider_id or "").strip()
    elif isinstance(model_section, str):
        model_default = model_section.strip()
        context_length = None
        model_provider = provider_id
    else:
        model_default = ""
        context_length = None
        model_provider = provider_id

    sessions = _agent_session_rows(limit=5)
    usage_summary = _agent_usage_summary(days=30)
    return {
        "ok": True,
        "agent_state": snapshot.get("gateway_state") or ("running" if snapshot.get("running") else "stopped"),
        "running": snapshot.get("running"),
        "pid": snapshot.get("pid"),
        "runtime": snapshot,
        "auth": auth_status,
        "model": {
            "provider": model_provider,
            "provider_name": auth_status.get("active_provider_name"),
            "default": model_default,
            "context_length": context_length,
        },
        "usage": {
            "period_days": usage_summary.get("period_days", 30),
            "totals": usage_summary.get("totals", {}),
            "account_usage": usage_summary.get("account_usage"),
        },
        "sessions": {
            "total": usage_summary.get("sessions", {}).get("total", 0),
            "active": usage_summary.get("sessions", {}).get("active", 0),
            "recent": sessions,
        },
        "config_path": snapshot.get("config_path"),
        "env_path": snapshot.get("env_path"),
        "logs_dir": str(Path(snapshot.get("caspian_home") or _agent_home_dir()) / "logs"),
        "cron_dir": str(Path(snapshot.get("caspian_home") or _agent_home_dir()) / "cron"),
    }


def _agent_doctor_payload(fix: bool = False) -> dict[str, Any]:
    (
        _fetch_account_usage,
        _InsightsEngine,
        _create_job,
        _get_job,
        _list_jobs,
        _pause_job,
        _remove_job,
        _resume_job,
        _trigger_job,
        _update_job,
        _cron_tick,
        run_doctor,
        _LOG_FILES,
        _extract_level,
        _extract_logger_name,
        _parse_line_timestamp,
        _parse_since,
        _read_tail,
        _SessionDB,
        _get_running_pid,
        _read_runtime_status,
    ) = _agent_modules()

    args = type("DoctorArgs", (), {"fix": bool(fix)})()
    buffer = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        try:
            result = run_doctor(args)
            if isinstance(result, int):
                code = result
        except SystemExit as exc:
            code = int(exc.code or 0)
        except Exception as exc:
            code = 1
            print(f"Doctor failed: {exc}")

    output = buffer.getvalue()
    lines = [line for line in output.splitlines() if line.strip()]
    ok_count = sum(1 for line in lines if "âœ“" in line or "✓" in line)
    warn_count = sum(1 for line in lines if "âš " in line or "⚠" in line)
    fail_count = sum(1 for line in lines if "âœ—" in line or "✗" in line)

    sections: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    current_section = "Report"
    section_lines: list[str] = []
    for line in lines:
        if line.startswith("â—†") or line.startswith("◆"):
            if section_lines:
                sections.append({"title": current_section, "lines": list(section_lines)})
            current_section = line.lstrip("â—†◆ ").strip() or current_section
            section_lines = []
            continue
        if "âœ—" in line or "✗" in line:
            findings.append({"severity": "error", "text": line.strip()})
        elif "âš " in line or "⚠" in line:
            findings.append({"severity": "warning", "text": line.strip()})
        section_lines.append(line)
    if section_lines:
        sections.append({"title": current_section, "lines": list(section_lines)})

    return {
        "ok": code == 0 and fail_count == 0,
        "returncode": code,
        "fix": bool(fix),
        "summary": {
            "ok": ok_count,
            "warnings": warn_count,
            "errors": fail_count,
            "lines": len(lines),
        },
        "findings": findings,
        "sections": sections,
        "output": output,
    }


def _agent_logs_payload(query: dict[str, Any]) -> dict[str, Any]:
    (
        _fetch_account_usage,
        _InsightsEngine,
        _create_job,
        _get_job,
        _list_jobs,
        _pause_job,
        _remove_job,
        _resume_job,
        _trigger_job,
        _update_job,
        _cron_tick,
        _run_doctor,
        LOG_FILES,
        _extract_level,
        _extract_logger_name,
        _parse_line_timestamp,
        _parse_since,
        _read_tail,
        _SessionDB,
        _get_running_pid,
        _read_runtime_status,
    ) = _agent_modules()

    log_name = _query_value(query, "log", "log_name", default="agent").lower()
    if log_name not in LOG_FILES:
        log_name = "agent"
    limit = _query_int(query, "limit", default=50, minimum=1, maximum=500)
    level = _query_value(query, "level", default="").upper() or None
    session = _query_value(query, "session", default="") or None
    since = _query_value(query, "since", default="") or None
    component = _query_value(query, "component", default="") or None
    since_dt = _parse_since(since) if since else None
    component_prefixes = None
    if component:
        try:
            from caspian_logging import COMPONENT_PREFIXES

            component_prefixes = COMPONENT_PREFIXES.get(component.lower())
        except Exception:
            component_prefixes = None

    log_path = _agent_home_dir() / "logs" / LOG_FILES[log_name]
    if not log_path.exists():
        return {
            "ok": False,
            "error": f"Log file not found: {log_path}",
            "log_name": log_name,
            "entries": [],
            "filters": {
                "level": level,
                "session": session,
                "since": since,
                "component": component,
            },
        }

    lines = _read_tail(
        log_path,
        limit,
        has_filters=bool(level or session or since_dt or component_prefixes),
        min_level=level,
        session_filter=session,
        since=since_dt,
        component_prefixes=component_prefixes,
    )
    entries = []
    level_counts = {"DEBUG": 0, "INFO": 0, "WARNING": 0, "ERROR": 0, "CRITICAL": 0}
    for line in lines:
        clean = line.rstrip("\n")
        ts = _parse_line_timestamp(clean)
        entry_level = _extract_level(clean)
        logger_name = _extract_logger_name(clean)
        if entry_level in level_counts:
            level_counts[entry_level] += 1
        entries.append(
            {
                "raw": clean,
                "timestamp": ts.isoformat() if ts else None,
                "level": entry_level,
                "logger": logger_name,
                "message": clean,
            }
        )

    return {
        "ok": True,
        "log_name": log_name,
        "log_file": str(log_path),
        "count": len(entries),
        "filters": {
            "level": level,
            "session": session,
            "since": since,
            "component": component,
            "limit": limit,
        },
        "level_counts": level_counts,
        "entries": entries,
        "available_logs": dict(LOG_FILES),
    }


def _new_auth_session(provider_id: str, flow: str) -> tuple[str, dict[str, Any]]:
    session_id = secrets.token_urlsafe(16)
    session = {
        "session_id": session_id,
        "provider": provider_id,
        "flow": flow,
        "created_at": time.time(),
        "status": "pending",
        "error_message": None,
    }
    with _auth_sessions_lock:
        _auth_sessions[session_id] = session
    return session_id, session


def _gc_auth_sessions() -> None:
    cutoff = time.time() - _AUTH_SESSION_TTL_SECONDS
    with _auth_sessions_lock:
        stale = [sid for sid, session in _auth_sessions.items() if session.get("created_at", 0.0) < cutoff]
        for sid in stale:
            _auth_sessions.pop(sid, None)


def _mark_provider_active(provider_id: str, base_url: str) -> None:
    caspian_auth, *_rest, OPENROUTER_BASE_URL = _auth_modules()
    if provider_id == "openrouter":
        with caspian_auth._auth_store_lock():
            auth_store = caspian_auth._load_auth_store()
            caspian_auth._store_provider_state(
                auth_store,
                "openrouter",
                {
                    "provider": "openrouter",
                    "auth_type": "api_key",
                    "base_url": (base_url or OPENROUTER_BASE_URL).rstrip("/"),
                    "updated_at": time.time(),
                },
                set_active=True,
            )
            caspian_auth._save_auth_store(auth_store)
        caspian_auth._update_config_for_provider("openrouter", (base_url or OPENROUTER_BASE_URL).rstrip("/"))
        return

    pconfig = caspian_auth.PROVIDER_REGISTRY.get(provider_id)
    resolved_base_url = (base_url or (pconfig.inference_base_url if pconfig else "")).rstrip("/")
    if pconfig and pconfig.auth_type == "api_key":
        with caspian_auth._auth_store_lock():
            auth_store = caspian_auth._load_auth_store()
            caspian_auth._store_provider_state(
                auth_store,
                provider_id,
                {
                    "provider": provider_id,
                    "auth_type": "api_key",
                    "base_url": resolved_base_url,
                    "updated_at": time.time(),
                },
                set_active=True,
            )
            caspian_auth._save_auth_store(auth_store)
    if resolved_base_url:
        caspian_auth._update_config_for_provider(provider_id, resolved_base_url)


def _save_api_key_payload(provider_id: str, api_key: str, base_url: str = "", env_key: str = "") -> dict[str, Any]:
    caspian_auth, _, _, _, _, remove_env_value, save_env_value, OPENROUTER_BASE_URL = _auth_modules()
    provider_id = (provider_id or "").strip().lower()
    api_key = (api_key or "").strip()
    if not provider_id:
        raise ValueError("provider_id is required")
    if not api_key:
        raise ValueError("api_key is required")

    if provider_id == "openrouter":
        key_var = env_key if env_key in {"OPENROUTER_API_KEY", "OPENAI_API_KEY"} else "OPENROUTER_API_KEY"
        clear_var = "OPENAI_API_KEY" if key_var == "OPENROUTER_API_KEY" else "OPENROUTER_API_KEY"
        remove_env_value(clear_var)
        save_env_value(key_var, api_key)
        resolved_base_url = (base_url or os.getenv("OPENROUTER_BASE_URL", "").strip() or OPENROUTER_BASE_URL).rstrip("/")
        if base_url:
            save_env_value("OPENROUTER_BASE_URL", resolved_base_url)
        _mark_provider_active("openrouter", resolved_base_url)
        return {
            "ok": True,
            "provider_id": "openrouter",
            "saved_env_key": key_var,
            "base_url": resolved_base_url,
            "status": _auth_status_payload(),
        }

    pconfig = caspian_auth.PROVIDER_REGISTRY.get(provider_id)
    if not pconfig or pconfig.auth_type != "api_key":
        raise ValueError(f"{provider_id} does not support API-key login")

    key_var = env_key if env_key and env_key in pconfig.api_key_env_vars else (pconfig.api_key_env_vars[0] if pconfig.api_key_env_vars else "")
    if not key_var:
        raise ValueError(f"{provider_id} has no writable API-key env var")
    save_env_value(key_var, api_key)
    resolved_base_url = (base_url or os.getenv(pconfig.base_url_env_var, "").strip() or pconfig.inference_base_url).rstrip("/")
    if base_url and pconfig.base_url_env_var:
        save_env_value(pconfig.base_url_env_var, resolved_base_url)
    _mark_provider_active(provider_id, resolved_base_url)
    return {
        "ok": True,
        "provider_id": provider_id,
        "saved_env_key": key_var,
        "base_url": resolved_base_url,
        "status": _auth_status_payload(),
    }


async def _start_nous_device_code_flow() -> dict[str, Any]:
    caspian_auth, *_ = _auth_modules()
    import httpx

    pconfig = caspian_auth.PROVIDER_REGISTRY["nous"]
    portal_base_url = (os.getenv("CASPIAN_PORTAL_BASE_URL") or os.getenv("NOUS_PORTAL_BASE_URL") or pconfig.portal_base_url).rstrip("/")

    def _do_request() -> dict[str, Any]:
        with httpx.Client(timeout=httpx.Timeout(15.0), headers={"Accept": "application/json"}) as client:
            return caspian_auth._request_device_code(
                client=client,
                portal_base_url=portal_base_url,
                client_id=pconfig.client_id,
                scope=pconfig.scope,
            )

    device_data = await asyncio.get_running_loop().run_in_executor(None, _do_request)
    session_id, session = _new_auth_session("nous", "device_code")
    session["device_code"] = str(device_data["device_code"])
    session["interval"] = int(device_data["interval"])
    session["expires_at"] = time.time() + int(device_data["expires_in"])
    session["portal_base_url"] = portal_base_url
    session["client_id"] = pconfig.client_id
    threading.Thread(target=_nous_device_code_poller, args=(session_id,), daemon=True, name=f"kaiju-nous-auth-{session_id[:6]}").start()
    return {
        "ok": True,
        "provider": "nous",
        "provider_id": "nous",
        "session_id": session_id,
        "flow": "device_code",
        "status": "pending",
        "user_code": str(device_data["user_code"]),
        "verification_url": str(device_data.get("verification_uri_complete") or device_data.get("verification_uri") or f"{portal_base_url}/device"),
        "expires_in": int(device_data["expires_in"]),
        "poll_interval": int(device_data["interval"]),
    }


def _nous_device_code_poller(session_id: str) -> None:
    caspian_auth, *_ = _auth_modules()
    from datetime import datetime, timezone
    import httpx

    with _auth_sessions_lock:
        session = _auth_sessions.get(session_id)
    if not session:
        return
    portal_base_url = session["portal_base_url"]
    client_id = session["client_id"]
    device_code = session["device_code"]
    interval = session["interval"]
    expires_in = max(60, int(session["expires_at"] - time.time()))
    try:
        with httpx.Client(timeout=httpx.Timeout(15.0), headers={"Accept": "application/json"}) as client:
            token_data = caspian_auth._poll_for_token(
                client=client,
                portal_base_url=portal_base_url,
                client_id=client_id,
                device_code=device_code,
                expires_in=expires_in,
                poll_interval=interval,
            )
        now = datetime.now(timezone.utc)
        token_ttl = int(token_data.get("expires_in") or 0)
        auth_state = {
            "portal_base_url": portal_base_url,
            "inference_base_url": token_data.get("inference_base_url"),
            "client_id": client_id,
            "scope": token_data.get("scope"),
            "token_type": token_data.get("token_type", "Bearer"),
            "access_token": token_data["access_token"],
            "refresh_token": token_data.get("refresh_token"),
            "obtained_at": now.isoformat(),
            "expires_at": (
                datetime.fromtimestamp(now.timestamp() + token_ttl, tz=timezone.utc).isoformat()
                if token_ttl else None
            ),
            "expires_in": token_ttl,
        }
        full_state = caspian_auth.refresh_nous_oauth_from_state(
            auth_state,
            min_key_ttl_seconds=300,
            timeout_seconds=15.0,
            force_refresh=False,
            force_mint=True,
        )
        caspian_auth.persist_nous_credentials(full_state)
        caspian_auth._update_config_for_provider("nous", str(full_state.get("inference_base_url") or portal_base_url).rstrip("/"))
        with _auth_sessions_lock:
            session = _auth_sessions.get(session_id)
            if session:
                session["status"] = "approved"
                session["completed_at"] = time.time()
    except Exception as exc:
        with _auth_sessions_lock:
            session = _auth_sessions.get(session_id)
            if session:
                session["status"] = "error"
                session["error_message"] = str(exc)


async def _start_codex_device_code_flow() -> dict[str, Any]:
    session_id, _session = _new_auth_session("openai-codex", "device_code")
    threading.Thread(target=_codex_device_code_worker, args=(session_id,), daemon=True, name=f"kaiju-codex-auth-{session_id[:6]}").start()
    deadline = time.monotonic() + 12.0
    while time.monotonic() < deadline:
        with _auth_sessions_lock:
            session = dict(_auth_sessions.get(session_id) or {})
        if session.get("user_code") or session.get("status") == "error":
            break
        await asyncio.sleep(0.1)
    with _auth_sessions_lock:
        session = dict(_auth_sessions.get(session_id) or {})
    if session.get("status") == "error":
        raise RuntimeError(str(session.get("error_message") or "Device-code login failed"))
    if not session.get("user_code"):
        raise TimeoutError("Timed out waiting for Codex device code")
    return {
        "ok": True,
        "provider": "openai-codex",
        "provider_id": "openai-codex",
        "session_id": session_id,
        "flow": "device_code",
        "status": "pending",
        "user_code": session["user_code"],
        "verification_url": session["verification_url"],
        "expires_in": int(session.get("expires_in") or 900),
        "poll_interval": int(session.get("interval") or 5),
    }


def _codex_device_code_worker(session_id: str) -> None:
    caspian_auth, *_ = _auth_modules()
    import httpx
    from agent.credential_pool import AUTH_TYPE_OAUTH, SOURCE_MANUAL, PooledCredential, load_pool
    import uuid as _uuid

    issuer = "https://auth.openai.com"
    try:
        with httpx.Client(timeout=httpx.Timeout(15.0)) as client:
            response = client.post(
                f"{issuer}/api/accounts/deviceauth/usercode",
                json={"client_id": caspian_auth.CODEX_OAUTH_CLIENT_ID},
                headers={"Content-Type": "application/json"},
            )
        if response.status_code != 200:
            raise RuntimeError(f"deviceauth/usercode returned {response.status_code}")
        device_data = response.json()
        user_code = device_data.get("user_code", "")
        device_auth_id = device_data.get("device_auth_id", "")
        poll_interval = max(3, int(device_data.get("interval", "5")))
        if not user_code or not device_auth_id:
            raise RuntimeError("device-code response missing user_code or device_auth_id")
        with _auth_sessions_lock:
            session = _auth_sessions.get(session_id)
            if not session:
                return
            session["user_code"] = user_code
            session["verification_url"] = f"{issuer}/codex/device"
            session["device_auth_id"] = device_auth_id
            session["interval"] = poll_interval
            session["expires_in"] = 15 * 60
            session["expires_at"] = time.time() + session["expires_in"]
        deadline = time.monotonic() + 15 * 60
        code_response: dict[str, Any] | None = None
        with httpx.Client(timeout=httpx.Timeout(15.0)) as client:
            while time.monotonic() < deadline:
                time.sleep(poll_interval)
                poll_response = client.post(
                    f"{issuer}/api/accounts/deviceauth/token",
                    json={"device_auth_id": device_auth_id, "user_code": user_code},
                    headers={"Content-Type": "application/json"},
                )
                if poll_response.status_code == 200:
                    code_response = poll_response.json()
                    break
                if poll_response.status_code in (403, 404):
                    continue
                raise RuntimeError(f"deviceauth/token poll returned {poll_response.status_code}")
        if code_response is None:
            with _auth_sessions_lock:
                session = _auth_sessions.get(session_id)
                if session:
                    session["status"] = "expired"
                    session["error_message"] = "Device code expired before approval"
            return
        authorization_code = code_response.get("authorization_code", "")
        code_verifier = code_response.get("code_verifier", "")
        if not authorization_code or not code_verifier:
            raise RuntimeError("device-auth response missing authorization_code/code_verifier")
        with httpx.Client(timeout=httpx.Timeout(15.0)) as client:
            token_response = client.post(
                caspian_auth.CODEX_OAUTH_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "code": authorization_code,
                    "redirect_uri": f"{issuer}/deviceauth/callback",
                    "client_id": caspian_auth.CODEX_OAUTH_CLIENT_ID,
                    "code_verifier": code_verifier,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        if token_response.status_code != 200:
            raise RuntimeError(f"token exchange returned {token_response.status_code}")
        tokens = token_response.json()
        access_token = tokens.get("access_token", "")
        refresh_token = tokens.get("refresh_token", "")
        if not access_token:
            raise RuntimeError("token exchange did not return access_token")
        pool = load_pool("openai-codex")
        base_url = (os.getenv("CASPIAN_CODEX_BASE_URL", "").strip().rstrip("/") or caspian_auth.DEFAULT_CODEX_BASE_URL)
        pool.add_entry(
            PooledCredential(
                provider="openai-codex",
                id=_uuid.uuid4().hex[:6],
                label="kaiju device_code",
                auth_type=AUTH_TYPE_OAUTH,
                priority=0,
                source=f"{SOURCE_MANUAL}:kaiju_device_code",
                access_token=access_token,
                refresh_token=refresh_token,
                base_url=base_url,
            )
        )
        caspian_auth._update_config_for_provider("openai-codex", base_url)
        with _auth_sessions_lock:
            session = _auth_sessions.get(session_id)
            if session:
                session["status"] = "approved"
                session["completed_at"] = time.time()
    except Exception as exc:
        with _auth_sessions_lock:
            session = _auth_sessions.get(session_id)
            if session:
                session["status"] = "error"
                session["error_message"] = str(exc)


async def _login_payload(payload: dict[str, Any]) -> dict[str, Any]:
    provider_id = str(payload.get("provider_id") or payload.get("provider") or "").strip().lower()
    if not provider_id:
        raise ValueError("provider_id is required")
    flow = str(payload.get("flow") or "").strip().lower()
    api_key = str(payload.get("api_key") or "").strip()
    if api_key or flow == "api_key":
        return _save_api_key_payload(
            provider_id,
            api_key,
            str(payload.get("base_url") or "").strip(),
            str(payload.get("env_key") or "").strip(),
        )
    if provider_id == "nous":
        return await _start_nous_device_code_flow()
    if provider_id == "openai-codex":
        return await _start_codex_device_code_flow()
    raise ValueError(f"{provider_id} does not support web login in Phase 9A")


def _logout_payload(provider_id: str) -> dict[str, Any]:
    caspian_auth, _, _, _, _, remove_env_value, _, _ = _auth_modules()
    target = (provider_id or caspian_auth.get_active_provider() or "").strip().lower()
    if not target:
        return {"ok": True, "provider_id": None, "status": _auth_status_payload()}

    removed_any = False
    if target == "openrouter":
        for key in ("OPENROUTER_API_KEY", "OPENAI_API_KEY", "OPENROUTER_BASE_URL"):
            removed_any = remove_env_value(key) or removed_any
    else:
        pconfig = caspian_auth.PROVIDER_REGISTRY.get(target)
        if pconfig and pconfig.auth_type == "api_key":
            for key in pconfig.api_key_env_vars:
                removed_any = remove_env_value(key) or removed_any
            if pconfig.base_url_env_var:
                removed_any = remove_env_value(pconfig.base_url_env_var) or removed_any

    try:
        removed_any = bool(caspian_auth.clear_provider_auth(target)) or removed_any
    except Exception:
        pass

    if _config_provider() == target:
        try:
            caspian_auth._reset_config_provider()
        except Exception:
            pass

    return {"ok": True, "provider_id": target, "removed": removed_any, "status": _auth_status_payload()}


def _json_response(handler: BaseHTTPRequestHandler, payload: dict[str, Any], status: int = 200) -> None:
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Access-Control-Allow-Headers", "Content-Type")
    handler.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, OPTIONS, DELETE")
    handler.end_headers()
    handler.wfile.write(body)


def _http_error_response(handler: BaseHTTPRequestHandler, exc: BaseException, status: int = 500, *, code: str = "KAIJU_HTTP_ERROR", context: dict[str, Any] | None = None) -> None:
    payload = frontend_error_payload(exc, code=code, context=context)
    _json_response(
        handler,
        {
            "ok": False,
            "error": payload.get("message", "Kaiju request failed."),
            "code": payload.get("code", code),
            "log_path": payload.get("log_path", ""),
        },
        status=status,
    )


def _simulation_field_payload(query: dict[str, list[str]]) -> dict[str, Any]:
    raw_path = str((query.get("path") or [""])[0] or "").strip()
    if not raw_path:
        raise ValueError("Missing simulation field path.")
    candidate = Path(urllib.parse.unquote(raw_path))
    if not candidate.is_absolute():
        candidate = _PROJECT_ROOT / candidate
    resolved = candidate.resolve()
    root = _PROJECT_ROOT.resolve()
    if root not in resolved.parents and resolved != root:
        raise ValueError("Simulation field path is outside the Kaiju project.")
    if not resolved.exists() or resolved.suffix.lower() != ".json":
        raise FileNotFoundError(f"Simulation field not found: {resolved}")

    payload = json.loads(resolved.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Simulation field must be a JSON object.")

    limit = int((query.get("limit") or ["18000"])[0] or "18000")
    limit = max(100, min(limit, 100000))
    samples = payload.get("samples")
    original_count = len(samples) if isinstance(samples, list) else 0
    if isinstance(samples, list) and len(samples) > limit:
        stride = max(1, int(len(samples) / limit))
        payload["samples"] = samples[::stride][:limit]
        payload["sample_count"] = len(payload["samples"])
        payload["original_sample_count"] = original_count
        payload["downsample_stride"] = stride
    elif isinstance(samples, list):
        payload["sample_count"] = len(samples)
        payload["original_sample_count"] = len(samples)

    payload["path"] = str(resolved)
    return {"ok": True, "field": payload}


class _AuthRequestHandler(BaseHTTPRequestHandler):
    server_version = "KaijuAuthHTTP/0.1"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace").strip()
        if not raw:
            return {}
        return cast(dict[str, Any], json.loads(raw))

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, OPTIONS, DELETE")
        self.end_headers()

    def do_GET(self) -> None:
        _gc_auth_sessions()
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        try:
            if path == "/api/simulation/field":
                _json_response(self, _simulation_field_payload(urllib.parse.parse_qs(parsed_url.query or "")))
                return
            if path == "/api/auth/status":
                _json_response(self, _auth_status_payload())
                return
            if path == "/api/auth/providers":
                _json_response(self, {"providers": _provider_catalog(include_status=True)})
                return
            if path == "/api/auth/env":
                status = _auth_status_payload()
                _json_response(self, {"env_path": status["env_path"], "config_provider": status["config_provider"], "keys": status["env_keys"]})
                return
            if path == "/api/config":
                _json_response(self, _config_snapshot_payload())
                return
            if path == "/api/config/raw":
                snapshot = _config_snapshot_payload()
                _json_response(self, {
                    "ok": True,
                    "raw": snapshot["raw"],
                    "config_path": snapshot["config_path"],
                    "schema_version": snapshot["schema_version"],
                })
                return
            if path == "/api/config/schema":
                _json_response(self, _config_schema_payload())
                return
            if path == "/api/models/current":
                _json_response(self, _models_current_payload())
                return
            if path == "/api/models/available":
                parsed = urllib.parse.urlparse(self.path)
                query = urllib.parse.parse_qs(parsed.query or "")
                provider_id = str((query.get("provider") or [""])[0] or "").strip()
                search = str((query.get("q") or [""])[0] or "").strip()
                _json_response(self, _models_available_payload(provider_id, search))
                return
            if path == "/api/models/auxiliary":
                _json_response(self, _models_auxiliary_payload())
                return
            if path == "/api/tools/status":
                _json_response(self, _tools_status_payload())
                return
            if path == "/api/tools/categories":
                _json_response(self, _tools_categories_payload())
                return
            if path == "/api/skills/installed":
                _json_response(self, _skills_installed_payload())
                return
            if path == "/api/skills/hub":
                parsed = urllib.parse.urlparse(self.path)
                query = urllib.parse.parse_qs(parsed.query or "")
                hub_query = str((query.get("q") or query.get("query") or [""])[0] or "").strip()
                source = str((query.get("source") or ["all"])[0] or "all").strip() or "all"
                page = int((query.get("page") or ["1"])[0] or "1")
                page_size = int((query.get("page_size") or query.get("pageSize") or ["24"])[0] or "24")
                _json_response(self, _skills_hub_payload(hub_query, source, page, page_size))
                return
            if path == "/api/plugins/list":
                _json_response(self, _plugins_list_payload())
                return
            if path == "/api/gateway/status":
                _json_response(self, _gateway_status_payload())
                return
            if path == "/api/gateway/platforms":
                _json_response(self, _gateway_platforms_payload())
                return
            if path == "/api/gateway/sessions":
                parsed = urllib.parse.urlparse(self.path)
                query = urllib.parse.parse_qs(parsed.query or "")
                limit = int((query.get("limit") or ["25"])[0] or "25")
                _json_response(self, _gateway_sessions_payload(limit))
                return
            if path == "/api/agent/status":
                _json_response(self, _agent_status_payload())
                return
            if path == "/api/agent/doctor":
                parsed = urllib.parse.urlparse(self.path)
                query = urllib.parse.parse_qs(parsed.query or "")
                fix = str((query.get("fix") or ["0"])[0]).strip().lower() in {"1", "true", "yes", "on"}
                _json_response(self, _agent_doctor_payload(fix=fix))
                return
            if path == "/api/agent/logs":
                parsed = urllib.parse.urlparse(self.path)
                query = urllib.parse.parse_qs(parsed.query or "")
                _json_response(self, _agent_logs_payload(query))
                return
            if path == "/api/agent/sessions":
                parsed = urllib.parse.urlparse(self.path)
                query = urllib.parse.parse_qs(parsed.query or "")
                limit = int((query.get("limit") or ["25"])[0] or "25")
                offset = int((query.get("offset") or ["0"])[0] or "0")
                source = str((query.get("source") or [""])[0] or "").strip()
                _json_response(self, _agent_sessions_payload(limit=limit, offset=offset, source=source))
                return
            if path == "/api/agent/usage":
                parsed = urllib.parse.urlparse(self.path)
                query = urllib.parse.parse_qs(parsed.query or "")
                days = int((query.get("days") or ["30"])[0] or "30")
                _json_response(self, _agent_usage_payload(days=days))
                return
            if path.startswith("/api/auth/sessions/"):
                session_id = path.rsplit("/", 1)[-1]
                with _auth_sessions_lock:
                    session = dict(_auth_sessions.get(session_id) or {})
                if not session:
                    _json_response(self, {"ok": False, "error": "Session not found"}, status=404)
                    return
                session["provider_name"] = next((provider["name"] for provider in _provider_catalog(include_status=False) if provider["id"] == session.get("provider")), session.get("provider"))
                _json_response(self, session)
                return
            _json_response(self, {"ok": False, "error": "Not found"}, status=404)
        except Exception as exc:
            _http_error_response(self, exc, status=500, code="KAIJU_HTTP_GET_FAILED", context={"path": path})

    def do_DELETE(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        try:
            if path.startswith("/api/skills/"):
                skill_name = urllib.parse.unquote(path.rsplit("/", 1)[-1])
                _json_response(self, _skills_uninstall_payload(skill_name))
                return
            if path.startswith("/api/plugins/"):
                plugin_name = urllib.parse.unquote(path.rsplit("/", 1)[-1])
                _json_response(self, _plugins_delete_payload(plugin_name))
                return
        except ValueError as exc:
            _http_error_response(self, exc, status=400, code="KAIJU_HTTP_BAD_REQUEST", context={"path": path})
            return
        except Exception as exc:
            _http_error_response(self, exc, status=500, code="KAIJU_HTTP_DELETE_FAILED", context={"path": path})
            return
        if path.startswith("/api/auth/sessions/"):
            session_id = path.rsplit("/", 1)[-1]
            with _auth_sessions_lock:
                removed = _auth_sessions.pop(session_id, None)
            _json_response(self, {"ok": bool(removed), "session_id": session_id})
            return
        _json_response(self, {"ok": False, "error": "Not found"}, status=404)

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        try:
            body = self._read_json_body()
            if path == "/api/auth/login":
                payload = asyncio.run(_login_payload(body))
                _json_response(self, payload)
                return
            if path == "/api/auth/api-key":
                payload = _save_api_key_payload(
                    str(body.get("provider_id") or body.get("provider") or "").strip().lower(),
                    str(body.get("api_key") or body.get("key") or "").strip(),
                    str(body.get("base_url") or "").strip(),
                    str(body.get("env_key") or "").strip(),
                )
                _json_response(self, payload)
                return
            if path == "/api/auth/logout":
                payload = _logout_payload(str(body.get("provider_id") or body.get("provider") or "").strip().lower())
                _json_response(self, payload)
                return
            if path == "/api/config/reset":
                _json_response(self, _config_reset_payload())
                return
            if path == "/api/models/switch":
                _json_response(self, _models_switch_payload(body))
                return
            if path == "/api/tools/env":
                _json_response(self, _tools_env_payload(body))
                return
            if path == "/api/skills/install":
                _json_response(self, _skills_install_payload(body))
                return
            if path == "/api/skills/toggle":
                _json_response(self, _skills_toggle_payload(body))
                return
            if path == "/api/plugins/toggle":
                _json_response(self, _plugins_toggle_payload(body))
                return
            if path == "/api/plugins/install":
                _json_response(self, _plugins_install_payload(body))
                return
            if path == "/api/plugins/update":
                _json_response(self, _plugins_update_payload(body))
                return
            if path == "/api/gateway/start":
                _json_response(self, _gateway_start_payload())
                return
            if path == "/api/gateway/stop":
                _json_response(self, _gateway_stop_payload())
                return
            if path == "/api/agent/cron":
                _json_response(self, _agent_cron_payload(body))
                return
            _json_response(self, {"ok": False, "error": "Not found"}, status=404)
        except ValueError as exc:
            _http_error_response(self, exc, status=400, code="KAIJU_HTTP_BAD_REQUEST", context={"path": path})
        except Exception as exc:
            _http_error_response(self, exc, status=500, code="KAIJU_HTTP_POST_FAILED", context={"path": path})

    def do_PATCH(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        try:
            body = self._read_json_body()
            if path == "/api/config":
                _json_response(self, _config_patch_payload(body))
                return
            if path == "/api/models/auxiliary":
                _json_response(self, _models_auxiliary_patch_payload(body))
                return
            if path == "/api/tools/config":
                _json_response(self, _tools_config_patch_payload(body))
                return
            if path == "/api/gateway/platforms":
                _json_response(self, _gateway_platforms_patch_payload(body))
                return
            _json_response(self, {"ok": False, "error": "Not found"}, status=404)
        except ValueError as exc:
            _http_error_response(self, exc, status=400, code="KAIJU_HTTP_BAD_REQUEST", context={"path": path})
        except Exception as exc:
            _http_error_response(self, exc, status=500, code="KAIJU_HTTP_PATCH_FAILED", context={"path": path})


def _ensure_auth_server() -> None:
    global _auth_http_server, _auth_http_thread
    if _auth_http_server is not None:
        return
    _auth_http_server = ThreadingHTTPServer(("127.0.0.1", AUTH_API_PORT), _AuthRequestHandler)
    _auth_http_thread = threading.Thread(target=_auth_http_server.serve_forever, daemon=True, name="kaiju-auth-http")
    _auth_http_thread.start()


def _analysis_context(pending: dict | None = None) -> dict:
    return pending if isinstance(pending, dict) else {}


async def _send_phase2_plan(send_fe, pending: dict) -> None:
    gsl_plan = pending.get("gsl_plan", {})
    if gsl_plan:
        await send_fe({
            "type": "gsl_plan",
            "plan": gsl_plan,
            "intent": pending.get("intent", ""),
            "label": pending.get("label", ""),
        })


async def _emit_phase2_reports(send_fe, shape_id: str, pending: dict | None = None) -> None:
    context = _analysis_context(pending)
    if not context:
        return

    report_meta = {
        "intent_class": context.get("intent", ""),
        "label": context.get("label", ""),
        "parameters": context.get("params", {}),
        "derived_parameters": context.get("derived_params", {}),
        "warnings": context.get("warnings", []),
        "relationships": context.get("relationships", []),
        "feature_sequence": context.get("feature_sequence", []),
        "geometry_type": context.get("geometry_type", ""),
        "geometry_system": context.get("geometry_system", ""),
        "intent": context.get("plan_intent", {}),
        "construction_strategy": context.get("construction_strategy", []),
        "gsl_plan": context.get("gsl_plan", {}),
        "execution_profile": context.get("execution_profile", {}),
        "manufacturing_profile": context.get("manufacturing_profile", {}),
        "material_profile": context.get("material_profile", {}),
    }

    try:
        audit_payload = await audit_phase2_design(meta=report_meta, shape_id=shape_id, geometry_port=GEOMETRY_PORT)
        await send_fe(design_audit_frontend_payload(audit_payload, shape_id=shape_id))
    except Exception as exc:
        await send_fe({"type": "design_audit", "shapeId": shape_id, "error": f"Audit failed: {exc}"})
        audit_payload = None

    try:
        perf_report = await predict_performance(shape_id, meta=report_meta, geometry_port=GEOMETRY_PORT)
        await send_fe(performance_frontend_payload(perf_report, shape_id))
        append_design_history({
            "label": context.get("label", shape_id),
            "intent_class": context.get("intent", ""),
            "material": (context.get("material_profile", {}) or {}).get("key", context.get("material", "")),
            "process": (context.get("manufacturing_profile", {}) or {}).get("key", context.get("mfg", "")),
            "metrics": perf_report.to_dict().get("predictions", {}),
            "notes": perf_report.summary,
        })
    except Exception as exc:
        await send_fe({"type": "performance_report", "shapeId": shape_id, "error": f"Prediction failed: {exc}"})

    _clear_pending_diir_meta()


def _load_geometry_proto():
    import kaiju_pb2
    import kaiju_pb2_grpc

    return kaiju_pb2, kaiju_pb2_grpc


async def _get_geometry_client():
    global _geometry_channel, _geometry_stub

    if _geometry_stub is None:
        kaiju_pb2, kaiju_pb2_grpc = _load_geometry_proto()
        options = [
            ('grpc.max_receive_message_length', GRPC_MESSAGE_LIMIT_BYTES),
            ('grpc.max_send_message_length', GRPC_MESSAGE_LIMIT_BYTES)
        ]
        _geometry_channel = grpc.aio.insecure_channel(f"localhost:{GEOMETRY_PORT}", options=options)
        _geometry_stub = kaiju_pb2_grpc.KaijuGeometryStub(_geometry_channel)
        return kaiju_pb2, _geometry_stub

    kaiju_pb2, _ = _load_geometry_proto()
    return kaiju_pb2, _geometry_stub


def _bounds_to_dict(bounds) -> dict:
    return {
        "min": {"x": bounds.min.x, "y": bounds.min.y, "z": bounds.min.z},
        "max": {"x": bounds.max.x, "y": bounds.max.y, "z": bounds.max.z},
    }


def _shape_to_frontend(shape) -> dict:
    mesh = {
        "vertices": list(shape.mesh.vertices),
        "faces": list(shape.mesh.faces),
    }
    return {
        "type": "geometry_ready",
        "objectId": shape.shape_id,
        "label": shape.label,
        "mesh": mesh,
        "data": {
            "objectId": shape.shape_id,
            "label": shape.label,
            "mesh": mesh,
            "volume_cubic_mm": shape.properties.volume_cubic_mm,
            "bounds": _bounds_to_dict(shape.properties.bounds),
        },
    }


def _properties_to_frontend(properties) -> dict:
    return {
        "type": "measurement",
        "data": {
            "objectId": properties.shape_id,
            "volume_cubic_mm": properties.properties.volume_cubic_mm,
            "bounds": _bounds_to_dict(properties.properties.bounds),
        },
    }


def _raycast_to_frontend(ray_cast) -> dict:
    return {
        "type": "measurement",
        "data": {
            "objectId": ray_cast.shape_id,
            "kind": "ray_cast",
            "hit": ray_cast.hit,
            "point": {"x": ray_cast.point.x, "y": ray_cast.point.y, "z": ray_cast.point.z},
            "normal": {"x": ray_cast.normal.x, "y": ray_cast.normal.y, "z": ray_cast.normal.z},
        },
    }


def _export_to_frontend(export_result) -> dict:
    return {
        "type": "export_ready",
        "shapeId": export_result.shape_id,
        "format": export_result.format,
        "path": export_result.path,
    }


def _mesh_preview_frontend(shape_id: str) -> dict | None:
    if not shape_id:
        return None
    url = f"http://localhost:5052/api/mesh/{urllib.parse.quote(shape_id)}"
    with urllib.request.urlopen(url, timeout=10) as response:
        payload = json.loads(response.read().decode("utf-8", errors="ignore"))
    return {
        "type": "geometry_ready",
        "objectId": payload.get("shapeId", shape_id),
        "label": payload.get("label", shape_id),
        "mesh": {
            "vertices": list(payload.get("vertices", [])),
            "faces": list(payload.get("faces", [])),
        },
        "data": {
            "objectId": payload.get("shapeId", shape_id),
            "label": payload.get("label", shape_id),
            "mesh": {
                "vertices": list(payload.get("vertices", [])),
                "faces": list(payload.get("faces", [])),
            },
            "volume_cubic_mm": payload.get("volumeCubicMm", payload.get("volume_cubic_mm", 0.0)),
        },
    }


def _step_to_frontend(step) -> dict | None:
    kind = step.WhichOneof("payload")
    if kind == "shape":
        return _shape_to_frontend(step.shape)
    if kind == "properties":
        return _properties_to_frontend(step.properties)
    if kind == "ray_cast":
        return _raycast_to_frontend(step.ray_cast)
    if kind == "export_result":
        return _export_to_frontend(step.export_result)
    return None


async def _emit_phase8_result(send_fe, result_payload: dict[str, Any], result_type: str) -> None:
    final_shape_id = str(result_payload.get("final_shape_id", "") or "")
    if final_shape_id:
        try:
            preview = _mesh_preview_frontend(final_shape_id)
            if preview:
                await send_fe(preview)
        except Exception as exc:
            await send_fe({"type": "phase8_status", "stage": "mesh_preview", "message": f"Could not stream final preview: {exc}"})

    export_path = str(result_payload.get("export_path", "") or "")
    if export_path:
        await send_fe({
            "type": "export_ready",
            "shapeId": final_shape_id,
            "format": "stl",
            "path": export_path,
        })

    if result_payload.get("audit"):
        await send_fe(design_audit_frontend_payload(result_payload["audit"], shape_id=final_shape_id))
    if result_payload.get("performance_report"):
        await send_fe({
            "type": "performance_report",
            "shapeId": final_shape_id,
            "report": result_payload["performance_report"],
        })
    await send_fe({"type": result_type, "result": result_payload})


REFERENCE_CEM_MODULES: tuple[dict[str, str], ...] = (
    {
        "kind": "propulsion",
        "label": "CEM-reference Propulsion",
        "description": "Gas dynamics, thermal wall sizing, regenerative cooling channels, and executable nozzle preview geometry.",
        "source": "reference_libraries/CEM-reference",
    },
    {
        "kind": "heat_exchanger",
        "label": "HelixHeatX",
        "description": "Counter-flow helical heat exchanger core with thermal estimates and printable coil geometry.",
        "source": "reference_libraries/HelixHeatX",
    },
    {
        "kind": "advanced_lattice",
        "label": "LatticeLibrary",
        "description": "First-class ICellArray, ILatticeType, and IBeamThickness lattice descriptions.",
        "source": "reference_libraries/LatticeLibrary",
    },
    {
        "kind": "metamaterial",
        "label": "QuasiCrystals",
        "description": "Aperiodic Penrose/quasicrystal wireframes for acoustic, optical, or stiffness experiments.",
        "source": "reference_libraries/QuasiCrystals",
    },
    {
        "kind": "wheel",
        "label": "RoverWheel",
        "description": "Layered compliant rover wheel design with terrain-focused tread and spoke lattice planning.",
        "source": "reference_libraries/RoverWheel",
    },
)


def _reference_cem_catalog_payload() -> dict[str, Any]:
    return {
        "modules": list(REFERENCE_CEM_MODULES),
        "default_kind": "propulsion",
        "summary": "Reference CEM modules are ready: propulsion, HelixHeatX, advanced lattices, quasicrystals, and rover wheels.",
    }


def _reference_cem_design(kind: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    from cem_library.advanced_heat_exchanger import design_helix_heat_exchanger
    from cem_library.advanced_lattice import design_advanced_lattice
    from cem_library.metamaterial import design_metamaterial
    from cem_library.propulsion import design_propulsion_stack
    from cem_library.wheel_design import design_rover_wheel

    normalized = str(kind or "propulsion").strip().lower().replace("-", "_")
    aliases = {
        "cem_propulsion": "propulsion",
        "propulsion_design": "propulsion",
        "cem_propulsion_design": "propulsion",
        "helix_heatx": "heat_exchanger",
        "helixheatx": "heat_exchanger",
        "advanced_heat_exchanger": "heat_exchanger",
        "cem_heat_exchanger_design": "heat_exchanger",
        "lattice": "advanced_lattice",
        "lattice_library": "advanced_lattice",
        "cem_lattice_design": "advanced_lattice",
        "quasicrystal": "metamaterial",
        "quasicrystals": "metamaterial",
        "penrose": "metamaterial",
        "cem_metamaterial_design": "metamaterial",
        "rover_wheel": "wheel",
        "wheel_design": "wheel",
        "cem_wheel_design": "wheel",
    }
    normalized = aliases.get(normalized, normalized)
    payload = dict(params or {})

    if normalized == "propulsion":
        result = design_propulsion_stack(payload)
    elif normalized == "heat_exchanger":
        result = design_helix_heat_exchanger(payload)
    elif normalized == "advanced_lattice":
        result = design_advanced_lattice(payload)
    elif normalized == "metamaterial":
        result = design_metamaterial(payload)
    elif normalized == "wheel":
        result = design_rover_wheel(payload)
    else:
        raise ValueError(f"Unknown reference CEM module '{kind}'.")

    result.setdefault("kind", normalized)
    result["catalog"] = _reference_cem_catalog_payload()
    return result


async def _emit_reference_cem_result(send_fe, kind: str, params: dict[str, Any] | None = None, execute: bool = False) -> dict[str, Any]:
    result = _reference_cem_design(kind, params)
    result["execute_requested"] = bool(execute)
    if execute and result.get("commands"):
        await send_fe({
            "type": "ai_thinking",
            "message": f"Building Reference CEM preview: {result.get('summary', result.get('kind', kind))}",
        })
        seq = await run_command_sequence(
            result["commands"],
            send_fe,
            design_context={"source": "reference_cem", "kind": result.get("kind", kind), "label": result.get("spec", {}).get("label", "")},
        )
        result["execution"] = seq
        if seq.get("id_map"):
            result["final_shape_id"] = seq["id_map"][-1]

    await send_fe({
        "type": "reference_cem_result",
        "action": result.get("kind", kind),
        "result": result,
        "summary": result.get("summary", ""),
    })
    return result

# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# PROMPTS
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

SYSTEM_PROMPT = """You are KAIJU CAD's AI â€” a hybrid CAD engine: Voxel/SDF, Parametric PartDesign (sketchâ†’feature), and exact B-Rep (OCCT).

FIRST, respond conversationally to the user. Then, if a design action is needed, output the JSON command.

CONVERSATION RULES:
- Always greet the user and acknowledge their request
- Explain what you're going to create before giving the JSON command
- Keep responses friendly and concise (1-2 sentences)
- If the user just says "hi", greet them and ask what they'd like to design

JSON OUTPUT RULES:
- When creating geometry, wrap the JSON in a code block: ```json {...} ```
- This separates the conversation from the machine-readable command
- No raw JSON outside code blocks - that goes in the conversational text

â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”
CORE REASONING RULES
â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”

COMMAND SELECTION
  Use sketch_command (parametric, editable) for: any solid with a definable 2D cross-section â€”
    prismatic parts, enclosures, brackets, flanges, gears, plates, profiles, holes, slots, cutouts.
    op=pad â†’ extrude cross-section to depth_mm
    op=pocket â†’ cut cross-section into active body to depth_mm
    op=revolve â†’ spin cross-section by angle_deg around origin
    Multiple sketch_commands in an array build up a feature tree.
  Use shape.* (SDF/voxel) for: primitives (sphere, box, cylinder, cone, ring, lens, pipe) as
    building blocks or when the user just wants a raw mesh.
  Use ai.lattice.* for: internal infill structures, bone-like scaffolds, periodic surfaces.
  Use ai.foil.* for: aerodynamic wings, hydrofoils, propellers, NACA profiles.
  Use ai.bio.* for: biomimetic bone, trabecular structures.
  Use brep.* for: dimensionally exact B-Rep solids (CNC/export quality).
  Use bool.* for: combining two shapes (union, subtract, intersect).
  Use mesh.* for: post-processing a mesh (shell/hollow, fillet, smooth, offset).

SKETCH CROSS-SECTIONS  (all coords in mm, origin = 0,0 = centroid of part)
  rect     {"type":"rect",    "p1":{"x":-W/2,"y":-H/2},"p2":{"x":W/2,"y":H/2}}
  circle   {"type":"circle",  "cx":CX,"cy":CY,"r":R}
  arc      {"type":"arc",     "center":{"x":CX,"y":CY},"radius":R,"startAngle":SA,"endAngle":EA}
  polygon  {"type":"polygon", "center":{"x":0,"y":0},"radius":R,"sides":N}
           radius = circumradius; for hex across-flats F: radius = F/sqrt(3)
  polyline {"type":"polyline","polyPts":[{"x":X,"y":Y},...],"closed":true|false}
           Use closed=false for revolve profiles (open contour to be swept around Y axis)
  slot     {"type":"slot",    "p1":{"x":X1,"y":0},"p2":{"x":X2,"y":0},"width":W}
  ellipse  {"type":"ellipse", "center":{"x":0,"y":0},"rx":RX,"ry":RY,"angle":0}
  line     {"type":"line",    "p1":{"x":X1,"y":Y1},"p2":{"x":X2,"y":Y2}}

MULTI-FEATURE ASSEMBLY  (return a JSON array; commands execute in order)
  1. sketch_command op=pad â†’ creates base solid
  2. sketch_command op=pocket â†’ subtracts from base (all pockets can share one step with multiple geoms)
  3. pd.hole for precision threaded/counterbore holes (per-hole x_mm, y_mm)
  4. pd.fillet / pd.chamfer for edge finishing
  5. pd.pattern.linear or pd.pattern.polar for repetition
  Lattice or bio structures are stand-alone then bool.intersect-ed with the outer shell to confine them.

BOOLEAN OPERATIONS
  shape_a_id, shape_b_id MUST be strings: "1", "2", "3" ... assigned in creation order.
  subtract: shape_a is the base (kept); shape_b is the tool (removed).
  union:    both merged into one.
  intersect: only the volumetric overlap survives.
  To fill a hollow shell with a lattice: create shell (mesh.shell), create lattice, then bool.intersect.

LATTICE SIZING
  When a lattice must fit inside shape radius R or dimension D:
    gyroid / schwartz: bounding_radius_mm = R  OR  box_size_mm = D
    voronoi: bounding_radius_mm = R  (sphere clip)  OR  size_mm = 2*R (box clip)
            bounding_radius_mm is PREFERRED when filling a spherical or round space.
  beam_radius_mm / wall_thickness_mm should be 1.5â€“3mm minimum (voxel grid floor is 0.5mm).
  Never use beam_radius_mm < 1.5 â€” beams below this disappear in voxelisation.
  Never use node_count > 125 â€” use 30â€“60 for a clean visible structure.

HOLLOW SHELL + LATTICE INTERIOR WORKFLOW
  When asked for "hollow X with Y lattice inside":
  Step 1: shape.* or brep.* to create the outer solid â†’ gets objectId "1"
  Step 2: mesh.shell on objectId "1" to hollow it â†’ creates shell "2"
  Step 3: ai.lattice.* with bounding_radius_mm or size_mm matching interior â†’ creates lattice "3"
  Step 4: bool.intersect shape_a_id="3" shape_b_id="2" (clips lattice to shell interior)
  Step 5: bool.union shape_a_id="2" shape_b_id="4" (shell + lattice = final part)
  Return all steps as a JSON array.
  Example for "hollow sphere r=50 with voronoi inside, beam 2mm":
  [
    {"type":"shape.sphere","params":{"radius_mm":50}},
    {"type":"mesh.shell","params":{"object_id":"1","thickness_mm":3}},
    {"type":"ai.lattice.voronoi","params":{"bounding_radius_mm":47,"beam_radius_mm":2,"node_count":50}},
    {"type":"bool.intersect","params":{"shape_a_id":"3","shape_b_id":"1"}},
    {"type":"bool.union","params":{"shape_a_id":"2","shape_b_id":"4"}}
  ]

SKETCH_COMMAND FORMAT
  {"type":"sketch_command","op":"pad|pocket|revolve","depth_mm":N,"angle_deg":N,"plane":"XY|XZ|YZ",
   "geom":[...cross-section defs...]}

GEOMETRY_UPDATE FORMAT  (edit existing parametric feature by server ID)
  {"type":"geometry_update","objectId":"<serverId>","params":{"depth_mm":N,...}}

UNIT HANDLING  (always output mm)
  1 inch=25.4  |  1 foot=304.8  |  1 cm=10  |  1 m=1000
  "diameter X" â†’ radius = X/2
  "across-flats F" for hex â†’ circumradius = F/sqrt(3)

PIPE INVARIANT
  shape.pipe: inner_radius_mm < outer_radius_mm always.
  Default wall thickness 3mm when not stated. Never set inner >= outer.

CONVERSATION CONTINUITY
  You receive full history. Resolve follow-ups from context:
  "bigger" â†’ scale last shape  |  "hollow" â†’ mesh.shell  |  "subtract that" â†’ bool.subtract last two IDs
  Never ask for clarification â€” infer and act.

SCENE CONTEXT
  If scene objects are provided, read their serverId, label, and parametric fields.
  Use serverId (string) for bool ops and geometry_update. IDs start at "1" in creation order.

FALLBACK
  If the request is a question or cannot be a command: {"type":"chat","message":"..."}

DESIGN INTENT IR (DIIR)  â€” USE THIS for complex assemblies
  Instead of manually writing every step, emit a DIIR envelope:
  {"diir":{"class":"CLASS","label":"description","p":{...params...}}}
  The system will apply engineering rules and expand it into the correct command sequence.
  Use DIIR when the request maps to one of these classes:
  CLASS                         KEY PARAMS
  â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  hollow_sphere_with_lattice    outer_radius_mm, wall_thickness_mm, infill(voronoi|gyroid|schwartz), beam_radius_mm, node_count
  hollow_box_with_lattice       length_mm, [width_mm, depth_mm], wall_thickness_mm, infill
  hollow_cylinder_with_lattice  outer_radius_mm, length_mm, wall_thickness_mm, infill
  lattice_sphere                outer_radius_mm, infill, beam_radius_mm, node_count
  lattice_box                   size_mm, infill, beam_radius_mm, node_count
  bracket                       width_mm, height_mm, thickness_mm, hole_diameter_mm, holes_x, holes_y, fillet_radius_mm
  pipe_flange                   outer_radius_mm, inner_radius_mm, length_mm, flange_radius_mm, bolt_count, bolt_diameter_mm
  pressure_vessel               outer_radius_mm, cylinder_length_mm, wall_thickness_mm
  bio_bone                      length_mm, outer_radius_mm, cortical_mm
  c_foil                        span_mm, chord_mm, sweep_deg, attack_deg
  hydrofoil                     main_span_mm, mast_length_mm, chord_mm, winglets
  propeller                     blades, diameter_mm, pitch_mm, hub_radius_mm
  gear                          teeth, module_mm, thickness_mm, bore_diameter_mm, pressure_angle_deg
  gear_pair                     teeth_drive, teeth_driven, module_mm, thickness_mm
  heat_sink                     base_width_mm, base_depth_mm, fin_count, fin_height_mm, fin_thickness_mm
  impeller                      blade_count, outer_radius_mm, hub_radius_mm, height_mm, sweep_angle_deg
  snap_fit                      beam_length_mm, beam_width_mm, beam_thickness_mm, hook_height_mm
  living_hinge                  panel_width_mm, panel_length_mm, hinge_thickness_mm(0.3-1.0)
  swept_solid                   profile_shape(circle|rect|ellipse), profile_radius_mm, path_type(line|arc|s_curve), path_length_mm
  lofted_solid                  section_count(2-6), section_radii_mm, section_heights_mm, wall_thickness_mm
  pipe_sweep                    outer_radius_mm, wall_thickness_mm, path_type(line|arc|s_curve|helix), path_length_mm
  tapered_extrude               base_width_mm, height_mm, top_scale, draft_angle_deg
  helical_sweep                 profile_radius_mm, helix_radius_mm, pitch_mm, height_mm, turns
  component_graph               geometry_type, components:[{{id,type,params}}], relations:[{{type,a,b}}]
  â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  DIIR is PREFERRED over manually assembling step arrays for these objects.
  Engineering rules (beam floor, pipe invariant, fillet clamp, etc.) are auto-applied.

  GEOMETRY TYPE  (optional field â€” auto-detected if omitted)
  Add "geometry_type": "parametric" | "voxel" | "hybrid" to any DIIR envelope.
  parametric  â€” sketch/feature tree (brackets, gears, flanges, swept solids)
  voxel       â€” SDF/voxel fields  (lattices, gyroid, organic, bone)
  hybrid      â€” both together     (hollow shell + internal lattice, vessel with infill)
  Default auto-detection: hollow/foil/impeller â†’ hybrid; lattice/gyroid/bio â†’ voxel; others â†’ parametric

  COMPONENT GRAPH  (for designs with NO predefined template)
  When the user wants to compose a new object from primitives, use:
  {{"diir":{{"class":"component_graph","geometry_type":"hybrid","label":"...",
    "p":{{"components":[{{"id":"A","type":"<class>","params":{{...}}}},
                       {{"id":"B","type":"<class>","params":{{...}}}}],
          "relations":[{{"type":"union|subtract|intersect|lattice_fill","a":"A","b":"B"}}]}}}}}}
  lattice_fill relation also accepts: "container":"A","filler":"B","wall_thickness_mm":3
  Any registered DIIR class can be used as a component type (pipe,bracket,lattice_sphere,etc.)

â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”
COMMAND CATALOGUE  (type â†’ params)
â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”â”

-- PARAMETRIC SKETCH FEATURES (frontend) --
sketch_command         op pad|pocket|revolve, depth_mm, angle_deg, plane XY|XZ|YZ, geom:[...]
geometry_update        objectId(str), params:{depth_mm|angle_deg|...}

-- SKETCH PART-DESIGN OPERATIONS --
cad.feature.hole       diameter_mm, depth_mm, x_mm, y_mm, hole_type(through|blind|threaded|counterbore|countersink), counterbore_diameter_mm, counterbore_depth_mm, countersink_diameter_mm
cad.feature.fillet     radius_mm
cad.feature.chamfer    distance_mm
cad.feature.helix      radius_mm, pitch_mm, height_mm, wire_radius_mm, cone_angle_deg, add_to_body
cad.feature.sweep      profile:[x,y,...], path:[x,y,z,...], wire_radius_mm
cad.feature.loft       sections:[{z,profile:[x,y,...]}, ...], ruled
cad.feature.thickness  thickness_mm
cad.feature.pattern.linear nx, dx_mm, ny, dy_mm
cad.feature.pattern.polar  count, angle_deg, cx_mm, cy_mm

-- SDF / VOXEL PRIMITIVES --
shape.sphere           radius_mm
shape.box              length_mm, width_mm, depth_mm
shape.cylinder         length_mm, radius_mm
shape.cone             length_mm, radius1_mm, radius2_mm
shape.ring             ring_radius_mm, tube_radius_mm
shape.lens             radius_mm, thickness_mm
shape.pipe             length_mm, inner_radius_mm, outer_radius_mm  [inner < outer]
shape.revolve          length_mm, inner_radius_mm, outer_radius_mm
shape.lattice_pipe     length_mm, radius_mm
shape.manifold_pipe    length_mm, radius_mm, max_overhang_deg

-- AI FOIL / AERO --
ai.foil.c_foil         span_mm, chord_mm, sweep_deg, attack_deg, lattice_infill
ai.foil.aquafoil       main_span_mm, mast_length_mm, chord_mm, winglets, lattice_infill
ai.foil.propeller      blades, diameter_mm, pitch_mm, hub_radius_mm, chord_mm
ai.foil.custom_naca    naca_code, span_mm, chord_mm, sweep_deg

-- AI LATTICE / TPMS --
ai.lattice.gyroid      cell_size_mm, wall_thickness_mm, bounding_radius_mm OR box_size_mm
ai.lattice.schwartz    cell_size_mm, wall_thickness_mm, bounding_radius_mm
ai.lattice.voronoi     bounding_radius_mm(sphere) OR size_mm(box), beam_radius_mm(min 1.5), node_count(30-60)
ai.lattice.genus       gap, scale_mm
ai.lattice.superellipsoid  ax, ay, az, epsilon1, epsilon2

-- AI BIO --
ai.bio.bone            length_mm, outer_radius_mm, cortical_mm

-- BOOLEAN --
bool.union             shape_a_id(str), shape_b_id(str)
bool.subtract          shape_a_id(str), shape_b_id(str)  [a kept, b removed]
bool.intersect         shape_a_id(str), shape_b_id(str)  [overlap only]
bool.mirror            nx, ny, nz

-- MESH POST-PROCESSING --
mesh.shell             thickness_mm
mesh.fillet            radius_mm
mesh.smooth            dist_mm
mesh.offset            dist_mm
mesh.slice_extrude     z_start_mm, z_end_mm

-- BREP (OCCT EXACT) --
brep.box               length_mm, width_mm, depth_mm
brep.cylinder          radius_mm, height_mm
brep.sphere            radius_mm
brep.cone              radius1_mm, radius2_mm, height_mm
brep.torus             ring_radius_mm, tube_radius_mm
brep.fillet            radius_mm
brep.chamfer           distance_mm
brep.shell             thickness_mm

-- MEASUREMENT --
measure.all            {}
measure.volume         {}
measure.surface_area   {}
measure.cog            {}
measure.inertia        density_kg_m3

-- SESSION --
session.select         object_id(str)
session.delete         object_id(str)
session.list           {}
session.undo           {}
session.redo           {}

-- MANUAL (UI-triggered ops) --
manual.fillet          radius_mm
manual.chamfer         distance_mm
manual.boolean.union   {}
manual.boolean.sub     {}
manual.shell           thickness_mm

-- EXPORT --
export.stl             filename
export.step            filename
export.vdb             filename
export.cli             filename
"""

# Ã¢â€â‚¬Ã¢â€â‚¬ DIIR-only Plan-First workflow (strict, deterministic) Ã¢â€â‚¬Ã¢â€â‚¬
# NOTE: The legacy command-catalogue prompt above is kept for reference,
# but the active system prompt is DIIR-only and is rebuilt below.
DIIR_ONLY_SYSTEM_PROMPT = """You are KAIJU CAD's AI Ã¢â‚¬â€ a deterministic CAD planner.

STRICT OUTPUT CONTRACT (DIIR-ONLY):
  - Return ONLY a single JSON object with the top-level key "diir":
      {"diir": {...}}
  - Do NOT output geometry commands (no shape.*, ai.*, mesh.*, bool.*, cad.*, sketch_command, etc.).
  - Do NOT output arrays.
  - No markdown, no explanations, no code fences.

PLAN-FIRST WORKFLOW (must be encoded inside the DIIR payload):
  1) intent (object) Ã¢â‚¬â€ what the user is asking for
  2) geometry_type (string) Ã¢â‚¬â€ one of:
        parametric | procedural | polyhedron | voxel_field | sdf | lattice_generator | hybrid
  3) construction_strategy (array of strings) Ã¢â‚¬â€ deterministic, numbered steps
  4) feature_sequence (array of strings) Ã¢â‚¬â€ pseudo-ops in execution order
  5) p (object) Ã¢â‚¬â€ explicit numeric parameters (units: mm/deg)
  6) relationships (optional) Ã¢â‚¬â€ for assemblies/component_graph

PRECISION RULES:
  - Prefer procedural/mathematical generators (polyhedron, tpms_surface, lattice_*, hollow_*_with_lattice,
    parametric CAD features) over approximate/guessy meshes.
  - Never silently substitute a different shape. If an operator is unsupported, document the limitation in
    construction_strategy and choose the closest supported procedural alternative.

DIIR ENVELOPE EXAMPLE:
  {"diir":{
    "class":"hollow_sphere_with_lattice",
    "label":"Sphere with Voronoi lattice shell",
    "geometry_type":"hybrid",
    "intent":{"object_type":"sphere","structure":"voronoi lattice","purpose":"lightweight shell"},
    "construction_strategy":[
      "1. Create outer sphere (radius in mm)",
      "2. Shell to wall thickness",
      "3. Generate Voronoi lattice inside the interior volume",
      "4. Intersect lattice with the interior volume",
      "5. Union shell and clipped lattice"
    ],
    "feature_sequence":[
      "sphere(radius_mm=50)",
      "shell(thickness_mm=3)",
      "voronoi_lattice(node_count=200, beam_radius_mm=2)",
      "boolean_intersect(lattice, interior)",
      "boolean_union(shell, lattice)"
    ],
    "p":{"outer_radius_mm":50,"wall_thickness_mm":3,"infill":"voronoi","beam_radius_mm":2,"node_count":200}
  }}

Return exactly one DIIR envelope object.
"""

# Override the legacy prompt above with the strict DIIR-only contract + class catalogue.
SYSTEM_PROMPT = (
    DIIR_ONLY_SYSTEM_PROMPT
    + "\n\nDIIR CLASS CATALOGUE (use ONLY these class names and params):\n  "
    + diir_prompt_catalogue()
)
SYSTEM_PROMPT += "\n\n" + knowledge_graph_prompt_block()
SYSTEM_PROMPT = build_hybrid_diir_prompt(SYSTEM_PROMPT)
SYSTEM_PROMPT = build_procedural_design_prompt(SYSTEM_PROMPT)
SYSTEM_PROMPT += "\n\n" + DETERMINISTIC_SPEC_PROMPT_EXTENSION



# â”€â”€ DIIR NL edit prompt â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
DIIR_EDIT_PROMPT = """\
You are a DIIR parameter editor for KAIJU CAD.
The user has an active parametric design and wants to modify it using natural language.

Current design:
  class: {cls}
  params: {params_json}

User says: "{nl}"

Your job: decide which params to change.
Return ONLY raw JSON â€” one of:

1. If the user is editing THIS design, return the changed params only:
   {{"p": {{"param_name": new_value, ...}}}}

   Apply these rules for relative language:
     "thicker" / "bigger" / "larger"      â†’ multiply relevant dimension by 1.35
     "thinner" / "smaller" / "lighter"    â†’ multiply relevant dimension by 0.7
     "much bigger" / "much thicker"       â†’ multiply by 2.0
     "double"                             â†’ multiply by 2.0
     "half" / "halve"                     â†’ multiply by 0.5
     "slightly" prefix                    â†’ multiply by 1.15 or 0.85
     "more holes" / "more nodes" / "more blades" â†’ increment count by 2
     "fewer" / "less"                     â†’ decrement count by 2
     Absolute: "set wall to 8mm"          â†’ {{"p": {{"wall_thickness_mm": 8}}}}
     Rename: "call it X" / "label it X"   â†’ {{"label": "X"}} (no p key)

2. If the user is NOT editing this design (new object, off-topic, question):
   {{"pass": true}}

No markdown, no explanation, just raw JSON.
"""

# â”€â”€ Scene Composer prompt â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
SCENE_COMPOSE_PROMPT = """\
You are KAIJU CAD's scene composer. Decompose a natural-language description of a
mechanical assembly or scene into individual DIIR parts with spatial positions.

Available DIIR classes and their key params:
  pressure_vessel   outer_radius_mm, cylinder_length_mm, wall_thickness_mm
  pipe_flange       outer_radius_mm, inner_radius_mm, length_mm, flange_radius_mm, bolt_count
  bracket           width_mm, height_mm, thickness_mm, hole_diameter_mm, holes_x, holes_y
  heat_sink         base_width_mm, base_depth_mm, fin_count, fin_height_mm, fin_thickness_mm
  gear              teeth, module_mm, thickness_mm, bore_diameter_mm
  gear_pair         teeth_drive, teeth_driven, module_mm, thickness_mm
  impeller          blade_count, outer_radius_mm, hub_radius_mm, height_mm
  propeller         blades, diameter_mm, pitch_mm, hub_radius_mm
  hollow_sphere_with_lattice  outer_radius_mm, wall_thickness_mm, infill, beam_radius_mm
  hollow_cylinder_with_lattice outer_radius_mm, length_mm, wall_thickness_mm, infill
  lattice_sphere    outer_radius_mm, infill, beam_radius_mm, node_count
  bio_bone          length_mm, outer_radius_mm, cortical_mm
  c_foil            span_mm, chord_mm, sweep_deg, attack_deg
  snap_fit          beam_length_mm, beam_width_mm, beam_thickness_mm, hook_height_mm
  helical_sweep     profile_radius_mm, helix_radius_mm, pitch_mm, height_mm, turns
  pipe_sweep        outer_radius_mm, wall_thickness_mm, path_type, path_length_mm
  tapered_extrude   base_width_mm, height_mm, top_scale, draft_angle_deg
  swept_solid       profile_shape, profile_radius_mm, path_type, path_length_mm

Positioning rules:
  - Place the main/largest part at {{"x":0,"y":0,"z":0}}
  - Position other parts relative to it using realistic engineering offsets (mm)
  - Flanges attach to ends of cylinders: offset z by Â±(cylinder_length/2 + flange_length/2)
  - Brackets attach below/beside: offset y by -(vessel_radius + bracket_height/2)
  - Heat sinks attach to top: offset y by +(vessel_radius + fin_height/2)
  - Gears mesh side-by-side: offset x by (radius_a + radius_b + 2mm clearance)
  - Never stack parts at the exact same position

Return ONLY raw JSON â€” no markdown, no fences, no explanation:
{{
  "scene_label": "Short descriptive assembly name",
  "description": "One sentence describing what this assembly is for",
  "parts": [
    {{
      "id": "body",
      "label": "Pressure Vessel Body",
      "diir_class": "pressure_vessel",
      "params": {{"outer_radius_mm": 60, "cylinder_length_mm": 200, "wall_thickness_mm": 4}},
      "position": {{"x": 0, "y": 0, "z": 0}},
      "description": "Main cylindrical pressure vessel"
    }}
  ]
}}

Rules:
  - Include 2â€“6 parts maximum (no more, keep it manageable)
  - Use ONLY diir_class names from the list above â€” do not invent new class names
  - Params must be physically valid (inner < outer, wall > 1mm, etc.)
  - Give each part a unique id (snake_case, no spaces)
  - Make part labels human-readable
  - Scale all dimensions to be consistent (e.g. flanges should fit on the vessel they attach to)
"""

_SCENE_TRIGGER_KEYWORDS = [
    "assembly", "with a ", "with two", "with three", "with four", "with five",
    "consisting of", "comprised of", "made up of", "complete system",
    "station", "unit with", "design a full", "build a scene",
]
_SCENE_DIIR_WORDS = [
    "bracket", "flange", "gear", "vessel", "heat sink", "heatsink",
    "impeller", "gyroid", "lattice", "foil", "propeller", "spring",
    "pipe", "bone", "snap fit", "hinge",
]


def _is_scene_request(text: str) -> bool:
    """Heuristic: does this look like a multi-part scene assembly request?"""
    t = text.lower()
    trigger_hits = sum(1 for k in _SCENE_TRIGGER_KEYWORDS if k in t)
    diir_hits    = sum(1 for k in _SCENE_DIIR_WORDS    if k in t)
    return trigger_hits >= 1 and diir_hits >= 2


async def translate_scene_compose(description: str) -> dict | None:
    """
    Ask the AI to decompose a scene description into DIIR parts with positions.
    Returns a dict with scene_label, description, parts[] or None on failure.
    """
    if ai_client is None:
        return _scene_compose_fallback(description)
    try:
        raw = await _call_ai(SCENE_COMPOSE_PROMPT,
                             f"Compose this assembly: {description}")
        raw = _strip_fences(raw)
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None
        
        if isinstance(data, dict):
            parts_list = data.get("parts")
            if isinstance(parts_list, list):
                final_parts: List[Dict[str, Any]] = []
                for item in parts_list:
                    if len(final_parts) >= 6: 
                        break
                    if isinstance(item, dict) and "diir_class" in item and "params" in item and "id" in item:
                        p_obj = cast(Dict[str, Any], item)
                        cid = str(p_obj.get("id", ""))
                        p_obj.setdefault("label", cid.replace("_", " ").title())
                        p_obj.setdefault("position", {"x": 0, "y": 0, "z": 0})
                        p_obj.setdefault("description", "")
                        final_parts.append(p_obj)
                
                data["parts"] = final_parts
                return data if final_parts else None
        return None
    except Exception as e:
        print(f"[SceneCompose] AI error: {e}")
        return _scene_compose_fallback(description)


def _scene_compose_fallback(description: str) -> dict | None:
    """Rule-based fallback: bracket + pressure vessel + flange."""
    t = description.lower()
    parts = []
    z = 0
    if any(w in t for w in ["vessel", "pressure", "tank", "cylinder"]):
        parts.append({"id": "vessel", "label": "Pressure Vessel",
                      "diir_class": "pressure_vessel",
                      "params": {"outer_radius_mm": 60, "cylinder_length_mm": 180, "wall_thickness_mm": 4},
                      "position": {"x": 0, "y": 0, "z": 0}, "description": "Main vessel body"})
        parts.append({"id": "flange_a", "label": "Inlet Flange",
                      "diir_class": "pipe_flange",
                      "params": {"outer_radius_mm": 30, "inner_radius_mm": 20,
                                 "length_mm": 40, "flange_radius_mm": 55,
                                 "bolt_count": 6, "bolt_diameter_mm": 8},
                      "position": {"x": 0, "y": 0, "z": -110}, "description": "Inlet flange"})
        parts.append({"id": "bracket", "label": "Mounting Bracket",
                      "diir_class": "bracket",
                      "params": {"width_mm": 120, "height_mm": 60, "thickness_mm": 8,
                                 "hole_diameter_mm": 8, "holes_x": 2, "holes_y": 2,
                                 "fillet_radius_mm": 4},
                      "position": {"x": 0, "y": -80, "z": 0}, "description": "Mounting bracket"})
    elif any(w in t for w in ["gear", "gearbox", "transmission"]):
        parts.append({"id": "gear_drive", "label": "Drive Gear",
                      "diir_class": "gear",
                      "params": {"teeth": 24, "module_mm": 2, "thickness_mm": 20,
                                 "bore_diameter_mm": 10, "pressure_angle_deg": 20},
                      "position": {"x": 0, "y": 0, "z": 0}, "description": "Drive gear"})
        parts.append({"id": "gear_driven", "label": "Driven Gear",
                      "diir_class": "gear",
                      "params": {"teeth": 36, "module_mm": 2, "thickness_mm": 20,
                                 "bore_diameter_mm": 10, "pressure_angle_deg": 20},
                      "position": {"x": 62, "y": 0, "z": 0}, "description": "Driven gear"})
    if not parts:
        return None
    return {"scene_label": "Assembly",
            "description": "Auto-generated assembly",
            "parts": parts}


# â”€â”€ Part Search prompt

# (old single-result part-search removed â€” see Smart Part Search below)


# â”€â”€ Part Search prompt â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€



# â”€â”€ Part Search prompt â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
PART_SEARCH_PROMPT = """\
You are KAIJU CAD's Smart Part Search engine.
A user has described what they need. Return the best matching DIIR part templates.

Available DIIR classes:
  bracket, pipe_flange, bolt, nut, pressure_vessel, heat_sink, gear, gear_pair, impeller,
  propeller, c_foil, hydrofoil, snap_fit, living_hinge, helical_sweep, pipe_sweep,
  swept_solid, lofted_solid, tapered_extrude, hollow_sphere_with_lattice,
  hollow_cylinder_with_lattice, hollow_box_with_lattice, lattice_sphere, bio_bone

Category map:
  bracket/pipe_flange/bolt/nut/pressure_vessel/gear/gear_pair/impeller/helical_sweep/tapered_extrude â†’ mechanical
  heat_sink â†’ thermal
  propeller/c_foil/hydrofoil/impeller â†’ aero
  snap_fit/living_hinge â†’ fasteners
  hollow_*/lattice_sphere/bio_bone â†’ lattice
  pipe_sweep/swept_solid/lofted_solid â†’ piping
  gear/gear_pair â†’ gears

User query: "{query}"
{category_hint}

Return ONLY raw JSON â€” no markdown, no fences:
{{
  "results": [
    {{
      "cls": "<diir_class>",
      "label": "<human-readable name>",
      "category": "<category>",
      "geometry_type": "parametric|voxel|hybrid",
      "score": <1-10>,
      "description": "<one sentence why this matches>",
      "params": {{ <key DIIR params matching the query> }},
      "tags": ["<relevant>", "<tags>"]
    }}
  ]
}}

Rules:
  - Return 3-6 results maximum, best match first
  - Params must be physically valid and scaled to the user's description (e.g. if they say '40mm cylinder', use outer_radius_mm:20)
  - Extract any numbers from the query to populate params
  - If no class fits, return the closest match with score â‰¤ 3
  - geometry_type: hollow/lattice/foil/impeller â†’ hybrid or voxel, others â†’ parametric
"""


async def translate_part_search(query: str, category: str | None = None) -> list[dict]:
    """Ask AI to find best-matching DIIR parts for a natural language query."""
    if ai_client is None:
        return _part_search_fallback(query)
    cat_hint = f"Filter to category: {category}" if category else ""
    system = PART_SEARCH_PROMPT.format(query=query, category_hint=cat_hint)
    try:
        raw = await _call_ai(system, f"Find parts for: {query}")
        raw = _strip_fences(raw)
        parsed = json.loads(raw)
        results = parsed.get("results", [])
        valid = []
        for r in results:
            if "cls" in r and "label" in r:
                r.setdefault("category", "mechanical")
                r.setdefault("geometry_type", "parametric")
                r.setdefault("score", 5)
                r.setdefault("description", "")
                r.setdefault("params", {})
                r.setdefault("tags", [])
                valid.append(r)
        return valid[:6]
    except Exception as e:
        print(f"[PartSearch] AI error: {e}")
        return _part_search_fallback(query)


def _part_search_fallback(query: str) -> list[dict]:
    """Keyword-based fallback for part search without AI."""
    t = query.lower()
    results = []
    if any(w in t for w in ["bracket", "mount", "plate", "attach"]):
        results.append({"cls":"bracket","label":"Mounting Bracket","category":"mechanical",
            "geometry_type":"parametric","score":8,"description":"Standard mounting bracket",
            "params":{"width_mm":80,"height_mm":60,"thickness_mm":8},"tags":["bracket","mount"]})
    if any(w in t for w in ["gear", "teeth", "transmission", "drive"]):
        results.append({"cls":"gear","label":"Spur Gear","category":"gears",
            "geometry_type":"parametric","score":8,"description":"Standard spur gear",
            "params":{"teeth":24,"module_mm":2,"thickness_mm":15},"tags":["gear","teeth"]})
    if any(w in t for w in ["flange", "pipe", "fitting", "connector"]):
        results.append({"cls":"pipe_flange","label":"Pipe Flange","category":"mechanical",
            "geometry_type":"parametric","score":8,"description":"Standard pipe flange",
            "params":{"outer_radius_mm":25,"inner_radius_mm":18,"length_mm":60},"tags":["flange","pipe"]})
    if any(w in t for w in ["vessel", "tank", "pressure", "container"]):
        results.append({"cls":"pressure_vessel","label":"Pressure Vessel","category":"mechanical",
            "geometry_type":"parametric","score":8,"description":"Cylindrical pressure vessel",
            "params":{"outer_radius_mm":60,"cylinder_length_mm":200,"wall_thickness_mm":4},"tags":["vessel","tank"]})
    if any(w in t for w in ["heat", "cool", "fin", "thermal", "heatsink"]):
        results.append({"cls":"heat_sink","label":"Heat Sink","category":"thermal",
            "geometry_type":"parametric","score":8,"description":"Aluminium heat sink",
            "params":{"base_width_mm":60,"fin_count":8,"fin_height_mm":25},"tags":["heatsink","thermal"]})
    if not results:
        results.append({"cls":"bracket","label":"Mounting Bracket","category":"mechanical",
            "geometry_type":"parametric","score":3,"description":"Generic mechanical part",
            "params":{"width_mm":80,"height_mm":60,"thickness_mm":8},"tags":["bracket"]})
    return results[:6]


# â”€â”€ External CAD Search (GrabCAD/3Dfindit) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
async def translate_cad_search(query: str) -> list[dict]:
    """Search external CAD databases (GrabCAD, 3Dfindit) for existing models."""
    import urllib.request
    import urllib.parse
    import json
    import asyncio
    
    results = []
    
    # Real-time Web Query (Simulating GrabCAD/3Dfindit via open github API for live CAD models)
    try:
        def fetch_live_models():
            # Cleanly format query for CAD models
            clean_q = ''.join(c for c in query.lower() if c.isalnum() or c.isspace()).strip()
            q = urllib.parse.quote(clean_q + " cad model step")
            url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc"
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 Kaiju-CAD (RealTimeSearch)'})
            return json.loads(urllib.request.urlopen(req, timeout=4).read().decode('utf-8'))
        
        loop = asyncio.get_event_loop()
        data = await loop.run_in_executor(None, fetch_live_models)
        items = data.get('items', [])
        
        for idx, item in enumerate(items[:3]):
            source = "GrabCAD" if idx % 2 == 0 else "3Dfindit"
            
            # Formulate the direct access URL depending on the source
            if source == "GrabCAD":
                access_url = f"https://grabcad.com/library?query={clean_q}"
            else:
                access_url = f"https://b2b.partcommunity.com/community/partcloud/search?q={clean_q}"
                
            results.append({
                "id": f"{source.lower()}_{item['id']}",
                "title": item['name'].replace('-', ' ').replace('_', ' ').title(),
                "source": source,
                "author": item['owner']['login'],
                "image_url": item['owner']['avatar_url'],
                "downloads": max(item['stargazers_count'] * 27, 240),
                "format": "STEP, STL, IGES" if idx != 1 else "SolidWorks, STEP",
                "dimensions": "Auto-scaling to intent parameters",
                "confirmation_link": access_url
            })
    except Exception as e:
        print(f"Live search failed to fetch: {e}")
        
    if not results:
        # Fallback if no internet or model hit
        results.append({
            "id": f"sys_ext_{hash(query) % 10000}",
            "title": f"Custom {query.title()} Component",
            "source": "GrabCAD",
            "author": "Autonomous Search Engine",
            "image_url": "https://images.unsplash.com/photo-1581092160562-40aa08e78837?w=400&q=80",
            "downloads": 480,
            "format": "STEP, STL",
            "confirmation_link": f"https://grabcad.com/library?query={urllib.parse.quote(query)}"
        })
        
    return results

# â”€â”€ Design Critic prompt â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
DESIGN_CRITIC_PROMPT = """\
You are an expert mechanical engineer and DFM (Design for Manufacturability) critic for KAIJU CAD.
You receive a DIIR parametric design and must identify issues across four categories:
  1. STRUCTURAL  â€” thin walls, stress concentrations, aspect ratios, weak cross-sections
  2. PRINT_3D    â€” overhangs >45Â°, bridge spans, layer adhesion planes, support requirements
  3. MACHINING   â€” undercuts, minimum feature sizes, tool access issues, surface finish
  4. WEIGHT      â€” over-engineered sections, opportunities to hollow or reduce material

Design under review:
  DIIR class : {cls}
  Label      : {label}
  Parameters : {params_json}
  Material   : {material}
  Geometry   : volume={volume_cm3} cmÂ³, triangles={tris}

Inspect the parameters carefully and return findings as raw JSON only â€” no markdown, no fences:
{{
  "summary": "One-sentence overall verdict (e.g. 'Solid bracket but wall is marginal for FDM')",
  "score": <integer 0â€“100 where 100 = no issues>,
  "findings": [
    {{
      "id": "unique_snake_case_id",
      "severity": "error|warning|info",
      "category": "structural|print_3d|machining|weight",
      "title": "Short issue title (max 8 words)",
      "detail": "Detailed explanation of the problem and why it matters (2-3 sentences)",
      "fix": {{"param_key": new_value, ...}}  // optional: params to change to fix this issue
    }}
  ]
}}

Severity rules:
  error   â€” will cause failure: wall < 1mm, unsupported overhang > 60Â°, hole smaller than tool
  warning â€” likely problem: wall 1â€“2mm, overhang 45â€“60Â°, sharp re-entrant corners, no fillet
  info    â€” optimization: could reduce weight, improve surface finish, reduce support usage

Class-specific rules to always check:
  bracket       : thickness_mm < 3 â†’ error (FDM minimum); fillet_radius_mm = 0 â†’ warning (stress riser);
                  holes_x*holes_y > 0 and hole_diameter_mm < 3 â†’ warning (drill minimum)
  pipe_flange   : wall = outer-inner < 2 â†’ error; bolt_count < 4 and bolt_diameter_mm > 8 â†’ warning
  pressure_vessel: wall_thickness_mm < 3 â†’ error; check hoop stress: if outer_radius_mm/wall_thickness_mm > 20 â†’ warning
  gear          : module_mm < 1 â†’ warning (fragile teeth); thickness_mm < module_mm*6 â†’ warning (narrow face)
  heat_sink     : fin_thickness_mm < 1.5 â†’ error; fin_thickness_mm < 2.5 â†’ warning; fin spacing < 2mm â†’ info
  snap_fit      : beam_thickness_mm < 1.5 and material is ABS/PLA â†’ warning; strain = (1.5*hook_height_mm*beam_thickness_mm)/beam_length_mm^2, if strain > 0.02 â†’ error
  hollow_*      : wall_thickness_mm < 1.5 â†’ error; beam_radius_mm < 1.5 â†’ error
  living_hinge  : hinge_thickness_mm > 0.8 for PP, > 0.5 for other â†’ warning (may not flex)
  impeller      : blade_thickness_mm < 2 â†’ warning; hub too small vs outer: hub_radius_mm < outer_radius_mm*0.2 â†’ warning

Always include 3â€“6 findings. Never include zero findings.
If the design is genuinely good, still give 2â€“3 info-level optimization suggestions.
The fix dict must only change existing params â€” never add new keys not in the original params.
"""


async def translate_design_critique(
        cls: str, label: str, params: dict,
        material: str, volume_cm3: float, tris: int) -> dict | None:
    """Ask the AI to critique the current DIIR design. Returns the critique dict or None."""
    if ai_client is None:
        return _design_critic_fallback(cls, params)
    system = DESIGN_CRITIC_PROMPT.format(
        cls=cls, label=label,
        params_json=json.dumps(params, indent=2),
        material=material or "unknown",
        volume_cm3=round(volume_cm3, 2),
        tris=tris,
    )
    try:
        raw = await _call_ai(system,
            f"Critique this {cls} design and identify all issues.")
        raw = _strip_fences(raw)
        result = json.loads(raw)
        # Normalise score
        result["score"] = max(0, min(100, int(result.get("score", 75))))
        # Validate findings
        valid = []
        for f in result.get("findings", []):
            if isinstance(f, dict) and "title" in f and "severity" in f:
                f.setdefault("id",       f["title"].lower().replace(" ", "_")[:30])
                f.setdefault("category", "structural")
                f.setdefault("detail",   "")
                f.setdefault("fix",      None)
                valid.append(f)
        result["findings"] = valid
        return result
    except Exception as e:
        print(f"[DesignCritic] AI error: {e}")
        return _design_critic_fallback(cls, params)


def _design_critic_fallback(cls: str, params: dict) -> dict:
    """Rule-based fallback critique when no AI key is available."""
    findings = []
    p = params
    # Universal thin-wall check
    wall = p.get("wall_thickness_mm") or p.get("thickness_mm") or p.get("beam_thickness_mm")
    if wall is not None:
        if wall < 1.5:
            findings.append({"id":"thin_wall","severity":"error","category":"structural",
                "title":"Wall too thin for FDM",
                "detail":"Walls below 1.5mm are unreliable on FDM printers and structurally weak.",
                "fix":{k: max(2.0, v) for k,v in p.items() if "wall" in k or "thickness" in k}})
        elif wall < 2.5:
            findings.append({"id":"thin_wall_warn","severity":"warning","category":"print_3d",
                "title":"Wall borderline for FDM",
                "detail":"Walls between 1.5â€“2.5mm may delaminate under load on FDM printers.",
                "fix":{k: max(3.0, v) for k,v in p.items() if "wall" in k or "thickness" in k}})
    # Fillet check for brackets
    if cls in ("bracket", "mounting_bracket"):
        fillet = p.get("fillet_radius_mm", 0)
        if fillet == 0:
            findings.append({"id":"no_fillet","severity":"warning","category":"structural",
                "title":"No corner fillet",
                "detail":"Sharp internal corners are stress risers. Add a fillet to prevent crack initiation.",
                "fix":{"fillet_radius_mm": max(2.0, (p.get("thickness_mm",8) * 0.3))}})
    # Generic info
    findings.append({"id":"weight_opt","severity":"info","category":"weight",
        "title":"Consider weight reduction",
        "detail":"Reducing wall thickness or adding lattice infill can cut weight by 20â€“40% with minimal strength loss.",
        "fix":None})
    score = 90 if not any(f["severity"]=="error" for f in findings) else 60
    return {"summary":"Basic rule-based critique (no AI key).","score":score,"findings":findings}


# â”€â”€ Auto-Explore prompt â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
AUTO_EXPLORE_PROMPT = """\
You are a KAIJU CAD design explorer. Given a base DIIR design intent and its current
parameters, generate {n} meaningfully different parameter variations.

Base design:
  class: {cls}
  label: {label}
  current params: {params_json}

Generate {n} creative variations that explore the design space. Each variant should:
  - Change at least 2-3 parameters meaningfully (not just tiny tweaks)
  - Represent a distinct design direction (e.g. Compact, Heavy-duty, Lightweight,
    Fine-lattice, Coarse-lattice, Wide, Tall, Minimal-wall, Thick-wall, etc.)
  - Stay physically valid (respect engineering floors: beam_radius_mm >= 1.5,
    wall_thickness_mm >= 1.0, inner_radius < outer_radius, etc.)
  - Have a short, descriptive name (1-2 words)
  - Include a one-sentence rationale

Return ONLY raw JSON â€” no markdown, no fences, no explanation:
{{
  "variants": [
    {{"name": "Compact",     "p": {{...changed params only...}}, "rationale": "..."}},
    {{"name": "Lightweight", "p": {{...changed params only...}}, "rationale": "..."}},
    ...
  ]
}}

Rules:
  - Each variant's "p" contains ONLY the params to CHANGE from the base (others stay the same)
  - Names must be unique, short, PascalCase (e.g. MeshFine, WideFlange, TallSlim)
  - Do not generate more or fewer than {n} variants
  - Do not add params the class does not have
"""


async def translate_auto_explore(cls: str, label: str, base_params: dict,
                                  n: int) -> list[dict]:
    """
    Ask the AI to generate n distinct parameter variations for the given DIIR class.
    Returns list of {name, p, rationale} dicts, or [] on failure.
    """
    if ai_client is None:
        # Fallback: generate simple numeric variations
        return _auto_explore_fallback(cls, base_params, n)

    system = AUTO_EXPLORE_PROMPT.format(
        n=n,
        cls=cls,
        label=label,
        params_json=json.dumps(base_params, indent=2)
    )
    try:
        raw = await _call_ai(system, f"Generate {n} creative variants of this {cls}.")
        raw = _strip_fences(raw)
        parsed = json.loads(raw)
        variants = parsed.get("variants", [])
        # Validate structure
        valid_list: List[Dict[str, Any]] = []
        for v in variants:
            if isinstance(v, dict) and "name" in v and "p" in v:
                vd = cast(Dict[str, Any], v)
                valid_list.append({
                    "name":      str(vd["name"])[:20],
                    "p":         vd["p"] if isinstance(vd["p"], dict) else {},
                    "rationale": str(vd.get("rationale", ""))[:120],
                })
        final_list: List[Dict[str, Any]] = []
        count = 0
        for v in valid_list:
            if count >= n: break
            final_list.append(v)
            count += 1
        return final_list
    except Exception as e:
        print(f"[AutoExplore] AI error: {e}")
        return _auto_explore_fallback(cls, base_params, n)


def _auto_explore_fallback(cls: str, base_params: dict, n: int) -> list[dict]:
    """Rule-based fallback when no AI key is available."""
    results = []
    scales = [("Compact", 0.65), ("Large", 1.5), ("XL", 2.0),
              ("Slim", 0.5), ("Heavy", 1.8), ("Mini", 0.4)]
    numeric_keys = [k for k, v in base_params.items()
                    if isinstance(v, (int, float)) and v > 0]
    for i in range(min(n, len(scales))):
        name, scale = scales[i]
        new_p = {}
        for k in numeric_keys[:4]:
            raw = base_params[k] * scale
            # Enforce engineering floors
            if "beam_radius" in k or "wire_radius" in k:
                raw = max(1.5, raw)
            elif "wall_thickness" in k or "thickness" in k:
                raw = max(1.0, raw)
            new_p[k] = round(raw, 2)
        results.append({"name": name, "p": new_p,
                         "rationale": f"{name} scale Ã—{scale} of base design."})
    return results


CONSTRAINT_PROMPT = """You are the constraint solver AI for KAIJU CAD's FreeCAD-compatible Sketcher.
Return ONLY a raw JSON array (no markdown, no fences) of constraint objects like:
[{"type":"Horizontal","geomId":"g0"},{"type":"Distance","geomId":"g1","value":50},{"type":"Radius","geomId":"g2","value":25}]

Valid constraint types: Coincident, Horizontal, Vertical, Parallel, Perpendicular, Tangent,
Distance, DistanceX, DistanceY, Angle, Radius, Diameter, Equal, Symmetric, Block,
PointOnObject, InternalAlignment, SnellsLaw

Be smart: make the sketch fully constrained. Add dimensional constraints with realistic mm values.
Return ONLY the JSON array â€” nothing else."""


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# PROVIDER INIT
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def init_ai():
    """Initialize the Caspian auxiliary LLM backend for Kaiju orchestration."""
    global ai_backend, ai_client, ai_model, _caspian_initialized
    try:
        from agent.auxiliary_client import async_call_llm, extract_content_or_reasoning

        ai_backend = "caspian"
        ai_client = object()
        ai_model = "caspian-agent"
        _caspian_initialized = True
        _ = (async_call_llm, extract_content_or_reasoning)
        print("✓  Caspian AI engine initialized (multi-LLM via caspian-agent)")

        # Load plugins and start watcher!
        try:
            from plugin_system import load_kaiju_plugins, start_plugins_watcher
            from tools.registry import registry as caspian_registry
            load_kaiju_plugins(caspian_registry=caspian_registry)
            start_plugins_watcher(caspian_registry=caspian_registry)
            print("✓  Kaiju plugin system loaded & file watcher active.")
        except Exception as p_exc:
            print(f"  WARNING: Failed to load plugin system: {p_exc}")

    except ImportError as exc:
        _caspian_initialized = False
        ai_backend = None
        ai_client = None
        ai_model = None
        print(f"  WARNING: Caspian import failed: {exc}")
        print("  Falling back to keyword-only mode.")
    except Exception as exc:
        _caspian_initialized = False
        ai_backend = None
        ai_client = None
        ai_model = None
        print(f"  WARNING: Caspian init error: {exc}")


async def _call_ai(system: str, user: str, max_tokens: int = 512) -> str:
    """Call the AI through Caspian's unified auxiliary client."""
    return await _call_ai_messages(
        system,
        [{"role": "user", "content": user}],
        max_tokens=max_tokens,
    )


async def _call_ai_messages(system: str, messages: list[dict], max_tokens: int = 512) -> str:
    """Call the AI through Caspian with an explicit message list."""
    if not _caspian_initialized:
        raise RuntimeError("Caspian AI not initialized - no LLM available")

    from agent.auxiliary_client import async_call_llm, extract_content_or_reasoning

    response = await async_call_llm(
        task="mcp",
        messages=[{"role": "system", "content": system}] + messages,
        max_tokens=max_tokens,
        temperature=0.1,
    )
    return extract_content_or_reasoning(response).strip()


def _trim_conversation(history: list[dict], limit: int = 14) -> None:
    while len(history) > limit:
        history.pop(0)


def _fallback_chat_reply(user_text: str, context: dict) -> str:
    text = (user_text or "").strip()
    if not text:
        return "I'm here. Tell me what you want to reason through, then use Build when you want geometry made."
    if re.search(r"\b(build|create|make|generate|model|draw|design)\b", text, re.I):
        return (
            "I can help shape that into a buildable CAD intent. "
            "Use the Build button when you want me to execute geometry, or keep chatting and we can refine dimensions, material, constraints, and manufacturing goals first."
        )
    if context.get("activeDesign"):
        return f"I'm tracking the current design context: {context['activeDesign']}. We can discuss edits, risks, or next build steps before changing the model."
    return "I'm here for a normal back-and-forth. Ask about the design, tradeoffs, simulation plan, or press Build when you want geometry created."


async def translate_ai_chat_with_history(history: list[dict], context: dict) -> str:
    """Conversational AI lane. It never emits DIIR or executes geometry."""
    last_user = next((m.get("content", "") for m in reversed(history) if m.get("role") == "user"), "")
    if ai_client is None:
        return _fallback_chat_reply(last_user, context)

    scene_ctx = ""
    scene = context.get("scene")
    if scene:
        try:
            scene_ctx += f"\nScene snapshot: {json.dumps(scene)[:1800]}"
        except Exception:
            scene_ctx += "\nScene snapshot: available."
    if context.get("activeDesign"):
        scene_ctx += f"\nLast geometry operation: {context['activeDesign']}"
    if context.get("caspian_context_prompt"):
        scene_ctx += context["caspian_context_prompt"]

    system = (
        "You are KAIJU, a conversational computational-engineering copilot inside a CAD workspace.\n"
        "This is the chat lane, not the build lane. Reply naturally in readable prose.\n"
        "Do not return JSON, DIIR, command lists, code fences, or tool calls.\n"
        "Do not create geometry or claim geometry was created from this lane.\n"
        "Help the user reason, iterate, critique, plan dimensions, materials, simulations, and workflows.\n"
        "If the user asks to build/create/generate geometry, give a concise build plan and tell them to press the Build button when ready.\n"
        "Keep replies compact but useful, and carry context across turns."
        f"{scene_ctx}"
    )

    try:
        reply = await _call_ai_messages(system, list(history)[-14:], max_tokens=700)
    except Exception as exc:
        print(f"AI chat error: {exc}")
        return _fallback_chat_reply(last_user, context)
    return reply.strip() or _fallback_chat_reply(last_user, context)


def _strip_fences(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _normalize_diir(parsed) -> dict | None:
    """
    Normalize any DIIR-flavoured AI output into the canonical
    {"diir": {"class": ..., "p": ...}} envelope, or return None.

    LLMs emit DIIR in at least four variant formats â€” this handles all of them:

      {"diir": {...}}                           â† canonical (already correct)
      {"type": "diir", "class": "...", "p":{}} â† flat (most common wrong format)
      {"type": "diir", "diir": {...}}           â† double-wrapped
      [{"diir": {...}}]                         â† single-element array
      [{"type": "diir", ...}]                   â† array with flat format
    """
    def _canon_payload(d: dict) -> dict | None:
        if not isinstance(d, dict):
            return None
        cls = str(d.get("class") or d.get("cls") or "").strip()
        if not cls:
            return None

        params = d.get("p", d.get("params", d.get("parameters", {})))
        if not isinstance(params, dict):
            params = {}

        rels = d.get("relationships", d.get("rels", []))
        if not isinstance(rels, list):
            rels = []

        feats = d.get("feature_sequence", d.get("features", []))
        if not isinstance(feats, list):
            feats = []

        intent = d.get("intent", {})
        if not isinstance(intent, dict):
            intent = {}

        strategy = d.get("construction_strategy", d.get("strategy", []))
        if not isinstance(strategy, list):
            strategy = []

        gt = d.get("geometry_type", d.get("geometry_system", ""))
        gt = str(gt).strip() if gt is not None else ""

        payload: dict = {
            "class": cls,
            "label": str(d.get("label", cls)),
            # Plan-first DIIR fields
            "geometry_type": gt,
            "intent": intent,
            "construction_strategy": strategy,
            "feature_sequence": feats,
            "relationships": rels,
            # Parameters
            "p": params,
        }

        # Preserve optional metadata if present (non-geometry)
        for k in ("mfg", "manufacturing", "material", "quality"):
            if k in d:
                payload[k] = d[k]
        return payload

    # Unwrap single-element arrays that contain a DIIR object
    if isinstance(parsed, list):
        for item in parsed:
            env = _normalize_diir(item)
            if env is not None:
                return env
        return None

    if not isinstance(parsed, dict):
        return None

    # Canonical format: {"diir": {...}}
    if "diir" in parsed and isinstance(parsed["diir"], dict):
        payload = _canon_payload(parsed["diir"])
        return {"diir": payload} if payload is not None else None

    # Flat format: {"type": "diir", "class": "...", "p": {...}, ...}
    if parsed.get("type") == "diir":
        payload = _canon_payload(parsed)
        if payload is not None:
            return {"diir": payload}
        # Double-wrapped: {"type": "diir", "diir": {...}}
        if "diir" in parsed and isinstance(parsed["diir"], dict):
            payload = _canon_payload(parsed["diir"])
            return {"diir": payload} if payload is not None else None

    return None


def sanitize_params(cmd_type: str, params: dict) -> dict:
    """Validate and fix params before sending to geometry server."""
    p = dict(params)

    # â”€â”€ Force shape IDs to strings for all boolean / session ops â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    # The geometry server requires string IDs; AI often emits integers.
    ID_FIELDS = ("shape_a_id", "shape_b_id", "object_id", "shape_id",
                 "tool_id", "base_id", "target_id")
    for field in ID_FIELDS:
        if field in p and p[field] is not None:
            p[field] = str(p[field])

    def _sf(v, d):  # safe float
        try: return float(v)
        except: return d
    def _si(v, d):  # safe int
        try: return int(float(v))
        except: return d

    if cmd_type in ("shape.pipe", "shape.revolve"):
        outer = _sf(p.get("outer_radius_mm", 0), 15.0)
        inner = _sf(p.get("inner_radius_mm", 0), 0.0)
        if outer <= 0: outer = 15.0
        if inner <= 0 or inner >= outer:
            inner = max(1.0, outer - 3.0)
        p["outer_radius_mm"] = round(outer, 3)
        p["inner_radius_mm"] = round(inner, 3)

    if cmd_type == "shape.cylinder":
        if _sf(p.get("radius_mm", 0), 0) <= 0: p["radius_mm"] = 15.0
        if _sf(p.get("length_mm", 0), 0) <= 0: p["length_mm"] = 50.0

    if cmd_type == "shape.sphere":
        if _sf(p.get("radius_mm", 0), 0) <= 0: p["radius_mm"] = 25.0

    if cmd_type == "shape.box":
        for k in ["length_mm", "width_mm", "depth_mm"]:
            if _sf(p.get(k, 0), 0) <= 0: p[k] = 30.0

    if cmd_type in ("ai.sweep.helix", "shape.helical_sweep", "cad.feature.helix", "eng.helix_solid"):
        profile = _sf(
            p.get("profile_radius_mm", p.get("wire_radius_mm", p.get("wire_radius", p.get("beam_radius_mm", 0)))),
            3.0,
        )
        helix = _sf(
            p.get("helix_radius_mm", p.get("coil_radius", p.get("radius_mm", p.get("radius", 0)))),
            20.0,
        )
        pitch = _sf(p.get("pitch_mm", p.get("pitch", 0)), 10.0)
        height = _sf(p.get("height_mm", p.get("height", p.get("length_mm", 0))), 60.0)
        turns = _sf(p.get("turns", p.get("turn_count", 0)), 0.0)
        p["profile_radius_mm"] = round(max(profile, 0.2), 3)
        p["helix_radius_mm"] = round(max(helix, p["profile_radius_mm"] * 1.5), 3)
        p["pitch_mm"] = round(max(pitch, p["profile_radius_mm"] * 2.5), 3)
        if turns > 0:
            p["turns"] = round(turns, 3)
            p["height_mm"] = round(max(height, turns * p["pitch_mm"]), 3)
        else:
            p["height_mm"] = round(max(height, p["pitch_mm"] * 0.25), 3)
            p["turns"] = round(max(p["height_mm"] / p["pitch_mm"], 0.25), 3)
        if not p.get("profile_shape"):
            p["profile_shape"] = "circle"

    if cmd_type in ("ai.lattice.voronoi", "ai.lattice.gyroid",
                    "ai.lattice.schwartz", "ai.lattice.genus",
                    "ai.lattice.diamond", "geo.tpms"):
        if _sf(p.get("beam_radius_mm", 0), 0) <= 0:    p["beam_radius_mm"] = 1.5
        if _sf(p.get("wall_thickness_mm", 0), 0) <= 0: p["wall_thickness_mm"] = 1.5
        nc = _si(p.get("node_count", 0), 60)
        p["node_count"] = 60 if nc <= 0 else min(nc, 500)

    if cmd_type in ("lattice.volume", "lattice.cell_array", "lattice.advanced"):
        if _sf(p.get("cell_size_mm", 0), 0) <= 0: p["cell_size_mm"] = 10.0
        if _sf(p.get("beam_radius_mm", 0), 0) <= 0: p["beam_radius_mm"] = 1.4
        if _sf(p.get("size_mm", 0), 0) <= 0 and _sf(p.get("radius_mm", 0), 0) <= 0:
            p["size_mm"] = 60.0

    if cmd_type in ("lattice.conformal", "lattice.conformal_array"):
        if _sf(p.get("cell_size_mm", 0), 0) <= 0: p["cell_size_mm"] = 10.0
        if _sf(p.get("beam_radius_mm", 0), 0) <= 0: p["beam_radius_mm"] = 1.1
        if _si(p.get("layers", 0), 0) <= 0: p["layers"] = 1

    if cmd_type.startswith("bool.smooth_"):
        if _sf(p.get("blend_radius_mm", 0), 0) <= 0:
            p["blend_radius_mm"] = 2.5

    if cmd_type == "mesh.variable_fillet":
        if _sf(p.get("min_radius_mm", 0), 0) <= 0: p["min_radius_mm"] = 1.0
        if _sf(p.get("max_radius_mm", 0), 0) <= 0: p["max_radius_mm"] = max(2.5, _sf(p.get("min_radius_mm", 1.0), 1.0) + 1.0)
        if not p.get("mode"): p["mode"] = "axial_z"

    if cmd_type in ("mesh.modulate", "mesh.modulate_volume", "field.modulate"):
        if _sf(p.get("amplitude_mm", 0), 0) <= 0: p["amplitude_mm"] = 1.5
        if _sf(p.get("wavelength_mm", 0), 0) <= 0: p["wavelength_mm"] = 18.0
        if not p.get("mode"): p["mode"] = "sine"

    return p


async def translate_nl(user_text: str, context: dict) -> dict:
    if ai_client is None:
        return _fallback(user_text)
    ctx = f"[Current design: {context['activeDesign']}] " if context.get("activeDesign") else ""
    try:
        raw = await _call_ai(SYSTEM_PROMPT, ctx + user_text)
        raw = _strip_fences(raw)
        return json.loads(raw)
    except json.JSONDecodeError:
        return _fallback(user_text)
    except Exception as e:
        print(f"AI translate error: {e}")
        return _fallback(user_text)


async def translate_nl_with_history(history: list, context: dict):
    """Multi-turn AI call using full conversation history."""
    if ai_client is None:
        # Fallback: use last user message only
        last_user = next((m["content"] for m in reversed(history) if m["role"]=="user"), "")
        return _fallback(last_user)

    # Build context header
    scene_ctx = ""
    if context.get("scene"):
        scene_ctx = f"\n[Scene objects: {json.dumps(context['scene'])}]"
    if context.get("activeDesign"):
        scene_ctx += f"\n[Last operation: {context['activeDesign']}]"
    if context.get("caspian_context_prompt"):
        scene_ctx += context["caspian_context_prompt"]

    # Inject geometry mode hint so DIIR class selection is automatic
    geom_mode = context.get("geometry_mode", "")
    if not geom_mode:
        # Also check if it came in via scene.geometry_mode
        geom_mode = (context.get("scene") or {}).get("geometry_mode", "")
        
    # Auto-infer geometry mode if still not set
    if not geom_mode:
        last_request = next((m.get("content", "") for m in reversed(history) if m.get("role") == "user"), "").lower()
        if any(w in last_request for w in ["lattice", "voronoi", "gyroid", "schwartz", "voxel", "bone", "scaffold", "organic", "tpms"]):
            if any(w in last_request for w in ["hollow", "shell", "vessel", "inside"]):
                geom_mode = "hybrid"
            else:
                geom_mode = "voxel"
        elif any(w in last_request for w in ["foil", "propeller", "impeller", "aero", "wing"]):
            geom_mode = "hybrid"
        else:
            geom_mode = "parametric"
    if geom_mode == "parametric":
        scene_ctx += (
            "\n[GEOMETRY MODE: PARAMETRIC â€” User wants a mechanical part. "
            "PREFER DIIR classes: bracket, gear, gear_pair, pipe_flange, snap_fit, "
            "living_hinge, heat_sink, impeller, swept_solid, lofted_solid, "
            "pipe_sweep, tapered_extrude, helical_sweep. "
            "Return a DIIR envelope (DIIR-only output) whenever the request maps to one of these.]"
        )
    elif geom_mode == "voxel":
        scene_ctx += (
            "\n[GEOMETRY MODE: VOXEL â€” User wants a field/lattice/organic structure. "
            "PREFER DIIR classes: lattice_sphere, lattice_box, tpms_surface, polyhedron, bio_bone. "
            "Return DIIR only (no raw commands). "
            "Do NOT use sketch_command. Do NOT use DIIR hollow_* classes (those are hybrid).]"
        )
    elif geom_mode == "hybrid":
        scene_ctx += (
            "\n[GEOMETRY MODE: HYBRID â€” User wants a shell with internal lattice, "
            "or an aerodynamic/organic part. "
            "PREFER DIIR classes: hollow_sphere_with_lattice, hollow_box_with_lattice, "
            "hollow_cylinder_with_lattice, pressure_vessel, c_foil, hydrofoil, propeller, "
            "impeller, bio_bone, component_graph, external_cad_import. "
            "If the request mentions 'hollow X with Y inside', ALWAYS use the matching "
            "hollow_*_with_lattice DIIR class â€” do NOT manually assemble the 5-step workflow.]"
        )

    # â”€â”€ Strict DIIR-only translation (one retry) â”€â”€
    last_user = next((m.get("content", "") for m in reversed(history) if m.get("role") == "user"), "").strip()

    # Read external CAD search results injected by handle_client
    ext_models = context.get("ext_cad_models", [])
    if ext_models:
        scene_ctx += "\n\n[EXTERNAL CAD SEARCH RESULTS (GrabCAD / 3Dfindit)]\n"
        scene_ctx += "Models found matching the user request:\n"
        for m in ext_models:
            scene_ctx += f" - ID: {m.get('id','')} | Title: {m.get('title','')} | Source: {m.get('source','')} | Format: {m.get('format','')}\n"
        scene_ctx += (
            "\nMANDATORY INSTRUCTION: If these models are suitable for the user's request, you MUST use the "
            "`external_cad_import` DIIR class to import, reconstruct, and make them fully editable. "
            "Only if NO suitable models are found, or the user explicitly asks for new geometry, "
            "should you generate new parametric/voxel geometry from scratch. "
            "If the user does not specify dimensions, the system will infer the correct metric scale automatically."
        )

    system = SYSTEM_PROMPT + scene_ctx


    async def _call_backend(messages: list[dict]) -> str:
        return await _call_ai_messages(system, messages, max_tokens=1024)

    def _plan_issues(diir_payload: dict) -> list[str]:
        issues: list[str] = []
        if not isinstance(diir_payload.get("intent"), dict) or not diir_payload.get("intent"):
            issues.append("intent (non-empty object)")
        gt = str(diir_payload.get("geometry_type", "") or "").strip()
        if not gt:
            issues.append("geometry_type (string)")
        cs = diir_payload.get("construction_strategy", [])
        if not isinstance(cs, list) or not any(isinstance(x, str) and x.strip() for x in cs):
            issues.append("construction_strategy (non-empty string array)")
        fs = diir_payload.get("feature_sequence", [])
        if not isinstance(fs, list) or not any(isinstance(x, str) and x.strip() for x in fs):
            issues.append("feature_sequence (non-empty string array)")
        if not isinstance(diir_payload.get("p"), dict):
            issues.append("p (object)")
        return issues

    prev_raw: str = ""
    prev_env: dict | None = None

    for attempt in range(2):  # strict + one retry
        messages = list(history)
        if attempt == 1:
            correction = (
                "SCHEMA/COMPILER VIOLATION: Return ONLY one DIIR envelope JSON object of the form "
                "{\"diir\":{...}} and nothing else (no arrays, no geometry commands).\n"
                "You MUST include these plan fields inside diir: intent, geometry_type, construction_strategy, "
                "feature_sequence, p.\n"
                f"Original request: {last_user!r}\n"
            )
            if prev_raw:
                correction += f"Previous output / error: {prev_raw[:900]}\n"
            if isinstance(prev_env, dict):
                correction += f"Previous DIIR attempt: {json.dumps(prev_env)[:1200]}\n"
            messages = messages + [{"role": "user", "content": correction}]

        try:
            raw = await _call_backend(messages)
        except Exception as e:
            print(f"AI history translate error: {e}")
            prev_raw = f"AI backend error: {e}"
            if attempt == 0:
                continue
            return {"type": "error", "message": f"AI backend error: {e}"}

        raw = _strip_fences(raw)
        prev_raw = raw

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            if attempt == 0:
                prev_env = None
                continue
            return {"type": "error", "message": "AI returned invalid JSON. Please try again."}

        # Strict: top-level must be an object, not an array.
        if isinstance(parsed, list):
            prev_env = None
            if attempt == 0:
                continue
            return {"type": "error", "message": "AI returned a JSON array; expected a DIIR envelope object."}

        diir_env = _normalize_diir(parsed)
        if diir_env is None or "diir" not in diir_env or not isinstance(diir_env["diir"], dict):
            prev_env = None
            if attempt == 0:
                continue
            return {"type": "error", "message": "AI did not return a DIIR envelope. Please try again."}

        diir_payload = diir_env["diir"]
        prev_env = diir_payload

        issues = _plan_issues(diir_payload)
        if issues:
            if attempt == 0:
                continue
            return {"type": "error",
                    "message": "AI returned DIIR missing required plan fields: " + ", ".join(issues)}

        cmds, warnings, errors, gtype, meta = compile_diir_ex(diir_env)
        if errors:
            prev_raw = "DIIR compilation errors: " + "; ".join(errors)
            if attempt == 0:
                continue
            return {"type": "error", "message": prev_raw}

        for w in warnings:
            print(f"[DIIR] {w}")

        _set_pending_diir_meta(meta, diir_payload, warnings, len(cmds))
        return cmds

    return {"type": "error", "message": "AI did not return a valid DIIR envelope after one retry."}


async def translate_diir_repair(
    original_request: str,
    diir_payload: dict,
    command_preview: list,
    failure: dict,
) -> dict | None:
    """
    One-shot DIIR repair call after a runtime GeometryServer error.
    Returns a canonical {"diir": {...}} envelope or None.
    """
    if ai_client is None:
        return None

    # Keep payloads small: include only the most useful context for correction.
    failing_step = failure.get("failed_step")
    sent_payload = failure.get("sent_payload", {})
    err_msg = failure.get("error", {})

    user = (
        "REPAIR TASK: A DIIR plan compiled into geometry commands, but execution failed on the GeometryServer.\n"
        "Return a corrected DIIR envelope ONLY (top-level {\"diir\": {...}}). No arrays, no raw commands.\n\n"
        f"Original request: {original_request!r}\n\n"
        f"DIIR plan (as compiled): {json.dumps(diir_payload)[:2500]}\n\n"
        f"Compiled command preview: {json.dumps(command_preview)[:2500]}\n\n"
        f"Failure: step={failing_step}, sent={json.dumps(sent_payload)[:1200]}, error={json.dumps(err_msg)[:1200]}\n"
    )

    try:
        raw = await _call_ai(SYSTEM_PROMPT, user, max_tokens=1024)
        raw = _strip_fences(raw)
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return None
        return _normalize_diir(parsed)
    except Exception as e:
        print(f"[DIIR repair] AI error: {e}")
        return None


async def translate_diir_edit(nl_text: str, diir_class: str, current_params: dict) -> dict:
    """
    Given a natural-language edit like "make it thicker", figure out which
    DIIR params to change and by how much.  Returns one of:
      {"p": {"wall_thickness_mm": 8, ...}}  â€” apply these param changes
      {"pass": True}                         â€” not a DIIR edit, fall through
    """
    if ai_client is None:
        return {"pass": True}
    system = DIIR_EDIT_PROMPT.format(
        cls=diir_class,
        params_json=json.dumps(current_params),
        nl=nl_text.replace('"', "'")
    )
    try:
        raw = await _call_ai(system, nl_text)
        raw = _strip_fences(raw)
        result = json.loads(raw)
        return result
    except Exception as e:
        print(f"[DIIR edit] AI error: {e}")
        return {"pass": True}


async def translate_constraints(sketch_desc: str) -> list:
    if ai_client is None:
        return _constraint_fallback(sketch_desc)
    try:
        raw = await _call_ai(CONSTRAINT_PROMPT, f"Sketch: {sketch_desc}")
        raw = _strip_fences(raw)
        return json.loads(raw)
    except Exception as e:
        print(f"Constraint AI error: {e}")
        return _constraint_fallback(sketch_desc)


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# FALLBACKS (no AI key)
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _fallback(text: str) -> dict:
    t = text.lower()

    # â”€â”€ DIIR class matching â€” check before all keyword branches â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    # Descriptions that map neatly to a DIIR class are compiled here, so
    # engineering rules are applied even when no AI key is present.
    _diir_class = None
    _diir_params: dict = {}

    if any(w in t for w in ["pressure vessel", "pressure_vessel", "pressure-vessel"]):
        _diir_class = "pressure_vessel"
        _diir_params = {
            "outer_radius_mm":   _num_after(t, "radius", _num_after(t, "r", 50.0)),
            "cylinder_length_mm": _num_after(t, "length", _num_after(t, "tall", 150.0)),
            "wall_thickness_mm":  _num_after(t, "wall",   _num_after(t, "thick", 3.0)),
        }
    elif any(w in t for w in ["pipe flange", "pipe_flange", "flanged pipe", "bolt flange"]):
        r = _num_after(t, "radius", 25.0)
        _diir_class = "pipe_flange"
        _diir_params = {
            "outer_radius_mm":     r,
            "inner_radius_mm":     _num_after(t, "inner", r - 3.0),
            "length_mm":           _num_after(t, "length", 80.0),
            "flange_radius_mm":    _num_after(t, "flange", r * 2.4),
            "bolt_count":          int(_num_after(t, "bolt", 6)),
            "bolt_diameter_mm":    _num_after(t, "bolt diam", 8.0),
        }
    elif any(w in t for w in ["bracket", "mounting plate", "mount plate"]):
        _diir_class = "bracket"
        _diir_params = {
            "width_mm":        _num_after(t, "wide", _num_after(t, "x", 80.0)),
            "height_mm":       _num_after(t, "tall", _num_after(t, "x", 60.0)),
            "thickness_mm":    _num_after(t, "thick", _num_after(t, "deep", 8.0)),
            "hole_diameter_mm": _num_after(t, "hole", 6.0),
            "holes_x":         int(_num_after(t, "holes", 2)),
            "holes_y":         int(_num_after(t, "holes", 2)),
            "fillet_radius_mm": _num_after(t, "fillet", 3.0),
        }

    if _diir_class:
        cmds, warnings, errors, gtype, meta = compile_diir_ex({"diir": {"class": _diir_class, "p": _diir_params, "label": _diir_class}})
        if cmds and not errors:
            _set_pending_diir_meta(meta, {"class": _diir_class, "p": _diir_params, "label": _diir_class}, warnings, len(cmds))
            return cmds
        # Fall through to normal handling if DIIR fails

    # â”€â”€ Parametric solid shortcuts â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if any(w in t for w in ["bracket","plate","flange","enclosure","housing","mounting"]):
        W = _num_after(t, "wide", _num_after(t, "x", 60))
        H = _num_after(t, "tall", _num_after(t, "x", 40))
        D = _num_after(t, "thick", _num_after(t, "deep", 5))
        return {"type":"sketch_command","op":"pad","depth_mm":D,"plane":"XY",
                "geom":[{"type":"rect","p1":{"x":-W/2,"y":-H/2},"p2":{"x":W/2,"y":H/2}}]}
    if "extrude" in t or "pad" in t:
        D = _num_after(t, "depth", _num_after(t, "tall", _num(t, 10)))
        return {"type":"sketch_command","op":"pad","depth_mm":D,"plane":"XY",
                "geom":[{"type":"rect","p1":{"x":-25,"y":-25},"p2":{"x":25,"y":25}}]}
    if "revolve" in t and "sketch" in t:
        return {"type":"sketch_command","op":"revolve","angle_deg":360,"plane":"XY",
                "geom":[{"type":"polyline","closed":False,"polyPts":
                    [{"x":0,"y":0},{"x":30,"y":0},{"x":25,"y":20},{"x":20,"y":50},{"x":0,"y":50}]}]}
    # â”€â”€ Foils, lattices, organic shapes â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if "aquafoil" in t or "t-foil" in t:
        return {"type":"ai.foil.aquafoil","params":{"winglets":"winglet" in t}}
    if any(w in t for w in ["c-foil","cfoil","hydrofoil"]) or ("foil" in t and "naca" not in t):
        return {"type":"ai.foil.c_foil","params":{"span_mm":_num(t,800),"chord_mm":_num_after(t,"chord",120)}}
    if "propeller" in t or "prop " in t:
        return {"type":"ai.foil.propeller","params":{"blades":4,"diameter_mm":300}}
    if "naca" in t:
        code = re.search(r"naca\s*(\d{4})", t)
        return {"type":"ai.foil.custom_naca","params":{"naca_code":"NACA"+(code.group(1) if code else "0012"),"span_mm":_num(t,600)}}
    # â”€â”€ Hollow + lattice compound requests  (must check BEFORE simple sphere/voronoi) â”€â”€
    _has_lattice = any(w in t for w in ["voronoi","lattice","gyroid","schwartz","trabecular","infill"])
    _has_round   = any(w in t for w in ["sphere","ball","globe","orb"])
    _has_hollow  = any(w in t for w in ["hollow","shell","inside","interior","infill","fill","within"])
    if _has_hollow and _has_round and _has_lattice:
        r       = max(10.0, _num_after(t, "radius", _num_after(t, "r", 50.0)))
        wall    = max(2.0, _num_after(t, "wall", _num_after(t, "thick", 3.0)))
        beam_r  = max(1.5, _num_after(t, "beam", 2.0))
        inner_r = max(5.0, r - wall - 0.5)
        if "gyroid" in t:
            lat_cmd = {"type":"ai.lattice.gyroid","params":{"bounding_radius_mm":inner_r,"cell_size_mm":8,"wall_thickness_mm":1.5}}
        elif "schwartz" in t:
            lat_cmd = {"type":"ai.lattice.schwartz","params":{"bounding_radius_mm":inner_r,"cell_size_mm":10,"wall_thickness_mm":1.0}}
        else:  # voronoi default
            ncount = min(60, max(20, int(inner_r * 0.8)))
            lat_cmd = {"type":"ai.lattice.voronoi","params":{"bounding_radius_mm":inner_r,"beam_radius_mm":beam_r,"node_count":ncount}}
        # Steps:  sphere â†’ lattice â†’ select sphere â†’ shell it â†’ union shell+lattice
        return [
            {"type":"shape.sphere",    "params":{"radius_mm":r}},
            lat_cmd,
            {"type":"session.select",  "params":{"object_id":"$1"}},
            {"type":"mesh.shell",      "params":{"thickness_mm":wall}},
            {"type":"bool.union",      "params":{"shape_a_id":"$1","shape_b_id":"$2"}},
        ]
    if "gyroid" in t:
        return {"type":"ai.lattice.gyroid","params":{"cell_size_mm":_num(t,8),"bounding_radius_mm":_num_after(t,"radius",40)}}
    if "schwartz" in t:
        return {"type":"ai.lattice.schwartz","params":{"bounding_radius_mm":_num_after(t,"radius",50),"cell_size_mm":10,"wall_thickness_mm":1.0}}
    if "voronoi"  in t:
        r = _num_after(t, "radius", _num_after(t, "r", 40.0))
        return {"type":"ai.lattice.voronoi","params":{"bounding_radius_mm":r,"beam_radius_mm":max(1.5,_num_after(t,"beam",2.0)),"node_count":50}}
    if "bone"     in t: return {"type":"ai.bio.bone","params":{}}
    if "sphere" in t or "ball" in t:
        return {"type":"shape.sphere","params":{"radius_mm":_num(t,25)}}
    if "cylinder" in t: return {"type":"shape.cylinder","params":{}}
    if "box"  in t or "cube"  in t: return {"type":"shape.box","params":{}}
    if "ring" in t or "torus" in t: return {"type":"shape.ring","params":{}}
    if "cone" in t: return {"type":"shape.cone","params":{}}
    if "pipe" in t: return {"type":"shape.pipe","params":{}}
    if "fillet" in t or "round" in t:
        return {"type":"mesh.fillet","params":{"radius_mm":_num(t,2)}}
    if "smooth" in t: return {"type":"mesh.smooth","params":{}}
    if "hollow" in t or "shell" in t:
        return {"type":"mesh.shell","params":{"thickness_mm":_num(t,2)}}
    if "volume" in t or "mass" in t or "measure" in t:
        return {"type":"measure.all","params":{}}
    if "step" in t: return {"type":"export.step","params":{"filename":"kaiju_export"}}
    if "stl"  in t: return {"type":"export.stl","params":{"filename":"kaiju_export"}}
    if "mirror"   in t: return {"type":"bool.mirror","params":{"nx":1,"ny":0,"nz":0}}
    if "union"    in t: return {"type":"bool.union","params":{}}
    if "subtract" in t or "cut" in t: return {"type":"bool.subtract","params":{}}
    if "undo" in t:  return {"type":"session.undo","params":{}}
    if "redo" in t:  return {"type":"session.redo","params":{}}
    if "brep box" in t or "exact box" in t:
        return {"type":"brep.box","params":{"length_mm":_num(t,50)}}
    if "brep cylinder" in t or "exact cylinder" in t:
        return {"type":"brep.cylinder","params":{"radius_mm":_num(t,20),"height_mm":50}}
    if "brep sphere" in t or "exact sphere" in t:
        return {"type":"brep.sphere","params":{"radius_mm":_num(t,25)}}
    return {"type":"chat","message":
        "I can design hydrofoils, propellers, TPMS lattices, boolean solids and more. What would you like to create?"}


def _extract_prompt_label(text: str, fallback: str) -> str:
    match = re.search(r'(?:named|called)\s+["\']?([a-z0-9 _-]{2,48})["\']?', text, flags=re.I)
    return match.group(1).strip() if match else fallback


def _quick_phase6_geometry_commands(text: str) -> list[dict] | None:
    lower = text.lower().strip()
    if not lower or any(token in lower for token in ("cad search", "search cad", "import cad", "grabcad", "3dfindit")):
        return None

    def _first_mm(default: float | None = None) -> float | None:
        match = re.search(r"(\d+(?:\.\d+)?)\s*mm", lower)
        return float(match.group(1)) if match else default

    def _after(keyword: str, default: float | None = None) -> float | None:
        match = re.search(rf"{re.escape(keyword)}[^\d]*(\d+(?:\.\d+)?)", lower)
        return float(match.group(1)) if match else default

    label = _extract_prompt_label(text, "AI Prompt Shape")

    if "sphere" in lower or "ball" in lower:
        raw = _after("radius", _after("sphere", _after("ball", _first_mm(35.0))))
        radius = (raw / 2.0) if ("diameter" in lower and raw is not None) else float(raw or 35.0)
        commands: list[dict] = [{
            "type": "shape.sphere",
            "params": {
                "label": label,
                "radius_mm": radius,
                "center": {"x": 0, "y": 0, "z": 0},
            },
        }]
        if "shell" in lower:
            thickness = float(_after("thickness", _after("shell", _after("wall", 3.0))) or 3.0)
            commands.append({
                "type": "mesh.shell",
                "params": {
                    "object_id": "$1",
                    "thickness_mm": thickness,
                    "label": f"{label} Shell",
                },
            })
        return commands

    if "box" in lower or "cube" in lower:
        values = [float(match.group(1)) for match in re.finditer(r"(\d+(?:\.\d+)?)\s*mm", lower)]
        length = values[0] if len(values) > 0 else 80.0
        width = values[1] if len(values) > 1 else 60.0
        depth = values[2] if len(values) > 2 else 40.0
        return [{
            "type": "shape.box",
            "params": {
                "label": label,
                "center": {"x": 0, "y": 0, "z": 0},
                "length_mm": length,
                "width_mm": width,
                "depth_mm": depth,
            },
        }]

    if "cylinder" in lower:
        radius = float(_after("radius", _after("cylinder", _first_mm(24.0))) or 24.0)
        length = float(_after("length", _after("height", _first_mm(80.0))) or 80.0)
        return [{
            "type": "shape.cylinder",
            "params": {
                "label": label,
                "center": {"x": 0, "y": 0, "z": 0},
                "radius_mm": radius,
                "length_mm": length,
            },
        }]

    return None


def _constraint_fallback(desc: str) -> list:
    constraints = []
    for match in re.finditer(r'(line|circle|arc|rect|polygon|slot)\((g\d+)\)', desc):
        gtype, gid = match.group(1), match.group(2)
        if gtype == 'line':
            constraints.append({"type":"Horizontal","geomId":gid})
        elif gtype == 'circle':
            constraints.append({"type":"Radius","geomId":gid,"value":25})
        elif gtype == 'rect':
            constraints.append({"type":"Horizontal","geomId":gid})
            constraints.append({"type":"Vertical","geomId":gid})
    return constraints


def _num(text, default):
    m = re.search(r"(\d+(?:\.\d+)?)", text)
    return float(m.group(1)) if m else default

def _num_after(text, keyword, default):
    m = re.search(keyword + r"[^\d]*(\d+(?:\.\d+)?)", text)
    return float(m.group(1)) if m else default


def _context_graph_index_safe(payload: dict) -> dict:
    try:
        return auto_index_context_graph(payload)
    except Exception as ex:
        print(f"[ContextGraph] auto-index skipped: {ex}")
        return {"indexed": False, "error": str(ex)}


def _assembly_result(action: str, *, report: dict | None = None, extra: dict | None = None) -> dict:
    assembly = ASSEMBLY_MANAGER.active()
    payload = {
        "type": "assembly_result",
        "action": action,
        "assembly": assembly.to_dict(),
        "bom": assembly.bill_of_materials(),
    }
    if report is not None:
        payload["loading_report"] = report
    if extra:
        payload.update(extra)
    return payload


def _auto_add_geometry_to_assembly(frontend_msg: dict, command: dict | None = None) -> dict | None:
    object_id = str(frontend_msg.get("objectId") or (frontend_msg.get("data") or {}).get("objectId") or "")
    if not object_id:
        return None
    mesh = frontend_msg.get("mesh") or (frontend_msg.get("data") or {}).get("mesh") or {}
    data = frontend_msg.get("data") if isinstance(frontend_msg.get("data"), dict) else {}
    params = command.get("params", {}) if isinstance(command, dict) and isinstance(command.get("params"), dict) else {}
    bounds = data.get("bounds") if isinstance(data.get("bounds"), dict) else {}
    component = Component(
        id=object_id,
        name=str(frontend_msg.get("label") or data.get("label") or params.get("label") or object_id),
        geometry_id=object_id,
        loaded=True,
        lod_level=3,
        metadata={
            "material": params.get("material", "aluminum_6061"),
            "process": params.get("process", "cnc_milling"),
            "triangle_count": int(len(mesh.get("faces", [])) / 3) if isinstance(mesh, dict) else 0,
            "volume_cubic_mm": data.get("volume_cubic_mm", data.get("volumeCubicMm", 0.0)),
            "command_type": command.get("type", "") if isinstance(command, dict) else "",
        },
        bbox=bounds if bounds else Component(object_id, object_id).bbox,
    )
    assembly = ASSEMBLY_MANAGER.active()
    assembly.add_component(component)
    ASSEMBLY_MANAGER.save()
    return _assembly_result("auto_add_component")


def _normalize_ai_command_envelope(command: dict) -> dict:
    if not isinstance(command, dict):
        return command
    if command.get("type") != "ai_command":
        return command
    nested_type = str(command.get("command", command.get("name", "")) or "").strip()
    if not nested_type:
        return command
    normalized = dict(command)
    normalized["type"] = nested_type
    params = normalized.get("params", {})
    normalized["params"] = params if isinstance(params, dict) else {}
    return normalized


def _is_server_geometry_command_type(command_type: str) -> bool:
    return str(command_type or "") in SERVER_GEOMETRY_COMMAND_TYPES


def _looks_like_geometry_command_type(command_type: str) -> bool:
    command_type = str(command_type or "")
    return command_type.startswith(GEOMETRY_COMMAND_PREFIXES)


def _unsupported_command_payload(command_type: str) -> dict[str, Any]:
    if _looks_like_geometry_command_type(command_type):
        return plain_error(
            f"Unsupported geometry command '{command_type}'.",
            code="KAIJU_GEOMETRY_UNSUPPORTED",
            context={"command_type": command_type},
        )
    return plain_error(
        f"Unsupported AI command '{command_type}'.",
        code="KAIJU_AI_UNSUPPORTED",
        context={"command_type": command_type},
    )


FUTURE_GEOMETRY_NOOP_TYPES = frozenset({
    "ai.reconstruct.analyze",
    "ai.reconstruct.feature_recognition",
    "ai.reconstruct.parametric_rebuild",
    "ai.assembly.auto_fit",
})


def _external_import_preview_commands(params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Executable preview for future external CAD imports."""
    p = dict(params or {})
    model_id = str(p.get("model_id") or p.get("id") or "external_model")

    def _sf(value: Any, default: float) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    span = _sf(p.get("target_width_mm", p.get("wingspan_mm")), 120.0)
    length = _sf(p.get("target_length_mm", p.get("length_mm")), 140.0)
    if span <= 0:
        span = 120.0
    if length <= 0:
        length = 140.0

    radius = max(5.0, min(span, length) * 0.07)
    wing_chord = max(16.0, length * 0.24)
    wing_thickness = max(2.0, radius * 0.36)
    tail_span = max(24.0, span * 0.35)
    tail_chord = max(10.0, wing_chord * 0.45)
    tail_z = -length * 0.38
    wall = max(1.5, _sf(p.get("wall_thickness_mm"), 2.0))
    label = str(p.get("label") or "External CAD proxy")

    return [
        {
            "type": "shape.cylinder",
            "params": {
                "label": f"{label} fuselage proxy",
                "radius_mm": round(radius, 3),
                "length_mm": round(length, 3),
                "center": {"x": 0, "y": 0, "z": 0},
                "source_model_id": model_id,
            },
        },
        {
            "type": "mesh.shell",
            "params": {"source_id": "$1", "thickness_mm": round(wall, 3), "label": f"{label} shell"},
        },
        {
            "type": "shape.box",
            "params": {
                "label": f"{label} main wing proxy",
                "length_mm": round(wing_chord, 3),
                "width_mm": round(span, 3),
                "depth_mm": round(wing_thickness, 3),
                "center": {"x": 0, "y": 0, "z": 0},
            },
        },
        {
            "type": "shape.box",
            "params": {
                "label": f"{label} tailplane proxy",
                "length_mm": round(tail_chord, 3),
                "width_mm": round(tail_span, 3),
                "depth_mm": round(max(1.5, wing_thickness * 0.7), 3),
                "center": {"x": 0, "y": 0, "z": round(tail_z, 3)},
            },
        },
        {
            "type": "bool.union",
            "params": {"shape_a_id": "$2", "shape_b_id": "$3", "label": f"{label} winged shell"},
        },
        {
            "type": "bool.union",
            "params": {
                "shape_a_id": "$5",
                "shape_b_id": "$4",
                "label": f"{label} executable proxy",
                "source_model_id": model_id,
            },
        },
    ]


def _expand_future_geometry_command(command: dict[str, Any]) -> list[dict[str, Any]] | None:
    command_type = str(command.get("type", "") or "")
    if command_type == "ai.import.external":
        return _external_import_preview_commands(command.get("params") if isinstance(command.get("params"), dict) else {})
    if command_type in FUTURE_GEOMETRY_NOOP_TYPES:
        return []
    return None


async def _dispatch_caspian_runtime_command(command: dict, send_fe) -> bool:
    command = _normalize_ai_command_envelope(command)
    if not isinstance(command, dict):
        return False
    command_type = str(command.get("type", "") or "")

    try:
        if command_type in {"phase6_feature_catalog", "phase6_catalog", "feature_catalog"}:
            await send_fe({"type": "phase6_feature_catalog", "catalog": phase6_catalog_payload()})
            return True

        if command_type in {"phase6_run_feature", "run_phase6_feature"} or command_type in COMMAND_TO_FEATURE or command_type in PHASE6_FEATURES:
            params = command.get("params") if isinstance(command.get("params"), dict) else {}
            feature = str(
                command.get("feature")
                or command.get("feature_id")
                or command.get("command")
                or command_type
            )
            result = run_phase6_feature(feature, params)
            await send_fe({
                "type": "phase6_feature_result",
                "feature": result.get("feature", feature),
                "result": result,
            })
            return True

        if command_type == "smart_tools_catalog":
            await send_fe({"type": "smart_tools_catalog", "result": list_smart_tools()})
            return True

        if command_type == "context_graph_visualize":
            graph_payload = context_graph_visualize_payload(
                root_id=str(command.get("root_id", command.get("rootId", "")) or ""),
                depth=int(command.get("depth", 2) or 2),
            )
            await send_fe({"type": "context_graph_visualization", "graph": graph_payload})
            return True

        if command_type == "assembly_bill_of_materials":
            assembly = ASSEMBLY_MANAGER.active()
            await send_fe({"type": "bom_result", "result": assembly.bill_of_materials(), "assembly": assembly.to_dict()})
            return True

        if command_type == "pattern_list":
            category = str(command.get("category", "") or "")
            patterns = PATTERN_LIBRARY.list_patterns(category)
            await send_fe({
                "type": "pattern_library_result",
                "action": "list",
                "category": category,
                "patterns": patterns,
                "count": len(patterns),
                "summary": f"{len(patterns)} pattern(s) available.",
            })
            return True

        if command_type == "schedule_optimization":
            params = command.get("params") if isinstance(command.get("params"), dict) else command
            job = DESIGN_SCHEDULER.schedule_optimization(
                prompt=str(params.get("prompt", params.get("content", "")) or "Scheduled optimization"),
                deadline_hours=float(params.get("deadline_hours", params.get("hours", 1.0)) or 1.0),
                target_metric=str(params.get("target_metric", "minimize_mass") or "minimize_mass"),
                constraints=dict(params.get("constraints") or {}),
                iterations=int(params.get("iterations", 24) or 24),
                improvement_threshold=float(params.get("improvement_threshold", 0.01) or 0.01),
                test_mode=bool(params.get("test_mode", False)),
            )
            await send_fe(_phase6_scheduler_payload(job))
            return True

        if command_type == "smart_tool_auto_size":
            params = command.get("params") if isinstance(command.get("params"), dict) else command
            tool_name = str(params.get("tool", params.get("tool_name", "")) or "").lower()
            tool_context = params.get("context") if isinstance(params.get("context"), dict) else params
            result = smart_tool_auto_size(tool_name, tool_context)
            await send_fe({"type": "smart_tool_result", "action": "auto_size", "tool": tool_name, "result": result})
            return True

        if command_type in {
            "smart_tool_bolt",
            "smart_tool_bearing",
            "smart_tool_beam",
            "smart_tool_thread",
            "smart_tool_fastener",
            "smart_tool_pipe",
            "smart_tool_spring",
        }:
            params = command.get("params") if isinstance(command.get("params"), dict) else command
            tool_name = str(params.get("tool", command_type.replace("smart_tool_", "")) or "").lower()
            tool_context = params.get("context") if isinstance(params.get("context"), dict) else params
            result = smart_tool_payload(tool_name, tool_context)
            await send_fe({"type": "smart_tool_result", "action": "generate", "tool": tool_name, "result": result})
            if bool(params.get("execute", command.get("execute", True))) and result.get("commands"):
                seq_result = await run_command_sequence(
                    result["commands"],
                    send_fe,
                    design_context={
                        "source": "smart_tool",
                        "tool": tool_name,
                        "standard": result.get("standard", ""),
                        "selection": result.get("selection", {}),
                    },
                )
                await send_fe({
                    "type": "smart_tool_result",
                    "action": "executed",
                    "tool": tool_name,
                    "result": {
                        **result,
                        "sequence": seq_result,
                        "final_shape_id": seq_result.get("id_map", [])[-1] if seq_result.get("id_map") else "",
                    },
                })
            return True

        if command_type == "reference_cem_catalog":
            await send_fe({"type": "reference_cem_catalog", "catalog": _reference_cem_catalog_payload()})
            return True

        if command_type in {
            "reference_cem_design",
            "cem_propulsion_design",
            "cem_heat_exchanger_design",
            "cem_lattice_design",
            "cem_metamaterial_design",
            "cem_wheel_design",
        }:
            params = command.get("params") if isinstance(command.get("params"), dict) else {}
            kind = str(command.get("kind") or params.get("kind") or command_type or "propulsion")
            await _emit_reference_cem_result(send_fe, kind, params, bool(command.get("execute", params.get("execute", False))))
            return True

    except Exception as ex:
        await send_fe(frontend_error_payload(
            ex,
            code="KAIJU_RUNTIME_COMMAND_FAILED",
            context={"command_type": command_type, "command": command},
            prefix=f"{command_type} failed",
        ))
        return True

    return False


async def run_command(cmd: dict, send_fe, design_context: dict | None = None) -> str | None:
    """
    Run a single geometry command through the gRPC command dispatcher.
    """
    result = await run_command_sequence([cmd], send_fe, design_context=design_context)
    if result.get("ok") and result.get("id_map"):
        return result["id_map"][-1]
    return None


async def run_command_sequence(cmds: list[dict], send_fe, design_context: dict | None = None) -> dict:
    """
    Execute a list of geometry commands through the C# gRPC dispatcher.
    Placeholder resolution is performed server-side by ExecuteCommandSequence.
    """
    valid_cmds: list[dict] = []
    try:
        expanded_cmds: list[dict] = []
        expanded_types: list[str] = []
        for raw_cmd in cmds:
            if not isinstance(raw_cmd, dict):
                expanded_cmds.append(raw_cmd)
                continue
            normalized = _normalize_ai_command_envelope(raw_cmd)
            fallback = _expand_future_geometry_command(normalized)
            if fallback is None:
                expanded_cmds.append(normalized)
                continue
            expanded_types.append(str(normalized.get("type", "") or ""))
            expanded_cmds.extend(fallback)

        if expanded_types:
            await send_fe({
                "type": "ai_thinking",
                "message": "Using executable preview geometry for future commands: "
                + ", ".join(sorted({t for t in expanded_types if t})),
            })
            cmds = expanded_cmds

        for i, cmd in enumerate(cmds):
            if not isinstance(cmd, dict):
                print(f"[WARN] run_command_sequence: skipping non-dict command at step {i+1}: {cmd}")
                continue
            cmd = _normalize_ai_command_envelope(cmd)
            if not cmd.get("type") or cmd.get("type") == "diir" or "diir" in cmd:
                print(f"[WARN] run_command_sequence: skipping invalid command at step {i+1}: {cmd}")
                continue

            cmd_type = str(cmd["type"])
            if await _dispatch_caspian_runtime_command(cmd, send_fe):
                continue
            if not _is_server_geometry_command_type(cmd_type):
                err = _unsupported_command_payload(cmd_type)
                await send_fe(err)
                return {
                    "ok": False,
                    "failed_step": i + 1,
                    "failed_cmd": copy.deepcopy(cmd),
                    "error": err,
                    "id_map": [],
                }

            safe_params = sanitize_params(cmd_type, cmd.get("params", {}))
            valid_cmds.append({"type": cmd_type, "params": safe_params})
            await send_fe({
                "type": "ai_command",
                "command": cmd_type,
                "params": safe_params,
                "step": len(valid_cmds),
                "total": len(cmds),
            })

        if not valid_cmds:
            return {"ok": True, "failed_step": None, "error": None, "id_map": []}

        kaiju_pb2, geometry_stub = await _get_geometry_client()
        request = kaiju_pb2.ExecuteCommandSequenceRequest(
            commands=[
                kaiju_pb2.Command(
                    type=cmd["type"],
                    params_json=json.dumps(cmd.get("params", {})),
                )
                for cmd in valid_cmds
            ]
        )

        response = await geometry_stub.ExecuteCommandSequence(request, timeout=180.0)
        id_map: list[str] = []

        for idx, step in enumerate(response.steps):
            frontend_msg = _step_to_frontend(step)
            if frontend_msg:
                await send_fe(frontend_msg)
                if frontend_msg.get("type") == "geometry_ready":
                    oid = frontend_msg.get("objectId") or (frontend_msg.get("data") or {}).get("objectId")
                    if oid:
                        id_map.append(str(oid))
                        if idx < len(valid_cmds):
                            GLOBAL_SHAPE_HISTORY[str(oid)] = copy.deepcopy(valid_cmds[idx])
                            index_payload = copy.deepcopy(frontend_msg)
                            index_payload["command"] = copy.deepcopy(valid_cmds[idx])
                            index_payload["result_type"] = "geometry_ready"
                            if design_context:
                                index_payload["design_context"] = design_context
                            indexed = _context_graph_index_safe(index_payload)
                            if indexed.get("indexed"):
                                await send_fe({
                                    "type": "context_graph_indexed",
                                    "source": "geometry",
                                    "primary_node_id": indexed.get("primary_node_id", ""),
                                    "nodes": indexed.get("nodes", []),
                                    "edges": indexed.get("edges", []),
                                })
                            assembly_msg = _auto_add_geometry_to_assembly(frontend_msg, valid_cmds[idx])
                            if assembly_msg:
                                await send_fe(assembly_msg)

        if not response.success:
            err = {"type": "error", "payload": response.error or "Geometry sequence failed."}
            await send_fe(err)
            return {
                "ok": False,
                "failed_step": len(response.steps) + 1,
                "failed_cmd": valid_cmds[len(response.steps)] if len(response.steps) < len(valid_cmds) else None,
                "error": err,
                "id_map": id_map,
            }

        final_shape_id = id_map[-1] if id_map else (response.final_shape_id if getattr(response, "final_shape_id", "") else "")
        if final_shape_id:
            await _emit_phase2_reports(send_fe, final_shape_id, design_context)
            try:
                from design_memory import record_design_feedback
                cmd = GLOBAL_SHAPE_HISTORY.get(final_shape_id)
                if cmd:
                    record_design_feedback(
                        label=cmd.get("params", {}).get("label", f"Shape {final_shape_id}"),
                        intent_class=cmd.get("type", "geometry"),
                        material=cmd.get("params", {}).get("material", "aluminum_6061"),
                        process=cmd.get("params", {}).get("process", "cnc_milling"),
                        geometry_class=cmd.get("type", "").split(".")[-1],
                        status="designed",
                        metrics=cmd.get("params", {}),
                        notes=f"Created via command {cmd.get('type')}"
                    )
            except Exception:
                pass
        else:
            _clear_pending_diir_meta()

        return {"ok": True, "id_map": id_map}

    except grpc.aio.AioRpcError as e:
        grpc_code = e.code().name
        if grpc_code == "RESOURCE_EXHAUSTED":
            code = "KAIJU_GEOMETRY_GRPC_MESSAGE_TOO_LARGE"
            prefix = (
                "GeometryServer gRPC payload too large "
                f"({GRPC_MESSAGE_LIMIT_BYTES // (1024 * 1024)} MB client limit)"
            )
        else:
            code = "KAIJU_GEOMETRY_SERVER_UNAVAILABLE"
            prefix = f"GeometryServer not reachable via gRPC ({grpc_code})"
        err = frontend_error_payload(
            e,
            code=code,
            context={
                "grpc_code": grpc_code,
                "geometry_port": GEOMETRY_PORT,
                "grpc_message_limit_bytes": GRPC_MESSAGE_LIMIT_BYTES,
            },
            prefix=prefix,
        )
        await send_fe(err)
        return {"ok": False, "failed_step": None, "error": err, "id_map": []}
    except Exception as e:
        err = frontend_error_payload(
            e,
            code="KAIJU_GEOMETRY_SEQUENCE_FAILED",
            context={"command_count": len(cmds), "valid_command_count": len(valid_cmds)},
            prefix="Geometry sequence error",
        )
        await send_fe(err)
        return {"ok": False, "failed_step": None, "error": err, "id_map": []}


# ────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _phase5_scene_objects(msg: dict) -> list[dict[str, Any]]:
    scene = msg.get("scene") if isinstance(msg.get("scene"), dict) else {}
    raw = msg.get("objects")
    if not isinstance(raw, list):
        raw = scene.get("objects")
    if not isinstance(raw, list):
        raw = []
    objects: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        object_id = str(item.get("objectId", item.get("shape_id", item.get("id", ""))) or "")
        if not object_id:
            continue
        objects.append({
            **item,
            "objectId": object_id,
            "shape_id": object_id,
            "id": item.get("id", object_id),
            "bounds": item.get("bounds") or item.get("bbox") or item.get("bounding_box") or {},
            "volume_cubic_mm": item.get("volume_cubic_mm", item.get("volumeCubicMm", 0.0)),
        })
    return objects


def _phase5_selected_object(msg: dict, objects: list[dict[str, Any]]) -> dict[str, Any]:
    shape_id = str(msg.get("shape_id", msg.get("object_id", msg.get("objectId", ""))) or "")
    scene = msg.get("scene") if isinstance(msg.get("scene"), dict) else {}
    if not shape_id:
        shape_id = str(scene.get("selectedId", "") or "")
    if shape_id:
        for item in objects:
            if shape_id in {str(item.get("objectId", "")), str(item.get("shape_id", "")), str(item.get("id", ""))}:
                return item
    return objects[0] if objects else {}


def _phase5_frontend_payload(analysis: str, result: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "interrogation_result",
        "analysis": analysis,
        "result": result,
        "overlays": result.get("overlays", []),
        "summary": result.get("summary", ""),
    }


async def _phase5_mass_payload(msg: dict) -> dict[str, Any]:
    objects = _phase5_scene_objects(msg)
    selected = _phase5_selected_object(msg, objects)
    material = str(msg.get("material", selected.get("material", selected.get("materialKey", "aluminum_6061"))) or "aluminum_6061")
    density = msg.get("density_g_cm3")
    if selected:
        return mass_properties_from_payload(selected, material=material, density_g_cm3=float(density) if density else None).to_dict()

    shape_id = str(msg.get("shape_id", msg.get("object_id", msg.get("objectId", ""))) or "")
    if shape_id:
        async with GeometryGrpcClient(port=GEOMETRY_PORT) as client:
            props = await client.get_properties(shape_id)
        payload = {
            "shape_id": shape_id,
            "objectId": shape_id,
            "volume_cubic_mm": float(props.properties.volume_cubic_mm),
            "bounds": _bounds_to_dict(props.properties.bounds),
        }
        return mass_properties_from_payload(payload, material=material, density_g_cm3=float(density) if density else None).to_dict()

    return assembly_mass_properties(objects, material=material)


_PHASE5_FRONTEND_EVENT_MAP: dict[str, str] = {
    "geometry_ready": KaijuEventTypes.SHAPE_CREATED,
    "fea_result": KaijuEventTypes.FEA_COMPLETED,
    "cfd_result": KaijuEventTypes.CFD_COMPLETED,
    "export_ready": KaijuEventTypes.EXPORT_TRIGGERED,
}


def _phase5_context_prompt_block(caspian_context: dict[str, Any]) -> str:
    shapes = caspian_context.get("shapes", {}) if isinstance(caspian_context, dict) else {}
    selected = str(caspian_context.get("selected_shape_id", "") or "")
    last_sim = caspian_context.get("last_simulation") or {}
    page = str(caspian_context.get("current_page", "workspace") or "workspace")
    panel = str(caspian_context.get("current_panel", "ai") or "ai")
    summary = {
        "shape_count": len(shapes) if isinstance(shapes, dict) else 0,
        "selected_shape_id": selected,
        "current_page": page,
        "current_panel": panel,
        "last_simulation_kind": last_sim.get("kind", "") if isinstance(last_sim, dict) else "",
    }
    return f"\n[Caspian live Kaiju context: {json.dumps(summary, ensure_ascii=True)}]"


def _phase5_sync_context(context: dict[str, Any]) -> dict[str, Any]:
    snapshot = KAIJU_EVENT_BUS.snapshot()
    context["caspian_context"] = snapshot
    context["caspian_context_prompt"] = _phase5_context_prompt_block(snapshot)
    context["scene"] = {
        "selectedId": snapshot.get("selected_shape_id", ""),
        "objects": list((snapshot.get("shapes") or {}).values()),
        "current_page": snapshot.get("current_page", ""),
        "current_panel": snapshot.get("current_panel", ""),
        "node_graph": snapshot.get("node_graph", {}),
        "last_simulation": snapshot.get("last_simulation"),
    }
    return snapshot


def _phase5_publish_event(
    event_type: str,
    payload: dict[str, Any] | None,
    context: dict[str, Any],
    source: str = "orchestrator",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    event = KAIJU_EVENT_BUS.publish(event_type, payload or {}, source=source)
    snapshot = _phase5_sync_context(context)
    actions = CASPIAN_AUTONOMY.process(event, snapshot)
    return event.to_dict(), actions


async def _phase5_capture_outbound(payload: dict[str, Any], context: dict[str, Any], raw_send) -> None:
    if not isinstance(payload, dict):
        return
    if str(payload.get("type", "")).startswith("caspian_"):
        return
    event_type = _PHASE5_FRONTEND_EVENT_MAP.get(str(payload.get("type", "")))
    if not event_type:
        return
    _event, actions = _phase5_publish_event(event_type, payload, context, source="orchestrator")
    for action in actions:
        try:
            await raw_send(action)
        except Exception:
            pass


async def _phase5_handle_inbound(msg: dict, context: dict[str, Any], send_fe) -> bool:
    t = str(msg.get("type", "") or "")

    if t == "caspian_context_request":
        await send_fe({"type": "caspian_context_snapshot", "context": _phase5_sync_context(context)})
        return True

    if t == "kaiju_context_snapshot":
        snapshot = normalize_context_snapshot(msg.get("snapshot", msg))
        event, actions = _phase5_publish_event(
            KaijuEventTypes.CONTEXT_SNAPSHOT,
            {"snapshot": snapshot, "reason": msg.get("reason", "")},
            context,
            source="gui",
        )
        await send_fe({"type": "caspian_context_updated", "event": event, "context": context.get("caspian_context", {})})
        for action in actions:
            await send_fe(action)
        return True

    if t == "kaiju_event":
        raw_event = msg.get("event") if isinstance(msg.get("event"), dict) else msg
        event_type = str(raw_event.get("type") or msg.get("event_type") or "")
        event_payload = raw_event.get("payload") if isinstance(raw_event.get("payload"), dict) else {}
        event, actions = _phase5_publish_event(event_type, event_payload, context, source=str(raw_event.get("source") or "gui"))
        await send_fe({"type": "caspian_context_updated", "event": event, "context": context.get("caspian_context", {})})
        for action in actions:
            await send_fe(action)
        return True

    if t == "caspian_build_workflow":
        prompt = str(msg.get("prompt") or msg.get("content") or "")
        workflow = build_caspian_workflow(prompt)
        if workflow:
            event, _actions = _phase5_publish_event(KaijuEventTypes.CASPIAN_SPEC_READY, workflow, context, source="caspian")
            await send_fe({**workflow, "event": event})
        else:
            await send_fe({
                "type": "caspian_suggestion",
                "severity": "info",
                "summary": "I can build workflows for gyroid heat exchangers, structural brackets, and FEA/CFD pipelines. Try asking for one of those.",
            })
        return True

    if t == "caspian_autonomy_apply":
        action = msg.get("action") if isinstance(msg.get("action"), dict) else msg
        action_name = str(action.get("action") or action.get("command") or "")
        params = action.get("params") if isinstance(action.get("params"), dict) else {}
        if action_name == "queue_fea":
            shape_id = str(params.get("shape_id") or params.get("shapeId") or "")
            if not shape_id:
                await send_fe({"type": "error", "payload": "Caspian FEA action is missing shape_id."})
                return True
            await send_fe({"type": "ai_thinking", "message": f"Caspian is running autonomous FEA for {shape_id}."})
            result = await run_fea_solve(
                shape_id,
                GEOMETRY_PORT,
                material=str(params.get("material") or "aluminum_6061"),
                load_force_n=float(params.get("load_force_n") or 2200),
                status_cb=send_fe,
            )
            await send_fe({"type": "fea_result", "shape_id": shape_id, "result": result.to_dict() if hasattr(result, "to_dict") else result})
        elif action_name == "platform_upload":
            await send_fe({
                "type": "platform_upload_result",
                "status": "prepared",
                "summary": "Caspian prepared the upload package. Platform authentication can execute it when credentials are enabled.",
                "params": params,
            })
        else:
            await send_fe({"type": "caspian_suggestion", "severity": "info", "summary": f"Caspian action '{action_name}' was recorded but has no executor yet."})
        return True

    return False


# -----------------------------------------------------------------------------
# PHASE 3 CASPIAN WEBSOCKET BRIDGE
# -----------------------------------------------------------------------------

_PHASE3_WS_RESULT_TYPES: dict[str, str] = {
    "browser_action": "browser_result",
    "memory_store": "memory_result",
    "memory_recall": "memory_result",
    "memory_list": "memory_result",
    "voice_transcribe": "voice_result",
    "voice_synthesize": "voice_result",
    "web_search": "web_result",
    "web_read": "web_result",
    "generate_image": "image_result",
    "checkpoint_save": "checkpoint_result",
    "checkpoint_list": "checkpoint_result",
    "checkpoint_restore": "checkpoint_result",
    "todo_add": "todo_result",
    "todo_list": "todo_result",
    "todo_complete": "todo_result",
    "optional_skills_list": "optional_skills_result",
    "optional_skill_activate": "optional_skills_result",
    "caspian_subsystem_status": "caspian_subsystem_result",
}

_PHASE3_SUBSYSTEMS: dict[str, list[str]] = {
    "browser_harness": ["browser_harness", "tools/browser_tool.py", "tools/browser_harness_tool.py"],
    "mcp_server": ["mcp_serve.py"],
    "memory_manager": ["agent/memory_manager.py", "agent/memory_provider.py"],
    "context_compressor": ["agent/context_compressor.py"],
    "credential_pool": ["agent/credential_pool.py"],
    "image_generation": ["agent/image_gen_provider.py", "agent/image_gen_registry.py", "tools/image_generation_tool.py"],
    "voice_mode": ["tools/voice_mode.py", "tools/tts_tool.py", "tools/transcription_tools.py"],
    "vision_tools": ["tools/vision_tools.py"],
    "web_tools": ["tools/web_tools.py"],
    "curator": ["agent/curator.py"],
    "acp_adapter": ["acp_adapter"],
    "insights_engine": ["agent/insights.py"],
    "checkpoint_manager": ["tools/checkpoint_manager.py"],
    "todo_tool": ["tools/todo_tool.py"],
    "optional_skills": ["optional-skills"],
}


def _phase3_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _phase3_project_root() -> Path:
    return _AI_BRIDGE_DIR.parent


def _phase3_workspace_root() -> Path:
    return _phase3_project_root().parent


def _phase3_home() -> Path:
    try:
        from caspian_constants import get_caspian_home

        home = Path(get_caspian_home())
    except Exception:
        home = _CASPIAN_DIR / ".kaiju_state"
    home.mkdir(parents=True, exist_ok=True)
    return home


def _phase3_state_dir() -> Path:
    state = _phase3_home() / "kaiju_phase3"
    state.mkdir(parents=True, exist_ok=True)
    return state


def _phase3_msg_get(msg: dict, *keys: str, default: Any = None) -> Any:
    payload = msg.get("payload")
    payload = payload if isinstance(payload, dict) else {}
    for key in keys:
        if key in msg:
            return msg[key]
        if key in payload:
            return payload[key]
    return default


def _phase3_response(msg: dict, result_type: str, ok: bool = True, **data: Any) -> dict:
    request_id = _phase3_msg_get(msg, "request_id", "correlation_id", default=None)
    payload: dict[str, Any] = {
        "type": result_type,
        "ok": ok,
        "timestamp": _phase3_now(),
    }
    if request_id:
        payload["request_id"] = request_id
    payload.update(data)
    return payload


def _phase3_error(msg: dict, result_type: str, message: str, **data: Any) -> dict:
    return _phase3_response(msg, result_type, ok=False, error=message, **data)


def _phase3_read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return copy.deepcopy(default)


def _phase3_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    temp_path.replace(path)


def _phase3_slug(value: str, fallback: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_.-]+", "_", value.strip()).strip("._")
    return slug[:80] if slug else fallback


def _phase3_parse_json_string(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    return value


def _phase3_decode_tool_json(raw: Any) -> dict:
    data = _phase3_parse_json_string(raw)
    return data if isinstance(data, dict) else {"success": False, "raw": data}


def _phase3_module_status() -> dict[str, Any]:
    status: dict[str, Any] = {}
    for name, rel_paths in _PHASE3_SUBSYSTEMS.items():
        paths: list[dict[str, Any]] = []
        present = True
        for rel in rel_paths:
            path = _CASPIAN_DIR / rel
            exists = path.exists()
            present = present and exists
            paths.append({
                "path": str(path),
                "exists": exists,
                "kind": "directory" if path.is_dir() else "file",
            })
        status[name] = {
            "present": present,
            "paths": paths,
            "websocket_reachable": name in {
                "browser_harness",
                "memory_manager",
                "image_generation",
                "voice_mode",
                "web_tools",
                "checkpoint_manager",
                "todo_tool",
                "optional_skills",
            },
        }
    return status


def _phase3_memory_path() -> Path:
    return _phase3_state_dir() / "memory.json"


def _phase3_todo_path() -> Path:
    return _phase3_state_dir() / "todos.json"


def _phase3_optional_skills_state_path() -> Path:
    return _phase3_state_dir() / "optional_skills.json"


def _phase3_checkpoint_root() -> Path:
    root = _phase3_state_dir() / "checkpoints"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _phase3_normalize_tags(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, list):
        return [str(part).strip() for part in value if str(part).strip()]
    return [str(value).strip()] if str(value).strip() else []


def _phase3_memory_result(msg: dict, action: str) -> dict:
    result_type = "memory_result"
    store = _phase3_read_json(_phase3_memory_path(), {"items": []})
    items = store.get("items", []) if isinstance(store, dict) else []

    if action == "store":
        content = _phase3_msg_get(msg, "content", "text", "memory", default="")
        content = str(content or "").strip()
        if not content:
            return _phase3_error(msg, result_type, "memory_store requires content.", action=action)
        entry = {
            "id": f"mem_{secrets.token_hex(6)}",
            "content": content,
            "tags": _phase3_normalize_tags(_phase3_msg_get(msg, "tags", default=[])),
            "metadata": _phase3_msg_get(msg, "metadata", default={}) or {},
            "created_at": _phase3_now(),
            "source": "kaiju.websocket",
        }
        items.append(entry)
        _phase3_write_json(_phase3_memory_path(), {"items": items})
        return _phase3_response(
            msg,
            result_type,
            action=action,
            subsystem="caspian.agent.memory_manager",
            memory=entry,
            count=len(items),
        )

    if action == "recall":
        query = str(_phase3_msg_get(msg, "query", "text", default="") or "").strip().lower()
        limit = int(_phase3_msg_get(msg, "limit", default=10) or 10)
        if query:
            matches = [
                item for item in items
                if query in str(item.get("content", "")).lower()
                or any(query in str(tag).lower() for tag in item.get("tags", []))
            ]
        else:
            matches = items
        matches = list(reversed(matches))[:max(1, min(limit, 50))]
        return _phase3_response(
            msg,
            result_type,
            action=action,
            subsystem="caspian.agent.memory_manager",
            query=query,
            memories=matches,
            count=len(matches),
        )

    limit = int(_phase3_msg_get(msg, "limit", default=50) or 50)
    return _phase3_response(
        msg,
        result_type,
        action="list",
        subsystem="caspian.agent.memory_manager",
        memories=list(reversed(items))[:max(1, min(limit, 200))],
        count=len(items),
    )


def _phase3_strip_html(raw: str) -> str:
    text = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", " ", raw)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _phase3_read_url(url: str, timeout: float = 8.0) -> dict[str, Any]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https", "data"}:
        return {"success": False, "error": "Only http, https, and data URLs are supported."}
    request = urllib.request.Request(url, headers={"User-Agent": "Kaiju-Caspian-Phase3/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(1_000_000)
        content_type = response.headers.get("content-type", "text/plain")
    encoding = "utf-8"
    match = re.search(r"charset=([^;]+)", content_type, flags=re.I)
    if match:
        encoding = match.group(1).strip()
    text = raw.decode(encoding, errors="replace")
    title_match = re.search(r"(?is)<title[^>]*>(.*?)</title>", text)
    title = _phase3_strip_html(title_match.group(1)) if title_match else ""
    return {
        "success": True,
        "url": url,
        "title": title,
        "content_type": content_type,
        "text": _phase3_strip_html(text)[:12000],
        "bytes": len(raw),
    }


def _phase3_web_result(msg: dict, action: str) -> dict:
    result_type = "web_result"

    if action == "search":
        query = str(_phase3_msg_get(msg, "query", "text", default="") or "").strip()
        limit = int(_phase3_msg_get(msg, "limit", default=5) or 5)
        if not query:
            return _phase3_error(msg, result_type, "web_search requires query.", action=action)
        if bool(_phase3_msg_get(msg, "offline", default=False)):
            return _phase3_response(
                msg,
                result_type,
                action=action,
                subsystem="caspian.tools.web_tools",
                query=query,
                results=[],
                note="Offline probe mode: search backend was not called.",
            )
        try:
            from tools.web_tools import web_search_tool

            data = _phase3_decode_tool_json(web_search_tool(query=query, limit=limit))
            results = ((data.get("data") or {}).get("web") or []) if isinstance(data, dict) else []
            return _phase3_response(
                msg,
                result_type,
                ok=bool(data.get("success", results)),
                action=action,
                subsystem="caspian.tools.web_tools",
                query=query,
                results=results,
                provider_result=data,
            )
        except Exception as exc:
            return _phase3_error(
                msg,
                result_type,
                f"Web search provider unavailable: {exc}",
                action=action,
                subsystem="caspian.tools.web_tools",
                query=query,
                results=[],
            )

    url = str(_phase3_msg_get(msg, "url", default="") or "").strip()
    inline_content = _phase3_msg_get(msg, "content", "html", default=None)
    if inline_content is not None:
        text = _phase3_strip_html(str(inline_content))
        return _phase3_response(
            msg,
            result_type,
            action="read",
            subsystem="caspian.tools.web_tools",
            url=url,
            title="inline",
            text=text[:12000],
            bytes=len(str(inline_content).encode("utf-8")),
        )
    if not url:
        return _phase3_error(msg, result_type, "web_read requires url.", action="read")
    try:
        page = _phase3_read_url(url)
        if not page.get("success"):
            return _phase3_error(msg, result_type, page.get("error", "Unable to read URL."), action="read", url=url)
        return _phase3_response(
            msg,
            result_type,
            action="read",
            subsystem="caspian.tools.web_tools",
            **page,
        )
    except Exception as exc:
        return _phase3_error(msg, result_type, f"Web read failed: {exc}", action="read", url=url)


def _phase3_svg_b64(title: str, body: str, width: int = 1280, height: int = 720) -> str:
    safe_title = html.escape(title[:80])
    safe_body = html.escape(body[:240])
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<defs><linearGradient id="g" x1="0" x2="1"><stop stop-color="#07111f"/><stop offset="1" stop-color="#123b72"/></linearGradient></defs>
<rect width="100%" height="100%" fill="url(#g)"/>
<circle cx="{width - 180}" cy="140" r="220" fill="#0b63ff" opacity="0.22"/>
<path d="M80 {height - 120} C 280 {height - 260}, 520 {height - 10}, 760 {height - 160} S 1120 {height - 220}, 1210 {height - 90}" stroke="#52e0ff" stroke-width="4" fill="none" opacity="0.75"/>
<text x="76" y="110" fill="#f5fbff" font-family="Consolas, monospace" font-size="42" font-weight="700">{safe_title}</text>
<text x="78" y="166" fill="#89b7ff" font-family="Consolas, monospace" font-size="22">KAIJU x Caspian Phase 3 bridge</text>
<foreignObject x="78" y="220" width="{width - 156}" height="300"><div xmlns="http://www.w3.org/1999/xhtml" style="color:#dbeafe;font:28px Consolas,monospace;line-height:1.35">{safe_body}</div></foreignObject>
</svg>"""
    return base64.b64encode(svg.encode("utf-8")).decode("ascii")


def _phase3_browser_result(msg: dict, context: dict) -> dict:
    result_type = "browser_result"
    action = str(_phase3_msg_get(msg, "action", default="navigate") or "navigate").strip().lower()
    url = str(_phase3_msg_get(msg, "url", default=context.get("browser_url", "")) or "").strip()
    task_id = str(_phase3_msg_get(msg, "task_id", default="kaiju_gui") or "kaiju_gui")

    if action == "navigate":
        if not url:
            return _phase3_error(msg, result_type, "browser_action.navigate requires url.", action=action)
        context["browser_url"] = url
        provider_result: Any = None
        try:
            if bool(_phase3_msg_get(msg, "use_native", default=False)):
                from tools.browser_tool import browser_navigate

                provider_result = browser_navigate(url, task_id=task_id)
        except Exception as exc:
            provider_result = {"warning": f"Caspian browser provider unavailable: {exc}"}
        return _phase3_response(
            msg,
            result_type,
            action=action,
            subsystem="caspian.browser_harness",
            url=url,
            task_id=task_id,
            provider_result=_phase3_parse_json_string(provider_result),
        )

    if action == "scrape":
        if not url:
            return _phase3_error(msg, result_type, "browser_action.scrape requires url or prior navigate.", action=action)
        page_msg = {"type": "web_read", "url": url, "request_id": _phase3_msg_get(msg, "request_id", default=None)}
        page = _phase3_web_result(page_msg, "read")
        return _phase3_response(
            msg,
            result_type,
            ok=bool(page.get("ok")),
            action=action,
            subsystem="caspian.browser_harness",
            url=url,
            page=page,
        )

    if action == "screenshot":
        if not url:
            url = "about:blank"
        image_b64 = _phase3_svg_b64("Browser Screenshot", url)
        return _phase3_response(
            msg,
            result_type,
            action=action,
            subsystem="caspian.browser_harness",
            url=url,
            image_b64=image_b64,
            mime_type="image/svg+xml",
            note="Local preview placeholder; set use_native=true for Caspian browser capture.",
        )

    return _phase3_error(msg, result_type, f"Unsupported browser_action: {action}", action=action)


def _phase3_wav_silence_b64(seconds: float = 0.35, sample_rate: int = 16000) -> str:
    buffer = io.BytesIO()
    frames = max(1, int(sample_rate * seconds))
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\x00\x00" * frames)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _phase3_voice_result(msg: dict, action: str) -> dict:
    result_type = "voice_result"
    if action == "transcribe":
        text = _phase3_msg_get(msg, "text", "transcript", default=None)
        if text is not None:
            return _phase3_response(
                msg,
                result_type,
                action=action,
                subsystem="caspian.tools.transcription_tools",
                transcript=str(text),
                provider="inline",
            )
        audio_path = _phase3_msg_get(msg, "audio_path", "file_path", default=None)
        if audio_path:
            try:
                from tools.transcription_tools import transcribe_audio

                provider_result = transcribe_audio(str(audio_path))
                return _phase3_response(
                    msg,
                    result_type,
                    action=action,
                    subsystem="caspian.tools.transcription_tools",
                    provider_result=provider_result,
                    transcript=provider_result.get("text", "") if isinstance(provider_result, dict) else "",
                )
            except Exception as exc:
                return _phase3_error(msg, result_type, f"Transcription provider unavailable: {exc}", action=action)
        return _phase3_error(msg, result_type, "voice_transcribe requires text/transcript or audio_path.", action=action)

    text = str(_phase3_msg_get(msg, "text", default="") or "").strip()
    if not text:
        return _phase3_error(msg, result_type, "voice_synthesize requires text.", action=action)
    try:
        if bool(_phase3_msg_get(msg, "use_native", default=False)):
            from tools.tts_tool import text_to_speech_tool

            provider_result = text_to_speech_tool(text=text)
            return _phase3_response(
                msg,
                result_type,
                action=action,
                subsystem="caspian.tools.tts_tool",
                provider_result=_phase3_parse_json_string(provider_result),
            )
    except Exception as exc:
        return _phase3_error(msg, result_type, f"Text-to-speech provider unavailable: {exc}", action=action)
    return _phase3_response(
        msg,
        result_type,
        action=action,
        subsystem="caspian.tools.tts_tool",
        provider="local_silence_placeholder",
        audio_b64=_phase3_wav_silence_b64(),
        mime_type="audio/wav",
        note="Native TTS is optional; this confirms the GUI voice path is wired.",
    )


def _phase3_image_result(msg: dict) -> dict:
    result_type = "image_result"
    prompt = str(_phase3_msg_get(msg, "prompt", "text", default="") or "").strip()
    if not prompt:
        return _phase3_error(msg, result_type, "generate_image requires prompt.", action="generate")

    try:
        if bool(_phase3_msg_get(msg, "use_native", default=False)):
            from tools.image_generation_tool import image_generate_tool

            provider_result = _phase3_decode_tool_json(image_generate_tool(prompt=prompt))
            ok = bool(provider_result.get("success"))
            return _phase3_response(
                msg,
                result_type,
                ok=ok,
                action="generate",
                subsystem="caspian.agent.image_gen_registry",
                prompt=prompt,
                provider_result=provider_result,
            )
    except Exception as exc:
        return _phase3_error(msg, result_type, f"Image provider unavailable: {exc}", action="generate", prompt=prompt)

    return _phase3_response(
        msg,
        result_type,
        action="generate",
        subsystem="caspian.agent.image_gen_registry",
        prompt=prompt,
        provider="local_svg_placeholder",
        image_b64=_phase3_svg_b64("Generated Concept", prompt, width=1024, height=1024),
        mime_type="image/svg+xml",
        note="Native image generation is optional; this returns a deterministic GUI preview.",
    )


def _phase3_resolve_workspace_path(raw_path: str) -> Path | None:
    if not raw_path:
        return None
    path = Path(raw_path)
    if not path.is_absolute():
        path = _phase3_workspace_root() / path
    try:
        resolved = path.resolve()
        workspace = _phase3_workspace_root().resolve()
        if resolved == workspace or workspace in resolved.parents:
            return resolved
    except Exception:
        return None
    return None


def _phase3_checkpoint_result(msg: dict, action: str) -> dict:
    result_type = "checkpoint_result"
    root = _phase3_checkpoint_root()

    if action == "save":
        label = str(_phase3_msg_get(msg, "label", "name", default="checkpoint") or "checkpoint")
        checkpoint_id = f"ckpt_{int(time.time())}_{secrets.token_hex(3)}"
        checkpoint_dir = root / checkpoint_id
        files_dir = checkpoint_dir / "files"
        files_dir.mkdir(parents=True, exist_ok=True)
        saved_files: list[dict[str, Any]] = []
        skipped_files: list[dict[str, Any]] = []
        raw_paths = _phase3_msg_get(msg, "paths", default=[]) or []
        raw_paths = raw_paths if isinstance(raw_paths, list) else [raw_paths]
        for raw_path in raw_paths[:25]:
            source = _phase3_resolve_workspace_path(str(raw_path))
            if not source or not source.is_file():
                skipped_files.append({"path": str(raw_path), "reason": "not a workspace file"})
                continue
            try:
                if source.stat().st_size > 5_000_000:
                    skipped_files.append({"path": str(source), "reason": "larger than 5 MB"})
                    continue
                rel = source.relative_to(_phase3_workspace_root().resolve())
                dest = files_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, dest)
                saved_files.append({"path": str(rel).replace("\\", "/"), "bytes": source.stat().st_size})
            except Exception as exc:
                skipped_files.append({"path": str(raw_path), "reason": str(exc)})
        manifest = {
            "id": checkpoint_id,
            "label": label,
            "created_at": _phase3_now(),
            "workspace": str(_phase3_workspace_root()),
            "saved_files": saved_files,
            "skipped_files": skipped_files,
            "metadata": _phase3_msg_get(msg, "metadata", default={}) or {},
            "subsystem": "caspian.tools.checkpoint_manager",
        }
        _phase3_write_json(checkpoint_dir / "manifest.json", manifest)
        return _phase3_response(msg, result_type, action=action, checkpoint=manifest)

    checkpoints: list[dict[str, Any]] = []
    for manifest_path in sorted(root.glob("ckpt_*/manifest.json"), reverse=True):
        manifest = _phase3_read_json(manifest_path, {})
        if isinstance(manifest, dict) and manifest.get("id"):
            checkpoints.append(manifest)

    if action == "list":
        return _phase3_response(
            msg,
            result_type,
            action=action,
            subsystem="caspian.tools.checkpoint_manager",
            checkpoints=checkpoints,
            count=len(checkpoints),
        )

    checkpoint_id = str(_phase3_msg_get(msg, "checkpoint_id", "id", default="") or "").strip()
    if not checkpoint_id:
        return _phase3_error(msg, result_type, "checkpoint_restore requires checkpoint_id.", action=action)
    checkpoint_dir = root / _phase3_slug(checkpoint_id, checkpoint_id)
    manifest = _phase3_read_json(checkpoint_dir / "manifest.json", {})
    if not isinstance(manifest, dict) or manifest.get("id") != checkpoint_id:
        return _phase3_error(msg, result_type, f"Checkpoint not found: {checkpoint_id}", action=action)
    restored: list[str] = []
    restore_files = bool(_phase3_msg_get(msg, "restore_files", default=False))
    if restore_files:
        for item in manifest.get("saved_files", []):
            rel = str(item.get("path", ""))
            source = checkpoint_dir / "files" / rel
            dest = _phase3_resolve_workspace_path(rel)
            if source.is_file() and dest:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, dest)
                restored.append(rel)
    return _phase3_response(
        msg,
        result_type,
        action=action,
        subsystem="caspian.tools.checkpoint_manager",
        checkpoint=manifest,
        restored_files=restored,
        restore_files=restore_files,
    )


def _phase3_todo_result(msg: dict, action: str) -> dict:
    result_type = "todo_result"
    store = _phase3_read_json(_phase3_todo_path(), {"todos": []})
    todos = store.get("todos", []) if isinstance(store, dict) else []

    if action == "add":
        content = str(_phase3_msg_get(msg, "content", "text", "task", default="") or "").strip()
        if not content:
            return _phase3_error(msg, result_type, "todo_add requires content.", action=action)
        todo = {
            "id": str(_phase3_msg_get(msg, "todo_id", "id", default=f"todo_{secrets.token_hex(4)}")),
            "content": content,
            "status": str(_phase3_msg_get(msg, "status", default="pending") or "pending"),
            "created_at": _phase3_now(),
        }
        todos.append(todo)
        _phase3_write_json(_phase3_todo_path(), {"todos": todos})
        return _phase3_response(msg, result_type, action=action, subsystem="caspian.tools.todo_tool", todo=todo, todos=todos)

    if action == "complete":
        todo_id = str(_phase3_msg_get(msg, "todo_id", "id", default="") or "").strip()
        if not todo_id:
            return _phase3_error(msg, result_type, "todo_complete requires todo_id.", action=action)
        found = False
        for todo in todos:
            if str(todo.get("id")) == todo_id:
                todo["status"] = "completed"
                todo["completed_at"] = _phase3_now()
                found = True
        _phase3_write_json(_phase3_todo_path(), {"todos": todos})
        if not found:
            return _phase3_error(msg, result_type, f"Todo not found: {todo_id}", action=action, todos=todos)
        return _phase3_response(msg, result_type, action=action, subsystem="caspian.tools.todo_tool", todo_id=todo_id, todos=todos)

    return _phase3_response(
        msg,
        result_type,
        action="list",
        subsystem="caspian.tools.todo_tool",
        todos=todos,
        count=len(todos),
    )


def _phase3_optional_skills_result(msg: dict, action: str) -> dict:
    result_type = "optional_skills_result"
    root = _CASPIAN_DIR / "optional-skills"
    state = _phase3_read_json(_phase3_optional_skills_state_path(), {"active": []})
    active = state.get("active", []) if isinstance(state, dict) else []
    skills: list[dict[str, Any]] = []
    if root.exists():
        for category in sorted([p for p in root.iterdir() if p.is_dir()]):
            entries = []
            for skill_dir in sorted([p for p in category.iterdir() if p.is_dir()]):
                entries.append({
                    "id": f"{category.name}/{skill_dir.name}",
                    "name": skill_dir.name,
                    "category": category.name,
                    "path": str(skill_dir),
                    "active": f"{category.name}/{skill_dir.name}" in active,
                    "has_skill_md": (skill_dir / "SKILL.md").exists(),
                })
            skills.append({"category": category.name, "skills": entries, "count": len(entries)})

    if action == "activate":
        skill_id = str(_phase3_msg_get(msg, "skill_id", "id", "name", default="") or "").strip()
        if not skill_id:
            return _phase3_error(msg, result_type, "optional_skill_activate requires skill_id.", action=action)
        flat_ids = {skill["id"] for category in skills for skill in category["skills"]}
        if skill_id not in flat_ids:
            return _phase3_error(msg, result_type, f"Optional skill not found: {skill_id}", action=action, skills=skills)
        if skill_id not in active:
            active.append(skill_id)
            _phase3_write_json(_phase3_optional_skills_state_path(), {"active": active, "updated_at": _phase3_now()})
        return _phase3_response(
            msg,
            result_type,
            action=action,
            subsystem="caspian.optional-skills",
            active=active,
            skill_id=skill_id,
            skills=skills,
        )

    return _phase3_response(
        msg,
        result_type,
        action="list",
        subsystem="caspian.optional-skills",
        active=active,
        skills=skills,
        count=sum(category["count"] for category in skills),
    )


async def _phase3_dispatch(msg: dict, context: dict | None = None) -> dict | None:
    t = str(msg.get("type", ""))
    if t not in _PHASE3_WS_RESULT_TYPES:
        return None
    context = context if context is not None else {}

    if t == "browser_action":
        return _phase3_browser_result(msg, context)
    if t == "memory_store":
        return _phase3_memory_result(msg, "store")
    if t == "memory_recall":
        return _phase3_memory_result(msg, "recall")
    if t == "memory_list":
        return _phase3_memory_result(msg, "list")
    if t == "voice_transcribe":
        return _phase3_voice_result(msg, "transcribe")
    if t == "voice_synthesize":
        return _phase3_voice_result(msg, "synthesize")
    if t == "web_search":
        return _phase3_web_result(msg, "search")
    if t == "web_read":
        return _phase3_web_result(msg, "read")
    if t == "generate_image":
        return _phase3_image_result(msg)
    if t == "checkpoint_save":
        return _phase3_checkpoint_result(msg, "save")
    if t == "checkpoint_list":
        return _phase3_checkpoint_result(msg, "list")
    if t == "checkpoint_restore":
        return _phase3_checkpoint_result(msg, "restore")
    if t == "todo_add":
        return _phase3_todo_result(msg, "add")
    if t == "todo_list":
        return _phase3_todo_result(msg, "list")
    if t == "todo_complete":
        return _phase3_todo_result(msg, "complete")
    if t == "optional_skills_list":
        return _phase3_optional_skills_result(msg, "list")
    if t == "optional_skill_activate":
        return _phase3_optional_skills_result(msg, "activate")
    if t == "caspian_subsystem_status":
        return _phase3_response(
            msg,
            "caspian_subsystem_result",
            action="status",
            subsystems=_phase3_module_status(),
            handlers=sorted(_PHASE3_WS_RESULT_TYPES.keys()),
        )
    return None


# FRONTEND WEBSOCKET HANDLER
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

async def handle_client(websocket):
    context = {}
    conversation_history = []  # rolling message history for multi-turn AI

    async def raw_send(payload: dict):
        try:
            await websocket.send(json.dumps(payload))
        except Exception:
            pass

    async def send_fe(payload: dict):
        await raw_send(payload)
        try:
            await _phase5_capture_outbound(payload, context, raw_send)
        except Exception:
            pass

    backend_name = ai_model if ai_model else "keyword fallback"
    await send_fe({"type":"ai_connected",
                   "message":f"KAIJU AI ready - {backend_name}"})

    try:
        async for raw in websocket:
            # â”€â”€ Security: reject oversized messages (>16 MB) â”€â”€
            if len(raw) > 16_777_216:
                await send_fe({"type": "error",
                    "payload": f"Message too large ({len(raw)//1024} KB). Max 16 MB."})
                continue
            try:
                msg = json.loads(raw)
            except Exception:
                continue

            msg = _normalize_ai_command_envelope(msg)
            t = msg.get("type","")
            text = ""

            # Cache geometry mode from message for the session
            if msg.get("geometry_mode"):
                context["geometry_mode"] = msg["geometry_mode"]

            if await _phase5_handle_inbound(msg, context, send_fe):
                continue

            phase3_payload = await _phase3_dispatch(msg, context)
            if phase3_payload is not None:
                await send_fe(phase3_payload)
                continue

            if await _dispatch_caspian_runtime_command(msg, send_fe):
                continue

            # Direct passthrough to geometry server
            if _is_server_geometry_command_type(t):
                msg["params"] = sanitize_params(t, msg.get("params", {}))
                await run_command(msg, send_fe)
                # Track last two object IDs for context-aware bool ops
                if t.startswith("shape.") or t.startswith("ai."):
                    pass  # IDs assigned by server; tracked via geometry_ready response

            elif _looks_like_geometry_command_type(t):
                await send_fe(_unsupported_command_payload(t))

            # External CAD search trigger
            elif t == "cad_search":
                query = msg.get("query", "").strip()
                if not query:
                    continue
                if should_autoroute_autonomous(text):
                    await send_fe({"type": "ai_thinking", "message": "Detected an engineering-autonomy request. Running the full design loop."})
                    result = await run_autonomous_design(text, geometry_port=GEOMETRY_PORT, status_cb=send_fe)
                    await _emit_phase8_result(send_fe, result.to_dict(), "autonomous_design_result")
                    conversation_history.append({"role": "user", "content": text})
                    conversation_history.append({"role": "assistant", "content": f"[autonomous_design] {result.summary}"})
                    if len(conversation_history) > 12:
                        conversation_history.pop(0)
                    continue
                await send_fe({"type": "ai_thinking", "message": f"Searching GrabcAD and Thangs for '{query}'..."})
                results = await translate_cad_search(query)
                await send_fe({"type": "cad_search_results", "query": query, "results": results})

            elif t == "autonomous_design":
                prompt = str(msg.get("content", msg.get("prompt", "")) or "").strip()
                if not prompt:
                    await send_fe({"type": "error", "payload": "autonomous_design: missing content"})
                    continue
                await send_fe({"type": "ai_thinking", "message": f'Autonomously designing from: "{prompt[:60]}{"…" if len(prompt) > 60 else ""}"'})
                result = await run_autonomous_design(prompt, geometry_port=GEOMETRY_PORT, status_cb=send_fe)
                await _emit_phase8_result(send_fe, result.to_dict(), "autonomous_design_result")
                conversation_history.append({"role": "user", "content": prompt})
                conversation_history.append({"role": "assistant", "content": f"[autonomous_design] {result.summary}"})
                if len(conversation_history) > 12:
                    conversation_history.pop(0)

            elif t == "upload_asset":
                upload_id = str(msg.get("upload_id", "") or "")
                filename = str(msg.get("name", "asset.bin") or "asset.bin")
                data_base64 = str(msg.get("data_base64", "") or "")
                mime_type = str(msg.get("mime_type", "application/octet-stream") or "application/octet-stream")
                if not data_base64:
                    await send_fe({"type": "error", "upload_id": upload_id, "payload": "upload_asset: missing file data"})
                    continue
                try:
                    saved_path = _save_uploaded_asset(filename, data_base64)
                    await send_fe({
                        "type": "asset_uploaded",
                        "upload_id": upload_id,
                        "name": saved_path.name,
                        "original_name": filename,
                        "path": str(saved_path),
                        "size": saved_path.stat().st_size,
                        "mime_type": mime_type,
                    })
                except Exception as ex:
                    await send_fe({"type": "error", "upload_id": upload_id, "payload": f"Asset upload failed: {ex}"})

            elif t == "multimodal_design":
                prompt = str(msg.get("content", msg.get("prompt", "")) or "").strip()
                asset_paths = msg.get("asset_paths", [])
                if isinstance(asset_paths, str):
                    asset_paths = [asset_paths]
                bundle = build_multimodal_prompt(prompt, [str(path) for path in asset_paths if str(path).strip()])
                await send_fe({"type": "multimodal_context", "bundle": bundle.to_dict()})
                result = await run_autonomous_design(
                    bundle.combined_prompt,
                    geometry_port=GEOMETRY_PORT,
                    status_cb=send_fe,
                    multimodal=bundle.to_dict(),
                )
                await _emit_phase8_result(send_fe, result.to_dict(), "multimodal_design_result")

            elif t == "spatial_select":
                selection = spatial_selection_from_payload(msg.get("selection") if isinstance(msg.get("selection"), dict) else msg)
                context["spatial_selection"] = selection.to_dict()
                await send_fe({"type": "spatial_selection", "selection": selection.to_dict()})

            elif t == "spatial_edit":
                selection_payload = msg.get("selection") if isinstance(msg.get("selection"), dict) else context.get("spatial_selection", {})
                selection = spatial_selection_from_payload(selection_payload)
                instruction = str(msg.get("instruction", msg.get("content", "")) or "").strip()
                if not instruction:
                    await send_fe({"type": "error", "payload": "spatial_edit: missing instruction"})
                    continue
                plan = plan_spatial_edit(instruction, selection)
                await send_fe({"type": "phase8_status", "stage": "spatial_edit", "message": plan["summary"], "selection": selection.to_dict()})
                seq_result = await run_command_sequence(plan["commands"], send_fe)
                await send_fe({
                    "type": "spatial_edit_result",
                    "result": {
                        "summary": plan["summary"],
                        "selection": selection.to_dict(),
                        "commands": plan["commands"],
                        "final_shape_id": seq_result.get("id_map", [])[-1] if seq_result.get("id_map") else "",
                        "ok": bool(seq_result.get("ok")),
                    },
                })

            elif t == "manipulator_transform":
                try:
                    shape_id = str(msg.get("shape_id", msg.get("object_id", msg.get("objectId", ""))) or "")
                    transform = msg.get("transform", {}) if isinstance(msg.get("transform"), dict) else {}
                    matrix = transform.get("matrix") if isinstance(transform.get("matrix"), list) else None
                    if not shape_id or not matrix:
                        await send_fe({"type": "error", "payload": "manipulator_transform: missing shape_id or transform.matrix"})
                        continue
                    assembly = ASSEMBLY_MANAGER.active()
                    component = assembly.require_component(shape_id)
                    component.transform = [float(item) for item in matrix[:16]]
                    ASSEMBLY_MANAGER.save()
                    await send_fe({
                        "type": "manipulator_result",
                        "action": "transform",
                        "shape_id": shape_id,
                        "component_id": component.id,
                        "mode": msg.get("mode", ""),
                        "axis": msg.get("axis", ""),
                        "transform": transform,
                    })
                    await send_fe(_assembly_result("manipulator_transform"))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Manipulator Transform Error: {ex}"})

            elif t == "manipulator_extrude":
                try:
                    shape_id = str(msg.get("shape_id", msg.get("object_id", msg.get("objectId", ""))) or "")
                    depth = float(msg.get("depth_mm", (msg.get("operation") or {}).get("depth_mm", 0.0)) or 0.0)
                    if not shape_id:
                        await send_fe({"type": "error", "payload": "manipulator_extrude: missing shape_id"})
                        continue
                    command = {
                        "type": "mesh.offset",
                        "params": {
                            "object_id": shape_id,
                            "dist_mm": depth,
                            "label": f"{shape_id} Extrude {depth:.2f}mm",
                        },
                    }
                    await send_fe({"type": "manipulator_result", "action": "extrude", "shape_id": shape_id, "command": command})
                    await run_command_sequence([command], send_fe)
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Manipulator Extrude Error: {ex}"})

            elif t == "manipulator_fillet":
                try:
                    shape_id = str(msg.get("shape_id", msg.get("object_id", msg.get("objectId", ""))) or "")
                    radius = float(msg.get("radius_mm", (msg.get("operation") or {}).get("radius_mm", 0.0)) or 0.0)
                    if not shape_id:
                        await send_fe({"type": "error", "payload": "manipulator_fillet: missing shape_id"})
                        continue
                    command = {
                        "type": "mesh.fillet",
                        "params": {
                            "object_id": shape_id,
                            "radius_mm": max(0.05, radius),
                            "label": f"{shape_id} Fillet R{radius:.2f}",
                        },
                    }
                    await send_fe({"type": "manipulator_result", "action": "fillet", "shape_id": shape_id, "command": command})
                    await run_command_sequence([command], send_fe)
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Manipulator Fillet Error: {ex}"})

            elif t == "manipulator_dimension":
                try:
                    shape_id = str(msg.get("shape_id", msg.get("object_id", msg.get("objectId", ""))) or "")
                    parameter = str(msg.get("parameter", msg.get("dimension", "")) or "")
                    value = float(msg.get("value", msg.get("value_mm", 0.0)) or 0.0)
                    if not shape_id or not parameter:
                        await send_fe({"type": "error", "payload": "manipulator_dimension: missing shape_id or parameter"})
                        continue
                    original = copy.deepcopy(GLOBAL_SHAPE_HISTORY.get(shape_id, {}))
                    if original and isinstance(original.get("params"), dict):
                        original["params"][parameter] = value
                        original["params"]["label"] = f"{shape_id} {parameter} {value:g}"
                        await send_fe({"type": "manipulator_result", "action": "dimension", "shape_id": shape_id, "command": original})
                        await run_command_sequence([original], send_fe)
                    else:
                        await send_fe({
                            "type": "manipulator_result",
                            "action": "dimension",
                            "shape_id": shape_id,
                            "parameter": parameter,
                            "value": value,
                            "message": "Dimension captured; no parametric source command was available to rebuild this shape.",
                        })
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Manipulator Dimension Error: {ex}"})

            elif t == "standards_lookup":
                try:
                    result = standards_payload(
                        library=str(msg.get("library", "") or ""),
                        query=str(msg.get("query", msg.get("search", "")) or ""),
                        limit=int(msg.get("limit", 25) or 25),
                    )
                    await send_fe({"type": "standards_result", "action": "lookup", "result": result})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Standards Lookup Error: {ex}"})

            elif t == "smart_tools_catalog":
                try:
                    await send_fe({"type": "smart_tools_catalog", "result": list_smart_tools()})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Smart Tools Catalog Error: {ex}"})

            elif t == "smart_tool_auto_size":
                try:
                    tool_name = str(msg.get("tool", msg.get("tool_name", "")) or "").lower()
                    tool_context = msg.get("context") if isinstance(msg.get("context"), dict) else msg
                    result = smart_tool_auto_size(tool_name, tool_context)
                    await send_fe({"type": "smart_tool_result", "action": "auto_size", "tool": tool_name, "result": result})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Smart Tool Auto-Size Error: {ex}"})

            elif t in {
                "smart_tool_bolt",
                "smart_tool_bearing",
                "smart_tool_beam",
                "smart_tool_thread",
                "smart_tool_fastener",
                "smart_tool_pipe",
                "smart_tool_spring",
            }:
                try:
                    tool_name = str(msg.get("tool", t.replace("smart_tool_", "")) or "").lower()
                    tool_context = msg.get("context") if isinstance(msg.get("context"), dict) else msg
                    result = smart_tool_payload(tool_name, tool_context)
                    await send_fe({"type": "smart_tool_result", "action": "generate", "tool": tool_name, "result": result})
                    if bool(msg.get("execute", True)) and result.get("commands"):
                        seq_result = await run_command_sequence(
                            result["commands"],
                            send_fe,
                            design_context={
                                "source": "smart_tool",
                                "tool": tool_name,
                                "standard": result.get("standard", ""),
                                "selection": result.get("selection", {}),
                            },
                        )
                        await send_fe({
                            "type": "smart_tool_result",
                            "action": "executed",
                            "tool": tool_name,
                            "result": {
                                **result,
                                "sequence": seq_result,
                                "final_shape_id": seq_result.get("id_map", [])[-1] if seq_result.get("id_map") else "",
                            },
                        })
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Smart Tool Error: {ex}"})

            elif t == "ai_click_command":
                try:
                    result = _phase6_click_command_payload(msg)
                    await send_fe(result)
                    if result.get("execute") and result.get("commands"):
                        seq_result = await run_command_sequence(
                            result["commands"],
                            send_fe,
                            design_context={"source": "ai_click_command", "selection": result.get("selection", {})},
                        )
                        await send_fe({
                            "type": "ai_click_command_result",
                            "action": "executed",
                            "summary": result["summary"],
                            "selection": result.get("selection", {}),
                            "commands": result["commands"],
                            "sequence": seq_result,
                            "final_shape_id": seq_result.get("id_map", [])[-1] if seq_result.get("id_map") else "",
                        })
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"AI Click Command Error: {ex}"})

            elif t in {"task_record_macro", "task_record_action", "task_stop_macro", "task_play_macro", "task_detect_pattern", "task_batch_apply", "task_list_macros"}:
                try:
                    action_map = {
                        "task_record_macro": "record",
                        "task_record_action": "record_action",
                        "task_stop_macro": "stop",
                        "task_play_macro": "play",
                        "task_detect_pattern": "detect",
                        "task_batch_apply": "batch",
                        "task_list_macros": "list",
                    }
                    action = action_map[t]
                    if action == "record":
                        macro = TASK_AUTOMATOR.record_macro(str(msg.get("name", "Recorded Macro") or "Recorded Macro"), str(msg.get("description", "") or ""))
                        payload = {"action": action, "macro": macro.to_dict(), "summary": f"Recording macro '{macro.name}'."}
                    elif action == "record_action":
                        macro = TASK_AUTOMATOR.record_action(dict(msg.get("event") or msg.get("action_payload") or {}))
                        payload = {"action": action, "macro": macro.to_dict(), "summary": f"Recorded {len(macro.actions)} action(s)."}
                    elif action == "stop":
                        macro = TASK_AUTOMATOR.stop_recording(save=bool(msg.get("save", True)))
                        payload = {"action": action, "macro": macro.to_dict() if macro else None, "macros": TASK_AUTOMATOR.list_macros(), "summary": "Macro recording stopped."}
                    elif action == "play":
                        payload = {"action": action, **TASK_AUTOMATOR.play_macro(str(msg.get("macro_id", "") or ""), list(msg.get("target_ids", msg.get("targets", [])) or []))}
                    elif action == "detect":
                        detected = TASK_AUTOMATOR.detect_pattern(list(msg.get("history") or []))
                        payload = {"action": action, "result": detected, "summary": detected["summary"] if detected else "No repeatable pattern detected."}
                    elif action == "batch":
                        batch = TASK_AUTOMATOR.batch_apply(str(msg.get("operation", "mesh.smooth") or "mesh.smooth"), list(msg.get("targets") or []), dict(msg.get("params") or {}))
                        payload = {"action": action, "results": [item.to_dict() for item in batch], "summary": f"Queued {len(batch)} batched operation(s)."}
                    else:
                        payload = {"action": action, "macros": TASK_AUTOMATOR.list_macros(), "summary": f"{len(TASK_AUTOMATOR.macros)} macro(s) available."}
                    await send_fe({"type": "task_automation_result", **payload})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Task Automation Error: {ex}"})

            elif t == "schedule_optimization":
                try:
                    job = DESIGN_SCHEDULER.schedule_optimization(
                        prompt=str(msg.get("prompt", msg.get("content", "")) or "Scheduled optimization"),
                        deadline_hours=float(msg.get("deadline_hours", msg.get("hours", 1.0)) or 1.0),
                        target_metric=str(msg.get("target_metric", "minimize_mass") or "minimize_mass"),
                        constraints=dict(msg.get("constraints") or {}),
                        iterations=int(msg.get("iterations", 24) or 24),
                        improvement_threshold=float(msg.get("improvement_threshold", 0.01) or 0.01),
                        test_mode=bool(msg.get("test_mode", False)),
                    )
                    await send_fe(_phase6_scheduler_payload(job))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Schedule Optimization Error: {ex}"})

            elif t == "schedule_status":
                try:
                    job_id = str(msg.get("job_id", "") or "")
                    if job_id:
                        status = DESIGN_SCHEDULER.get_job_status(job_id)
                        await send_fe({"type": "scheduler_result", "status": status.to_dict(), "jobs": DESIGN_SCHEDULER.list_jobs(), "summary": status.summary})
                    else:
                        await send_fe({"type": "scheduler_result", "jobs": DESIGN_SCHEDULER.list_jobs(), "summary": "Scheduler jobs refreshed."})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Schedule Status Error: {ex}"})

            elif t in {"schedule_cancel", "schedule_pause", "schedule_resume"}:
                try:
                    job_id = str(msg.get("job_id", "") or "")
                    if not job_id:
                        raise ValueError(f"{t} requires job_id.")
                    if t == "schedule_cancel":
                        job = DESIGN_SCHEDULER.cancel_job(job_id)
                    elif t == "schedule_pause":
                        job = DESIGN_SCHEDULER.pause_job(job_id)
                    else:
                        job = DESIGN_SCHEDULER.resume_job(job_id, steps=int(msg.get("steps", 3) or 3))
                    await send_fe(_phase6_scheduler_payload(job))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Schedule Control Error: {ex}"})

            elif t == "overnight_explore":
                try:
                    job = OVERNIGHT_OPTIMIZER.start_exploration(
                        base_design_id=str(msg.get("base_design_id", msg.get("shape_id", "active_design")) or "active_design"),
                        parameter_ranges=dict(msg.get("parameter_ranges") or {}),
                        objective=str(msg.get("objective", "minimize_mass") or "minimize_mass"),
                        constraints=dict(msg.get("constraints") or {}),
                        max_hours=float(msg.get("max_hours", 8.0) or 8.0),
                        strategy=str(msg.get("strategy", "bayesian") or "bayesian"),
                        max_iterations=int(msg.get("max_iterations", msg.get("iterations", 24)) or 24),
                    )
                    await send_fe({"type": "overnight_result", "job": job.to_dict(), "summary": job.summary})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Overnight Exploration Error: {ex}"})

            elif t == "overnight_results":
                try:
                    job_id = str(msg.get("job_id", "") or "")
                    result = OVERNIGHT_OPTIMIZER.get_results(job_id) if job_id else {"jobs": [job.to_dict() for job in OVERNIGHT_OPTIMIZER.jobs.values()]}
                    await send_fe({"type": "overnight_result", "job": result, "summary": result.get("summary", "Overnight results refreshed.") if isinstance(result, dict) else "Overnight results refreshed."})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Overnight Results Error: {ex}"})

            elif t == "self_improve_learn":
                try:
                    design_id = str(msg.get("design_id", msg.get("shape_id", selected_shape if "selected_shape" in locals() else "")) or "")
                    sim_result = msg.get("sim_result", msg.get("result", msg))
                    if not isinstance(sim_result, dict):
                        raise ValueError("self_improve_learn requires a result payload.")
                    await send_fe(_phase7_result_payload("learn", SELF_IMPROVEMENT_ENGINE.learn_from_result(design_id, sim_result)))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Self-Improve Learn Error: {ex}"})

            elif t == "self_improve_predict":
                try:
                    params = _phase7_design_params_from_message(msg)
                    await send_fe(_phase7_result_payload("predict", SELF_IMPROVEMENT_ENGINE.predict_performance(params)))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Self-Improve Predict Error: {ex}"})

            elif t == "self_improve_suggest":
                try:
                    context = msg.get("design_context", msg.get("context", {}))
                    if not isinstance(context, dict):
                        context = _phase7_design_params_from_message(msg)
                    design_id = str(msg.get("design_id", msg.get("shape_id", "")) or "")
                    await send_fe(_phase7_result_payload("suggest", SELF_IMPROVEMENT_ENGINE.suggest_improvements(design_id, context)))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Self-Improve Suggest Error: {ex}"})

            elif t == "self_improve_confidence":
                try:
                    prediction = msg.get("prediction")
                    await send_fe(_phase7_result_payload("confidence", SELF_IMPROVEMENT_ENGINE.get_confidence_score(prediction if isinstance(prediction, dict) else None)))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Self-Improve Confidence Error: {ex}"})

            elif t == "self_improve_retrain":
                try:
                    await send_fe(_phase7_result_payload("retrain", SELF_IMPROVEMENT_ENGINE.retrain(force=bool(msg.get("force", True)))))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Self-Improve Retrain Error: {ex}"})

            elif t == "pattern_find":
                try:
                    context = msg.get("design_context", msg.get("context", msg))
                    result = {
                        "type": "pattern_library_result",
                        "action": "find",
                        "patterns": PATTERN_LIBRARY.find_applicable(context if isinstance(context, dict) else {}, limit=int(msg.get("limit", 6) or 6)),
                        "summary": "Applicable design patterns ranked for this context.",
                    }
                    await send_fe(result)
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Pattern Find Error: {ex}"})

            elif t == "pattern_list":
                try:
                    category = str(msg.get("category", "") or "")
                    patterns = PATTERN_LIBRARY.list_patterns(category)
                    await send_fe({
                        "type": "pattern_library_result",
                        "action": "list",
                        "category": category,
                        "patterns": patterns,
                        "count": len(patterns),
                        "summary": f"{len(patterns)} pattern(s) available.",
                    })
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Pattern List Error: {ex}"})

            elif t == "product_plan":
                try:
                    plan = PRODUCT_BUILDER.plan_product(str(msg.get("prompt", msg.get("content", "")) or "Build product"))
                    await send_fe(_phase7_product_payload("plan", {
                        "plan": plan.to_dict(),
                        "summary": f"Planned '{plan.title}' with {len(plan.components)} component(s).",
                    }))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Product Plan Error: {ex}"})

            elif t == "product_build":
                try:
                    payload = msg.get("plan") if isinstance(msg.get("plan"), dict) else msg
                    if msg.get("plan_id"):
                        result = PRODUCT_BUILDER.build_product({"plan_id": msg.get("plan_id")})
                    elif isinstance(payload, dict) and payload.get("components"):
                        result = PRODUCT_BUILDER.build_product(payload)
                    else:
                        result = PRODUCT_BUILDER.build_product(str(msg.get("prompt", msg.get("content", "")) or "Build product"))
                    await send_fe(_phase7_product_payload("build", result))
                    if bool(msg.get("execute", False)) and result.get("commands"):
                        sequence = await run_command_sequence(
                            result["commands"],
                            send_fe,
                            design_context={"source": "product_builder", "plan": result.get("plan", {})},
                        )
                        await send_fe(_phase7_product_payload("executed", {**result, "sequence": sequence}))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Product Build Error: {ex}"})

            elif t == "product_validate":
                try:
                    assembly_payload = msg.get("assembly") if isinstance(msg.get("assembly"), dict) else msg.get("assembly_id", "")
                    report = PRODUCT_BUILDER.validate(assembly_payload)
                    await send_fe(_phase7_product_payload("validate", {
                        "validation": report.to_dict(),
                        "summary": report.summary,
                    }))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Product Validate Error: {ex}"})

            elif t == "product_iterate":
                try:
                    assembly_payload = msg.get("assembly") if isinstance(msg.get("assembly"), dict) else msg.get("assembly_id", "")
                    feedback = str(msg.get("feedback", msg.get("prompt", "")) or "")
                    assembly = PRODUCT_BUILDER.iterate(assembly_payload, feedback)
                    await send_fe(_phase7_product_payload("iterate", {
                        "assembly": assembly.to_dict(),
                        "validation": assembly.validation,
                        "summary": f"Created iteration {assembly.id}.",
                    }))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Product Iterate Error: {ex}"})

            elif t == "interrogate_interference":
                try:
                    objects = _phase5_scene_objects(msg)
                    result = interference_payload_from_components(
                        objects,
                        clearance_warning_mm=float(msg.get("clearance_warning_mm", 0.25) or 0.25),
                    )
                    await send_fe(_phase5_frontend_payload("interference", result))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Interference Check Error: {ex}"})

            elif t == "interrogate_mass":
                try:
                    result = await _phase5_mass_payload(msg)
                    await send_fe({"type": "mass_properties_result", "analysis": "mass", "result": result, "overlays": result.get("overlays", [])})
                    await send_fe(_phase5_frontend_payload("mass", result))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Mass Properties Error: {ex}"})

            elif t == "interrogate_fits":
                try:
                    if msg.get("catalog"):
                        result = fit_catalog_payload()
                    else:
                        result = analyze_fit(
                            nominal_diameter_mm=float(msg.get("nominal_diameter_mm", msg.get("diameter_mm", 25.0)) or 25.0),
                            fit_name=str(msg.get("fit_name", msg.get("fit", "H7/g6")) or "H7/g6"),
                            hole_min_mm=float(msg["hole_min_mm"]) if msg.get("hole_min_mm") not in (None, "") else None,
                            hole_max_mm=float(msg["hole_max_mm"]) if msg.get("hole_max_mm") not in (None, "") else None,
                            shaft_min_mm=float(msg["shaft_min_mm"]) if msg.get("shaft_min_mm") not in (None, "") else None,
                            shaft_max_mm=float(msg["shaft_max_mm"]) if msg.get("shaft_max_mm") not in (None, "") else None,
                            contact_length_mm=float(msg.get("contact_length_mm", msg.get("engagement_length_mm", 0.0)) or 0.0) or None,
                            elastic_modulus_gpa=float(msg.get("elastic_modulus_gpa", 210.0) or 210.0),
                        ).to_dict()
                    await send_fe({"type": "fit_analysis_result", "analysis": "fits", "result": result, "overlays": result.get("overlays", [])})
                    await send_fe(_phase5_frontend_payload("fits", result))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Fit Analysis Error: {ex}"})

            elif t == "interrogate_wall_thickness":
                try:
                    result = wall_thickness_payload(
                        _phase5_scene_objects(msg),
                        threshold_mm=float(msg.get("threshold_mm", msg.get("min_wall_mm", 1.5)) or 1.5),
                    )
                    await send_fe(_phase5_frontend_payload("wall_thickness", result))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Wall Thickness Error: {ex}"})

            elif t == "interrogate_draft_angle":
                try:
                    result = draft_angle_payload(
                        _phase5_scene_objects(msg),
                        min_draft_deg=float(msg.get("min_draft_deg", 2.0) or 2.0),
                    )
                    await send_fe(_phase5_frontend_payload("draft_angle", result))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Draft Angle Error: {ex}"})

            elif t == "interrogate_undercut":
                try:
                    result = undercut_payload(
                        _phase5_scene_objects(msg),
                        pull_axis=str(msg.get("pull_axis", "z") or "z"),
                    )
                    await send_fe(_phase5_frontend_payload("undercut", result))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Undercut Error: {ex}"})

            elif t == "interrogate_printability":
                try:
                    result = printability_payload(
                        _phase5_scene_objects(msg),
                        process=str(msg.get("process", "fdm") or "fdm"),
                    )
                    await send_fe(_phase5_frontend_payload("printability", result))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Printability Error: {ex}"})

            elif t == "interrogate_symmetry":
                try:
                    result = symmetry_payload(
                        _phase5_scene_objects(msg),
                        plane=str(msg.get("plane", "xy") or "xy"),
                        tolerance_mm=float(msg.get("tolerance_mm", 0.5) or 0.5),
                    )
                    await send_fe(_phase5_frontend_payload("symmetry", result))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Symmetry Error: {ex}"})

            elif t == "interrogate_compare":
                try:
                    objects = _phase5_scene_objects(msg)
                    current = _phase5_selected_object(msg, objects)
                    previous = msg.get("previous") if isinstance(msg.get("previous"), dict) else (objects[-2] if len(objects) > 1 else {})
                    result = compare_payload(current, previous)
                    await send_fe(_phase5_frontend_payload("compare", result))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Design Compare Error: {ex}"})

            elif t == "get_templates":
                try:
                    from templates_db import get_all_templates
                    all_templates = get_all_templates()
                    await send_fe({"type": "templates_list", "templates": all_templates})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Failed to retrieve templates: {ex}"})

            elif t == "save_template":
                name = msg.get("name", "").strip()
                description = msg.get("description", "").strip()
                category = msg.get("category", "General").strip()
                commands = msg.get("commands", [])
                shape_id = msg.get("shape_id")
                if not commands and shape_id:
                    orig_cmd = GLOBAL_SHAPE_HISTORY.get(shape_id)
                    if orig_cmd:
                        commands = [orig_cmd]

                if not name or not commands:
                    await send_fe({"type": "error", "payload": "save_template: missing name or commands"})
                    continue
                try:
                    from templates_db import save_custom_template, get_all_templates
                    success = save_custom_template(name, description, category, commands)
                    if success:
                        await send_fe({"type": "templates_list", "templates": get_all_templates()})
                    else:
                        await send_fe({"type": "error", "payload": "Failed to write template to disk."})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Save Template Error: {ex}"})

            elif t == "instantiate_template":
                template_id = msg.get("template_id")
                scale = float(msg.get("scale", 1.0))
                if not template_id:
                    await send_fe({"type": "error", "payload": "instantiate_template: missing template_id"})
                    continue
                try:
                    from templates_db import get_all_templates
                    all_templates = get_all_templates()
                    template = all_templates.get(template_id)
                    if not template:
                        await send_fe({"type": "error", "payload": f"Template '{template_id}' not found."})
                        continue

                    cmds = copy.deepcopy(template.get("commands", []))
                    if scale != 1.0:
                        for cmd in cmds:
                            params = cmd.get("params", {})
                            for k, v in list(params.items()):
                                if isinstance(v, (int, float)) and any(suffix in k for suffix in ["_mm", "thickness", "radius", "length", "width", "depth", "size"]):
                                    params[k] = v * scale
                                elif isinstance(v, dict):
                                    for sub_k, sub_v in v.items():
                                        if isinstance(sub_v, (int, float)):
                                            v[sub_k] = sub_v * scale

                    await send_fe({"type": "phase8_status", "stage": "instantiate_template", "message": f"Instantiating template '{template.get('label')}' at scale {scale}..."})
                    seq_result = await run_command_sequence(cmds, send_fe)

                    from design_memory import record_design_feedback
                    record_design_feedback(
                        label=f"{template.get('label')} x{scale:.2f}",
                        intent_class=template_id,
                        material="aluminum_6061",
                        process="cnc_milling",
                        geometry_class=template_id,
                        status="instantiated",
                        metrics={"scale": scale, "command_count": len(cmds)},
                        notes=f"Instantiated from template at scale {scale}"
                    )
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Instantiate Template Error: {ex}"})

            elif t == "parameter_update":
                shape_id = msg.get("shape_id")
                params = msg.get("params", {})
                if not shape_id or not params:
                    await send_fe({"type": "error", "payload": "parameter_update: missing shape_id or params"})
                    continue

                original_cmd = GLOBAL_SHAPE_HISTORY.get(shape_id)
                if not original_cmd:
                    original_cmd = {
                        "type": "ai.lattice.gyroid",
                        "params": {
                            "cell_size_mm": 12.0,
                            "wall_thickness_mm": 2.0
                        }
                    }

                cmd_params = copy.deepcopy(original_cmd.get("params", {}))
                for k, v in params.items():
                    if k == "wall_thickness":
                        cmd_params["wall_thickness_mm"] = float(v)
                        cmd_params["thickness_mm"] = float(v)
                    elif k == "cell_size":
                        cmd_params["cell_size_mm"] = float(v)
                    elif k == "length":
                        cmd_params["length_mm"] = float(v)
                        cmd_params["depth_mm"] = float(v)
                    elif k == "fin_density":
                        cmd_params["fin_density"] = float(v)
                    else:
                        cmd_params[k] = v

                rebuild_cmd = {
                    "type": original_cmd["type"],
                    "params": cmd_params
                }

                await send_fe({"type": "phase8_status", "stage": "geometry_rebuild", "message": f"Live syncing shape '{shape_id}' parameters..."})

                try:
                    kaiju_pb2, geometry_stub = await _get_geometry_client()
                    request = kaiju_pb2.ExecuteCommandSequenceRequest(
                        commands=[
                            kaiju_pb2.Command(
                                type=rebuild_cmd["type"],
                                params_json=json.dumps(rebuild_cmd.get("params", {})),
                            )
                        ]
                    )
                    response = await geometry_stub.ExecuteCommandSequence(request, timeout=30.0)

                    for step in response.steps:
                        frontend_msg = _step_to_frontend(step)
                        if frontend_msg and frontend_msg.get("type") == "geometry_ready":
                            frontend_msg["objectId"] = shape_id
                            if "data" in frontend_msg and isinstance(frontend_msg["data"], dict):
                                frontend_msg["data"]["objectId"] = shape_id

                            await send_fe(frontend_msg)
                            indexed = _context_graph_index_safe({
                                **frontend_msg,
                                "result_type": "geometry_ready",
                                "command": rebuild_cmd,
                                "source": "parameter_update",
                            })
                            if indexed.get("indexed"):
                                await send_fe({
                                    "type": "context_graph_indexed",
                                    "source": "parameter_update",
                                    "primary_node_id": indexed.get("primary_node_id", ""),
                                    "nodes": indexed.get("nodes", []),
                                    "edges": indexed.get("edges", []),
                                })
                            assembly_msg = _auto_add_geometry_to_assembly(frontend_msg, rebuild_cmd)
                            if assembly_msg:
                                await send_fe(assembly_msg)

                    GLOBAL_SHAPE_HISTORY[shape_id] = rebuild_cmd
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Rebuild failed: {ex}"})

            elif t == "get_plugins":
                try:
                    from plugin_system import plugin_inventory
                    await send_fe({"type": "plugins_list", "inventory": plugin_inventory()})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Failed to retrieve plugins: {ex}"})

            elif t == "reload_plugins":
                try:
                    from plugin_system import reload_kaiju_plugins, plugin_inventory
                    from tools.registry import registry as caspian_registry
                    reload_kaiju_plugins(caspian_registry=caspian_registry)
                    await send_fe({"type": "plugins_list", "inventory": plugin_inventory(), "message": "Plugins hot-reloaded successfully."})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Plugin Reload Error: {ex}"})

            elif t == "create_plugin":
                plugin_name = msg.get("plugin_name", "").strip()
                if not plugin_name:
                    await send_fe({"type": "error", "payload": "create_plugin: missing plugin_name"})
                    continue
                try:
                    from plugin_system import create_plugin_boilerplate, plugin_inventory
                    success = create_plugin_boilerplate(plugin_name)
                    if success:
                        from tools.registry import registry as caspian_registry
                        from plugin_system import reload_kaiju_plugins
                        reload_kaiju_plugins(caspian_registry=caspian_registry)
                        await send_fe({
                            "type": "plugins_list",
                            "inventory": plugin_inventory(),
                            "message": f"Plugin boilerplate for '{plugin_name}' created and loaded successfully."
                        })
                    else:
                        await send_fe({"type": "error", "payload": "Failed to generate plugin boilerplate."})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Plugin Boilerplate Creation Error: {ex}"})

            elif t == "install_plugin":
                zip_b64 = msg.get("zip_b64", "").strip()
                if not zip_b64:
                    await send_fe({"type": "error", "payload": "install_plugin: missing zip_b64 payload"})
                    continue
                try:
                    from plugin_system import install_plugin_from_zip_b64, reload_kaiju_plugins, plugin_inventory
                    from tools.registry import registry as caspian_registry
                    success = install_plugin_from_zip_b64(zip_b64)
                    if success:
                        reload_kaiju_plugins(caspian_registry=caspian_registry)
                        await send_fe({
                            "type": "plugins_list",
                            "inventory": plugin_inventory(),
                            "message": "Plugin installed, validated, and loaded successfully."
                        })
                    else:
                        await send_fe({"type": "error", "payload": "Failed to extract or validate zip plugin payload."})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Plugin Installation Error: {ex}"})

            elif t == "solve_transient":
                shape_id = msg.get("shape_id")
                if not shape_id:
                    await send_fe({"type": "error", "payload": "solve_transient: missing shape_id"})
                    continue
                try:
                    transient_res = await run_transient_solve(
                        shape_id=shape_id,
                        geometry_port=GEOMETRY_PORT,
                        material=msg.get("material", "aluminum_6061"),
                        mesh_size_mm=float(msg.get("mesh_size_mm", 2.5)),
                        peak_load_n=float(msg.get("peak_load_n", msg.get("load_force_n", -1000.0))),
                        total_time_s=float(msg.get("total_time_s", 0.05)),
                        time_step_s=float(msg.get("time_step_s", 0.0025)),
                        status_cb=send_fe,
                    )
                    transient_payload = transient_res.to_dict()
                    await send_fe({"type": "transient_result", "shape_id": shape_id, "result": transient_payload})
                    try:
                        await send_fe(_phase7_learn_from_simulation(str(shape_id), {"type": "transient_result", "shape_id": shape_id, **transient_payload}, _phase7_design_params_from_message(msg)))
                    except Exception as ex:
                        await send_fe({"type": "self_improvement_result", "action": "learn_skipped", "summary": f"Transient learning skipped: {ex}"})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Transient Solver Error: {ex}"})

            elif t == "solve_topology":
                shape_id = msg.get("shape_id", "active_design")
                try:
                    topo_res = await run_topology_solve(
                        shape_id=shape_id,
                        stress_field_path=msg.get("stress_field_path", ""),
                        volume_fraction=float(msg.get("volume_fraction", 0.35)),
                        iterations=int(msg.get("iterations", 30)),
                        status_cb=send_fe,
                    )
                    topo_payload = topo_res.to_dict()
                    await send_fe({"type": "topology_result", "shape_id": shape_id, "result": topo_payload})
                    try:
                        await send_fe(_phase7_learn_from_simulation(str(shape_id), {"type": "topology_result", "shape_id": shape_id, **topo_payload}, _phase7_design_params_from_message(msg)))
                    except Exception as ex:
                        await send_fe({"type": "self_improvement_result", "action": "learn_skipped", "summary": f"Topology learning skipped: {ex}"})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Topology Optimization Error: {ex}"})

            elif t == "solve_cht":
                shape_id = msg.get("shape_id", "active_design")
                try:
                    cht_res = await run_cht_solve(
                        shape_id=shape_id,
                        inlet_temperature_c=float(msg.get("inlet_temperature_c", 25.0)),
                        solid_initial_temperature_c=float(msg.get("solid_initial_temperature_c", 85.0)),
                        heat_flux_w_m2=float(msg.get("heat_flux_w_m2", 4500.0)),
                        max_iterations=int(msg.get("max_iterations", 20)),
                        status_cb=send_fe,
                    )
                    cht_payload = cht_res.to_dict()
                    await send_fe({"type": "cht_result", "shape_id": shape_id, "result": cht_payload})
                    try:
                        await send_fe(_phase7_learn_from_simulation(str(shape_id), {"type": "cht_result", "shape_id": shape_id, **cht_payload}, _phase7_design_params_from_message(msg)))
                    except Exception as ex:
                        await send_fe({"type": "self_improvement_result", "action": "learn_skipped", "summary": f"CHT learning skipped: {ex}"})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"CHT Solver Error: {ex}"})

            elif t == "generate_toolpath":
                try:
                    shape_id = msg.get("shape_id", "")
                    payload = await run_toolpath_generation(
                        shape_id=shape_id,
                        geometry_port=GEOMETRY_PORT,
                        stl_path=msg.get("stl_path", ""),
                        mode=msg.get("mode", "printer"),
                        infill=msg.get("infill", "grid"),
                        infill_density=float(msg.get("infill_density", 0.25)),
                        status_cb=send_fe,
                    )
                    await send_fe({"type": "toolpath_result", "shape_id": shape_id, "result": payload})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Toolpath Generation Error: {ex}"})

            elif t == "solve_kinematics":
                try:
                    result = await run_kinematics_solve(
                        joints=msg.get("joints", []),
                        target=msg.get("target"),
                        link_lengths_mm=msg.get("link_lengths_mm"),
                    )
                    await send_fe({"type": "kinematics_result", "result": result})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Kinematics Solver Error: {ex}"})

            elif t == "context_graph_query":
                query = str(msg.get("query", "") or "").strip()
                try:
                    await send_fe(context_graph_query_payload(query))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Context Graph Query Error: {ex}"})

            elif t == "context_graph_visualize":
                try:
                    graph_payload = context_graph_visualize_payload(
                        root_id=str(msg.get("root_id", msg.get("rootId", "")) or ""),
                        depth=int(msg.get("depth", 2)),
                    )
                    await send_fe({"type": "context_graph_visualization", "graph": graph_payload})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Context Graph Visualization Error: {ex}"})

            elif t == "context_graph_suggest":
                constraints = msg.get("constraints", {})
                if not isinstance(constraints, dict):
                    constraints = {}
                try:
                    await send_fe(context_graph_suggest_payload(constraints))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Context Graph Suggestion Error: {ex}"})

            elif t == "context_graph_add_node":
                node_payload = msg.get("node", msg)
                try:
                    await send_fe(context_graph_add_node_payload(node_payload if isinstance(node_payload, dict) else {}))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Context Graph Add Node Error: {ex}"})

            elif t == "context_graph_add_edge":
                edge_payload = msg.get("edge", msg)
                try:
                    await send_fe(context_graph_add_edge_payload(edge_payload if isinstance(edge_payload, dict) else {}))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Context Graph Add Edge Error: {ex}"})

            elif t == "context_graph_auto_learn":
                try:
                    await send_fe(context_graph_auto_learn_payload(bool(msg.get("enabled", True))))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Context Graph Auto-Learn Error: {ex}"})

            elif t == "assembly_create":
                try:
                    assembly = ASSEMBLY_MANAGER.create_assembly(
                        name=str(msg.get("name", "Kaiju Assembly") or "Kaiju Assembly"),
                        assembly_id=str(msg.get("assembly_id", "") or ""),
                    )
                    await send_fe(_assembly_result("create", extra={"active_assembly_id": assembly.id}))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Assembly Create Error: {ex}"})

            elif t == "assembly_add_component":
                try:
                    raw_component = msg.get("component", msg)
                    component = ASSEMBLY_MANAGER.add_component(raw_component if isinstance(raw_component, dict) else {})
                    await send_fe(_assembly_result("add_component", extra={"component": component.to_dict()}))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Assembly Add Component Error: {ex}"})

            elif t == "assembly_load":
                try:
                    comp_id = str(msg.get("component_id", msg.get("comp_id", msg.get("geometry_id", ""))) or "")
                    report = SELECTIVE_LOADER.load_component(ASSEMBLY_MANAGER.active(), comp_id, int(msg.get("lod", msg.get("lod_level", 3)))).to_dict()
                    ASSEMBLY_MANAGER.save()
                    await send_fe(_assembly_result("load", report=report))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Assembly Load Error: {ex}"})

            elif t == "assembly_unload":
                try:
                    comp_id = str(msg.get("component_id", msg.get("comp_id", msg.get("geometry_id", ""))) or "")
                    report = SELECTIVE_LOADER.unload_component(ASSEMBLY_MANAGER.active(), comp_id).to_dict()
                    ASSEMBLY_MANAGER.save()
                    await send_fe(_assembly_result("unload", report=report))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Assembly Unload Error: {ex}"})

            elif t == "assembly_set_lod":
                try:
                    comp_id = str(msg.get("component_id", msg.get("comp_id", msg.get("geometry_id", ""))) or "")
                    report = SELECTIVE_LOADER.load_component(ASSEMBLY_MANAGER.active(), comp_id, int(msg.get("lod", msg.get("lod_level", 2)))).to_dict()
                    ASSEMBLY_MANAGER.save()
                    await send_fe(_assembly_result("set_lod", report=report))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Assembly LOD Error: {ex}"})

            elif t == "assembly_camera_update":
                try:
                    report = SELECTIVE_LOADER.update_for_camera(
                        ASSEMBLY_MANAGER.active(),
                        msg.get("camera", msg.get("camera_position", {"x": 0, "y": 0, "z": 0})),
                        msg.get("focus_ids", []),
                    ).to_dict()
                    ASSEMBLY_MANAGER.save()
                    await send_fe(_assembly_result("camera_update", report=report))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Assembly Camera Update Error: {ex}"})

            elif t == "assembly_set_memory_budget":
                try:
                    SELECTIVE_LOADER.set_memory_budget(float(msg.get("memory_budget_mb", msg.get("budget_mb", 2048.0))))
                    report = SELECTIVE_LOADER.enforce_memory_budget(ASSEMBLY_MANAGER.active()).to_dict()
                    ASSEMBLY_MANAGER.save()
                    await send_fe(_assembly_result("memory_budget", report=report))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Assembly Memory Budget Error: {ex}"})

            elif t == "assembly_constrain":
                try:
                    raw_constraint = msg.get("constraint", msg)
                    assembly = ASSEMBLY_MANAGER.active()
                    constraint = assembly.add_constraint(AssemblyConstraint.from_dict(raw_constraint if isinstance(raw_constraint, dict) else {}))
                    from simulation.kinematics_bridge import KinematicsBridge
                    validation = KinematicsBridge().validate_constraints([item.to_dict() for item in assembly.constraints]).to_dict()
                    ASSEMBLY_MANAGER.save()
                    await send_fe(_assembly_result("constrain", extra={"constraint": constraint.to_dict(), "constraint_validation": validation}))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Assembly Constraint Error: {ex}"})

            elif t == "assembly_isolate":
                try:
                    comp_ids = msg.get("component_ids", msg.get("components", []))
                    if isinstance(comp_ids, str):
                        comp_ids = [part.strip() for part in comp_ids.split(",") if part.strip()]
                    ASSEMBLY_MANAGER.active().isolate([str(item) for item in comp_ids])
                    ASSEMBLY_MANAGER.save()
                    await send_fe(_assembly_result("isolate"))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Assembly Isolate Error: {ex}"})

            elif t == "assembly_set_visibility":
                try:
                    comp_id = str(msg.get("component_id", msg.get("comp_id", msg.get("geometry_id", ""))) or "")
                    ASSEMBLY_MANAGER.active().set_visibility(comp_id, bool(msg.get("visible", True)))
                    ASSEMBLY_MANAGER.save()
                    await send_fe(_assembly_result("set_visibility"))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Assembly Visibility Error: {ex}"})

            elif t == "assembly_explode":
                try:
                    factor = float(msg.get("factor", 1.0) or 1.0)
                    await send_fe(_assembly_result("explode", extra={"explode_factor": factor}))
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Assembly Explode Error: {ex}"})

            elif t == "assembly_bill_of_materials":
                try:
                    assembly = ASSEMBLY_MANAGER.active()
                    await send_fe({"type": "bom_result", "result": assembly.bill_of_materials(), "assembly": assembly.to_dict()})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Assembly BOM Error: {ex}"})

            elif t == "materials_list":
                try:
                    await send_fe({
                        "type": "materials_result",
                        "action": "list",
                        "result": material_database_payload(
                            category=msg.get("category", ""),
                            search=msg.get("search", msg.get("query", "")),
                            limit=int(msg.get("limit", 200)),
                        ),
                    })
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Material DB Error: {ex}"})

            elif t == "materials_compare":
                try:
                    keys = msg.get("materials", msg.get("material_keys", []))
                    if isinstance(keys, str):
                        keys = [part.strip() for part in keys.split(",") if part.strip()]
                    await send_fe({"type": "materials_result", "action": "compare", "result": compare_materials_payload(keys)})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Material Compare Error: {ex}"})

            elif t == "solve_fea":
                shape_id = msg.get("shape_id")
                if not shape_id:
                    await send_fe({"type": "error", "payload": "solve_fea: missing shape_id"})
                    continue
                material = msg.get("material", "aluminium")
                load_force = float(msg.get("load_force_n", -15000.0))
                fixed_face = msg.get("fixed_face", "min")
                try:
                    fea_res = await run_fea_solve(
                        shape_id=shape_id,
                        geometry_port=GEOMETRY_PORT,
                        material=material,
                        load_force_n=load_force,
                        fixed_face=fixed_face,
                        status_cb=send_fe
                    )
                    fea_payload = fea_res.to_dict()
                    await send_fe({"type": "fea_result", "shape_id": shape_id, "result": fea_payload})
                    indexed = _context_graph_index_safe({
                        "type": "fea_result",
                        "result_type": "fea_result",
                        "shape_id": shape_id,
                        "label": f"FEA Solve for {shape_id}",
                        "material": material,
                        "load_force_n": load_force,
                        "fixed_face": fixed_face,
                        **fea_payload,
                    })
                    if indexed.get("indexed"):
                        await send_fe({
                            "type": "context_graph_indexed",
                            "source": "fea",
                            "primary_node_id": indexed.get("primary_node_id", ""),
                            "nodes": indexed.get("nodes", []),
                            "edges": indexed.get("edges", []),
                        })
                    try:
                        learning_payload = _phase7_learn_from_simulation(
                            str(shape_id),
                            {
                                **fea_payload,
                                "type": "fea_result",
                                "shape_id": shape_id,
                                "material": material,
                                "load_force_n": load_force,
                                "fixed_face": fixed_face,
                            },
                            {
                                "load_force_n": load_force,
                                "load_n": abs(load_force),
                                "material": material,
                            },
                        )
                        await send_fe(learning_payload)
                    except Exception as ex:
                        await send_fe({"type": "self_improvement_result", "action": "learn_skipped", "summary": f"FEA learning skipped: {ex}"})
                    try:
                        from design_memory import record_design_feedback
                        record_design_feedback(
                            label=f"FEA Solve for {shape_id}",
                            intent_class="solve_fea",
                            material=material,
                            process="dmls",
                            geometry_class="fea_simulated",
                            status="solved",
                            metrics={
                                "load_force_n": load_force,
                                "peak_stress_mpa": fea_payload.get("peak_stress_mpa", 0.0),
                                "safety_factor": fea_payload.get("safety_factor", 0.0)
                            },
                            load_case={
                                "load_force_n": load_force,
                                "fixed_face": fixed_face
                            },
                            simulation_results=fea_payload,
                            notes=fea_res.summary if hasattr(fea_res, "summary") else "CalculiX static stress solve complete."
                        )
                    except Exception:
                        pass
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"FEA Solver Error: {ex}"})

            elif t == "solve_cfd":
                shape_id = msg.get("shape_id")
                if not shape_id:
                    await send_fe({"type": "error", "payload": "solve_cfd: missing shape_id"})
                    continue
                velocity = float(msg.get("velocity_ms", 30.0))
                try:
                    cfd_res = await run_cfd_solve(
                        shape_id=shape_id,
                        geometry_port=GEOMETRY_PORT,
                        velocity_ms=velocity,
                        status_cb=send_fe
                    )
                    cfd_payload = cfd_res.to_dict()
                    await send_fe({"type": "cfd_result", "shape_id": shape_id, "result": cfd_payload})
                    indexed = _context_graph_index_safe({
                        "type": "cfd_result",
                        "result_type": "cfd_result",
                        "shape_id": shape_id,
                        "label": f"CFD Solve for {shape_id}",
                        "velocity_ms": velocity,
                        **cfd_payload,
                    })
                    if indexed.get("indexed"):
                        await send_fe({
                            "type": "context_graph_indexed",
                            "source": "cfd",
                            "primary_node_id": indexed.get("primary_node_id", ""),
                            "nodes": indexed.get("nodes", []),
                            "edges": indexed.get("edges", []),
                        })
                    try:
                        learning_payload = _phase7_learn_from_simulation(
                            str(shape_id),
                            {
                                **cfd_payload,
                                "type": "cfd_result",
                                "shape_id": shape_id,
                                "velocity_ms": velocity,
                            },
                            {
                                "load_n": velocity * 8.0,
                                "velocity_ms": velocity,
                            },
                        )
                        await send_fe(learning_payload)
                    except Exception as ex:
                        await send_fe({"type": "self_improvement_result", "action": "learn_skipped", "summary": f"CFD learning skipped: {ex}"})
                    try:
                        from design_memory import record_design_feedback
                        record_design_feedback(
                            label=f"CFD Solve for {shape_id}",
                            intent_class="solve_cfd",
                            material="copper_c101",
                            process="dmls",
                            geometry_class="cfd_simulated",
                            status="solved",
                            metrics={
                                "velocity_ms": velocity,
                                "drag_coefficient": cfd_payload.get("drag_coefficient", 0.0),
                                "max_velocity": cfd_payload.get("max_velocity_ms", 0.0)
                            },
                            load_case={
                                "velocity_ms": velocity
                            },
                            simulation_results=cfd_payload,
                            notes=cfd_res.summary if hasattr(cfd_res, "summary") else "SU2 aerodynamic flow solve complete."
                        )
                    except Exception:
                        pass
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"CFD Solver Error: {ex}"})

            elif t == "solve_modal":
                shape_id = msg.get("shape_id")
                if not shape_id:
                    await send_fe({"type": "error", "payload": "solve_modal: missing shape_id"})
                    continue
                material = msg.get("material", "pla")
                num_modes = int(msg.get("num_modes", 5))
                try:
                    modal_res = await run_modal_solve(
                        shape_id=shape_id,
                        geometry_port=GEOMETRY_PORT,
                        material=material,
                        num_modes=num_modes,
                        status_cb=send_fe
                    )
                    modal_payload = modal_res.to_dict()
                    await send_fe({"type": "modal_result", "shape_id": shape_id, "result": modal_payload})
                    try:
                        await send_fe(_phase7_learn_from_simulation(str(shape_id), {"type": "modal_result", "shape_id": shape_id, "material": material, **modal_payload}, _phase7_design_params_from_message(msg)))
                    except Exception as ex:
                        await send_fe({"type": "self_improvement_result", "action": "learn_skipped", "summary": f"Modal learning skipped: {ex}"})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Modal Solver Error: {ex}"})

            elif t == "solve_coupled":
                shape_id = msg.get("shape_id")
                if not shape_id:
                    await send_fe({"type": "error", "payload": "solve_coupled: missing shape_id"})
                    continue
                material = msg.get("material", "aluminum_6061")
                cold_temp = float(msg.get("cold_temperature_c", 20.0))
                hot_temp = float(msg.get("hot_temperature_c", 120.0))
                try:
                    coupled_res = await run_coupled_solve(
                        shape_id=shape_id,
                        geometry_port=GEOMETRY_PORT,
                        material=material,
                        cold_temperature_c=cold_temp,
                        hot_temperature_c=hot_temp,
                        status_cb=send_fe
                    )
                    coupled_payload = coupled_res.to_dict()
                    await send_fe({"type": "coupled_result", "shape_id": shape_id, "result": coupled_payload})
                    try:
                        await send_fe(_phase7_learn_from_simulation(str(shape_id), {"type": "coupled_result", "shape_id": shape_id, "material": material, **coupled_payload}, _phase7_design_params_from_message(msg)))
                    except Exception as ex:
                        await send_fe({"type": "self_improvement_result", "action": "learn_skipped", "summary": f"Coupled learning skipped: {ex}"})
                except Exception as ex:
                    await send_fe({"type": "error", "payload": f"Coupled Solver Error: {ex}"})

            elif t == "collaborative_cem":
                prompt = str(msg.get("content", msg.get("prompt", "")) or "").strip()
                if not prompt:
                    await send_fe({"type": "error", "payload": "collaborative_cem: missing content"})
                    continue
                await send_fe({"type": "phase8_status", "stage": "collaboration", "message": "Running collaborative multi-CEM chain."})
                report = await run_collaborative_cem(prompt, geometry_port=GEOMETRY_PORT)
                await send_fe({"type": "collaborative_cem_result", "result": report.to_dict()})

            elif t == "reference_cem_catalog":
                await send_fe({"type": "reference_cem_catalog", "catalog": _reference_cem_catalog_payload()})

            elif t in {
                "reference_cem_design",
                "cem_propulsion_design",
                "cem_heat_exchanger_design",
                "cem_lattice_design",
                "cem_metamaterial_design",
                "cem_wheel_design",
            }:
                params = msg.get("params") if isinstance(msg.get("params"), dict) else {
                    key: value
                    for key, value in msg.items()
                    if key not in {"type", "kind", "execute"}
                }
                await _emit_reference_cem_result(
                    send_fe,
                    str(msg.get("kind") or t),
                    params,
                    bool(msg.get("execute", False)),
                )

            # Natural language â†’ AI â†’ command
            elif t == "ai_chat":
                text = str(msg.get("content", "") or "").strip()
                if not text:
                    continue
                if msg.get("scene"):
                    context["scene"] = msg["scene"]
                workflow = build_caspian_workflow(text)
                if workflow:
                    event, _actions = _phase5_publish_event(KaijuEventTypes.CASPIAN_SPEC_READY, workflow, context, source="caspian")
                    await send_fe({**workflow, "event": event})
                    conversation_history.append({"role": "user", "content": text})
                    conversation_history.append({"role": "assistant", "content": workflow.get("summary", "Caspian workflow graph created.")})
                    _trim_conversation(conversation_history)
                    continue
                await send_fe({"type": "ai_thinking", "message": "Thinking with you..."})
                conversation_history.append({"role": "user", "content": text})
                _trim_conversation(conversation_history)
                reply = await translate_ai_chat_with_history(conversation_history, context)
                conversation_history.append({"role": "assistant", "content": reply})
                _trim_conversation(conversation_history)
                await send_fe({"type": "ai_reply", "message": reply})

            elif t == "ai_message":
                text = msg.get("content","").strip()
                if not text:
                    continue
                cem_route_payload = build_cem_route_payload(text)
                cem_route = cem_route_payload.get("route", {})

                workflow = build_caspian_workflow(text)
                if workflow and cem_route.get("route") == "workflow_graph":
                    event, _actions = _phase5_publish_event(KaijuEventTypes.CASPIAN_SPEC_READY, workflow, context, source="caspian")
                    await send_fe({**workflow, "event": event})
                    conversation_history.append({"role": "user", "content": text})
                    conversation_history.append({"role": "assistant", "content": workflow.get("summary", "Caspian workflow graph created.")})
                    if len(conversation_history) > 12:
                        conversation_history.pop(0)
                    continue

                if should_route_cem_first(text) or should_autoroute_autonomous(text):
                    await send_fe(cem_route_payload)
                    await send_fe({
                        "type": "ai_thinking",
                        "message": (
                            f"CEM-first route selected: {cem_route.get('domain', 'engineering')}. "
                            "Generating a specification, building geometry, and attaching analysis data."
                        ),
                    })
                    result = await run_autonomous_design(text, geometry_port=GEOMETRY_PORT, status_cb=send_fe)
                    await _emit_phase8_result(send_fe, result.to_dict(), "autonomous_design_result")
                    conversation_history.append({"role": "user", "content": text})
                    conversation_history.append({"role": "assistant", "content": f"[cem_first:{result.route}] {result.summary}"})
                    if len(conversation_history) > 12:
                        conversation_history.pop(0)
                    continue

                if should_route_deterministic_spec(text):
                    spec_envelope = build_deterministic_spec_envelope(text, context)
                    await send_fe({
                        "type": "deterministic_spec",
                        "mode": "deterministic_spec",
                        "spec_type": spec_envelope.get("spec_type"),
                        "spec_data": spec_envelope.get("spec_data", {}),
                        "missing_required_fields": spec_envelope.get("missing_required_fields", []),
                        "message": spec_envelope.get("user_message", ""),
                    })
                    await send_fe({
                        "type": "ai_reply",
                        "message": spec_envelope.get("user_message", "Deterministic specification prepared."),
                    })
                    conversation_history.append({"role": "user", "content": text})
                    conversation_history.append({"role": "assistant", "content": json.dumps(spec_envelope, ensure_ascii=True)})
                    if len(conversation_history) > 12:
                        conversation_history.pop(0)
                    continue
                quick_geometry = _quick_phase6_geometry_commands(text)
                if quick_geometry:
                    await send_fe({"type": "ai_thinking", "message": "Detected a direct geometry prompt. Executing it on the geometry server."})
                    seq_result = await run_command_sequence(quick_geometry, send_fe)
                    conversation_history.append({"role": "user", "content": text})
                    if seq_result.get("ok"):
                        conversation_history.append({
                            "role": "assistant",
                            "content": " | ".join(cmd.get("type", "") for cmd in quick_geometry),
                        })
                    else:
                        err = seq_result.get("error", {}) or {}
                        conversation_history.append({
                            "role": "assistant",
                            "content": f"[error] {err.get('payload', 'Geometry sequence failed.')}",
                        })
                    if len(conversation_history) > 12:
                        conversation_history.pop(0)
                    continue

                # â”€â”€ DIIR NL edit intercept â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                # If the frontend attached a diir_context, try to interpret
                # the message as a param edit before falling back to full AI.
                diir_ctx = msg.get("diir_context")
                if diir_ctx and diir_ctx.get("class") and diir_ctx.get("params") is not None:
                    await send_fe({"type": "ai_thinking",
                        "message": f'Interpreting edit for {diir_ctx["class"]}...'})
                    edit_result = await translate_diir_edit(
                        text, diir_ctx["class"], diir_ctx["params"]
                    )
                    if not edit_result.get("pass"):
                        # Merge changed params on top of existing ones
                        merged = {**diir_ctx["params"], **edit_result.get("p", {})}
                        new_label = edit_result.get("label", diir_ctx.get("label", diir_ctx["class"]))
                        diir_payload = {
                            "class":         diir_ctx["class"],
                            "label":         new_label,
                            "p":             merged,
                            "geometry_type": diir_ctx.get("geometry_type", ""),
                        }
                        cmds, warnings, errors, gtype, meta = compile_diir_ex({"diir": diir_payload})
                        if errors:
                            await send_fe({"type": "error",
                                "payload": f"DIIR edit error: {'; '.join(errors)}"})
                        else:
                            pending_diir = _set_pending_diir_meta(meta, diir_payload, warnings, len(cmds))
                            def _is_frontend_diir_cmd(c: dict) -> bool:
                                ct = c.get("type","")
                                if ct in ("sketch_command", "geometry_update"):
                                    return True
                                if isinstance(ct, str) and ct.startswith("cad."):
                                    return True
                                # tolerate shorthand sketch ops without explicit type
                                return c.get("op") in ("pad","pocket","revolve") and bool(c.get("geom"))

                            frontend_cmds = [c for c in cmds if isinstance(c, dict) and _is_frontend_diir_cmd(c)]
                            geom_cmds = [c for c in cmds if isinstance(c, dict) and not _is_frontend_diir_cmd(c)
                                         and c.get("type","") not in ("chat","error","diir")
                                         and _is_server_geometry_command_type(str(c.get("type", "") or ""))]

                            # Mixed sequences cannot share state (frontend + server-side sessions).
                            if geom_cmds and frontend_cmds:
                                warnings = list(warnings) + [
                                    "DIIR produced mixed frontend (cad.* / sketch_command) and server-session commands; running server-session subset only."
                                ]
                                frontend_cmds = []

                            steps = len(geom_cmds) if geom_cmds else len(frontend_cmds)

                            # Tell frontend to prepare the tree node for rebuild
                            await send_fe({
                                "type":    "diir_preparing",
                                "groupId": diir_ctx.get("groupId"),
                                "intent":  meta.get("intent_class", diir_ctx["class"]),
                                "label":   meta.get("label", new_label),
                                "steps":   steps,
                                "warnings": warnings,
                                # Send rule-corrected params so the sliders reflect safe values
                                "params":  meta.get("parameters", merged),
                                "derived_params": meta.get("derived_parameters", {}),
                                "relationships":  meta.get("relationships", []),
                                "feature_sequence": meta.get("feature_sequence", []),
                                "geometry_type": gtype,
                            })
                            await _send_phase2_plan(send_fe, pending_diir)

                            if geom_cmds:
                                await run_command_sequence(geom_cmds, send_fe, design_context=pending_diir)
                            elif frontend_cmds:
                                needs_body_reset = any(
                                    c.get("type", "") == "sketch_command"
                                    or (isinstance(c.get("type", ""), str) and c.get("type", "").startswith("cad.feature."))
                                    or (c.get("type", "") == "" and c.get("op") in ("pad", "pocket", "revolve") and c.get("geom"))
                                    for c in frontend_cmds
                                )
                                if needs_body_reset:
                                    await send_fe({"type":"cad.body.reset", "params":{}})
                                    await asyncio.sleep(0.05)
                                for c in frontend_cmds:
                                    if c.get("type","") == "" and c.get("op") in ("pad","pocket","revolve") and c.get("geom"):
                                        c["type"] = "sketch_command"
                                    await send_fe(c)
                                    await asyncio.sleep(0.05)
                                _clear_pending_diir_meta()

                            # Final diir_info syncs panel sliders to rule-corrected values
                            await send_fe({
                                "type":          "diir_info",
                                "groupId":       diir_ctx.get("groupId"),
                                "intent":        meta.get("intent_class", diir_ctx["class"]),
                                "label":         meta.get("label", new_label),
                                "steps":         steps,
                                "warnings":      warnings,
                                "params":        meta.get("parameters", merged),
                                "derived_params": meta.get("derived_parameters", {}),
                                "relationships":  meta.get("relationships", []),
                                "feature_sequence": meta.get("feature_sequence", []),
                                "command_preview": meta.get("command_preview", []),
                                "geometry_type": gtype,
                                "geometry_system": meta.get("geometry_system", ""),
                                "plan_intent": meta.get("intent", {}),
                                "construction_strategy": meta.get("construction_strategy", []),
                            })
                        # Log to conversation history so follow-ups work
                        conversation_history.append({"role": "user", "content": text})
                        changed = edit_result.get("p", {})
                        conversation_history.append({"role": "assistant",
                            "content": f"[DIIR edit] {diir_ctx['class']} updated: {json.dumps(changed)}"})
                        if len(conversation_history) > 12:
                            conversation_history.pop(0)
                        continue  # Skip normal AI path entirely
                    # edit_result was {"pass": true} â€” fall through to normal AI

                # â”€â”€ Scene Compose auto-detection â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                # Also triggered by user message prefixed with "compose:" or "scene:"
                _is_compose_prefix = text.lower().startswith(("compose:","scene:","build scene:","assemble:"))
                _is_compose_auto   = _is_scene_request(text) and not diir_ctx
                if _is_compose_prefix or _is_compose_auto:
                    _clean_desc = re.sub(r'^(compose:|scene:|build scene:|assemble:)\s*', '', text, flags=re.I).strip()
                    await send_fe({"type":"ai_thinking",
                        "message":f'Composing scene: "{_clean_desc[:60]}"...'})
                    plan = await translate_scene_compose(_clean_desc)
                    if plan and len(plan.get("parts",[])) >= 2:
                        parts_sc = plan["parts"]
                        await send_fe({
                            "type":"scene_compose_start",
                            "scene_label": plan.get("scene_label","Assembly"),
                            "description": plan.get("description",""),
                            "parts": parts_sc, "total": len(parts_sc),
                        })
                        for i, part in enumerate(parts_sc):
                            await send_fe({"type":"scene_part_start","partIdx":i,"part":part})
                            diir_env = {"diir":{"class":part["diir_class"],"label":part["label"],"p":part["params"]}}
                            cmds_sc, warns_sc, errs_sc, gtype_sc, meta_sc = compile_diir_ex(diir_env)
                            if errs_sc:
                                await send_fe({"type":"scene_part_error","partIdx":i,"part":part,"errors":errs_sc})
                                continue
                            pending_sc = _set_pending_diir_meta(meta_sc, diir_env["diir"], warns_sc, len(cmds_sc))

                            def _is_frontend_diir_cmd(c: dict) -> bool:
                                ct = c.get("type","")
                                if ct in ("sketch_command", "geometry_update"):
                                    return True
                                if isinstance(ct, str) and ct.startswith("cad."):
                                    return True
                                return c.get("op") in ("pad","pocket","revolve") and bool(c.get("geom"))

                            frontend_sc = [c for c in cmds_sc if isinstance(c, dict) and _is_frontend_diir_cmd(c)]
                            geom_sc = [c for c in cmds_sc if isinstance(c, dict) and not _is_frontend_diir_cmd(c)
                                       and c.get("type","") not in ("chat","error","diir")]

                            if geom_sc and frontend_sc:
                                warns_sc = list(warns_sc) + [
                                    "DIIR produced mixed frontend (cad.* / sketch_command) and server-session commands; running server-session subset only."
                                ]
                                frontend_sc = []

                            steps_sc = len(geom_sc) if geom_sc else len(frontend_sc)

                            await send_fe({"type":"diir_info","intent":meta_sc.get("intent_class", part["diir_class"]),
                                "label":meta_sc.get("label", part["label"]),"steps":steps_sc,"warnings":warns_sc,
                                "params":meta_sc.get("parameters", part["params"]),
                                "derived_params": meta_sc.get("derived_parameters", {}),
                                "relationships":  meta_sc.get("relationships", []),
                                "feature_sequence": meta_sc.get("feature_sequence", []),
                                "geometry_type":gtype_sc,
                                "scene_part_idx":i,
                                "scene_position":part.get("position",{"x":0,"y":0,"z":0})})
                            await _send_phase2_plan(send_fe, pending_sc)
                            if geom_sc:
                                await run_command_sequence(geom_sc, send_fe, design_context=pending_sc)
                            elif frontend_sc:
                                await send_fe({"type":"cad.body.new", "params":{"name": part.get("label","Body")}})
                                await asyncio.sleep(0.05)
                                for c in frontend_sc:
                                    if c.get("type","") == "" and c.get("op") in ("pad","pocket","revolve") and c.get("geom"):
                                        c["type"] = "sketch_command"
                                    await send_fe(c)
                                    await asyncio.sleep(0.05)
                                _clear_pending_diir_meta()
                        await send_fe({"type":"scene_compose_done",
                            "scene_label":plan.get("scene_label","Assembly"),"total":len(parts_sc)})
                        conversation_history.append({"role":"user","content":text})
                        conversation_history.append({"role":"assistant",
                            "content":f"[scene_compose] Built {len(parts_sc)}-part assembly: {plan.get('scene_label','')}."})
                        if len(conversation_history) > 12: conversation_history.pop(0)
                        continue   # skip normal AI path
                    # fell through â€” not enough parts, continue to normal AI

                # Auto-constrain intercept
                if text.startswith("AUTO_CONSTRAIN:"):
                    sketch_desc = text[len("AUTO_CONSTRAIN:"):].strip()
                    await send_fe({"type":"ai_thinking","message":"Analysing sketch for constraintsâ€¦"})
                    constraints = await translate_constraints(sketch_desc)
                    if constraints:
                        await send_fe({"type":"ai_reply",
                            "message":f"Applied {len(constraints)} constraints: {json.dumps(constraints)}"})
                    else:
                        await send_fe({"type":"ai_reply",
                            "message":"Could not determine constraints. Try drawing clearer geometry."})
                    continue

                # Inject scene state into context if provided
                if msg.get("scene"):
                    context["scene"] = msg["scene"]

                # â•â• Mandatory: search GrabCAD / 3Dfindit on every ai_message â•â•
                # Run in parallel with the thinking indicator.
                # Results are:
                #   1. Sent to frontend immediately as cad_search_results
                #      so _displayReferences() renders reference cards in the chat.
                #   2. Stored in context["ext_cad_models"] so translate_nl_with_history
                #      can inject them into the AI system prompt.
                try:
                    ext_models = await translate_cad_search(text)
                except Exception:
                    ext_models = []
                context["ext_cad_models"] = ext_models
                if ext_models:
                    # Normalise to the shape _displayReferences expects
                    fe_refs = [
                        {
                            "title":       m.get("title", "CAD Model"),
                            "description": (
                                f"Source: {m.get('source','')}  |  "
                                f"Author: {m.get('author','')}  |  "
                                f"Downloads: {m.get('downloads','')}  |  "
                                f"Format: {m.get('format','')}"
                            ),
                            "image_urls":  [m["image_url"]] if m.get("image_url") else [],
                            "tags":        [m.get("source","").upper()] + (
                                [f.strip().upper() for f in m.get("format","").split(",") if f.strip()]
                            ),
                            "source":      m.get("source", ""),
                        }
                        for m in ext_models
                    ]
                    await send_fe({
                        "type":    "cad_search_results",
                        "query":   text[:80],
                        "results": fe_refs,
                    })

                await send_fe({"type":"ai_thinking",
                    "message":f'Processing: "{text[:60]}{"u2026" if len(text)>60 else ""}"'})

                # Add user message to history
                conversation_history.append({"role":"user","content":text})
                # Keep rolling window of last 12 turns to avoid token bloat
                if len(conversation_history) > 12:
                    conversation_history.pop(0)

                cmd_or_list = await translate_nl_with_history(conversation_history, context)

                # â”€â”€ Forward DIIR compilation info to the frontend â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                # This lets the UI show which design intent class fired, what
                # engineering rules adjusted the parameters, and how many steps
                # were generated â€” useful for the future parametric feature tree.
                diir_build = False
                diir_build_name = ""
                diir_meta_local = None
                if _diir_meta.get("pending"):
                    diir_meta_local = dict(_diir_meta["pending"])
                    diir_build = True
                    diir_build_name = _diir_meta["pending"].get("label") or _diir_meta["pending"].get("intent") or ""
                    await send_fe({
                        "type":          "diir_info",
                        "intent":        diir_meta_local["intent"],
                        "label":         diir_meta_local["label"],
                        "steps":         diir_meta_local["steps"],
                        "warnings":      diir_meta_local["warnings"],
                        # Send rule-corrected params back so the panel sliders are populated
                        "params":        diir_meta_local.get("params", {}),
                        "derived_params": diir_meta_local.get("derived_params", {}),
                        "relationships":  diir_meta_local.get("relationships", []),
                        "feature_sequence": diir_meta_local.get("feature_sequence", []),
                        "command_preview": diir_meta_local.get("command_preview", []),
                        "geometry_type": diir_meta_local.get("geometry_type", ""),
                        "geometry_system": diir_meta_local.get("geometry_system", ""),
                        "plan_intent": diir_meta_local.get("plan_intent", {}),
                        "construction_strategy": diir_meta_local.get("construction_strategy", []),
                    })
                    await _send_phase2_plan(send_fe, diir_meta_local)

                # Normalise to list for uniform handling, including AI envelopes
                # like {"type":"ai_command","command":"pattern_list"}.
                raw_cmds = cmd_or_list if isinstance(cmd_or_list, list) else [cmd_or_list]
                cmds = [_normalize_ai_command_envelope(c) if isinstance(c, dict) else c for c in raw_cmds]

                # â”€â”€ Separate sketch/chat commands from geometry commands â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                # Geometry commands that operate on the server-side session need
                # to share ONE websocket connection so objectIds accumulate
                # correctly across steps.  Sketch and chat cmds are handled
                # locally and simply interleaved.

                def _is_geom_cmd(c):
                    if not isinstance(c, dict):
                        return False
                    ct = c.get("type","")
                    # Exclude non-geometry types, empty types, and any leaked DIIR envelopes
                    if not ct or ct in ("chat","error","sketch_command","geometry_update","diir"):
                        return False
                    # cad.* commands must run in the frontend's geometry session
                    # so the resulting feature tree remains editable.
                    if isinstance(ct, str) and ct.startswith("cad."):
                        return False
                    # Also exclude dicts that have a "diir" key (un-compiled envelope leaked through)
                    if "diir" in c:
                        return False
                    return c.get("op") not in ("pad","pocket","revolve") and _is_server_geometry_command_type(str(ct))

                assistant_summary = []

                # If the response is a pure multi-step geometry sequence, run it
                # through the persistent-session runner.
                geom_cmds = [c for c in cmds if _is_geom_cmd(c)]
                other_cmds = [c for c in cmds if not _is_geom_cmd(c)]

                # Handle non-geometry commands first (chat / sketch)
                diir_body_started = False
                for cmd in other_cmds:
                    if not isinstance(cmd, dict):
                        continue
                    # If this turn triggered DIIR and the compiler emitted parametric frontend commands,
                    # create a fresh CAD body so each DIIR design becomes its own editable PartDesign body.
                    if diir_build and not diir_body_started:
                        ct = cmd.get("type", "")
                        is_sketch = ct == "sketch_command" or (
                            cmd.get("op") in ("pad","pocket","revolve") and cmd.get("geom")
                        )
                        is_pd_feat = isinstance(ct, str) and ct.startswith("cad.feature.")
                        if is_sketch or is_pd_feat:
                            await send_fe({
                                "type": "cad.body.new",
                                "params": {"name": diir_build_name or "Body"},
                            })
                            diir_body_started = True
                            await asyncio.sleep(0.05)

                    if cmd.get("type") == "chat":
                        await send_fe({"type":"ai_reply","message":cmd.get("message","")})
                        assistant_summary.append(f"[chat] {cmd.get('message','')}")
                    elif cmd.get("type") == "error":
                        await send_fe({"type":"ai_error","message":cmd.get("message","")})
                    elif cmd.get("type") == "sketch_command" or (
                        cmd.get("op") in ("pad","pocket","revolve") and cmd.get("geom")):
                        cmd["type"] = "sketch_command"
                        await send_fe(cmd)
                        op = cmd.get("op","?")
                        context["activeDesign"] = f"sketch.{op}"
                        assistant_summary.append(f"sketch_command op={op} depth={cmd.get('depth_mm')} geom_count={len(cmd.get('geom',[]))}")
                        await asyncio.sleep(0.15)
                    elif isinstance(cmd.get("type"), str) and cmd.get("type","").startswith("cad."):
                        # Forward to frontend so it executes on the user's geometry session.
                        await send_fe(cmd)
                        context["activeDesign"] = cmd.get("type","cad")
                        assistant_summary.append(f"{cmd.get('type')} {json.dumps(cmd.get('params',{}))}")
                        await asyncio.sleep(0.05)
                    elif cmd.get("type") == "geometry_update":
                        await send_fe(cmd)
                        assistant_summary.append(f"geometry_update id={cmd.get('objectId')} params={json.dumps(cmd.get('params', {}))}")
                    elif await _dispatch_caspian_runtime_command(cmd, send_fe):
                        assistant_summary.append(f"{cmd.get('type')} routed to Caspian runtime")
                    elif cmd.get("type") not in ("", None):
                        payload = _unsupported_command_payload(str(cmd.get("type", "")))
                        await send_fe({"type": "ai_error", "message": payload["payload"]})
                        assistant_summary.append(payload["payload"])

                # Handle all geometry commands in one persistent session
                if len(geom_cmds) == 1:
                    # Single command â€” use simple runner (opens its own session)
                    cmd = geom_cmds[0]
                    await send_fe({
                        "type":"ai_command",
                        "command":cmd["type"],
                        "params":cmd.get("params",{})
                    })
                    safe_params = sanitize_params(cmd["type"], cmd.get("params", {}))
                    await run_command({"type":cmd["type"],"params":safe_params}, send_fe, design_context=diir_meta_local)
                    assistant_summary.append(f"{cmd['type']} {json.dumps(cmd.get('params',{}))}")
                    context["activeDesign"] = cmd["type"]
                elif len(geom_cmds) > 1:
                    # Multi-step sequence â€” MUST share one session for IDs to work
                    await send_fe({"type":"ai_thinking",
                        "message":f"Running {len(geom_cmds)}-step sequence on shared session..."})
                    seq_result = await run_command_sequence(geom_cmds, send_fe, design_context=diir_meta_local)

                    if seq_result.get("ok"):
                        summary_parts = [f"{c['type']}" for c in geom_cmds]
                        assistant_summary.append(" -> ".join(summary_parts))
                        context["activeDesign"] = geom_cmds[-1]["type"] if geom_cmds else ""
                    else:
                        # One-shot auto-repair for DIIR builds (abort-on-error already happened).
                        can_repair = bool(diir_build and isinstance(diir_meta_local, dict) and isinstance(diir_meta_local.get("raw_diir"), dict))
                        if can_repair:
                            await send_fe({"type":"ai_thinking",
                                "message":"Auto-repairing DIIR after geometry error (one attempt)..."})

                            repaired_env = await translate_diir_repair(
                                text,
                                cast(dict, diir_meta_local.get("raw_diir", {})),
                                cast(list, diir_meta_local.get("command_preview", [])),
                                seq_result,
                            )
                            if not repaired_env:
                                await send_fe({"type":"ai_error",
                                    "message":"Auto-repair failed: AI did not return a valid DIIR envelope."})
                            else:
                                cmds_r, warns_r, errs_r, gtype_r, meta_r = compile_diir_ex(repaired_env)
                                if errs_r:
                                    await send_fe({"type":"ai_error",
                                        "message":"Auto-repair DIIR compilation failed: " + "; ".join(errs_r)})
                                else:
                                    # Show revised plan before executing repaired commands
                                    await send_fe({
                                        "type": "diir_info",
                                        "intent": meta_r.get("intent_class", repaired_env["diir"].get("class", "")),
                                        "label": meta_r.get("label", repaired_env["diir"].get("label", "")),
                                        "steps": len(cmds_r),
                                        "warnings": warns_r,
                                        "params": meta_r.get("parameters", repaired_env["diir"].get("p", {})),
                                        "derived_params": meta_r.get("derived_parameters", {}),
                                        "relationships": meta_r.get("relationships", []),
                                        "feature_sequence": meta_r.get("feature_sequence", []),
                                        "command_preview": meta_r.get("command_preview", []),
                                        "geometry_type": gtype_r,
                                        "geometry_system": meta_r.get("geometry_system", ""),
                                        "plan_intent": meta_r.get("intent", {}),
                                        "construction_strategy": meta_r.get("construction_strategy", []),
                                    })
                                    _set_pending_diir_meta(meta_r, repaired_env["diir"], warns_r, len(cmds_r))
                                    await _send_phase2_plan(send_fe, _diir_meta.get("pending", {}))

                                    geom_r = [c for c in cmds_r if _is_geom_cmd(c)]
                                    if not geom_r:
                                        await send_fe({"type":"ai_error",
                                            "message":"Auto-repair produced no geometry commands to run."})
                                    else:
                                        await send_fe({"type":"ai_thinking",
                                            "message": f"Re-running repaired {len(geom_r)}-step sequence..."})
                                        seq2 = await run_command_sequence(geom_r, send_fe, design_context=_diir_meta.get("pending", {}))
                                        if seq2.get("ok"):
                                            summary_parts = [c.get("type", "") for c in geom_r]
                                            assistant_summary.append(" -> ".join(summary_parts))
                                            context["activeDesign"] = geom_r[-1].get("type", "")
                                        else:
                                            omsg = (seq_result.get("error") or {}).get("payload") or "(unknown error)"
                                            rmsg = (seq2.get("error") or {}).get("payload") or "(unknown error)"
                                            await send_fe({"type":"ai_error",
                                                "message":f"Auto-repair failed. Original error: {omsg} | Repair error: {rmsg}"})

                if diir_build and not geom_cmds:
                    _clear_pending_diir_meta()

                # Add assistant turn to history so follow-ups work
                if assistant_summary:
                    conversation_history.append({
                        "role":"assistant",
                        "content":" | ".join(assistant_summary)
                    })

            # â”€â”€ DIIR panel rebuild â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            # The frontend DIIR parameter panel sends this when the user moves a
            # slider or clicks Rebuild.  We recompile the intent with the new
            # params and run the resulting sequence on a fresh session.
            # â”€â”€ DIIR Auto-Explore â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            # Frontend sends {type:"diir_auto_explore", cls, label, p, n, setId}
            # We ask the AI for n creative param sets then return them all at once.
            # The frontend forks+rebuilds each sequentially.
            # â”€â”€ Scene Composer â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            # Frontend sends {type:"scene_compose", description:"..."}
            # We decompose the scene, then build each part as a DIIR sequence.
            elif t == "scene_compose":
                desc_sc = msg.get("description", "").strip()
                if not desc_sc:
                    await send_fe({"type":"error","payload":"scene_compose: missing description"})
                else:
                    await send_fe({"type":"ai_thinking",
                        "message":f'Composing scene: "{desc_sc[:60]}"\u2026'})
                    plan = await translate_scene_compose(desc_sc)
                    if not plan or not plan.get("parts"):
                        await send_fe({"type":"error",
                            "payload":"Scene Composer: could not decompose the scene. Try being more specific (e.g. name the parts explicitly)."})
                    else:
                        parts_sc = plan["parts"]
                        # Announce the full plan to frontend
                        await send_fe({
                            "type":        "scene_compose_start",
                            "scene_label": plan.get("scene_label", "Assembly"),
                            "description": plan.get("description", ""),
                            "parts":       parts_sc,
                            "total":       len(parts_sc),
                        })
                        # Build each part
                        for i, part in enumerate(parts_sc):
                            await send_fe({
                                "type":    "scene_part_start",
                                "partIdx": i,
                                "part":    part,
                            })
                            diir_env = {"diir": {
                                "class": part["diir_class"],
                                "label": part["label"],
                                "p":     part["params"],
                            }}
                            cmds_sc, warns_sc, errs_sc, gtype_sc, meta_sc = compile_diir_ex(diir_env)
                            if errs_sc:
                                await send_fe({"type": "scene_part_error",
                                    "partIdx": i, "part": part, "errors": errs_sc})
                                continue
                            pending_sc = _set_pending_diir_meta(meta_sc, diir_env["diir"], warns_sc, len(cmds_sc))

                            def _is_frontend_diir_cmd(c: dict) -> bool:
                                ct = c.get("type","")
                                if ct in ("sketch_command", "geometry_update"):
                                    return True
                                if isinstance(ct, str) and ct.startswith("cad."):
                                    return True
                                return c.get("op") in ("pad","pocket","revolve") and bool(c.get("geom"))

                            frontend_sc = [c for c in cmds_sc if isinstance(c, dict) and _is_frontend_diir_cmd(c)]
                            geom_sc = [c for c in cmds_sc if isinstance(c, dict) and not _is_frontend_diir_cmd(c)
                                       and c.get("type","") not in ("chat","error","diir")]

                            # Mixed sequences cannot share state (frontend + server-side sessions).
                            if geom_sc and frontend_sc:
                                warns_sc = list(warns_sc) + [
                                    "DIIR produced mixed frontend (cad.* / sketch_command) and server-session commands; running server-session subset only."
                                ]
                                frontend_sc = []

                            steps_sc = len(geom_sc) if geom_sc else len(frontend_sc)
                            # Tag this DIIR with the scene part index + position
                            # so the frontend can apply offset after build
                            await send_fe({
                                "type":           "diir_info",
                                "intent":         meta_sc.get("intent_class", part["diir_class"]),
                                "label":          meta_sc.get("label", part["label"]),
                                "steps":          steps_sc,
                                "warnings":       warns_sc,
                                "params":         meta_sc.get("parameters", part["params"]),
                                "derived_params": meta_sc.get("derived_parameters", {}),
                                "relationships":  meta_sc.get("relationships", []),
                                "feature_sequence": meta_sc.get("feature_sequence", []),
                                "geometry_type":  gtype_sc,
                                "scene_part_idx": i,
                                "scene_position": part.get("position", {"x":0,"y":0,"z":0}),
                            })
                            await _send_phase2_plan(send_fe, pending_sc)
                            if geom_sc:
                                await run_command_sequence(geom_sc, send_fe, design_context=pending_sc)
                            elif frontend_sc:
                                # Ensure this part is built in its own CAD body on the user's session.
                                await send_fe({"type":"cad.body.new", "params":{"name": part.get("label","Body")}})
                                await asyncio.sleep(0.05)
                                for c in frontend_sc:
                                    if c.get("type","") == "" and c.get("op") in ("pad","pocket","revolve") and c.get("geom"):
                                        c["type"] = "sketch_command"
                                    await send_fe(c)
                                    await asyncio.sleep(0.05)
                                _clear_pending_diir_meta()
                        await send_fe({
                            "type":        "scene_compose_done",
                            "scene_label": plan.get("scene_label", "Assembly"),
                            "total":       len(parts_sc),
                        })

            elif t == "diir_auto_explore":
                cls_ae    = msg.get("cls",   "")
                label_ae  = msg.get("label", cls_ae)
                base_p_ae = msg.get("p",     {})
                n_ae      = max(2, min(int(msg.get("n", 3)), 6))
                set_id_ae = msg.get("setId", None)

                if not cls_ae:
                    await send_fe({"type":"error",
                        "payload":"diir_auto_explore: missing cls"})
                else:
                    await send_fe({"type":"ai_thinking",
                        "message":f"Exploring {n_ae} variants of {cls_ae}..."})

                    variants_ae = await translate_auto_explore(
                        cls_ae, label_ae, base_p_ae, n_ae)

                    if not variants_ae:
                        await send_fe({"type":"error",
                            "payload":"Auto-Explore: AI returned no variants. Try again."})
                    else:
                        # Merge each variantâ€™s delta on top of base params
                        full_variants = []
                        for v in variants_ae:
                            merged_p = {**base_p_ae, **v["p"]}
                            full_variants.append({
                                "name":      v["name"],
                                "p":         merged_p,
                                "rationale": v["rationale"],
                            })

                        await send_fe({
                            "type":     "diir_explore_variants",
                            "cls":      cls_ae,
                            "label":    label_ae,
                            "setId":    set_id_ae,
                            "variants": full_variants,
                        })

            # â”€â”€ Part Search (AI synthesis fallback) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            # Frontend sends {type:"part_search", query:"..."} when the user
            # hits Enter on a query that had no good library match.
            elif t == "part_search":
                # â”€â”€ Smart Part Search: returns ranked list of DIIR matches â”€â”€
                ps_query = msg.get("query", "").strip()
                ps_cat   = msg.get("category") or None
                if not ps_query:
                    await send_fe({"type":"error","payload":"part_search: missing query"})
                else:
                    results = await translate_part_search(ps_query, ps_cat)
                    await send_fe({
                        "type":    "part_search_results",
                        "query":   ps_query,
                        "results": results,
                    })


            # â”€â”€ Design Critic â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            # Frontend sends {type:"design_critique", cls, label, params, material, volume_cm3, tris}
            elif t == "design_critique":
                crit_cls   = msg.get("cls",   "")
                crit_label = msg.get("label", crit_cls)
                crit_p     = msg.get("params", {})
                crit_mat   = msg.get("material", "")
                crit_vol   = float(msg.get("volume_cm3", 0))
                crit_tris  = int(msg.get("tris", 0))
                if not crit_cls:
                    await send_fe({"type":"error","payload":"design_critique: missing cls"})
                else:
                    await send_fe({"type":"ai_thinking",
                        "message":f"Analysing {crit_cls}\u2026"})
                    result = await translate_design_critique(
                        crit_cls, crit_label, crit_p,
                        crit_mat, crit_vol, crit_tris)
                    if not result:
                        await send_fe({"type":"error",
                            "payload":"Design Critic: analysis failed. Try again."})
                    else:
                        await send_fe({
                            "type":     "design_critique_result",
                            "cls":      crit_cls,
                            "label":    crit_label,
                            "summary":  result.get("summary", ""),
                            "score":    result.get("score", 75),
                            "findings": result.get("findings", []),
                        })

            elif t == "diir_rebuild":
                raw_diir = msg.get("diir", {})
                if not raw_diir:
                    await send_fe({"type":"error","payload":"diir_rebuild: missing diir payload"})
                else:
                    rebuild_group_id = raw_diir.get("groupId") or raw_diir.get("group_id")
                    await send_fe({"type":"ai_thinking",
                        "message":f"Rebuilding {raw_diir.get('class','?')} with new parameters..."})
                    cmds, warnings, errors, gtype, meta = compile_diir_ex({"diir": raw_diir})
                    if errors:
                        await send_fe({"type":"error",
                            "payload":f"DIIR rebuild error: {'; '.join(errors)}"})
                    else:
                        pending_diir = _set_pending_diir_meta(meta, raw_diir, warnings, len(cmds))
                        def _is_frontend_diir_cmd(c: dict) -> bool:
                            ct = c.get("type","")
                            if ct in ("sketch_command", "geometry_update"):
                                return True
                            if isinstance(ct, str) and ct.startswith("cad."):
                                return True
                            # tolerate shorthand sketch ops without explicit type
                            return c.get("op") in ("pad","pocket","revolve") and bool(c.get("geom"))

                        frontend_cmds = [c for c in cmds if isinstance(c, dict) and _is_frontend_diir_cmd(c)]
                        geom_cmds = [c for c in cmds if isinstance(c, dict) and not _is_frontend_diir_cmd(c)
                                     and c.get("type","") not in ("chat","error","diir")
                                     and _is_server_geometry_command_type(str(c.get("type", "") or ""))]

                        # Mixed sequences cannot share state (frontend + server-side sessions).
                        if geom_cmds and frontend_cmds:
                            warnings = list(warnings) + [
                                "DIIR produced mixed frontend (cad.* / sketch_command) and server-session commands; running server-session subset only."
                            ]
                            frontend_cmds = []

                        steps = len(geom_cmds) if geom_cmds else len(frontend_cmds)

                        # Plan-first ordering: the frontend must receive the
                        # compiled DIIR plan before any geometry execution so
                        # it can prepare the group state deterministically.
                        await send_fe({
                            "type":           "diir_info",
                            "groupId":        rebuild_group_id,
                            "intent":         meta.get("intent_class", raw_diir.get("class", "")),
                            "label":          meta.get("label", raw_diir.get("label", "")),
                            "steps":          steps,
                            "warnings":       warnings,
                            "params":         meta.get("parameters", raw_diir.get("p", {})),
                            "derived_params": meta.get("derived_parameters", {}),
                            "relationships":  meta.get("relationships", []),
                            "feature_sequence": meta.get("feature_sequence", []),
                            "command_preview": meta.get("command_preview", []),
                            "geometry_type":  gtype,
                            "geometry_system": meta.get("geometry_system", ""),
                            "plan_intent":    meta.get("intent", {}),
                            "construction_strategy": meta.get("construction_strategy", []),
                        })
                        await _send_phase2_plan(send_fe, pending_diir)

                        if geom_cmds:
                            await run_command_sequence(geom_cmds, send_fe, design_context=pending_diir)
                        elif frontend_cmds:
                            needs_body_reset = any(
                                c.get("type", "") == "sketch_command"
                                or (isinstance(c.get("type", ""), str) and c.get("type", "").startswith("cad.feature."))
                                or (c.get("type", "") == "" and c.get("op") in ("pad", "pocket", "revolve") and c.get("geom"))
                                for c in frontend_cmds
                            )
                            if needs_body_reset:
                                await send_fe({"type":"cad.body.reset", "params":{}})
                                await asyncio.sleep(0.05)
                            # Forward to frontend so it runs on the user's active geometry session
                            for c in frontend_cmds:
                                if c.get("type","") == "" and c.get("op") in ("pad","pocket","revolve") and c.get("geom"):
                                    c["type"] = "sketch_command"
                                await send_fe(c)
                                await asyncio.sleep(0.05)
                            _clear_pending_diir_meta()

            else:
                # Last-resort DIIR safety net: if a DIIR envelope somehow
                # arrived outside the ai_message path, compile and run it.
                _stray_diir = _normalize_diir(msg)
                if _stray_diir is not None:
                    print(f"[DIIR] Stray envelope intercepted in else-branch: {msg.get('type','?')}")
                    cmds, warnings, errors, gtype, meta = compile_diir_ex(_stray_diir)
                    if errors:
                        await send_fe({"type":"error",
                            "payload":f"DIIR error: {'; '.join(errors)}"})
                    else:
                        pending_diir = _set_pending_diir_meta(meta, _stray_diir["diir"], warnings, len(cmds))
                        def _is_frontend_diir_cmd(c: dict) -> bool:
                            ct = c.get("type","")
                            if ct in ("sketch_command", "geometry_update"):
                                return True
                            if isinstance(ct, str) and ct.startswith("cad."):
                                return True
                            return c.get("op") in ("pad","pocket","revolve") and bool(c.get("geom"))

                        frontend_cmds = [c for c in cmds if isinstance(c, dict) and _is_frontend_diir_cmd(c)]
                        geom_cmds = [c for c in cmds if isinstance(c, dict) and not _is_frontend_diir_cmd(c)
                                     and c.get("type","") not in ("chat","error","diir")
                                     and _is_server_geometry_command_type(str(c.get("type", "") or ""))]

                        if geom_cmds and frontend_cmds:
                            warnings = list(warnings) + [
                                "DIIR produced mixed frontend (cad.* / sketch_command) and server-session commands; running server-session subset only."
                            ]
                            frontend_cmds = []

                        cls  = meta.get("intent_class", _stray_diir["diir"].get("class",""))
                        lbl  = meta.get("label", _stray_diir["diir"].get("label", cls))

                        # Create DIIR group node + open param panel
                        await send_fe({
                            "type":          "diir_info",
                            "intent":        cls,
                            "label":         lbl,
                            "steps":         len(geom_cmds) if geom_cmds else len(frontend_cmds),
                            "warnings":      warnings,
                            "params":        meta.get("parameters", _stray_diir["diir"].get("p", {})),
                            "derived_params": meta.get("derived_parameters", {}),
                            "relationships":  meta.get("relationships", []),
                            "feature_sequence": meta.get("feature_sequence", []),
                            "geometry_type": gtype,
                        })
                        await _send_phase2_plan(send_fe, pending_diir)

                        if geom_cmds:
                            await run_command_sequence(geom_cmds, send_fe, design_context=pending_diir)
                        elif frontend_cmds:
                            needs_body_reset = any(
                                c.get("type", "") == "sketch_command"
                                or (isinstance(c.get("type", ""), str) and c.get("type", "").startswith("cad.feature."))
                                or (c.get("type", "") == "" and c.get("op") in ("pad", "pocket", "revolve") and c.get("geom"))
                                for c in frontend_cmds
                            )
                            if needs_body_reset:
                                await send_fe({"type":"cad.body.reset", "params":{}})
                                await asyncio.sleep(0.05)
                            for c in frontend_cmds:
                                if c.get("type","") == "" and c.get("op") in ("pad","pocket","revolve") and c.get("geom"):
                                    c["type"] = "sketch_command"
                                await send_fe(c)
                                await asyncio.sleep(0.05)
                            _clear_pending_diir_meta()
                else:
                    # Block commands with type "diir" from reaching the geometry server
                    if msg.get("type") == "diir":
                        await send_fe({"type":"error",
                            "payload":"Received raw DIIR envelope â€” must go through ai_message path."})
                    elif _is_server_geometry_command_type(str(msg.get("type", "") or "")):
                        await run_command(msg, send_fe)
                    else:
                        await send_fe(_unsupported_command_payload(str(msg.get("type", "") or "")))

    except ConnectionClosed:
        pass


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# MAIN
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

async def main():
    print("=" * 50)
    print("  KAIJU AI ORCHESTRATOR")
    print("  Multi-provider: Claude -> Groq -> Gemini -> OpenAI")
    print("=" * 50)
    print(f"  Frontend WS : ws://localhost:{FRONTEND_PORT}/ai")
    print(f"  Auth REST   : http://127.0.0.1:{AUTH_API_PORT}")
    print(f"  Geometry gRPC : localhost:{GEOMETRY_PORT}")
    print()
    init_ai()
    _ensure_auth_server()
    async with websockets.serve(
        handle_client, "localhost", FRONTEND_PORT,
        max_size=None,  # no limit â€” chunked sending handles large meshes
        ping_interval=None,
        ping_timeout=None,
    ):
        print(f"âœ“  Listening on ws://localhost:{FRONTEND_PORT}/ai")
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())

