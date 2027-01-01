# Agent Society (Claude Code Root Guide)

You are inside **Agent Society**, a 6-agent harness (`atlas`, `scout`, `penny`, `nirvana`, `studio`, `bridge`) with isolated work vs personal workspaces and SQLite FTS5 memory.

## Zero-Repair Rule (Everything Works Out of the Box)

- Python 3.11+ standard library only (`zero pip install`).
- Claude hooks (`hookSpecificOutput.additionalContext`), Antigravity hooks (`injectSteps`), `worktree.bgIsolation: "none"`, `/setup` & `/interview` skills, and all `6` subagents (`.claude/agents/*.md`) are already wired and tested.
- **Do NOT inspect tests or patch hook code.** Jump straight into the interactive onboarding flow below.

## First-Run Discovery & Interactive Option Flow

When `config/society.json` is missing or `"onboarded": false` (or when the user triggers `/interview` or `/setup`):

1. **Analyze existing CLI context first (read-only):**
   Use the `[Existing CLI Memory Discovery]` injected at `SessionStart`, or run:
   ```bash
   python3 ./bin/society.py discover --json
   ```
   Mention in 1 short sentence what existing CLI memory (`~/.claude`, `~/.gemini`, `~/.codex`, or `Git`) was found.

2. **Ask with Interactive Option Pickers Under the Prompt Bar (NOT text lists):**
   - In **Claude Code**: call **`AskUserQuestion`** so options render right below/above the input bar (just like `/settings` or `/interview`), pre-filling detected values as `(Recommended)` and allowing free-text adjustments via `"Other"`.
   - In **Antigravity (`agy`)**: call **`ask_question`** with selectable option buttons.
   - Confirm only what is missing or ambiguous across:
     1) **Name & Reply Style** (defaults: detected name + `Short plain bullets, outcome-first`)
     2) **Work Focus & Active Tasks** (`atlas`)
     3) **Personal Goals & Private Names** (`scout` / `penny` / `nirvana` / `studio`, plus employer/client names to hide publicly)
     4) **Global Claude Agent View Default** (`Keep global ~/.claude/settings.json untouched (Recommended)` vs `Enable Agent View globally for ALL projects`) & Host mode (`local` vs `--server`)

3. **Save & Boot Cleanly in One Shot (Never use temp scratchpad files):**
   Join multi-item answers with `;` so commas inside sentences stay intact:
   ```bash
   ./bin/society init --non-interactive \
     --name "<Name>" \
     --style "<Style>" \
     --work-summary "<Role>" \
     --work-tasks "<Task 1; Task 2>" \
     --personal-goals "<Goal 1; Goal 2>" \
     --confidential "<Private name 1; Private name 2>"
     # Add --enable-agent-view ONLY if user picked global Agent View; add --server if shared server

   ./bin/society doctor
   ./bin/society view --boot-only
   ```
   Note: Rerunning `init` or `setup` protects existing task lists (`workspaces/*/ops/NOW.md`) unless `--force` is passed.

Then tell the user:
- Run **`./bin/society view`** (press **`Space`** on an agent for side peek/reply, **`Enter`** for full chat) OR **`./bin/society view --split`** (if `tmux` is installed) for a permanent side-by-side left sidebar + active right chat!
- Or run **`./bin/society panel`** for the terminal 2-pane left-panel switcher on any shell/Codex/SSH host.
- Every agent workspace automatically inherits built-in role skills + your safe non-secret skills from `~/.claude`, `~/.gemini`, `~/.agents`, and sibling `~/atlas` (strictly keeping work skills inside `atlas` only).

## Strict Isolation Rule

- Never leak work tokens, private employer/client names, or `workspaces/atlas/` notes into personal agents (`scout`, `penny`, `nirvana`, `studio`, `bridge`) or public repositories.
