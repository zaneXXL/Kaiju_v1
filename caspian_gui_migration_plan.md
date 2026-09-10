# Caspian → Kaiju GUI Migration Plan

> **Objective:** Migrate all Caspian agent CLI functionality that requires user interaction, configuration, or visual feedback into the Kaiju web GUI (`kaiju/gui`). After verification, delete the CLI and other unnecessary parts.

---

## Architecture Overview

```mermaid
graph LR
    subgraph "Kaiju GUI (Vite + Vanilla JS)"
        A[Auth Page] --> B[Settings Dashboard]
        B --> C[Provider Config]
        B --> D[Tool Config]
        B --> E[Skills Hub]
        B --> F[Gateway/Platforms]
        B --> G[Agent Controls]
        B --> H[Logs & Debug]
    end
    subgraph "Backend (Python)"
        I[ai_orchestrator.py<br>WebSocket + REST API]
    end
    subgraph "Caspian Core (Keep)"
        J[agent/] 
        K[tools/]
        L[gateway/run.py]
        M[caspian_state.py]
        N[providers/]
    end
    A & B & C & D & E & F & G & H <--> I
    I <--> J & K & L & M & N
```

**Key Principle:** The Caspian *runtime engine* (agent loop, tool execution, provider adapters, gateway session management) stays intact. Only the *interactive CLI surfaces* (setup wizards, curses menus, terminal prompts) are replaced by web UI pages served from `kaiju/gui`.

---

## Phase 9A: Authentication & Onboarding UI

### Goal
Replace `caspian setup`, `caspian auth`, and `caspian login` CLI flows with a web-based authentication page that is the first thing users see.

### Backend Endpoints (add to `ai_orchestrator.py`)
| Endpoint | Method | Purpose |
|---|---|---|
| `GET /api/auth/status` | REST | Return current auth state (provider, logged in, token expiry) |
| `POST /api/auth/login` | REST | Initiate OAuth device code flow or save API key |
| `POST /api/auth/logout` | REST | Clear auth state for a provider |
| `GET /api/auth/providers` | REST | List available providers from `PROVIDER_REGISTRY` |
| `POST /api/auth/api-key` | REST | Save an API key to `~/.caspian/.env` |
| `GET /api/auth/env` | REST | Return non-secret env status (which keys are set, not their values) |

### GUI Files to Create
| File | Purpose |
|---|---|
| `gui/src/pages/auth.js` | Full-page auth/login UI with provider picker |
| `gui/src/services/auth-client.js` | Fetch wrapper for `/api/auth/*` endpoints |
| `gui/src/utils/router.js` | Simple hash-based SPA router (`#/auth`, `#/workspace`, `#/settings`) |

### Source CLI Files (read logic from)
- `caspian_cli/auth.py` — `PROVIDER_REGISTRY`, OAuth flows, API key save
- `caspian_cli/auth_commands.py` — `login_command()`, `logout_command()`
- `caspian_cli/copilot_auth.py` — GitHub Copilot token flow
- `caspian_cli/vercel_auth.py` — Vercel token flow

### Crosscheck Criteria
- [ ] Auth page renders at `http://localhost:3000/#/auth`
- [ ] Can select a provider from a visual card grid
- [ ] Can paste and save an API key (e.g. OpenRouter)
- [ ] OAuth device code flow shows QR/link and polls for completion
- [ ] Auth status badge updates in real-time on the main workspace
- [ ] Logout clears credentials and redirects to auth page

---

## Phase 9B: Settings & Configuration Dashboard

### Goal
Replace `caspian config`, `caspian config edit`, `caspian config set`, and `caspian config wizard` with a visual settings page.

### Backend Endpoints
| Endpoint | Method | Purpose |
|---|---|---|
| `GET /api/config` | REST | Return full merged config (with defaults) |
| `PATCH /api/config` | REST | Update specific config keys (deep merge) |
| `GET /api/config/raw` | REST | Return raw user config (no defaults) |
| `POST /api/config/reset` | REST | Reset config to defaults |
| `GET /api/config/schema` | REST | Return `DEFAULT_CONFIG` structure with descriptions |

### GUI Files to Create
| File | Purpose |
|---|---|
| `gui/src/pages/settings.js` | Settings dashboard with tabbed sections |
| `gui/src/panels/settings/general.js` | Model, max_turns, compression, timeout |
| `gui/src/panels/settings/terminal.js` | Backend, Docker image, resource limits |
| `gui/src/panels/settings/display.js` | Theme, personality, compact mode, language |
| `gui/src/panels/settings/browser.js` | Browser engine, timeouts, recording |
| `gui/src/panels/settings/checkpoints.js` | Enable/disable, retention, pruning |
| `gui/src/panels/settings/advanced.js` | Tool output limits, guardrails, caching |
| `gui/src/services/config-client.js` | Fetch wrapper for `/api/config/*` |

