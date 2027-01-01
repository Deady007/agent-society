# Cross-CLI Compatibility Guide

Agent Society detects the active CLI from environment variables (`ANTIGRAVITY_*` / `AGY_*`, `CLAUDECODE`, `CODEX_*`), `--cli` flags, or `config/society.json -> environment.primary_cli` so setup, skills, hooks, and views behave naturally in whichever CLI you run.

## Feature Parity Matrix

| Capability | Antigravity (`agy`) | Claude Code (`claude`) | Codex CLI (`codex`) | Shared Server / POSIX Shell |
| :--- | :--- | :--- | :--- | :--- |
| **Instruction File** | `GEMINI.md` + `GUIDE.md` + `~/.gemini/config/agents/<name>/agent.md` | Root & workspace `CLAUDE.md` + `.claude/agents/*.md` | Root & workspace `AGENTS.md` | `AGENTS.md` / `GUIDE.md` |
| **Lifecycle Hooks** | `injectSteps` via `~/.gemini/config/plugins/agent-society/hooks.json` | `hookSpecificOutput.additionalContext` via `.claude/settings.json` | Manual `./bin/society query` command in `AGENTS.md` | Shell wrappers / hooks |
| **Skills Path** | `.agents/skills/<skill>/SKILL.md` | `.claude/skills/<skill>/SKILL.md` | `.agents/skills/<skill>/SKILL.md` | `.agents/skills/` Markdown |
| **MCP Config** | `.mcp.json` / `.agents/mcp_config.json` (gitignored) | `.mcp.json` (gitignored) | `.codex/config.toml` (gitignored) | Env-scoped MCP registry |
| **Slash Workflows** | `/dashboard`, `/board`, `/tasks`, `/integrations` | `/dashboard`, `/board`, `/tasks`, `/integrations` | `.agents/skills/` prompts | `./bin/society dash\|board\|tasks` |
| **Agent Side View** | `./bin/society view --cli agy` (`agy agentview` / `Alt+[` / `agy --hub`) | `./bin/society view --split` (`tmux`) or `view` (`Space` peek) or `hub` | `./bin/society panel --cli codex` or `./bin/society dash` | `./bin/society dash` / `panel` / `hub` |
| **3D Notice Room** | `./bin/society room` (`:4747`, Squad dock links `agy agentview`) | `./bin/society room` (`:4747`, Squad dock links `view --split`) | `./bin/society room --snapshot` | `./bin/society room` (forward `:4747` over SSH) |
| **Interactive Questions** | `ask_question` picker UI | `AskUserQuestion` picker UI | Numbered option wizard (`./setup.sh`) | Numbered option wizard (`./setup.sh`) |

## Antigravity (`agy`) Specifics

1. **Global Agent & Plugin Wiring (`--install-agy`):**
   - When `agy` is detected or selected, Agent Society writes per-agent definitions under `state/antigravity/agents/<name>/agent.md` and installs them cleanly into `~/.gemini/config/agents/<name>/agent.md` (protecting pre-existing unmanaged agent files unless `--force` is passed).
   - If `~/.gemini/config/plugins/personal-memory/` is not already installed on the host, Agent Society installs `~/.gemini/config/plugins/agent-society/{plugin.json,hooks.json}` so `SessionStart`, `PreInvocation`, and `PostToolUse` run natively inside `agy`.
2. **Side-by-Side Agent View in `agy`:**
   - `./bin/society view --cli agy` launches `agy agentview` (or `agy --hub` with `--split`), and pressing **`Alt + [`** inside `agy` toggles the live Agent View sidebar directly.

## Claude Code (`claude`) Specifics

1. **Worktree Isolation Off (`bgIsolation: "none"`):** Background sessions edit workspace files directly instead of isolated git worktrees that miss gitignored folders.
2. **Side View Options:**
   - `./bin/society view --split` (uses `tmux` with mouse click pane switching: `claude agents` left pane + attached agent chat right pane).
   - `./bin/society view` (press `Space` on an agent row for side peek/reply, `Enter` to open full chat, `Left Arrow` on empty prompt to return).
   - `./bin/society hub` (localhost web sidebar matching Antigravity's left sidebar + live logs & chat).

## Codex CLI (`codex`) & Shared Servers

- Codex reads `AGENTS.md`, `.agents/skills/*/SKILL.md`, and `.codex/config.toml` directly inside each workspace.
- Multi-user shared Linux servers isolate per-user state via `export AGENT_SOCIETY_HOME="$HOME/.agent-society"` or `--root`.
