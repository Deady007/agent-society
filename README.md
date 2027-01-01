# Agent Society

Portable multi-agent harness with isolated **work vs personal** workspaces, persistent **SQLite FTS5 memory**, interactive **first-run onboarding**, **CLI-to-server handover prompts**, and native **cross-CLI adapters** for **Antigravity (`agy`)**, **Claude Code (`claude`)**, **OpenAI Codex CLI (`codex`)**, and **shared Linux server CLIs**.

## Why Agent Society?

1. **Clear Separation of Concerns (6 Specialized Agents):**
   - `atlas` (`work` scope): daily planning, issue specs, stakeholder updates, work MCP connectors.
   - `scout` (`personal` scope): job search, confidential resume prep, mock interviews.
   - `penny` (`personal` scope): monthly budgeting, runway math, savings plans.
   - `nirvana` (`personal` scope): reading notes, deep research, interactive study guides.
   - `studio` (`personal` scope): content formats, daily learning logs, public-safe storytelling.
   - `bridge` (`personal` scope): generates and validates `CLAUDE.md`, `AGENTS.md`, `.mcp.json`, `.claude/settings.json`, `.codex/config.toml`, and enforces work-vs-personal token isolation.
2. **One Brain Across Every CLI:** Write your workspace context once; `bridge` renders native adapters for Antigravity, Claude Code, Codex CLI, and plain POSIX server shells.
3. **Strict Isolation & Secret Hygiene:** Work MCP tokens and `work_memory` stay strictly locked inside `work` agents (`atlas`). Personal agents never see work memory or work tokens, and `.mcp.json`, `.codex/`, `.claude/settings.local.json`, and `*.db` stay `.gitignore`d.
4. **Zero-Friction Onboarding & CLI Handover:** New users get a 5-question interview on first `SessionStart` (or `./bin/society init`), plus a universal copy-paste prompt (`./bin/society handover-prompt`) to extract context from their existing CLI into a shared server CLI.

## Requirements

- Python **3.11+** (uses stdlib only: `sqlite3` FTS5, `tomllib`, `json`, `re`, `argparse` — zero `pip install` needed).
- `git` (optional, for per-agent private context backup branches via `sync-git`).

## Quick Start (Local Machine)

```bash
git clone https://github.com/Deady007/agent-society.git
cd agent-society
chmod +x bin/society bin/society.py

# Option 1: Interactive 10-question terminal setup
./bin/society init

# Option 2: Or inspect the first-run interview / handover prompts
./bin/society onboard --show-prompt
./bin/society handover-prompt

# Verify adapters, JSON/TOML syntax, and secret hygiene
./bin/society doctor
```

## Shared Server CLI Setup (Multi-User Safe)

On a shared Linux box, clone the repo once (e.g. `/opt/agent-society`) and set a per-user `AGENT_SOCIETY_HOME` (or `--root`) so teammates never share memory databases, `.mcp.json` secrets, or hot state:

```bash
export AGENT_SOCIETY_HOME="$HOME/.agent-society"

# Generate the handover prompt to run inside your old laptop CLI:
/opt/agent-society/bin/society handover-prompt

# On the shared server, import your redacted handover bundle:
/opt/agent-society/bin/society import-handover handover.md --allow-redaction
/opt/agent-society/bin/society doctor

# Launch an agent in whichever CLI is installed on the server:
/opt/agent-society/bin/society run --agent atlas --cli claude
/opt/agent-society/bin/society run --agent scout --cli codex
```

## Generated Per-Workspace Adapters

Running `./bin/society adapters` creates and validates inside each workspace under `$AGENT_SOCIETY_HOME/workspaces/<agent>/`:

- `GUIDE.md` & `GEMINI.md` — canonical agent rules and playbooks
- `CLAUDE.md` & `.claude/settings.json` — Claude Code entrypoint + `SessionStart` / `UserPromptSubmit` / `PostToolUse` hooks
- `AGENTS.md` & `.codex/config.toml` — Codex / universal agent entrypoint + TOML MCP bindings
- `.mcp.json` (gitignored) — isolated per-scope MCP servers loaded from `config/mcp_registry.json`
- `.gitignore` — blocks `.mcp.json`, `.codex/`, `.claude/settings.local.json`, `.env*`, and `*.db`
- `state/antigravity/agents/<agent>/agent.md` & `state/antigravity/hooks.json` — Antigravity agent & lifecycle hook definitions

## CLI Reference

| Command | Purpose |
| :--- | :--- |
| `./bin/society init` | Interactive onboarding (`--non-interactive`, `--server` supported) |
| `./bin/society onboard` | Re-run interview or `--show-prompt` |
| `./bin/society handover-prompt` | Print the universal CLI-to-server handover prompt |
| `./bin/society import-handover <file>` | Parse and import handover JSON/Markdown (`--allow-redaction` scrubs secrets) |
| `./bin/society adapters` | Regenerate and validate Claude Code, Codex, and Antigravity configs |
| `./bin/society index --scope all` | Build or refresh local SQLite FTS5 index |
| `./bin/society query "<terms>" --scope personal` | Query memory inside isolated scope (`work` or `personal`) |
| `./bin/society hook <SessionStart\|PreInvocation\|PostToolUse>` | Run lifecycle hook JSON from stdin |
| `./bin/society run --agent <name> --cli <auto\|claude\|codex\|agy>` | Open workspace with selected CLI |
| `./bin/society doctor` | Verify adapters, TOML/JSON validity, and secret scan |
| `./bin/society sync-git --repo <path>` | Snapshot clean files into per-agent branches of a private git repo |

## Running Tests

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

## Security Model

- `config/society.json`, `config/mcp_registry.json`, `workspaces/`, and `state/` are gitignored in this repository so personal data is never pushed back to the template repo.
- `core/secret_guard.py` automatically strips common token patterns before indexing text into FTS5 or importing handovers (with `--allow-redaction`), and blocks secret leaks during `doctor` and `sync-git`.
