# Agent Society

Portable multi-agent harness with isolated **work vs personal** workspaces, persistent **SQLite FTS5 memory**, **automatic existing-CLI memory analysis**, **interactive option-picker `/interview` onboarding**, **CLI-to-server handover prompts**, **Claude Left-Panel Agent View**, and a **universal terminal left-panel UI** across **Claude Code (`claude`)**, **OpenAI Codex CLI (`codex`)**, **Antigravity (`agy`)**, and **shared Linux server CLIs**.

## 2-Step Quick Start

```bash
git clone https://github.com/Deady007/agent-society.git
cd agent-society
claude                # Or run `agy .`, `codex`, or `./setup.sh` in terminal
```

Opening the repo in **Antigravity (`agy`)** or **Claude Code (`claude`)** triggers CLI-native discovery automatically — or invoke **`/interview`** / **`/setup`** anytime for interactive option pickers (`ask_question` in `agy`, `AskUserQuestion` in `claude`).

Then launch the **CLI-appropriate Agent View** (auto-detected from environment or `--cli`):

```bash
# Auto-adapts: opens `agy agentview` under Antigravity, `claude agents` under Claude, or terminal panel elsewhere
./bin/society view

# Antigravity native Agent View or Web Hub sidebar:
./bin/society view --cli agy       # runs `agy agentview` (`--split` opens `agy --hub`)

# Claude Code side-by-side tmux split (left = Agent View, right = active agent chat):
./bin/society view --split

# Universal localhost Web Sidebar Hub or Terminal 2-Pane Left Panel:
./bin/society hub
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

- **Built-In Dashboard, Notice Board & Slash Commands (`/dashboard`, `/board`, `/tasks`, `/integrations`):** Manage unified checklists (`ops/NOW.md`), scoped Notice Board pins (`state/board.json`), FTS5 search, and Bridge MCP connectors from inside any CLI via `/dashboard` / `/board` / `/tasks`, terminal keyboard shortcuts (`./bin/society dash`), or the 4-tab Web Dashboard (`./bin/society hub`).

## Documentation Index

Deep-dive docs live under `docs/` and CLI root guides:
- **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** — 6-agent architecture, FTS5 scoping, and module map
- **[docs/CLI_COMPATIBILITY.md](docs/CLI_COMPATIBILITY.md)** — Native parity across `agy`, `claude`, `codex`, and server shells
- **[docs/AGENTS_CATALOG.md](docs/AGENTS_CATALOG.md)** — Role playbooks, built-in skills, and guardrails per agent
- **[docs/SKILLS_AND_MEMORY.md](docs/SKILLS_AND_MEMORY.md)** — Discovery noise filtering, safe skill inheritance, and recall
- **[docs/REFERENCED_REPOS.md](docs/REFERENCED_REPOS.md)** — Linking existing sibling repos (`--link-existing`) and `referenced_repos`
- Root guides: **[GEMINI.md](GEMINI.md)** (`agy`) · **[CLAUDE.md](CLAUDE.md)** (`claude`) · **[AGENTS.md](AGENTS.md)** (`codex`)

## Linking Existing Workspaces & Referenced Repos

Already maintain `~/atlas`, `~/scout`, or separate codebase/notes repositories?
- **Auto-link existing sibling workspaces during setup:** `./bin/society init --non-interactive --link-existing` (never overwrites existing `ops/NOW.md`, `GEMINI.md`, or `Hub.md` without `--force`).
- **Link a primary workspace or extra referenced repo anytime:**
  ```bash
  ./bin/society link --agent atlas --repo ~/atlas --primary
  ./bin/society link --agent atlas --repo ~/work/api-service
  ./bin/society link --list
  ./bin/society unlink --agent atlas --repo ~/work/api-service
  ```
- Referenced repo docs stay strictly isolated inside that agent's FTS5 scope (`atlas` stays separated from `personal` agents).

## CLI Command Reference

| Command | Purpose |
| :--- | :--- |
| `./bin/society discover` | Analyze existing Claude, Antigravity, Codex, Git, and sibling repos read-only |
| `./setup.sh` | Interactive option wizard (`--quick`, `--force`, `--cli`, `--link-existing`, `--server`) |
| `./bin/society view` | CLI-native Agent View (`agy agentview`, `claude agents`, `--split`, `--cli hub`) |
| `./bin/society hub` | Open unified 4-tab Web Dashboard + Side Agent View (`http://127.0.0.1:4410`) |
| `./bin/society dash` | Open inbuilt terminal dashboard (`1-4` tabs, `a` add, `x` toggle, `p` promote, `--snapshot`) |
| `./bin/society tasks` | Manage Markdown tasks in `ops/NOW.md` (`--add`, `--done`, `--reopen`, `--scope`) |
| `./bin/society board` | Manage scoped Virtual Notice Board pins (`--add`, `--move`, `--promote`, `--done`) |
| `./bin/society integrations` | Inspect Bridge MCP connectors matrix across `work` and `personal` scopes |
| `./bin/society panel` | Open 2-pane terminal left-panel switcher (`--snapshot` for text preview) |
| `./bin/society run --agent <name> --cli <auto\|agy\|claude\|codex>` | Open one agent directly |
| `./bin/society init` | Scriptable onboarding (`--non-interactive`, `--cli`, `--link-existing`, `--install-agy`, `--force`) |
| `./bin/society link` / `unlink` | Attach or remove a `--primary` workspace override or `referenced_repos` |
| `./bin/society handover-prompt` | Print the universal CLI-to-server handover prompt |
| `./bin/society import-handover <file>` | Import handover JSON/Markdown (`--allow-redaction`, `--force`) |
| `./bin/society adapters` | Regenerate Claude, Codex, and Antigravity bindings (`--install-agy`) |
| `./bin/society query "<terms>" --scope <work\|personal>` | Search isolated FTS5 memory |
| `./bin/society doctor` | Validate adapters, linked repos, `bgIsolation`, and secret hygiene |
| `./bin/society sync-git --repo <path>` | Sync clean per-agent branches into a private git repo |

## Running Tests

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

## Security Model

- `config/society.json`, `config/mcp_registry.json`, `workspaces/`, and `state/` stay gitignored.
- Work MCP tokens and `state/memory/work-projects.md` are never exposed to `personal` workspaces.
- `core/secret_guard.py` scrubs common token patterns before indexing or handover import and blocks raw secret leaks during `doctor` and `sync-git`.
