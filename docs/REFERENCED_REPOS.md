# Linking Existing Workspaces & Referenced Repositories

Agent Society can either manage fresh workspaces under `workspaces/<agent>/` or connect directly to repositories you already maintain across machines.

## Mode A — Link Existing Agent Repositories (`workspace_path`)

If you already sync folders like `~/atlas`, `~/scout`, or `~/studio` on this machine:

```bash
# Link a single existing workspace repository as primary workspace for an agent:
./bin/society link --agent atlas --repo ~/atlas --primary

# Or automatically detect & link existing ~/{atlas,scout,penny,nirvana,studio,bridge} folders during setup:
./bin/society init --non-interactive --link-existing --name "Sam"
```

When an agent uses an external `workspace_path`:
- Existing `ops/NOW.md`, `GEMINI.md`, and `Hub.md` files are **never overwritten** unless `--force` is passed.
- CLI adapters (`CLAUDE.md`, `AGENTS.md`, `.claude/`, `.codex/`, `.mcp.json`) and skills are synced cleanly alongside your repo while ensuring `.gitignore` blocks `.mcp.json`, `.codex/`, and local secrets.
- `view`, `run`, `panel`, and `hub` open sessions inside that real repository path automatically.

## Mode B — Attach Referenced Code or Documentation Repos (`referenced_repos`)

If an agent should reference an external codebase or documentation repository without making it the workspace root:

```bash
./bin/society link --agent atlas --repo ~/work/api-service
./bin/society link --agent nirvana --repo ~/notes/systems-reading
```

What linking a referenced repo enables:
1. Stored cleanly under `config/society.json -> agents.<name>.referenced_repos`.
2. Markdown docs (`README.md`, `docs/*.md`, architectural notes up to bounded limits) inside each referenced repo are indexed into SQLite FTS5 strictly under that agent's scope (`atlas` stays isolated from `personal` agents).
3. Listed in the agent's `CLAUDE.md`, `AGENTS.md`, `GUIDE.md`, and `Hub.md` so any CLI opens with immediate awareness of where related code and docs live.
4. Works cleanly across Antigravity (`agy`), Claude Code (`claude`), Codex CLI (`codex`), and server shells.

To inspect or remove links:
```bash
./bin/society link --list
./bin/society unlink --agent atlas --repo ~/work/api-service
```
