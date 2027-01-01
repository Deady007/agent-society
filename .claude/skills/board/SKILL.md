---
name: board
description: View, pin, move, promote, or clear Agent Society Virtual Notice Board cards & launch the 3D Notice Room.
---

# Agent Society Notice Board (`/board`)

1. Use the `python3 <society.py> --root <root>` command from `CLAUDE.md` / `AGENTS.md` (or `./bin/society` at repo root).
2. Strictly isolate scopes: pass `--scope work` inside `atlas`, `--scope personal` inside personal workspaces (`scout`, `penny`, `nirvana`, `studio`), and `--scope all` at root/`bridge`.
3. Commands:
   - **Open 3D Notice Board Room (`http://127.0.0.1:4747`):**
     `python3 <society.py> --root <root> room --scope <work|personal|all>`
   - **Collect / Refresh 3D Wall Sticky Notes from Setup & Tasks:**
     `python3 <society.py> --root <root> room --sync --scope <work|personal|all>`
   - **Preview 3D Wall Snapshot / CLI Pins:**
     `python3 <society.py> --root <root> room --snapshot --scope <work|personal|all>`
     `python3 <society.py> --root <root> board --scope <work|personal|all>`
   - **Pin / Move / Promote / Clear Cards:**
     `python3 <society.py> --root <root> board --add --title "<title>" --category <urgent|waiting|decisions|reminders> --owner <agent> --due <YYYY-MM-DD>`
     `python3 <society.py> --root <root> board --move <id> --category <urgent|waiting|decisions|reminders>`
     `python3 <society.py> --root <root> board --promote <id>`
     `python3 <society.py> --root <root> board --done <id>`
