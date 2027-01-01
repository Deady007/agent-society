# Agent Society (Antigravity `agy` Root Guide)

You are inside **Agent Society**, a cross-CLI 6-agent harness (`atlas`, `scout`, `penny`, `nirvana`, `studio`, `bridge`) supporting **Antigravity (`agy`)**, **Claude Code (`claude`)**, **OpenAI Codex CLI (`codex`)**, and **shared Linux servers**.

## Repository Documentation Map

Read these docs for full system context:
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — 6-agent layout, work vs personal isolation, and SQLite FTS5 memory engine
- [docs/CLI_COMPATIBILITY.md](docs/CLI_COMPATIBILITY.md) — Parity matrix across Antigravity (`agy`), Claude Code (`claude`), Codex CLI (`codex`), and server shells
- [docs/AGENTS_CATALOG.md](docs/AGENTS_CATALOG.md) — Detailed responsibilities and default workflows for all `6` agents
- [docs/SKILLS_AND_MEMORY.md](docs/SKILLS_AND_MEMORY.md) — Auto-discovery, safe skill inheritance, and secret scrubbing
- [docs/REFERENCED_REPOS.md](docs/REFERENCED_REPOS.md) — Linking existing workspaces and code/doc repositories (`referenced_repos`)

## First-Run Onboarding Flow in Antigravity (`agy`)

When `config/society.json` is missing or `"onboarded": false` (or when `/interview` / `/setup` runs):

1. Inspect existing CLI memory & existing sibling repos (`~/atlas`, etc.) read-only:
   ```bash
   python3 ./bin/society.py discover --json
   ```
2. Use **`ask_question`** to show clickable options pre-filled from detected context instead of dumping long text prompts (ask whether to link existing sibling repos like `~/atlas` cleanly via `--link-existing`, confirm `Name`, `Work focus`, `Personal goals`, and primary CLI).
3. Save and install native CLI bindings in one command:
   ```bash
   ./bin/society init --non-interactive \
     --cli agy \
     --name "<Name>" \
     --style "<Style>" \
     --work-summary "<Role>" \
     --work-tasks "<Task 1; Task 2>" \
     --personal-goals "<Goal 1; Goal 2>" \
     --confidential "<Private names>"
     # Add --link-existing if existing workspace repos (~/<agent>) should be linked directly

   ./bin/society doctor
   ```

## Launching in Antigravity (`agy`)

- Open native Agent View: `./bin/society view --cli agy` (runs `agy agentview`; inside `agy`, press `Alt + [` to toggle Agent View)
- Open Antigravity Web Hub sidebar: `agy --hub`
- Open a single agent in its workspace: `./bin/society run --agent atlas --cli agy`
- Link extra code/docs repositories to an agent's search scope: `./bin/society link --agent atlas --repo ~/path/to/repo`

## Strict Isolation Rule

- Never share `atlas` credentials, work skills, work memory (`work-projects.md`), or work-referenced repositories with personal agents (`scout`, `penny`, `nirvana`, `studio`, `bridge`).