### Source CLI Files
- `caspian_cli/config.py` — `DEFAULT_CONFIG` (the master schema), `load_config()`, `save_config()`
- `caspian_cli/setup.py` — Section 3 (Agent Settings), Section 2 (Terminal Backend)

### Crosscheck Criteria
- [ ] Settings page renders at `http://localhost:3000/#/settings`
- [ ] All sections from `DEFAULT_CONFIG` are represented as form controls
- [ ] Changing a value auto-saves to `~/.caspian/config.yaml`
- [ ] Reset button restores defaults
- [ ] Terminal backend selector shows Docker/SSH/Local/Modal/Vercel options

---

## Phase 9C: Provider & Model Management

### Goal
Replace `caspian model`, `caspian model switch`, and the model setup wizard with a visual provider/model management panel.

### Backend Endpoints
| Endpoint | Method | Purpose |
|---|---|---|
| `GET /api/models/current` | REST | Return active provider + model |
| `GET /api/models/available` | REST | List models for current provider |
| `POST /api/models/switch` | REST | Switch active model |
| `GET /api/models/auxiliary` | REST | Return auxiliary model config (vision, compression, etc.) |
| `PATCH /api/models/auxiliary` | REST | Update auxiliary model settings |

### GUI Files to Create
| File | Purpose |
|---|---|
| `gui/src/panels/settings/providers.js` | Provider cards with status indicators |
| `gui/src/panels/settings/models.js` | Model picker with search/filter |
| `gui/src/panels/settings/auxiliary.js` | Auxiliary model config (vision, web_extract, etc.) |

### Source CLI Files
- `caspian_cli/setup.py` — `setup_model_provider()`, `_DEFAULT_PROVIDER_MODELS`
- `caspian_cli/model_switch.py` — Model switching logic
- `caspian_cli/models.py` — Model catalog, live model listing
- `caspian_cli/model_catalog.py` — Static model metadata
- `caspian_cli/runtime_provider.py` — Runtime provider resolution

### Crosscheck Criteria
- [ ] Can browse available models per provider
- [ ] Can switch models with a single click
- [ ] Auxiliary model config shows all 8 task categories
- [ ] Provider status shows connected/disconnected state

---

## Phase 9D: Tool Configuration UI

### Goal
Replace `caspian setup tools`, `caspian tools`, and tool-specific configuration wizards.

### Backend Endpoints
| Endpoint | Method | Purpose |
|---|---|---|
| `GET /api/tools/status` | REST | Return tool availability matrix |
| `GET /api/tools/categories` | REST | Return tool categories with env var requirements |
| `PATCH /api/tools/config` | REST | Update tool-specific settings (TTS provider, web backend, etc.) |
| `POST /api/tools/env` | REST | Save tool-related env vars |

### GUI Files to Create
| File | Purpose |
|---|---|
| `gui/src/panels/settings/tools.js` | Tool grid showing enabled/disabled/missing status |
| `gui/src/panels/settings/tool-detail.js` | Per-tool config modal (TTS voice, web backend, etc.) |

### Source CLI Files
- `caspian_cli/tools_config.py` — Tool categories, env var requirements, provider config
- `caspian_cli/setup.py` — Section 5 (Tools), `_print_setup_summary()`
- `caspian_cli/voice.py` — TTS provider selection
- `caspian_cli/mcp_config.py` — MCP server configuration

### Crosscheck Criteria
- [ ] Tool grid shows ✓/✗ for each tool category
- [ ] Missing env vars shown with setup guidance
- [ ] Can configure TTS provider (Edge/ElevenLabs/OpenAI)
- [ ] Can configure web search backend
- [ ] MCP server list is editable

---

## Phase 9E: Skills Hub & Plugin Manager

### Goal
Replace `caspian skills`, `caspian plugins`, and the Skills Hub CLI with a visual browser.

### Backend Endpoints
| Endpoint | Method | Purpose |
|---|---|---|
| `GET /api/skills/installed` | REST | List installed skills |
| `GET /api/skills/hub` | REST | Search/browse Skills Hub |
| `POST /api/skills/install` | REST | Install a skill from Hub |
| `DELETE /api/skills/{name}` | REST | Uninstall a skill |
| `GET /api/plugins/list` | REST | List installed plugins |
| `POST /api/plugins/toggle` | REST | Enable/disable a plugin |

