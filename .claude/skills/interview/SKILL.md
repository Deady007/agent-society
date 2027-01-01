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
4. **CLI Setup, Linked Repos & Privacy:**
   - If `existing_workspaces` were found (e.g. `~/atlas`), offer `Link existing sibling repos directly (--link-existing) (Recommended)` vs `Create fresh blank workspaces under workspaces/`.
   - In **Claude Code**, keep global `~/.claude/settings.json` unchanged by default (`Keep global settings unchanged (Recommended)` vs `Enable Agent View globally`).
   - In **Antigravity (`agy`)**, pass `--cli agy` so `~/.gemini/config/agents` and native hooks wire up automatically.
   - If `suggested.confidentiality_rules` is empty, offer `Default rule only (Recommended)` vs `Type private company/client names in Other`.

## Step 3: Save, Verify, and Launch CLI-Appropriate View

Convert user answers cleanly (joining multiple custom items with `;`) and run ONE command (never creating temp scratchpad files; only pass `--force` if reconfiguring an already-set-up repo with user consent):

```bash
./bin/society init --non-interactive \
  --cli <auto|agy|claude|codex> \
  --name "<Name>" \
  --style "<Style>" \
  --work-summary "<Role>" \
  --work-tasks "<Tasks joined with ;>" \
  --personal-goals "<Goals joined with ;>" \
  --confidential "<Names joined with ;>"
  # Add --link-existing if linking existing sibling repos; add --enable-agent-view ONLY if user chose global Claude Agent View
./bin/society doctor
```

Then tell the user:
- **Antigravity (`agy`):** Run **`./bin/society view --cli agy`** (`agy agentview`) or **`agy --hub`**.
- **Claude Code:** Run **`./bin/society view --boot-only`** then **`./bin/society view`** (`--split` with `tmux`).
- **Codex / SSH / Any Shell:** Run **`./bin/society panel`** or **`./bin/society hub`**.
- Link extra code/doc repos anytime with **`./bin/society link --agent <name> --repo <path>`**.
