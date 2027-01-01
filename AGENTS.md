# Agent Society (Codex & Universal Agent Guide)

Welcome to **Agent Society** (`atlas`, `scout`, `penny`, `nirvana`, `studio`, `bridge`), a cross-CLI harness adapting natively to **Antigravity (`agy`)**, **Claude Code (`claude`)**, **Codex CLI (`codex`)**, and **shared Linux servers**.

## Documentation Map

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Workspace isolation and scoped SQLite FTS5 memory
- [docs/CLI_COMPATIBILITY.md](docs/CLI_COMPATIBILITY.md) — Behavior across `agy`, `claude`, `codex`, and shells
- [docs/AGENTS_CATALOG.md](docs/AGENTS_CATALOG.md) — Playbooks for all 6 agents
- [docs/SKILLS_AND_MEMORY.md](docs/SKILLS_AND_MEMORY.md) — Auto-discovery and safe skill inheritance
- [docs/REFERENCED_REPOS.md](docs/REFERENCED_REPOS.md) — Linking existing workspaces and `referenced_repos`
- [GEMINI.md](GEMINI.md) · [CLAUDE.md](CLAUDE.md)

## Setup & Repo Linking

- Initialize interactively or with flags: `./setup.sh` or `./bin/society init --non-interactive --cli <auto|agy|claude|codex> ...` (add `--link-existing` to wire existing `~/{atlas,scout,...}` repos directly)
- Attach code or documentation repos to an agent's FTS5 scope: `./bin/society link --agent atlas --repo ~/path/to/repo`

## Launching

- **CLI-Adaptive Agent View:** `./bin/society view` (`agy agentview` in Antigravity, `claude agents` in Claude Code, curses left panel otherwise)
- **Universal Left-Panel Console / Web Hub:** `./bin/society panel` · `./bin/society hub`
- **Single Agent:** `./bin/society run --agent <name> --cli <auto|agy|codex|claude|gemini>`
- **Scoped Memory Recall:** `./bin/society query "<terms>" --scope <work|personal>`

Keep work secrets, work skills, and `atlas` repos strictly separated from personal agents (`scout`, `penny`, `nirvana`, `studio`, `bridge`).
