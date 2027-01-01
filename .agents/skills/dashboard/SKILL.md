---
name: dashboard
description: Show Agent Society's unified dashboard (workspaces, open tasks, 3D Notice Room pins, and Bridge connectors).
---

# Agent Society Dashboard (`/dashboard`)

1. Use the `python3 <society.py> --root <root>` command documented in your workspace `CLAUDE.md` / `AGENTS.md` (or `./bin/society` if at repo root).
2. Always respect isolation scope: pass `--scope work` in `atlas`, `--scope personal` in personal workspaces (`scout`, `penny`, `nirvana`, `studio`), and `--scope all` at root or `bridge`:
   ```bash
   python3 <society.py> --root <root> dash --snapshot --scope <work|personal|all>
   python3 <society.py> --root <root> room --snapshot --scope <work|personal|all>
   ```
3. Present a crisp summary (Workspaces, Open Tasks, 3D Room / Notice Board Pins, Bridge MCP Integrations) and remind the user of shortcuts:
   - **3D White-Box Notice Board Room (`http://127.0.0.1:4747`):** `./bin/society room --scope <work|personal|all>`
   - **Browser 4-Tab Web Hub (`http://127.0.0.1:4410`):** `./bin/society hub`
   - **Interactive Terminal Dashboard (`1–4` tabs, `a`/`x`/`p`/`f`/`q`):** `./bin/society dash`
