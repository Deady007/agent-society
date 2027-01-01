---
name: board
description: View, pin, move, promote, or clear items on Agent Society's scoped Virtual Notice Board.
---

# Agent Society Notice Board (`/board`)

1. Use the `python3 <society.py> --root <root>` command from `CLAUDE.md` / `AGENTS.md` (or `./bin/society` at repo root).
2. Strictly isolate scopes: pass `--scope work` inside `atlas`, `--scope personal` inside personal workspaces (`scout`, `penny`, `nirvana`, `studio`), and `--scope all` at root/`bridge`.
3. Available commands:
   - View pins: `python3 <society.py> --root <root> board --scope <work|personal|all>`
   - Pin note: `python3 <society.py> --root <root> board --add --title "<title>" --category <urgent|waiting|decisions|reminders> --owner <agent> --due <YYYY-MM-DD>`
   - Move column: `python3 <society.py> --root <root> board --move <id> --category <urgent|waiting|decisions|reminders>`
   - Promote pin to `ops/NOW.md`: `python3 <society.py> --root <root> board --promote <id>`
   - Mark cleared: `python3 <society.py> --root <root> board --done <id>`
