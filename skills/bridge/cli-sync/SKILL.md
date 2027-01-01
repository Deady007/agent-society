---
name: cli-sync
description: Sync cross-CLI adapters, verify inherited skills, audit secret hygiene, and inspect Agent View setup.
---

# Cross-CLI Adapter & Sync (`bridge`)

1. Run `./bin/society adapters` to refresh `CLAUDE.md`, `AGENTS.md`, `.mcp.json`, `.codex/config.toml`, and workspace skills.
2. Run `./bin/society doctor` to verify JSON/TOML configs, worktree settings, inherited skills, and zero secret leaks.
3. Enforce strict isolation: work MCP servers and work skills belong strictly inside `workspaces/atlas/`.
