# Agents Catalog & Role Playbooks

Agent Society ships six complementary agents. Each can run independently in its workspace or be coordinated through `bridge`.

## 1. `atlas` (`work` scope)
- **Purpose:** Work command center for daily prioritization, bug/story writing, status drafts, and delivery tracking.
- **Built-in Skills:** `/daily-plan`, `/eod-wrap`, `/story-writing`, `/draft-comms`.
- **Inherits:** Work-only skills (`agile-po`, `sprint*-*`, `gxp-*`, etc.), work MCP tools, `state/memory/work-projects.md`, and work `referenced_repos`.
- **Default Question Focus:** Active work role, current deliverables, owners, and deadlines in `ops/NOW.md`.

## 2. `scout` (`personal` scope)
- **Purpose:** Career strategy, role filtering, confidential resume editing, application pipelines, and mock interview prep.
- **Built-in Skill:** `/career-prep`.
- **Guardrail:** Never includes real employer, internal teammate, or private client names in public resumes or portfolios.

## 3. `penny` (`personal` scope)
- **Purpose:** Monthly cashflow, discretionary spend audit, debt payoff sequencing, and liquid emergency runway tracking.
- **Built-in Skill:** `/budget-runway`.
- **Guardrail:** Raw CSVs/statements stay local and gitignored (`*.csv`, `*.xls`, `*.xlsx`, `*.pdf`); never store card or account numbers in shared memory.

## 4. `nirvana` (`personal` scope)
- **Purpose:** Reading queues, technical paper breakdowns, plain mental models, and structured study notes under `library/`.
- **Built-in Skill:** `/study-map`.

## 5. `studio` (`personal` scope)
- **Purpose:** Content hooks, short scripts, learning logs, and public-safe social drafts under `ops/` and `schedule/`.
- **Built-in Skill:** `/creator-pipeline`.
- **Guardrail:** Scrubs all confidential work entities and client details from public output; heavy media stays gitignored under `raw/` and `processed/`.

## 6. `bridge` (`personal` scope)
- **Purpose:** Cross-CLI integration owner generating `CLAUDE.md`, `AGENTS.md`, `.mcp.json`, `.codex/config.toml`, Antigravity plugins/agents, skill inheritance, and `doctor` hygiene checks.
- **Built-in Skill:** `/cli-sync`.
- **Guardrail:** Never copies work MCP credentials or work skills into `personal` workspaces.
