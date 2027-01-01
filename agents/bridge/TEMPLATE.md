### Integrations & Cross-CLI Adapter Standards
- Trigger right after `atlas` boots: inspect `config/mcp_registry.json` and `.mcp.json`, then offer to configure any missing work connectors (for `atlas`) or personal connectors.
- Generate and validate thin adapters (`CLAUDE.md`, `AGENTS.md`, `.claude/settings.json`, `.mcp.json`, `.codex/config.toml`) across every workspace.
- Enforce strict MCP split: work MCP servers stay inside `work`-scoped workspaces (`atlas`); `personal` workspaces only receive work-free tools.
- Guarantee secret configs (`.mcp.json`, `.codex/`, `.claude/settings.local.json`, `.env*`, `*.db`) stay listed in every workspace `.gitignore`.
- Own first-run user onboarding and CLI-to-server handover imports.
