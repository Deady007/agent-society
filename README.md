# Agent Society

Portable multi-agent harness with isolated **work vs personal** workspaces, persistent **SQLite FTS5 memory**, first-run **6-question onboarding**, **CLI-to-server handover prompts**, **Claude Left-Panel Agent View**, and a **universal terminal left-panel UI** across **Claude Code (`claude`)**, **OpenAI Codex CLI (`codex`)**, **Antigravity (`agy`)**, and **shared Linux server CLIs**.

## 2-Step Quick Start

```bash
git clone https://github.com/Deady007/agent-society.git
cd agent-society
./setup.sh            # 6 quick questions (Enter accepts defaults; global Agent View defaults to No)
```

Then open the **left panel**:

```bash
# Option A: Native Claude Code Left-Panel Agent View (boots agents once + opens `claude agents`)
./bin/society view

# Option B: Universal Terminal Left-Panel UI (works on SSH servers, Codex, Gemini, Claude, or shell)
./bin/society panel
```

Or run `claude` straight inside the cloned folder — hooks, subagents, and onboarding prompt immediately!

## For AI Assistants Setting Up This Repo (`Claude`, `Codex`, `Antigravity`)

- Everything works cleanly with Python **3.11+ stdlib only** (`zero pip install`).
- Claude hooks (`hookSpecificOutput.additionalContext`), Antigravity hooks (`injectSteps`), `worktree.bgIsolation: "none"`, and `.claude/agents/*.md` are already built and verified — **do not patch hooks or create scratchpad temp files**.
- When `config/society.json` is missing or `"onboarded": false`, immediately ask the **6 numbered questions** in [ONBOARDING_INTERVIEW.md](prompts/ONBOARDING_INTERVIEW.md), then run:

```bash
./bin/society init --non-interactive \
  --name "<Name>" \
  --style "<Style>" \
  --work-summary "<Role>" \
  --work-tasks "<Task 1; Task 2>" \
  --personal-goals "<Goal 1; Goal 2>" \
  --confidential "<Private names>"
  # Add --enable-agent-view ONLY if user chose Yes to changing global ~/.claude/settings.json
./bin/society doctor
./bin/society view --boot-only
```

- Tell the user to open **`./bin/society view`** (or `claude agents --cwd .`) for the Left Panel, or **`./bin/society panel`** on any shell.

## The 6 Isolated Agents

| Agent | Scope | Focus |
| :--- | :--- | :--- |
| `atlas` | `work` | Daily planning, stakeholder updates, work deliverables, work MCP tools |
| `scout` | `personal` | Job search, confidential resume prep, mock interviews |
| `penny` | `personal` | Monthly budget, emergency runway, debt payoff, local CSV summaries |
| `nirvana` | `personal` | Reading queue, mental models, visual study guides |
| `studio` | `personal` | Content formats, daily learning logs, public-safe storytelling |
| `bridge` | `personal` | Cross-CLI adapters (`CLAUDE.md`, `AGENTS.md`, `.mcp.json`, `.codex/config.toml`) & strict isolation |

## Safety Guarantees

- **Safe Reruns:** Running `setup`, `init`, or `import-handover` never overwrites an existing setup or `workspaces/*/ops/NOW.md` unless you explicitly pass `--force`.
- **Safe Global Settings:** If `~/.claude/settings.json` has invalid JSON (for example a trailing comma), `--enable-agent-view` stops with an error instead of replacing your file.
- **No Duplicate `view` Sessions:** `./bin/society view` tracks booted agents per host session so rerunning `view` does not spawn duplicates (use `--respawn` to force a fresh spawn).
- **Clean Errors:** Common mistakes (`run` before `setup`, `view` before `setup`, `panel` without a terminal, or closed stdin) print a concise error message with no Python traceback.

## Claude Code Agent View & Worktree Isolation

- Every generated `.claude/settings.json` sets `"worktree": {"bgIsolation": "none"}` so `claude --bg` sessions edit their real `workspaces/<agent>/` directory instead of creating git worktrees that miss gitignored workspaces.
- Both `SessionStart`, `UserPromptSubmit`, and `PostToolUse` hooks natively return Claude Code's `hookSpecificOutput.additionalContext` (`--client claude`) AND Antigravity's `injectSteps` (`--client antigravity`).
- Only pass `--enable-agent-view` if you want plain `claude` to open Agent View globally across all projects (`defaultToAgentsView=true` in `~/.claude/settings.json`).
- Want only 1–2 background agents running to conserve quota? Run `./bin/society view --agents atlas,scout`.

## Shared Server Setup & Handover From Another CLI

When moving context from your normal laptop CLI to another machine or a shared Linux server:

```bash
# 1. Print the handover prompt and run it inside your current CLI:
./bin/society handover-prompt

# 2. On the shared server (isolated per Linux user via AGENT_SOCIETY_HOME):
export AGENT_SOCIETY_HOME="$HOME/.agent-society"
./bin/society import-handover handover.md --allow-redaction
./bin/society doctor
./bin/society panel
```

## CLI Command Reference

| Command | Purpose |
| :--- | :--- |
| `./setup.sh` | Fast interactive setup (`--quick`, `--force`, `--server`, `--enable-agent-view`) |
| `./bin/society view` | Boot background agents once and open Claude Agent View (`--boot-only`, `--respawn`) |
| `./bin/society panel` | Open 2-pane terminal left-panel switcher (`--snapshot` for text preview) |
| `./bin/society run --agent <name> --cli <auto\|claude\|codex\|agy>` | Open one agent directly |
| `./bin/society init` | Scriptable onboarding (`--non-interactive`, `--force`) |
| `./bin/society handover-prompt` | Print the universal CLI-to-server handover prompt |
| `./bin/society import-handover <file>` | Import handover JSON/Markdown (`--allow-redaction`, `--force`) |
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
