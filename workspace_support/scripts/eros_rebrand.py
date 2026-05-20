#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║         EROS REBRAND & STRIP ENGINE — Hermes → Eros         ║
║                                                              ║
║  Phase 1: DELETE bloat (messaging, social, RL, etc.)         ║
║  Phase 2: REBRAND hermes → eros across all surviving files   ║
║                                                              ║
║  Usage:                                                      ║
║    python eros_rebrand.py --strip        (delete bloat)      ║
║    python eros_rebrand.py --rebrand      (rename hermes)     ║
║    python eros_rebrand.py --full         (strip + rebrand)   ║
║    python eros_rebrand.py --dry-run      (preview only)      ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import re
import sys
import json
import time
import shutil
import argparse
from pathlib import Path
from datetime import datetime
from collections import defaultdict
from typing import List, Tuple, Dict, Set

# ═══════════════════════════════════════════════════════════════
#  CONFIGURATION
# ═══════════════════════════════════════════════════════════════

ROOT_DIR = Path(r"c:\Users\DELL\Videos\Kaiju\hermes-agent-2026.5.7")
LOG_DIR = ROOT_DIR / "_eros_rebrand_logs"

# ══════════════════════════════════════════════════════════════
#  PHASE 1: STRIP LIST — Directories & files to DELETE
# ══════════════════════════════════════════════════════════════
#
#  These are components that a CAD engineering AI does NOT need.
#  The core agent loop, tools, skills framework, memory, vision,
#  voice, browser, code execution, and scheduling are KEPT.
#

