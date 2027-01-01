# Agent Society

Portable multi-agent harness with isolated **work vs personal** workspaces, persistent **SQLite FTS5 memory**, **automatic existing-CLI memory analysis**, **interactive option-picker `/interview` onboarding**, **CLI-to-server handover prompts**, **Claude Left-Panel Agent View**, and a **universal terminal left-panel UI** across **Claude Code (`claude`)**, **OpenAI Codex CLI (`codex`)**, **Antigravity (`agy`)**, and **shared Linux server CLIs**.

## 2-Step Quick Start

```bash
git clone https://github.com/Deady007/agent-society.git
cd agent-society
claude                # Or run `./setup.sh` in terminal; analyzes existing CLI memory & asks interactive options!
```

Inside Claude Code, opening the repo triggers first-run discovery automatically — or type **`/interview`** / **`/setup`** anytime to get interactive option choices right under the prompt bar (`AskUserQuestion`).

Then open the **left / side panel**:

```bash
# Option A: Always-visible Side-by-Side View (requires tmux: left = Agent View, right = active agent chat)
./bin/society view --split

# Option B: Native Claude Code Agent View (press Space for side peek panel, Enter for full chat)
./bin/society view

# Option C: Antigravity-style Web Sidebar Hub (permanent Left Agent View + right workspace chat/logs)
./bin/society hub

# Option D: Universal Terminal 2-Pane Left-Panel UI (works on SSH servers, Codex, Gemini, Claude, or shell)
./bin/society panel
```

- **Ready-to-Go Skills (`workspaces/<agent>/.claude/skills/` & `.agents/skills/`):** Each agent receives built-in workflow skills (`daily-plan`, `eod-wrap`, `story-writing`, `draft-comms`, `career-prep`, `budget-runway`, `study-map`, `creator-pipeline`, `cli-sync`) AND inherits your existing compatible skills from `~/.claude/skills/`, `~/.agents/skills/`, `~/.gemini/config/skills/`, and sibling workspaces (strictly keeping work-only skills locked inside `atlas`). Pass `--no-inherit-skills` to use built-in skills only.

## Auto-Discovery + Option-Picker Interview

When setting up inside **Claude Code** or **Antigravity**:

1. **Reads existing CLI context safely (read-only):** `./bin/society discover` checks non-secret Markdown and config files across `~/.claude/`, `~/.gemini/`, `~/.codex/`, and `Git` (never secret files, always scrubbing token patterns) to pre-fill your name, timezone, style, active work hints, personal goals, and existing subagents.
2. **Prompts with native UI options instead of raw text walls:** `.claude/skills/interview/SKILL.md` (`/interview`), `.claude/skills/setup/SKILL.md` (`/setup`), and `SessionStart` hooks instruct the assistant to use `AskUserQuestion` (Claude Code) or `ask_question` (Antigravity) so you pick detected defaults or type custom answers in `Other` right below the prompt bar.
3. **Saves in one clean command:** Joins multi-item values with `;` so commas inside sentences stay intact, writes isolated workspaces, verifies with `./bin/society doctor`, and pre-boots `view --boot-only`.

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
- **Safe Global Settings:** If `~/.claude/settings.json` has invalid JSON (for example a trailing comma), `--enable-agent-view` stops with an error instead of replacing your file. Global Agent View defaults to **No**.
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
| `./bin/society discover` | Analyze existing Claude, Antigravity, Codex, and Git context read-only |
| `./setup.sh` | Interactive option wizard (`--quick`, `--force`, `--server`, `--enable-agent-view`) |
| `./bin/society view` | Boot background agents once and open Claude Agent View (`--split` for tmux side-by-side, `--boot-only`, `--respawn`) |
| `./bin/society hub` | Start Antigravity-style localhost Side Agent View Web UI (`http://127.0.0.1:4410`) |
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
