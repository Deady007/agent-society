---
description: Analyze existing CLI memory (Claude, Antigravity, Codex, Git) and onboard Agent Society using interactive prompt-bar option pickers (`AskUserQuestion`).
---

# Agent Society Interactive Interview (`/interview`)

Run this structured interactive onboarding flow whenever the user invokes `/interview` or asks to set up Agent Society:

## Step 1: Analyze Existing CLI Context (Read-Only)

Run:
```bash
python3 ./bin/society.py discover --json
```

Read `suggested` and `gaps` from the output cleanly (secrets are already filtered out). Briefly state in 1 short sentence which CLI sources were found (for example: `~/.claude/CLAUDE.md`, `~/.gemini/...`, `~/.codex/...`, or `Git`), or that this is a fresh profile.

## Step 2: Ask Missing Choices With Interactive Options Under the Prompt Bar

- **DO NOT print a numbered wall of text questions.**
- In **Claude Code**, call **`AskUserQuestion`** once with up to 4 compact questions so selectable tabs appear right under the prompt bar (with `Other` enabled automatically).
- In **Antigravity (`agy`)**, call **`ask_question`** with clickable option buttons.
- Pre-populate options dynamically using `suggested` (putting the detected value first marked `(Recommended)` so pressing Enter confirms fast; Claude Code automatically gives the user `"Other"` for custom edits!).

Ask across clean compact options:
1. **Profile & Reply Style:**
   - Option 1: `Use <suggested.display_name> (<suggested.timezone>) · Short bullets (Recommended)`
   - Option 2: `Use <suggested.display_name> · Concise spoken prose`
   - Option 3: `Custom name or style (use Other)`
2. **Work Focus & Active Tasks (`atlas`):**
   - If `suggested.work_tasks` was found: Option 1 `Keep detected: <summary> (Recommended)`
   - Option 2: `Skip work tasks for now`
   - (User can type custom `Role; Task 1; Task 2` via `Other`)
3. **Personal Focus Areas (`scout`, `penny`, `nirvana`, `studio` — multi-select enabled):**
   - Pre-check / offer detected goals (`Use detected: <goals> (Recommended)` if found) alongside domain presets (`Career / Job Search`, `Personal Finance`, `Research & Study`, `Creator / Content`, `Skip`).
4. **Global Claude Agent View & Privacy:**
   - Option 1: `Keep global ~/.claude/settings.json unchanged (Recommended — use ./bin/society view here)`
   - Option 2: `Enable Agent View globally for all Claude projects`
   - (Plus optional follow-up if `suggested.confidentiality_rules` is empty: ask if any company/client names should be masked, with `Default rule only (Recommended)` vs `Type names in Other`).

## Step 3: Save, Verify, and Offer Left Panel

Convert user answers cleanly (joining multiple custom items with `;`) and run ONE command (never creating temp scratchpad files; only pass `--force` if reconfiguring an already-set-up repo with user consent):

```bash
./bin/society init --non-interactive \
  --name "<Name>" \
  --style "<Style>" \
  --work-summary "<Role>" \
  --work-tasks "<Tasks joined with ;>" \
  --personal-goals "<Goals joined with ;>" \
  --confidential "<Names joined with ;>"
  # Add --enable-agent-view ONLY if user chose global Agent View
./bin/society doctor
./bin/society view --boot-only
```

Then tell the user:
- Run **`./bin/society view`** (or `claude agents --cwd .`) to open the Claude Left Panel.
- Or run **`./bin/society panel`** on any shell/Codex/SSH terminal.