DIRS_TO_DELETE: List[str] = [
    # ── Messaging Gateway Platforms (Kaiju uses native Qt GUI) ──
    "gateway/platforms/discord.py",       # Discord bot
    "gateway/platforms/telegram.py",      # Telegram bot
    "gateway/platforms/telegram_network.py",
    "gateway/platforms/slack.py",         # Slack bot
    "gateway/platforms/whatsapp.py",      # WhatsApp bot
    "gateway/platforms/signal.py",        # Signal bot
    "gateway/platforms/signal_rate_limit.py",
    "gateway/platforms/email.py",         # Email gateway
    "gateway/platforms/sms.py",           # SMS gateway
    "gateway/platforms/matrix.py",        # Matrix protocol
    "gateway/platforms/mattermost.py",    # Mattermost
    "gateway/platforms/dingtalk.py",      # DingTalk (Chinese)
    "gateway/platforms/feishu.py",        # Feishu/Lark (Chinese)
    "gateway/platforms/feishu_comment.py",
    "gateway/platforms/feishu_comment_rules.py",
    "gateway/platforms/wecom.py",         # WeCom (Chinese)
    "gateway/platforms/wecom_callback.py",
    "gateway/platforms/wecom_crypto.py",
    "gateway/platforms/weixin.py",        # WeChat (Chinese)
    "gateway/platforms/yuanbao.py",       # Tencent Yuanbao
    "gateway/platforms/yuanbao_media.py",
    "gateway/platforms/yuanbao_proto.py",
    "gateway/platforms/yuanbao_sticker.py",
    "gateway/platforms/bluebubbles.py",   # iMessage bridge
    "gateway/platforms/webhook.py",       # Generic webhook
    "gateway/platforms/homeassistant.py", # Home Assistant
    "gateway/platforms/qqbot",            # QQ bot (directory)
    "gateway/whatsapp_identity.py",
    "gateway/sticker_cache.py",
    "gateway/pairing.py",                # DM pairing for chat platforms
    "gateway/mirror.py",                 # Message mirroring

    # ── Messaging-specific CLI modules ────────────────────────
    "hermes_cli/dingtalk_auth.py",
    "hermes_cli/slack_cli.py",
    "hermes_cli/pairing.py",
    "hermes_cli/webhook.py",
    "hermes_cli/gateway.py",             # Gateway CLI (we use Qt GUI)

    # ── Tools not needed for CAD engineering ──────────────────
    "tools/discord_tool.py",             # Discord interaction
    "tools/send_message_tool.py",        # Multi-platform messaging
    "tools/homeassistant_tool.py",       # Smart home
    "tools/feishu_doc_tool.py",          # Feishu docs
    "tools/feishu_drive_tool.py",        # Feishu drive
    "tools/yuanbao_tools.py",            # Tencent Yuanbao
    "tools/kanban_tools.py",             # Kanban boards
    "tools/rl_training_tool.py",         # RL training
    "tools/mixture_of_agents_tool.py",   # MoA (research)
    "tools/neutts_synth.py",             # NeuTTS synthesis
    "tools/neutts_samples",              # TTS samples (directory)
    "tools/xai_http.py",                 # xAI specific

    # ── Skills not needed for CAD ─────────────────────────────
    "skills/gaming",                     # Gaming skills
    "skills/social-media",               # Social media
    "skills/email",                      # Email automation
    "skills/apple",                      # Apple ecosystem
    "skills/red-teaming",                # Security testing
    "skills/dogfood",                    # Internal testing
    "skills/gifs",                       # GIF creation
    "skills/smart-home",                 # Home automation
    "skills/yuanbao",                    # Tencent platform
    "skills/inference-sh",               # Inference.sh specific

    # ── Plugins not needed ────────────────────────────────────
    "plugins/spotify",                   # Spotify integration
    "plugins/google_meet",              # Google Meet
    "plugins/hermes-achievements",       # Achievement system
    "plugins/kanban",                    # Kanban board plugin
    "plugins/example-dashboard",         # Example dashboard
    "plugins/strike-freedom-cockpit",    # Custom UI

    # ── RL/Training environments ──────────────────────────────
    "environments",                      # Full RL training suite
    "tinker-atropos",                    # Atropos RL

    # ── Web frontends (Kaiju uses Qt GUI) ─────────────────────
    "web",                               # React web UI
    "ui-tui",                            # TUI web UI
    "website",                           # Marketing website

    # ── CLI-specific modules we replace with Qt GUI ───────────
    "hermes_cli/kanban.py",
    "hermes_cli/kanban_db.py",
    "hermes_cli/kanban_diagnostics.py",
    "hermes_cli/claw.py",               # OpenClaw migration
    "hermes_cli/nous_subscription.py",   # Nous subscription

    # ── Batch/Research runners ────────────────────────────────
    "batch_runner.py",
    "mini_swe_runner.py",
    "datagen-config-examples",

    # ── Docker (not needed for native desktop) ────────────────
    "docker",
    "docker-compose.yml",
    "Dockerfile",
    ".dockerignore",

    # ── CI/CD ─────────────────────────────────────────────────
    ".github",

    # ── Release notes / Migration docs (bloat) ────────────────
    "RELEASE_v0.2.0.md",
    "RELEASE_v0.3.0.md",
    "RELEASE_v0.4.0.md",
    "RELEASE_v0.5.0.md",
    "RELEASE_v0.6.0.md",
    "RELEASE_v0.7.0.md",
    "RELEASE_v0.8.0.md",
    "RELEASE_v0.9.0.md",
    "RELEASE_v0.10.0.md",
    "RELEASE_v0.11.0.md",
    "RELEASE_v0.12.0.md",
    "RELEASE_v0.13.0.md",
    "hermes-already-has-routines.md",
    "README.zh-CN.md",
    "CONTRIBUTING.md",
    "SECURITY.md",

    # ── Gateway-specific agent modules ────────────────────────
    "agent/google_oauth.py",
    "agent/moonshot_schema.py",
    "agent/nous_rate_guard.py",

    # ── Nix build system ──────────────────────────────────────
    "nix",
    "flake.nix",
    "flake.lock",

    # ── Packaging (RPM, etc.) ─────────────────────────────────
    "packaging",

    # ── Misc ──────────────────────────────────────────────────
    ".gitmodules",
    ".envrc",
    "constraints-termux.txt",
    "setup-hermes.sh",
]


# ══════════════════════════════════════════════════════════════
#  PHASE 2: REBRAND MAP — Hermes → Eros
# ══════════════════════════════════════════════════════════════

REBRAND_MAP: List[Tuple[str, str]] = [
    # ── Compound identifiers (longest first) ──────────────────
    ("HermesAgent",          "ErosAgent"),
    ("HermesState",          "ErosState"),
    ("HermesCLI",            "ErosCLI"),
    ("HermesConfig",         "ErosConfig"),
    ("HermesBaseEnv",        "ErosBaseEnv"),
    ("HermesTime",           "ErosTime"),
    ("HermesLogging",        "ErosLogging"),
    ("hermes_agent",         "eros_agent"),
    ("hermes_state",         "eros_state"),
    ("hermes_cli",           "eros_cli"),
    ("hermes_constants",     "eros_constants"),
    ("hermes_logging",       "eros_logging"),
    ("hermes_time",          "eros_time"),
    ("hermes-agent",         "eros-agent"),

    # ── Brand patterns ────────────────────────────────────────
    ("Hermes",               "Eros"),
    ("hermes",               "eros"),
    ("HERMES",               "EROS"),

    # ── URLs ──────────────────────────────────────────────────
    ("hermes-agent.nousresearch.com", "eros.kaiju-engine.com"),
]