### GUI Files to Create
| File | Purpose |
|---|---|
| `gui/src/pages/skills.js` | Skills Hub browser with search and install |
| `gui/src/pages/plugins.js` | Plugin manager grid |

### Source CLI Files
- `caspian_cli/skills_hub.py` — Hub search, install, sync
- `caspian_cli/skills_config.py` — Skill config
- `caspian_cli/plugins.py` — Plugin discovery, enable/disable
- `caspian_cli/plugins_cmd.py` — Plugin CLI commands

### Crosscheck Criteria
- [ ] Can browse and search the Skills Hub
- [ ] Can install/uninstall skills
- [ ] Installed skills show version and description
- [ ] Plugin toggle works with immediate effect

---

## Phase 9F: Gateway & Platform Management

### Goal
Replace `caspian setup gateway`, `caspian gateway`, and platform-specific configuration.

### Backend Endpoints
| Endpoint | Method | Purpose |
|---|---|---|
| `GET /api/gateway/status` | REST | Return gateway running state + connected platforms |
| `POST /api/gateway/start` | REST | Start the gateway |
| `POST /api/gateway/stop` | REST | Stop the gateway |
| `GET /api/gateway/platforms` | REST | List configured platforms |
| `PATCH /api/gateway/platforms` | REST | Configure platform credentials |
| `GET /api/gateway/sessions` | REST | List active sessions |

### GUI Files to Create
| File | Purpose |
|---|---|
| `gui/src/pages/gateway.js` | Gateway dashboard with start/stop and platform cards |
| `gui/src/panels/settings/platforms.js` | Platform config forms (Discord, Telegram, Slack, etc.) |

### Source CLI Files
- `caspian_cli/setup.py` — Section 4 (Messaging Platforms)
- `gateway/run.py` — Gateway startup
- `gateway/config.py` — Platform configuration
- `gateway/platform_registry.py` — Platform registry
- `gateway/session.py` — Session management

### Crosscheck Criteria
- [ ] Gateway can be started/stopped from the UI
- [ ] Platform cards show connected/disconnected
- [ ] Can configure Discord/Telegram/Slack tokens
- [ ] Active sessions are listed with metadata

---

## Phase 9G: Agent Runtime Controls & Monitoring

### Goal
Replace `caspian chat`, `caspian status`, `caspian doctor`, `caspian logs`, and runtime monitoring.

### Backend Endpoints
| Endpoint | Method | Purpose |
|---|---|---|
| `GET /api/agent/status` | REST | Return agent state, model, provider, usage |
| `GET /api/agent/doctor` | REST | Run diagnostics and return results |
| `GET /api/agent/logs` | REST | Return recent log entries |
| `GET /api/agent/sessions` | REST | List past sessions |
| `GET /api/agent/usage` | REST | Return token usage and cost data |
| `POST /api/agent/cron` | REST | Manage cron jobs |

### GUI Files to Create
| File | Purpose |
|---|---|
| `gui/src/pages/dashboard.js` | Main dashboard with status, usage, recent sessions |
| `gui/src/panels/settings/doctor.js` | Diagnostics panel |
| `gui/src/panels/settings/logs.js` | Log viewer with filtering |
| `gui/src/panels/settings/cron.js` | Cron job manager |

### Source CLI Files
- `caspian_cli/status.py` — Agent status display
- `caspian_cli/doctor.py` — Diagnostics checks
- `caspian_cli/logs.py` — Log viewing
- `caspian_cli/cron.py` — Cron job management
- `caspian_cli/debug.py` — Debug utilities
- `agent/account_usage.py` — Usage tracking

### Crosscheck Criteria
- [ ] Dashboard shows real-time agent status
- [ ] Doctor runs all checks and displays results
- [ ] Log viewer shows filterable entries
- [ ] Usage panel shows token counts and estimated cost

---

## Phase 9H: Cleanup & Deletion

### Goal
After all UI functionality is verified, remove the CLI and other unnecessary parts.

### Files/Directories to DELETE

