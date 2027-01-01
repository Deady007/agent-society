# Agent Society

A simple, private **6-agent AI workspace** (`Python 3.11+` standard library only — zero `pip` or `npm` installs). It keeps **work** and **personal** memory strictly apart and works smoothly in **Antigravity (`agy`)**, **Claude Code (`claude`)**, **Codex CLI (`codex`)**, and **SSH terminals**.

---

## Direct Setup Steps

### 1. Clone the Repo
```bash
git clone https://github.com/Deady007/agent-society.git
cd agent-society
```

### 2. Run Setup (Pick Your CLI)
- **Antigravity (`agy`) or Claude Code (`claude`):**
  Open the folder (`agy .` or `claude`) and type **`/setup`** (or **`/interview`**).
  It inspects safe local CLI context (`--discover`), pre-fills options right under your prompt bar (`ask_question` / `AskUserQuestion`), and saves everything cleanly.
- **Terminal / SSH / Codex (`codex`):**
  ```bash
  ./setup.sh            # Interactive numbered setup
  # OR fast defaults:
  ./setup.sh --quick
  ```
- **On a shared Linux server (per-user isolation):**
  ```bash
  export AGENT_SOCIETY_HOME="$HOME/.agent-society"
  ```
- **Already have `~/atlas` or existing workspace repos?**
  Choose **Link existing workspace** during setup (or pass `--link-existing`). Your existing `ops/NOW.md`, `GEMINI.md`, and `git`-tracked skills are preserved untouched.

### 3. Open the Sidebar, Dashboard, or Slash Commands
- **Antigravity (`agy`):** `./bin/society view --cli agy` (`agy agentview`), press **`Alt + [`** inside `agy`, or run `agy --hub`
- **Claude Code (`claude`):** `./bin/society view --split` (pinned `tmux` sidebar + chat), or `./bin/society view` (`Space` for side peek)
- **Built-in 4-Tab Web Dashboard (`http://127.0.0.1:4410`):** `./bin/society hub`
- **Terminal Keyboard Dashboard (`SSH` / `Codex`):** `./bin/society dash` (`1-4` tabs, `a` add, `x` toggle, `p` promote pin, `f` scope, `q` quit)
- **Slash Commands Inside Any Chat:** **`/dashboard`** · **`/board`** · **`/tasks`** · **`/integrations`**

---

## The 6 Agents

| Agent | Scope | What It Owns |
| :--- | :--- | :--- |
| `atlas` | `work` | Daily planning, bug/story specs, status updates, work MCP connectors |
| `scout` | `personal` | Job search, resumes (zero employer/client names), interview prep |
| `penny` | `personal` | Monthly budget, debt payoff, emergency runway, local CSV summaries |
| `nirvana` | `personal` | Reading queue, mental models, visual study notes |
| `studio` | `personal` | Content hooks, daily learning logs, public-safe drafts |
| `bridge` | `personal` | Syncs CLI configs (`CLAUDE.md`, `AGENTS.md`, `.mcp.json`, `.codex/`) & checks integrations after `atlas` boots |

---

## Test the Outputs Checklist

Run these checks after setup to verify everything works end to end:

- [ ] **1. Automated Test Suite Passes**
  ```bash
  python3 -m unittest discover -s tests -p "test_*.py" -v
  ```
  *Expected:* `Ran 14 tests ... OK` with zero failures or errors.

- [ ] **2. Config, Skills & Secrets Health Check (`doctor`)**
  ```bash
  ./bin/society doctor
  ```
  *Expected:* `"ok": true`, `"onboarded": true`, `"checked_adapter_files": 30`, `"issues": []`, `"secret_findings_in_workspaces": []`.

- [ ] **3. Built-In Dashboard Snapshot Works**
  ```bash
  ./bin/society dash --snapshot
  ```
  *Expected:* Prints `AGENT SOCIETY DASHBOARD`, lists all enabled agents with open task counts, active Notice Board pins, and Bridge MCP counts.