# ── Skip directories for content scan ─────────────────────────
SKIP_DIRS: Set[str] = {
    ".git", "__pycache__", "node_modules", "_eros_rebrand_logs",
    ".vs", ".vscode", "build",
}

# ── Binary extensions to skip ─────────────────────────────────
BINARY_EXTENSIONS: Set[str] = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".icns",
    ".ttf", ".otf", ".woff", ".woff2",
    ".exe", ".dll", ".so", ".dylib", ".pyd", ".o", ".a", ".lib",
    ".zip", ".gz", ".tar", ".bz2", ".xz", ".7z", ".rar",
    ".pdf", ".pyc", ".pyo", ".bin", ".dat", ".pkl", ".pickle",
    ".mp3", ".mp4", ".wav", ".webp",
    ".db", ".sqlite", ".sqlite3",
    ".qm",
}


# ═══════════════════════════════════════════════════════════════
#  STRIP ENGINE
# ═══════════════════════════════════════════════════════════════

class StripEngine:
    """Deletes unnecessary directories and files."""

    def __init__(self, root: Path, dry_run: bool = True):
        self.root = root
        self.dry_run = dry_run
        self.deleted: List[str] = []
        self.missing: List[str] = []
        self.errors: List[Dict] = []
        self.bytes_freed = 0

    def _get_size(self, path: Path) -> int:
        """Get total size of a file or directory."""
        if path.is_file():
            return path.stat().st_size
        total = 0
        try:
            for p in path.rglob("*"):
                if p.is_file():
                    try:
                        total += p.stat().st_size
                    except OSError:
                        pass
        except OSError:
            pass
        return total

    def run(self):
        print("\n" + "=" * 60)
        print("  PHASE 1: STRIPPING BLOAT")
        print("=" * 60)

        for rel_path in DIRS_TO_DELETE:
            target = self.root / rel_path
            if not target.exists():
                self.missing.append(rel_path)
                continue

            size = self._get_size(target)
            self.bytes_freed += size

            if target.is_dir():
                kind = "DIR "
            else:
                kind = "FILE"

            if not self.dry_run:
                try:
                    if target.is_dir():
                        shutil.rmtree(target)
                    else:
                        target.unlink()
                    self.deleted.append(f"{kind} {rel_path} ({size:,} bytes)")
                except Exception as e:
                    self.errors.append({"path": rel_path, "error": str(e)})
            else:
                self.deleted.append(f"{kind} {rel_path} ({size:,} bytes)")

        action = "Would delete" if self.dry_run else "Deleted"
        print(f"\n  ✓ {action} {len(self.deleted)} items")
        print(f"  ✓ {self.bytes_freed / (1024*1024):.1f} MB freed")
        print(f"  ✓ {len(self.missing)} items already missing")
        if self.errors:
            print(f"  ⚠ {len(self.errors)} errors")
            for err in self.errors[:5]:
                print(f"     {err['path']}: {err['error']}")

        # Show top 10 largest deletions
        if self.deleted:
            print(f"\n  🗑️  Deletions (showing first 20):")
            for item in self.deleted[:20]:
                print(f"     {item}")
            if len(self.deleted) > 20:
                print(f"     ... and {len(self.deleted) - 20} more")


# ═══════════════════════════════════════════════════════════════
#  REBRAND ENGINE (reused pattern from eden_rebrand.py)
# ═══════════════════════════════════════════════════════════════

