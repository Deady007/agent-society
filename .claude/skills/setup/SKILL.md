---
description: Analyze existing CLI memory and set up Agent Society interactively via option-picker prompts (`AskUserQuestion`).
---

Follow `.claude/skills/interview/SKILL.md` step-by-step:
1. Run `python3 ./bin/society.py discover --json` to analyze existing Claude, Antigravity, Codex, and Git context first.
2. Call `AskUserQuestion` (`ask_question` in Antigravity) with pre-filled options to confirm discovered fields and fill gaps.
3. Run `./bin/society init --non-interactive --cli <agy|claude|codex|auto> ...` and `./bin/society doctor` (see `.claude/skills/interview/SKILL.md` for `--link-existing` and launch commands).
