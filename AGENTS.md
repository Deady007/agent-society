# Agent Society (Codex & Universal Agent Guide)

Welcome to **Agent Society** (`atlas`, `scout`, `penny`, `nirvana`, `studio`, `bridge`).

## Setup (First Time)

Run `./setup.sh` (or `./bin/society init --non-interactive ...`) to create `config/society.json`, isolated workspaces under `workspaces/`, cross-CLI configs (`CLAUDE.md`, `AGENTS.md`, `.mcp.json`, `.codex/config.toml`), and SQLite FTS5 `state/memory.db`.

## Launching

- **Universal Left-Panel Console:** `./bin/society panel`
- **Single Agent:** `./bin/society run --agent <name> --cli <auto|codex|claude|agy|gemini>`
- **Claude Left-Panel Agent View:** `./bin/society view`
- **Scoped Memory Recall:** `./bin/society query "<terms>" --scope <work|personal>`

Keep work secrets and `workspaces/atlas/` strictly separated from personal agents (`scout`, `penny`, `nirvana`, `studio`, `bridge`).
