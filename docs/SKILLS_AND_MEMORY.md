# Skills Inheritance, Auto-Discovery & FTS5 Memory

## 1. Existing CLI Context Auto-Discovery (`core/discovery.py`)

Before onboarding, `./bin/society discover --json` reads safe non-secret files across:
- **Claude Code:** `~/.claude/CLAUDE.md`, `~/.claude/settings.json` (model/UI prefs only), `~/.claude/projects/*/memory/*.md`, `~/.claude/agents/*.md`, `./CLAUDE.local.md`
- **Antigravity (`agy`):** `~/.gemini/GEMINI.md`, `~/.gemini/AGENTS.md`, `~/.gemini/config/plugins/personal-memory/`
- **Codex CLI:** `~/.codex/AGENTS.md`, `~/.codex/instructions.md`, `~/.codex/config.toml` (`model` metadata only; `[mcp_servers.*.env]` ignored)
- **Sibling Workspaces & Git:** `~/{atlas,scout,penny,nirvana,studio,bridge}/{GEMINI.md,GUIDE.md,ops/NOW.md}` and `git config user.name`

### Discovery Noise Filtering
- Markdown tables (`| ... |`), horizontal dividers, fenced code blocks, file slugs (`*.md`), email addresses, and placeholder strings (`"Your Name"`) are skipped so extracted defaults stay clean.
- Secret filenames (`*secret*`, `*token*`, `*credential*`, `*oauth*`, `.env*`, `settings.local.json`) are never read, and inline credentials are scrubbed via `core/secret_guard.py`.

## 2. Work vs Personal Skill Inheritance

During `setup`, `init`, `import-handover`, or `adapters`:
- Each workspace receives its built-in skills from `skills/<agent>/` into **both** `.claude/skills/` and `.agents/skills/`.
- External skills discovered in `~/.claude/skills/`, `~/.agents/skills/`, `~/.gemini/config/skills/`, `~/.codex/skills/`, and sibling workspaces are classified before copying:
  - Work sibling skills (`~/atlas/.agents/skills/`, etc.) and global skills matching work/PO/GxP/validation keywords (`WORK_ONLY_SKILL_RE` + user confidentiality terms) go **strictly into `atlas`**.
  - General non-work skills inherit safely across enabled workspaces with inline tokens scrubbed.
- A `.inherited-skills.json` manifest tracks society-managed skill copies so removing or reclassifying a skill automatically cleans personal workspaces on refresh without touching hand-written local skills.
- Pass `--no-inherit-skills` to use built-in skills only.

## 3. FTS5 Recall & Hooks

- SQLite `chunks_fts` (`tokenize='porter unicode61'`) indexes Markdown chunks lazily on `index`, `SessionStart`, `PreInvocation`, and `PostToolUse`.
- Use `./bin/society query "<terms>" --scope <work|personal|all>` from any CLI or script.
