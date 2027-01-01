---
name: interview
description: Analyze existing CLI memory (Claude, Antigravity, Codex, Git) and onboard Agent Society using interactive prompt-bar option pickers (`AskUserQuestion` / `ask_question`).
---

Run the interactive Agent Society onboarding flow:
1. Execute `python3 ./bin/society.py discover --json` to inspect existing non-secret CLI memory and rules.
2. Present interactive multiple-choice options (`ask_question` in Antigravity, `AskUserQuestion` in Claude Code) pre-filled with detected defaults so the user confirms or picks rather than reading long text prompts.
3. Save via `./bin/society init --non-interactive ...` (never temporary scratchpad files), validate with `./bin/society doctor`, and offer `./bin/society view` or `./bin/society panel`.
