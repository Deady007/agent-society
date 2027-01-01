# Agent Society Architecture

Agent Society organizes workflows into **six role-focused workspaces** sharing one portable SQLite FTS5 memory engine, strict **work vs personal isolation**, and native adapters for every major terminal AI CLI.

## Design Goals

1. **Same Experience Across CLIs:** Write workspace rules, hot state (`ops/NOW.md`), referenced repos, and skills once; `adapters` renders native entrypoints for **Antigravity (`agy`)**, **Claude Code (`claude`)**, **Codex CLI (`codex`)**, and POSIX shells.
2. **Strict Work vs Personal Firewall:**
   - **Work scope (`atlas`):** Allowed to access work MCP servers, `state/memory/work-projects.md`, work-only skills, and work-referenced repositories.
   - **Personal scope (`scout`, `penny`, `nirvana`, `studio`, `bridge`):** Blocked from `work_memory`, work skills, work MCP configs, and `atlas` referenced repositories.
3. **Zero External Dependencies:** Runs purely on Python **3.11+ stdlib** (`sqlite3` with FTS5, `tomllib`, `json`, `http.server`, `curses`, `re`, `argparse`).
4. **Multi-User & Clean-Run Safe:** Runtime data lives under `--root` (or `$AGENT_SOCIETY_HOME`, defaulting to repo root). Template config, secrets, and user workspaces stay gitignored in public checkouts.

## Directory Layout

```text
agent-society/
├── bin/society.py              # Main CLI entrypoint
├── core/
│   ├── paths.py                # Resolves runtime root, workspace paths, referenced repos
│   ├── discovery.py            # Read-only scanner for ~/.claude, ~/.gemini, ~/.codex, Git, sibling repos & skills
│   ├── memory_engine.py        # Scoped SQLite FTS5 indexer & Antigravity/Claude hook handlers
│   ├── cli_adapters.py         # Generates CLAUDE.md, AGENTS.md, GEMINI/agy configs, .mcp.json, .codex/config.toml
│   ├── handover.py             # First-run wizard, CLI-to-server handover parser, workspace hydration
│   ├── panel.py                # CLI-aware view launcher (agy agentview / claude agents / tmux --split / curses TUI)
│   ├── board.py                # Unified ops/NOW.md tasklist, scoped Notice Board, and curses dashboard
│   ├── room.py                 # 3D White-Box Notice Board Room server & setup note collector (:4747)
│   ├── board_ui/               # Three.js interactive 3D white-box sticky-note room assets
│   ├── hub.py                  # Browser Side Agent View Web UI (`./bin/society hub`)
│   ├── secret_guard.py         # Regex scanner & redactor for API keys and tokens
│   └── sync_git.py             # Per-agent branch mirror for private context backup repos
├── agents/<name>/TEMPLATE.md   # Role playbooks injected into GUIDE.md
├── skills/<agent>/<skill>/     # Built-in portable SKILL.md workflows per workspace
├── docs/                       # Modular architecture, CLI parity, memory, and repo linking guides
├── prompts/                    # First-run interview & CLI-to-server handover prompts
└── tests/test_society.py       # Offline isolated unit & integration tests
```

## Memory Scoping Model (`SQLite FTS5`)

Every indexed document chunk carries a `scope` column in `chunks_fts`:
- `shared_personal`: `state/RULES.md`, `state/memory/user-profile.md`
- `work_memory`: `state/memory/work-projects.md`, `state/memory/work-board.md`, `state/memory/work-room.md`
- `<agent>`: Markdown under each enabled agent's workspace (`ops/`, `projects/`, `library/`, etc.) and its `referenced_repos` (`README.md`, `docs/`, Markdown notes).

When querying or firing `PreInvocation` / `UserPromptSubmit`:
- Active `work` agents read `{"shared_personal", "work_memory"} | work_agents`.
- Active `personal` agents read `{"shared_personal"} | personal_agents`.
- Every chunk passes through `secret_guard.redact()` before insertion into SQLite.