class RebrandEngine:
    """Renames hermes → eros across all surviving files."""

    def __init__(self, root: Path, dry_run: bool = True):
        self.root = root.resolve()
        self.dry_run = dry_run
        self.stats = defaultdict(int)
        self.content_changes: List[Dict] = []
        self.file_renames: List[Dict] = []
        self.folder_renames: List[Dict] = []
        self.errors: List[Dict] = []

        sorted_map = sorted(REBRAND_MAP, key=lambda x: len(x[0]), reverse=True)
        self._replacements = sorted_map
        escaped = [re.escape(old) for old, _ in sorted_map]
        self._pattern = re.compile("|".join(escaped))
        self._lookup = {old: new for old, new in sorted_map}

    def _replace_match(self, match):
        return self._lookup.get(match.group(0), match.group(0))

    def _apply(self, text: str) -> Tuple[str, int]:
        count = len(self._pattern.findall(text))
        if count == 0:
            return text, 0
        return self._pattern.sub(self._replace_match, text), count

    def _is_binary(self, filepath: Path) -> bool:
        if filepath.suffix.lower() in BINARY_EXTENSIONS:
            return True
        try:
            with open(filepath, "rb") as f:
                chunk = f.read(8192)
                if b"\x00" in chunk:
                    return True
        except (OSError, PermissionError):
            return True
        return False

    def pass_content(self):
        print("\n" + "=" * 60)
        print("  PHASE 2a: CONTENT REBRAND (hermes → eros)")
        print("=" * 60)

        file_count = 0
        replaced_count = 0

        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]

            for fname in filenames:
                filepath = Path(dirpath) / fname
                file_count += 1

                if self._is_binary(filepath):
                    continue

                try:
                    try:
                        with open(filepath, "r", encoding="utf-8") as f:
                            content = f.read()
                    except UnicodeDecodeError:
                        try:
                            with open(filepath, "r", encoding="latin-1") as f:
                                content = f.read()
                        except Exception:
                            continue

                    new_content, count = self._apply(content)
                    if count > 0:
                        replaced_count += 1
                        self.stats["files_modified"] += 1
                        self.stats["total_replacements"] += count

                        rel = filepath.relative_to(self.root)
                        self.content_changes.append({
                            "file": str(rel),
                            "replacements": count,
                        })

                        if not self.dry_run:
                            with open(filepath, "w", encoding="utf-8", newline="") as f:
                                f.write(new_content)

                except Exception as e:
                    self.errors.append({
                        "type": "content",
                        "path": str(filepath),
                        "error": str(e),
                    })

        action = "Would modify" if self.dry_run else "Modified"
        print(f"\n  ✓ Scanned {file_count:,} files")
        print(f"  ✓ {action} {replaced_count:,} files")
        print(f"  ✓ {self.stats['total_replacements']:,} total replacements")

    def pass_file_rename(self):
        print("\n" + "=" * 60)
        print("  PHASE 2b: FILE RENAMING")
        print("=" * 60)

        renames = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for fname in filenames:
                new_fname, count = self._apply(fname)
                if count > 0:
                    old_path = Path(dirpath) / fname
                    new_path = Path(dirpath) / new_fname
                    renames.append((old_path, new_path, fname, new_fname))

        renames.sort(key=lambda x: len(x[0].parts), reverse=True)

        for old_path, new_path, old_name, new_name in renames:
            rel_old = old_path.relative_to(self.root)
            rel_new = new_path.relative_to(self.root)
            self.file_renames.append({"old": str(rel_old), "new": str(rel_new)})
            self.stats["files_renamed"] += 1

            if not self.dry_run:
                try:
                    if new_path.exists() and old_path != new_path:
                        temp = old_path.with_name(old_name + ".__eros_temp__")
                        old_path.rename(temp)
                        temp.rename(new_path)
                    else:
                        old_path.rename(new_path)
                except Exception as e:
                    self.errors.append({"type": "file_rename", "old": str(old_path), "error": str(e)})

        action = "Would rename" if self.dry_run else "Renamed"
        print(f"\n  ✓ {action} {len(renames):,} files")

    def pass_folder_rename(self):
        print("\n" + "=" * 60)
        print("  PHASE 2c: FOLDER RENAMING")
        print("=" * 60)

        renames = []
        for dirpath, dirnames, _ in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for dname in dirnames:
                new_dname, count = self._apply(dname)
                if count > 0:
                    old_path = Path(dirpath) / dname
                    new_path = Path(dirpath) / new_dname
                    renames.append((old_path, new_path, dname, new_dname))

        renames.sort(key=lambda x: len(x[0].parts), reverse=True)

        for old_path, new_path, old_name, new_name in renames:
            try:
                rel_old = old_path.relative_to(self.root)
            except ValueError:
                rel_old = old_path
            try:
                rel_new = new_path.relative_to(self.root)
            except ValueError:
                rel_new = new_path

            self.folder_renames.append({"old": str(rel_old), "new": str(rel_new)})
            self.stats["folders_renamed"] += 1

            if not self.dry_run:
                try:
                    if new_path.exists() and old_path != new_path:
                        temp = old_path.with_name(old_name + ".__eros_temp__")
                        old_path.rename(temp)
                        temp.rename(new_path)
                    else:
                        old_path.rename(new_path)
                except Exception as e:
                    self.errors.append({"type": "folder_rename", "old": str(old_path), "error": str(e)})

        action = "Would rename" if self.dry_run else "Renamed"
        print(f"\n  ✓ {action} {len(renames):,} folders")

    def print_summary(self):
        print("\n" + "═" * 60)
        print("  REBRAND SUMMARY")
        print("═" * 60)
        mode = "🔍 DRY RUN" if self.dry_run else "✅ EXECUTED"
        print(f"\n  Mode: {mode}")
        print(f"  Files modified:     {self.stats.get('files_modified', 0):>6,}")
        print(f"  Total replacements: {self.stats.get('total_replacements', 0):>6,}")
        print(f"  Files renamed:      {self.stats.get('files_renamed', 0):>6,}")
        print(f"  Folders renamed:    {self.stats.get('folders_renamed', 0):>6,}")
        print(f"  Errors:             {len(self.errors):>6,}")

        if self.file_renames:
            print(f"\n  📁 File Renames:")
            for item in self.file_renames[:15]:
                print(f"     {item['old']} → {item['new']}")

        if self.folder_renames:
            print(f"\n  📂 Folder Renames:")
            for item in self.folder_renames[:15]:
                print(f"     {item['old']} → {item['new']}")

        if self.content_changes:
            top = sorted(self.content_changes, key=lambda x: x["replacements"], reverse=True)[:15]
            print(f"\n  🔥 Top Files by Replacement Count:")
            for item in top:
                print(f"     {item['replacements']:>5} hits │ {item['file']}")

    def save_report(self):
        LOG_DIR.mkdir(exist_ok=True)
        mode = "dry_run" if self.dry_run else "executed"
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = LOG_DIR / f"rebrand_{mode}_{ts}.json"
        report = {
            "timestamp": datetime.now().isoformat(),
            "mode": mode,
            "stats": dict(self.stats),
            "content_changes": self.content_changes,
            "file_renames": self.file_renames,
            "folder_renames": self.folder_renames,
            "errors": self.errors,
        }
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\n  📄 Report: {path}")


