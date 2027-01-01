# Agent Society

Portable multi-agent harness with isolated **work vs personal** workspaces, persistent **SQLite FTS5 memory**, interactive **30-second setup**, **CLI-to-server handover prompts**, **Claude Left-Panel Agent View**, and a **universal terminal left-panel UI** across **Claude Code (`claude`)**, **OpenAI Codex CLI (`codex`)**, **Antigravity (`agy`)**, and **shared Linux server CLIs**.

## 2-Step Quick Start

```bash
git clone https://github.com/Deady007/agent-society.git
cd agent-society
./setup.sh            # 5 simple prompts (or `./setup.sh --quick --enable-agent-view`)
```

Then launch the **left panel**:

```bash
# Option A: Native Claude Code Left-Panel Agent View (boots agents + opens `claude agents`)
./bin/society view

# Option B: Universal Terminal Left-Panel UI (works on SSH servers, Codex, Gemini, Claude, or shell)
./bin/society panel
```

Or open `claude` right inside the cloned folder — `.claude/settings.json` and `.claude/agents/*.md` are pre-wired so onboarding and all 6 subagents work immediately!

## The 6 Isolated Agents

| Agent | Scope | Focus |
| :--- | :--- | :--- |
| `atlas` | `work` | Daily planning, stakeholder updates, work deliverables, work MCP tools |
| `scout` | `personal` | Job search, confidential resume prep, mock interviews |
| `penny` | `personal` | Monthly budget, emergency runway, debt payoff, local CSV summaries |
| `nirvana` | `personal` | Reading queue, mental models, visual study guides |
| `studio` | `personal` | Content formats, daily learning logs, public-safe storytelling |
| `bridge` | `personal` | Cross-CLI adapters (`CLAUDE.md`, `AGENTS.md`, `.mcp.json`, `.codex/config.toml`) & strict isolation |

## Claude Code Agent View & Worktree Isolation

- Every generated `.claude/settings.json` sets `"worktree": {"bgIsolation": "none"}` so `claude --bg` sessions edit their real `workspaces/<agent>/` directory instead of creating git worktrees that miss gitignored workspaces.
- Both `SessionStart`, `UserPromptSubmit`, and `PostToolUse` hooks natively return Claude Code's `hookSpecificOutput.additionalContext` (`--client claude`) AND Antigravity's `injectSteps` (`--client antigravity`).
- Pass `--enable-agent-view` (during `setup`, `init`, or `view`) to set `"defaultToAgentsView": true` in `~/.claude/settings.json` so plain `claude` opens the left-panel Agent View automatically.
- Want only 1–2 background agents running to conserve quota? Run `./bin/society view --agents atlas,scout`.

## Shared Server Setup & Handover From Another CLI

When moving context from your normal laptop CLI to another machine or a shared Linux server:

```bash
# 1. Print the handover prompt and run it inside your current CLI:
./bin/society handover-prompt

# 2. On the shared server (isolated per Linux user via AGENT_SOCIETY_HOME):
export AGENT_SOCIETY_HOME="$HOME/.agent-society"
./bin/society import-handover handover.md --allow-redaction --enable-agent-view
./bin/society doctor
./bin/society panel
```

## CLI Command Reference

| Command | Purpose |
| :--- | :--- |
| `./setup.sh` | Fast interactive setup (`--quick`, `--server`, `--enable-agent-view`) |
| `./bin/society view` | Boot background agents and open Claude Code Agent View (`claude agents`) |
| `./bin/society panel` | Open 2-pane terminal left-panel switcher (`--snapshot` for text preview) |
| `./bin/society run --agent <name> --cli <auto\|claude\|codex\|agy>` | Open one agent directly |
| `./bin/society init` | Scriptable non-interactive onboarding (`--non-interactive`) |
| `./bin/society handover-prompt` | Print the universal CLI-to-server handover prompt |
| `./bin/society import-handover <file>` | Import handover JSON/Markdown (`--allow-redaction` scrubs tokens) |
| `./bin/society adapters` | Regenerate Claude, Codex, and Antigravity configs |
| `./bin/society query "<terms>" --scope <work\|personal>` | Search isolated FTS5 memory |
| `./bin/society doctor` | Validate adapters, JSON/TOML, `bgIsolation`, and secret hygiene |
| `./bin/society sync-git --repo <path>` | Sync clean per-agent branches into a private git repo |

## Running Tests

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

## Security Model

- `config/society.json`, `config/mcp_registry.json`, `workspaces/`, and `state/` stay gitignored.
- Work MCP tokens and `state/memory/work-projects.md` are never exposed to `personal` workspaces.
- `core/secret_guard.py` scrubs common token patterns before indexing or handover import and blocks raw secret leaks during `doctor` and `sync-git`.
