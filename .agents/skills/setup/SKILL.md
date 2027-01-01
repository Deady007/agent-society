---
name: setup
description: Quick Agent Society setup wizard powered by existing CLI memory discovery and interactive option pickers.
---

Follow `.agents/skills/interview/SKILL.md`:
1. Run `python3 ./bin/society.py discover --json`.
2. Ask missing preferences via interactive option picker (`ask_question` / `AskUserQuestion`).
3. Initialize via `./bin/society init --non-interactive --cli <agy|claude|codex|auto> ...` and verify with `./bin/society doctor` (pass `--link-existing` if linking existing sibling repos).