# ═══════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="Eros Rebrand & Strip Engine — Hermes → Eros",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python eros_rebrand.py --dry-run       Preview everything (safe)
  python eros_rebrand.py --strip         Delete bloat only
  python eros_rebrand.py --rebrand       Rename hermes→eros only
  python eros_rebrand.py --full          Strip + Rebrand (both)
        """,
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true",
                       help="Preview all changes (strip + rebrand)")
    group.add_argument("--strip", action="store_true",
                       help="Delete unnecessary components")
    group.add_argument("--rebrand", action="store_true",
                       help="Rename hermes → eros")
    group.add_argument("--full", action="store_true",
                       help="Strip + Rebrand (both)")

    args = parser.parse_args()
    start = time.time()

    print("\n" + "╔" + "═" * 58 + "╗")
    print("║" + "  EROS REBRAND & STRIP ENGINE".center(58) + "║")
    print("║" + "  Hermes → Eros (Kaiju AI Core)".center(58) + "║")
    print("╚" + "═" * 58 + "╝")

    if not ROOT_DIR.exists():
        print(f"\n  ❌ Root not found: {ROOT_DIR}")
        sys.exit(1)

    dry_run = args.dry_run
    do_strip = args.dry_run or args.strip or args.full
    do_rebrand = args.dry_run or args.rebrand or args.full

    if not dry_run:
        print("\n  ⚠️  WARNING: This will PERMANENTLY modify the codebase!")
        confirm = input("  Type 'EROS' to confirm: ").strip()
        if confirm != "EROS":
            print("  Aborted.")
            return

    # Phase 1: Strip
    if do_strip:
        stripper = StripEngine(ROOT_DIR, dry_run=dry_run)
        stripper.run()

    # Phase 2: Rebrand
    if do_rebrand:
        engine = RebrandEngine(ROOT_DIR, dry_run=dry_run)
        engine.pass_content()
        engine.pass_file_rename()
        engine.pass_folder_rename()
        engine.print_summary()
        engine.save_report()

    elapsed = time.time() - start
    print(f"\n  ⏱  Completed in {elapsed:.1f} seconds")

    if dry_run:
        print("\n  💡 To apply:")
        print("     python eros_rebrand.py --full")
    else:
        print("\n  ✅ Done! Hermes is now Eros.")
        print("  💡 Don't forget to rename the root folder:")
        print(f'     Rename-Item -Path "{ROOT_DIR}" -NewName "eros-agent"')
    print()


if __name__ == "__main__":
    main()
