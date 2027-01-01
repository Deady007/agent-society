---
name: tasks
description: View, add, or toggle Markdown checklist tasks across Agent Society ops/NOW.md files.
---

# Agent Society Tasklist (`/tasks`)

1. Use the `python3 <society.py> --root <root>` command from `CLAUDE.md` / `AGENTS.md` (or `./bin/society` at repo root).
2. Enforce strict scope boundaries (`--scope work` in `atlas`, `--scope personal` in personal workspaces):
   - List tasks: `python3 <society.py> --root <root> tasks --scope <work|personal|all>`
   - Add task: `python3 <society.py> --root <root> tasks --agent <agent> --add "<task text>"`
   - Complete task: `python3 <society.py> --root <root> tasks --done "<task_id>"`
   - Reopen task: `python3 <society.py> --root <root> tasks --reopen "<task_id>"`
3. Present open items grouped cleanly without copying work tasks into personal workspaces.