#### CLI Layer (fully replaced by GUI)
| Path | Reason |
|---|---|
| `caspian_cli/main.py` | CLI entry point → replaced by web UI |
| `caspian_cli/commands.py` | CLI command dispatch → replaced by REST API |
| `caspian_cli/setup.py` | Setup wizard → replaced by settings UI |
| `caspian_cli/banner.py` | CLI ASCII art banner |
| `caspian_cli/curses_ui.py` | Terminal curses menus |
| `caspian_cli/skin_engine.py` | CLI theme/skin system |
| `caspian_cli/colors.py` | CLI color codes |
| `caspian_cli/cli_output.py` | CLI print helpers |
| `caspian_cli/tips.py` | CLI startup tips |
| `caspian_cli/completion.py` | Shell tab-completion |
| `caspian_cli/fallback_cmd.py` | CLI fallback commands |
| `caspian_cli/relaunch.py` | CLI self-update/relaunch |
| `caspian_cli/uninstall.py` | CLI uninstaller |
| `caspian_cli/pty_bridge.py` | PTY bridge for CLI |
| `caspian_cli/browser_connect.py` | CLI browser connect flow |
| `caspian_cli/clipboard.py` | CLI clipboard integration |
| `caspian_cli/dump.py` | CLI session dump |
| `caspian_cli/oneshot.py` | CLI one-shot mode |
| `cli.py` | Root CLI entry point |
| `rl_cli.py` | RL training CLI |

#### Keep/Refactor (extract backend logic, delete CLI wrappers)
| Path | Action |
|---|---|
| `caspian_cli/config.py` | **KEEP** — core config logic (load/save/merge) |
| `caspian_cli/auth.py` | **KEEP** — auth logic (OAuth, API key mgmt) |
| `caspian_cli/auth_commands.py` | **DELETE** — CLI wrappers around auth.py |
| `caspian_cli/model_switch.py` | **KEEP** — model switching logic |
| `caspian_cli/models.py` | **KEEP** — model listing logic |
| `caspian_cli/providers.py` | **KEEP** — provider listing |
| `caspian_cli/tools_config.py` | **KEEP** — tool config schema |
| `caspian_cli/plugins.py` | **KEEP** — plugin discovery logic |
| `caspian_cli/plugins_cmd.py` | **DELETE** — CLI wrapper |
| `caspian_cli/skills_hub.py` | **KEEP** — hub search/install logic |
| `caspian_cli/doctor.py` | **KEEP** — diagnostic checks |
| `caspian_cli/cron.py` | **KEEP** — cron logic |
| `caspian_cli/voice.py` | **KEEP** — TTS provider logic |
| `caspian_cli/mcp_config.py` | **KEEP** — MCP config logic |
| `caspian_cli/status.py` | **KEEP** — status data collection |
| `caspian_cli/logs.py` | **KEEP** — log reading logic |
| `caspian_cli/debug.py` | **KEEP** — debug utilities |
| `caspian_cli/profiles.py` | **KEEP** — profile management |
| `caspian_cli/memory_setup.py` | **KEEP** — memory provider setup |
| `caspian_cli/checkpoints.py` | **KEEP** — checkpoint logic |
| `caspian_cli/goals.py` | **KEEP** — goal tracking |
| `caspian_cli/hooks.py` | **KEEP** — hook system |
| `caspian_cli/env_loader.py` | **KEEP** — env loading |
| `caspian_cli/callbacks.py` | **KEEP** — callback logic |

#### Other Deletions
| Path | Reason |
|---|---|
| `tui_gateway/` | Terminal UI gateway — replaced by web gateway |
| `caspian` (shell script) | CLI launcher script |
| `scripts/` | CLI-related scripts (audit individually) |

### Crosscheck Criteria
- [ ] All GUI pages function identically to their CLI counterparts
- [ ] `python ai_orchestrator.py` starts the full system (no CLI needed)
- [ ] No import errors after deletion
- [ ] Gateway can be started/stopped from GUI
- [ ] Auth flow works end-to-end from GUI
- [ ] All tools remain functional via WebSocket commands

---

## Execution Order

```mermaid
gantt
    title Caspian GUI Migration
    dateFormat X
    axisFormat %s
    section Foundation
    9A Auth & Onboarding    :a1, 0, 2
    Router & Page System    :a2, 0, 1
    section Configuration
    9B Settings Dashboard   :b1, after a1, 2
    9C Provider/Model Mgmt  :c1, after a1, 2
    section Tools & Skills
    9D Tool Configuration   :d1, after b1, 2
    9E Skills Hub & Plugins :e1, after b1, 2
    section Runtime
    9F Gateway & Platforms  :f1, after c1, 2
    9G Agent Controls       :g1, after d1, 2
    section Cleanup
    9H CLI Deletion         :h1, after g1, 1
```

> **Note:** Each phase has its own `phase9X_crosscheck.py` validation script. The other AI will implement each phase; this AI will crosscheck when done.
