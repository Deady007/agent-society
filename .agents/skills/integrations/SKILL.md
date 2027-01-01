---
name: integrations
description: Inspect Bridge MCP integrations across work (atlas) and personal workspaces and check doctor readiness.
---

# Agent Society Integrations (`/integrations`)

1. Check connected MCP connectors safely (never exposing secret values):
   ```bash
   python3 <society.py> --root <root> integrations --scope <work|personal|all>
   ```
   *(Pass `--scope work` in `atlas`, `--scope personal` in personal workspaces.)*
2. To add or update connectors:
   - Guide the user to place work connectors under `work` (`atlas` only) and non-work connectors under `personal` in `config/mcp_registry.json`.
   - Run `python3 <society.py> --root <root> adapters` and `python3 <society.py> --root <root> doctor` after editing so `.mcp.json` and `.codex/config.toml` update safely.
