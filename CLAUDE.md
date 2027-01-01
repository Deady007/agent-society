# Agent Society (Claude Code Root Guide)

You are inside **Agent Society**, a 6-agent harness (`atlas`, `scout`, `penny`, `nirvana`, `studio`, `bridge`) with isolated work vs personal workspaces and SQLite FTS5 memory.

## Zero-Repair Rule (Everything Works Out of the Box)

- Python 3.11+ standard library only (`zero pip install`).
- Claude hooks (`hookSpecificOutput.additionalContext`), Antigravity hooks (`injectSteps`), `worktree.bgIsolation: "none"`, and all `6` subagents (`.claude/agents/*.md`) are already wired and tested.
- **Do NOT inspect tests or patch hook code.** Jump straight into the first-run setup flow below.

## First-Run Onboarding Flow

When `config/society.json` is missing or `"onboarded": false`, ask the user these **6 short numbered questions once**:

1. **Name & style** (e.g., `Alex`, default `Short plain bullets`)
2. **Work role & top 1–2 tasks** for `atlas` (`optional`)
3. **Personal goals** (career `scout`, finance `penny`, learning `nirvana`, content `studio` — `optional`)
4. **Private company/client names** that must never appear in public repos (`optional`)
5. **Enable Claude Left-Panel Agent View** (`defaultToAgentsView=true` in `~/.claude/settings.json`)? (`y/n`, default `y`)
6. **Personal PC (`local`) or multi-user shared server (`--server`)?** (default `local`)

As soon as they answer, run these exact commands directly (no temporary JSON or scratchpad files):

```bash
./bin/society init --non-interactive \
  --name "<Name>" \
  --style "<Style>" \
  --work-summary "<Role>" \
  --work-tasks "<Task 1, Task 2>" \
  --personal-goals "<Goal 1, Goal 2>" \
  --confidential "<Private names>" \
  --enable-agent-view        # omit if user answered 'n' to Q5; add --server if Q6 is server

./bin/society doctor
./bin/society view --boot-only
```

Then tell the user:
- Run **`claude agents --cwd .`** (or simply **`claude`** if Agent View default was enabled) to open the **Left Panel**!
- Or run **`./bin/society panel`** for the terminal 2-pane left-panel switcher on any shell/Codex/SSH host.

## Strict Isolation Rule

- Never leak work tokens, private employer/client names, or `workspaces/atlas/` notes into personal agents (`scout`, `penny`, `nirvana`, `studio`, `bridge`) or public repositories.