- [ ] **4. Notice Board & Work-vs-Personal Isolation Work**
  ```bash
  ./bin/society board --add --title "Verify release checklist" --category urgent --owner atlas
  ./bin/society query "Verify release checklist" --scope personal
  ./bin/society query "Verify release checklist" --scope work
  ```
  *Expected:* `--scope personal` returns `"count": 0` (work cards stay hidden from personal agents), while `--scope work` returns `"count": 1`. Clean up the test pin afterward with `./bin/society board --done <id>`.

- [ ] **5. Tasklist & `ops/NOW.md` Sync Works**
  ```bash
  ./bin/society tasks --agent atlas --add "Smoke test task"
  ./bin/society tasks --scope work --agent atlas --json
  ```
  *Expected:* Appends `- [ ] Smoke test task` inside `atlas`'s `ops/NOW.md`, and `./bin/society tasks --done <id>` flips it to `[x]`.

- [ ] **6. Integrations & Linked Repos Check Cleanly**
  ```bash
  ./bin/society integrations
  ./bin/society link --list
  ```
  *Expected:* Lists connected `work` vs `personal` MCP connector names without printing tokens or URLs, and shows any `--primary` workspace or `referenced_repos`.

- [ ] **7. CLI-Adaptive Agent View & Boot Order Verify**
  ```bash
  ./bin/society view --dry-run
  ```
  *Expected:* Under `agy`, `"view_command"` resolves to `["agy", "agentview"]`. Under `claude`, `boot_commands` lists `atlas` first and `bridge` last (`after atlas`).

- [ ] **8. Slash Commands & Web Hub Verify**
  - Open `./bin/society hub` at `http://127.0.0.1:4410` and switch tabs (`1` Overview, `2` Tasklist, `3` Notice Board, `4` Memory & Bridge).
  - Inside `agy` or `claude`, type `/dashboard`, `/board`, `/tasks`, or `/integrations` and confirm scoped output returns cleanly.

---

## Safety Rules

- **Safe Reruns:** `setup`, `init`, and `import-handover` never overwrite existing `ops/NOW.md`, `GEMINI.md`, or `git`-tracked custom skills unless you pass `--force`.
- **Safe Global Settings:** `--enable-agent-view` aborts cleanly if `~/.claude/settings.json` has invalid JSON (never overwrites your file), and defaults to **No**. Explicit `--cli claude` never modifies `~/.gemini`.
- **Secret Hygiene:** `config/society.json`, `config/mcp_registry.json`, `workspaces/`, and `state/` are gitignored, and common API tokens are automatically scrubbed before indexing or Notice Board storage.

---

## Everyday Commands & Docs

| Command | Purpose |
| :--- | :--- |
| `./bin/society view` | Open native Agent View (`agy agentview`, `claude agents`, `--split` tmux view, or `panel`) |
| `./bin/society hub` | Open 4-tab Browser Dashboard + Multi-CLI Agent View (`http://127.0.0.1:4410`) |
| `./bin/society dash` | Interactive curses dashboard (`--snapshot` for text summary) |
| `./bin/society tasks` / `board` | Manage `ops/NOW.md` checkboxes and scoped Notice Board cards |
| `./bin/society integrations` | Show `Bridge` MCP connectors across `work` and `personal` |
| `./bin/society link` / `unlink` | Attach `--primary` existing workspace or extra `referenced_repos` |
| `./bin/society query "<terms>"` | Search isolated SQLite FTS5 memory (`--scope work\|personal`) |
| `./bin/society handover-prompt` | Print prompt to export context from one CLI into a server/new laptop |
| `./bin/society sync-git --repo <path>` | Back up clean per-agent branches into a private git repository |

**Further Reading:**
- **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** · **[docs/CLI_COMPATIBILITY.md](docs/CLI_COMPATIBILITY.md)** · **[docs/AGENTS_CATALOG.md](docs/AGENTS_CATALOG.md)** · **[docs/SKILLS_AND_MEMORY.md](docs/SKILLS_AND_MEMORY.md)** · **[docs/REFERENCED_REPOS.md](docs/REFERENCED_REPOS.md)**
- CLI guides: **[GEMINI.md](GEMINI.md)** (`agy`) · **[CLAUDE.md](CLAUDE.md)** (`claude`) · **[AGENTS.md](AGENTS.md)** (`codex`)
