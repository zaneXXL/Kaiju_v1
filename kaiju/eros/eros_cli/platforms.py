"""
Shared platform registry for Eros Agent.

Single source of truth for platform metadata consumed by both
skills_config (label display) and tools_config (default toolset
resolution).  Import ``PLATFORMS`` from here instead of maintaining
duplicate dicts in each module.
"""

from collections import OrderedDict
from typing import NamedTuple


class PlatformInfo(NamedTuple):
    """Metadata for a single platform entry."""
    label: str
    default_toolset: str


# Ordered so that TUI menus are deterministic.
PLATFORMS: OrderedDict[str, PlatformInfo] = OrderedDict([
    ("cli",            PlatformInfo(label="🖥️  CLI",            default_toolset="eros-cli")),
    ("telegram",       PlatformInfo(label="📱 Telegram",        default_toolset="eros-telegram")),
    ("discord",        PlatformInfo(label="💬 Discord",         default_toolset="eros-discord")),
    ("slack",          PlatformInfo(label="💼 Slack",           default_toolset="eros-slack")),
    ("whatsapp",       PlatformInfo(label="📱 WhatsApp",        default_toolset="eros-whatsapp")),
    ("signal",         PlatformInfo(label="📡 Signal",          default_toolset="eros-signal")),
    ("bluebubbles",    PlatformInfo(label="💙 BlueBubbles",     default_toolset="eros-bluebubbles")),
    ("email",          PlatformInfo(label="📧 Email",           default_toolset="eros-email")),
    ("homeassistant",  PlatformInfo(label="🏠 Home Assistant",  default_toolset="eros-homeassistant")),
    ("mattermost",     PlatformInfo(label="💬 Mattermost",      default_toolset="eros-mattermost")),
    ("matrix",         PlatformInfo(label="💬 Matrix",          default_toolset="eros-matrix")),
    ("dingtalk",       PlatformInfo(label="💬 DingTalk",        default_toolset="eros-dingtalk")),
    ("feishu",         PlatformInfo(label="🪽 Feishu",          default_toolset="eros-feishu")),
    ("wecom",          PlatformInfo(label="💬 WeCom",           default_toolset="eros-wecom")),
    ("wecom_callback", PlatformInfo(label="💬 WeCom Callback",  default_toolset="eros-wecom-callback")),
    ("weixin",         PlatformInfo(label="💬 Weixin",          default_toolset="eros-weixin")),
    ("qqbot",          PlatformInfo(label="💬 QQBot",           default_toolset="eros-qqbot")),
    ("yuanbao",        PlatformInfo(label="🤖 Yuanbao",         default_toolset="eros-yuanbao")),
    ("webhook",        PlatformInfo(label="🔗 Webhook",         default_toolset="eros-webhook")),
    ("api_server",     PlatformInfo(label="🌐 API Server",      default_toolset="eros-api-server")),
    ("cron",           PlatformInfo(label="⏰ Cron",            default_toolset="eros-cron")),
])


def platform_label(key: str, default: str = "") -> str:
    """Return the display label for a platform key, or *default*.

    Checks the static PLATFORMS dict first, then the plugin platform
    registry for dynamically registered platforms.
    """
    info = PLATFORMS.get(key)
    if info is not None:
        return info.label
    # Check plugin registry
    try:
        from gateway.platform_registry import platform_registry
        entry = platform_registry.get(key)
        if entry:
            return f"{entry.emoji}  {entry.label}" if entry.emoji else entry.label
    except Exception:
        pass
    return default


def get_all_platforms() -> "OrderedDict[str, PlatformInfo]":
    """Return PLATFORMS merged with any plugin-registered platforms.

    Plugin platforms are appended after builtins.  This is the function
    that tools_config and skills_config should use for platform menus.
    """
    merged = OrderedDict(PLATFORMS)
    try:
        from gateway.platform_registry import platform_registry
        for entry in platform_registry.plugin_entries():
            if entry.name not in merged:
                merged[entry.name] = PlatformInfo(
                    label=f"{entry.emoji}  {entry.label}" if entry.emoji else entry.label,
                    default_toolset=f"eros-{entry.name}",
                )
    except Exception:
        pass
    return merged
