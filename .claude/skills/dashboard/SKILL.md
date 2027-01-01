---
name: dashboard
description: Show Agent Society's unified dashboard (workspaces, open tasks, Notice Board pins, and Bridge integrations).
---

# Agent Society Dashboard (`/dashboard`)

1. Use the `python3 <society.py> --root <root>` command documented in your workspace `CLAUDE.md` / `AGENTS.md` (or `./bin/society` if at repo root).
2. Always respect isolation scope: pass `--scope work` in `atlas`, `--scope personal` in personal workspaces (`scout`, `penny`, `nirvana`, `studio`), and `--scope all` at root or `bridge`:
   ```bash
   python3 <society.py> --root <root> dash --snapshot --scope <work|personal|all>
   ```
3. Present a crisp 4-section summary (Workspaces, Open Tasks, Notice Board Pins, Bridge MCP Integrations) and remind the user of shortcuts:
   - Terminal interactive dashboard: `./bin/society dash` (`1-4` tabs, `a` add, `x` toggle, `p` promote pin, `f` filter scope)
   - Browser Web Hub: `./bin/society hub` (`http://127.0.0.1:4410`)
