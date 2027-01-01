# Agent Society (Claude Code Root Guide)

You are inside **Agent Society**, a 6-agent harness (`atlas`, `scout`, `penny`, `nirvana`, `studio`, `bridge`) with isolated work vs personal workspaces and SQLite FTS5 memory.

## Zero-Repair Rule (Everything Works Out of the Box)

- Python 3.11+ standard library only (`zero pip install`).
- Claude hooks (`hookSpecificOutput.additionalContext`), Antigravity hooks (`injectSteps`), `worktree.bgIsolation: "none"`, and all `6` subagents (`.claude/agents/*.md`) are already wired and tested.
- **Do NOT inspect tests or patch hook code.** Jump straight into the first-run setup flow below.

## First-Run Onboarding Flow

When `config/society.json` is missing or `"onboarded": false`, ask the user these **6 short numbered questions once**:

1. **Name & style** (e.g., `Alex`, default `Short plain bullets`)
2. **Work role & top 1–2 tasks** for `atlas` (`optional`, separate multiple items with `;`)
3. **Personal goals** (career `scout`, finance `penny`, learning `nirvana`, content `studio` — `optional`, separate multiple items with `;`)
4. **Private company/client names** that must never appear in public repos (`optional`, separate multiple items with `;`)
5. **Set Agent View as global default for ALL Claude projects** (`defaultToAgentsView=true` in `~/.claude/settings.json`)? (`y/N`, default **No** — `./bin/society view` still opens Agent View just for this project without changing global settings)
6. **Personal PC (`local`) or multi-user shared server (`--server`)?** (default `local`)

As soon as they answer, run these exact commands directly (no temporary JSON or scratchpad files):

```bash
./bin/society init --non-interactive \
  --name "<Name>" \
  --style "<Style>" \
  --work-summary "<Role>" \
  --work-tasks "<Task 1; Task 2>" \
  --personal-goals "<Goal 1; Goal 2>" \
  --confidential "<Private name 1; Private name 2>"
  # Add --enable-agent-view ONLY if user answered 'y' to Q5; add --server if Q6 is server

./bin/society doctor
./bin/society view --boot-only
```

Note: Rerunning `init` or `setup` protects existing task lists (`workspaces/*/ops/NOW.md`) unless `--force` is passed.

Then tell the user:
- Run **`./bin/society view`** (or `claude agents --cwd .`) to open the **Left Panel**!
- Or run **`./bin/society panel`** for the terminal 2-pane left-panel switcher on any shell/Codex/SSH host.

## Strict Isolation Rule

- Never leak work tokens, private employer/client names, or `workspaces/atlas/` notes into personal agents (`scout`, `penny`, `nirvana`, `studio`, `bridge`) or public repositories.
