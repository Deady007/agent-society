---
name: interview
description: Analyze existing CLI memory (Claude, Antigravity, Codex, Git) and onboard Agent Society using interactive prompt-bar option pickers (`AskUserQuestion` / `ask_question`).
---

Run the interactive Agent Society onboarding flow:
1. Execute `python3 ./bin/society.py discover --json` to inspect existing non-secret CLI memory, rules, and sibling workspaces (`existing_workspaces`).
2. Present interactive multiple-choice options (`ask_question` in Antigravity, `AskUserQuestion` in Claude Code) pre-filled with detected defaults so the user confirms Name/Style, Work Focus, Personal Goals, and whether to link existing sibling workspaces (`--link-existing`).
3. Save via `./bin/society init --non-interactive --cli <agy|claude|codex|auto> ...`, validate with `./bin/society doctor`, and offer `./bin/society view`, `./bin/society panel`, or `./bin/society link`.
