"""
Browser Harness - CDP-based browser automation for Eros Agent.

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
