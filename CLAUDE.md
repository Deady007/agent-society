# Agent Society (Claude Code Root Guide)

You are inside **Agent Society**, a 6-agent harness (`atlas`, `scout`, `penny`, `nirvana`, `studio`, `bridge`) with isolated work vs personal workspaces and SQLite FTS5 memory.

## First-Run Onboarding Rule (Read Carefully)

If `config/society.json` is missing or `"onboarded": false`, ask the user **5 short questions once** (let them press skip/default on anything):
1. Display name & reply style (default: short plain bullets).
2. Work role & top 1-2 active tasks (for `atlas`).
3. Personal goals (career `scout`, finance `penny`, learning `nirvana`, content `studio`).
4. Confidential company/client names that must NEVER appear in public repos or personal agents.
5. Should plain `claude` open the **Agent View left panel** automatically (`defaultToAgentsView=true` in `~/.claude/settings.json`)?

Then save in **ONE command** (never write temporary scratchpad files):
```bash
./bin/society init --non-interactive \
  --name "<Name>" \
  --style "<Style>" \
  --work-summary "<Role>" \
  --work-tasks "<Task 1, Task 2>" \
  --personal-goals "<Goal 1, Goal 2>" \
  --confidential "<Private names>" \
  --enable-agent-view   # include if user wants left-panel Agent View default on
```

Or tell the user they can run `./setup.sh` in a terminal for a 30-second interactive wizard.

## Launching the Left Panel & Agents

- **Claude Agent View (left panel):**
  - Run `./bin/society view` in a normal terminal to boot agents in background (`--bg`) and open `claude agents --cwd .`!
  - Use `--agents atlas,scout` if you only want specific agents running to save quota.
- **Universal Terminal Left Panel (works over SSH, Codex, Gemini, or any shell):**
  - Run `./bin/society panel`.
- **Use subagents right inside this session:** `.claude/agents/{atlas,scout,penny,nirvana,studio,bridge}.md` are already loaded (`--worktree` isolation disabled via `.claude/settings.json`).

## Strict Isolation Rule

- Never leak work tokens, private company/client names, or `workspaces/atlas/` notes into personal agents (`scout`, `penny`, `nirvana`, `studio`, `bridge`) or public repositories.
