# Agent Society

> **Private 6-agent AI workspace** built with `Python 3.11+` standard library only (zero `pip` or `npm` installs). Works natively inside **Antigravity (`agy`)**, **Claude Code (`claude`)**, **Codex CLI (`codex`)**, and **SSH terminals** while keeping work and personal memory strictly separate.

[Quick Setup](#quick-setup) · [Agents](#the-6-agents) · [Views & Slash Commands](#views-shortcuts--slash-commands) · [Verify Checklist](#test-the-outputs-checklist) · [Safety](#safety-guarantees) · [Docs](#documentation)

---

## Architecture at a Glance

```mermaid
flowchart LR
    U["User Prompt / CLI"] --> B{"Isolation Firewall"}
    B -->|"work scope"| A["atlas (Work Ops & MCPs)"]
    B -->|"personal scope"| S["scout (Career)"]
    B -->|"personal scope"| P["penny (Finance)"]
    B -->|"personal scope"| N["nirvana (Study)"]
    B -->|"personal scope"| T["studio (Content)"]
    B -->|"personal scope"| BR["bridge (Adapters & Sync)"]
```

- **Work context (`atlas`)** never leaks into personal agents (`scout`, `penny`, `nirvana`, `studio`, `bridge`).
- **One setup across CLIs** generates native configs for `agy`, `claude`, `codex`, and POSIX shells.

---

## Quick Setup

### Step 1 — Clone the Repository

```bash
git clone https://github.com/Deady007/agent-society.git
cd agent-society
```

### Step 2 — Run First-Time Setup

Pick the row matching your environment:

| Your CLI / Host | Command or Action | How It Configures |
| :--- | :--- | :--- |
| **Antigravity (`agy`)** | Run `agy .` then type `/setup` | Inspects safe CLI memory and prompts clickable `ask_question` options |
| **Claude Code (`claude`)** | Run `claude` then type `/setup` | Inspects safe CLI memory and prompts `AskUserQuestion` options |
| **Terminal / Codex / SSH** | Run `./setup.sh` *(or `./setup.sh --quick`)* | Interactive numbered setup with OS defaults |
| **Shared Linux Server** | `export AGENT_SOCIETY_HOME="$HOME/.agent-society"` then `./setup.sh` | Isolates config, memory DB, and workspaces per Linux user |

> [!TIP]
> **Already maintain `~/atlas` or existing workspace repos?**
> Pick **Link existing workspace** during `/setup` (or pass `--link-existing` to `init`). Existing `ops/NOW.md`, `GEMINI.md`, and `git`-tracked skills stay untouched.

### Step 3 — Open a Sidebar, Dashboard, or Chat View

| Mode | Command | Best For |
| :--- | :--- | :--- |
| **Antigravity Native** | `./bin/society view --cli agy` *(or press `Alt + [` inside `agy`)* | Native `agy agentview` (`--split` opens `agy --hub`) |
| **Claude Tmux Split** | `./bin/society view --split --focus atlas` | Pinned agent sidebar on left + live chat on right |
| **Claude Native List** | `./bin/society view` | Agent list (`Space` peek panel, `Enter` full chat) |
| **3D Notice Board Room** | `./bin/society room` | Interactive 3D sticky-note room on `http://127.0.0.1:4747` (populated during setup) |
| **4-Tab Web Dashboard** | `./bin/society hub` | Browser UI at `http://127.0.0.1:4410` (Overview, Tasks, Notice Board, Bridge) |
| **Terminal TUI Dashboard** | `./bin/society dash` | Keyboard dashboard over raw SSH or Codex (`1–4` tabs, `a` add, `x` toggle, `p` promote) |

---

## The 6 Agents

| Agent | Scope | Focus |
| :--- | :--- | :--- |
| `atlas` | `work` | Daily planning, bug/story specs, status updates, work MCP connectors |
| `scout` | `personal` | Job search, confidential resumes, pipeline tracking, interview prep |
| `penny` | `personal` | Monthly budget, debt payoff, emergency runway, local CSV analysis |
| `nirvana` | `personal` | Reading queue, mental models, visual study guides |
| `studio` | `personal` | Content hooks, daily learning logs, public-safe drafts |
| `bridge` | `personal` | Cross-CLI adapters, memory sync, and integration checks after `atlas` boots |

---

## Views, Shortcuts & Slash Commands

| Trigger | Where | What It Does |
| :--- | :--- | :--- |
| `/dashboard` | Chat (`agy` / `claude`) | Summary of workspaces, open tasks, pinned notices, and Bridge MCPs |
| `/board` | Chat (`agy` / `claude`) | View, pin, move, promote, or clear scoped Notice Board cards |
| `/tasks` | Chat (`agy` / `claude`) | List, add, complete, or reopen `ops/NOW.md` checkboxes |
| `/integrations` | Chat (`agy` / `claude`) | Check work vs personal MCP connectors without exposing secrets |
| `1–4`, `/` | Web Hub (`:4410`) | Switch dashboard tabs (`1–4`) or jump to scoped FTS5 search (`/`) |
| `Ctrl`, `N`, `L`, `M`, `B`, `W`, `A` | 3D Room (`:4747`) | Reveal HUD (`Ctrl`), new note (`N`), cursor/auto-lock spotlight (`L`), drag (`M`), dark box (`B`), wind (`W`), squad (`A`) |
| `a`, `x`, `m`, `p`, `f`, `q` | Terminal (`dash`) | Add item, mark done, move column, promote card to task, filter scope, quit |

---

## Test the Outputs Checklist

Check off each verification point after setup:

- [ ] **1. Unit test suite** passes cleanly (`15/15` tests)
- [ ] **2. Health check (`doctor`)** reports zero missing adapters and zero leaked secrets
- [ ] **3. Built-in dashboard (`dash --snapshot`)** lists enabled workspaces, open tasks, and MCP counts
- [ ] **4. 3D Notice Room & isolation (`room`, `board`, `query`)** populates setup notes and hides `work` cards from `personal` scope
- [ ] **5. Tasklist sync (`tasks`)** adds and toggles checkboxes in `ops/NOW.md`
- [ ] **6. Integrations & repo links (`integrations`, `link --list`)** show connectors without leaking tokens
- [ ] **7. CLI-adaptive view & boot order (`view --dry-run`)** matches `agy` or `claude` (`atlas` first, `bridge` last)
- [ ] **8. Slash commands, 3D Room & Web Hub** open cleanly across scopes

### Run & Verify Each Output

#### 1. Unit Tests
```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```
> **Expected:** `Ran 15 tests ... OK` with zero failures or errors.

#### 2. Adapter, Skill & Secret Check
```bash
./bin/society doctor
```
> **Expected:** `"ok": true`, `"onboarded": true`, `"checked_adapter_files": 30`, `"issues": []`, `"secret_findings_in_workspaces": []`.

#### 3. Built-In Dashboard Snapshot
```bash
./bin/society dash --snapshot
```
> **Expected:** Prints `=== AGENT SOCIETY DASHBOARD ... ===` with agent rows, open task counts, active Notice Board pins, and Bridge MCP counts.

#### 4. 3D Notice Room & Work-vs-Personal Isolation
```bash
./bin/society room --snapshot
./bin/society board --add --title "Verify release checklist" --category urgent --owner atlas
./bin/society query "Verify release checklist" --scope personal
./bin/society query "Verify release checklist" --scope work
./bin/society board --done <pin_id>
```
> **Expected:** Setup-collected sticky notes appear in `room --snapshot`, `--scope personal` returns `"count": 0`, `--scope work` returns `"count": 1`, and `--done <pin_id>` clears the test pin.

#### 5. Tasklist Sync (`ops/NOW.md`)
```bash
./bin/society tasks --agent atlas --add "Smoke test task"
./bin/society tasks --scope work --agent atlas --json
./bin/society tasks --done <task_id>
```
> **Expected:** Writes `- [ ] Smoke test task` into `atlas`'s `ops/NOW.md`, and `--done <task_id>` flips it to `[x]`.

#### 6. Integrations & Linked Repositories
```bash
./bin/society integrations
./bin/society link --list
```
> **Expected:** Lists `work` vs `personal` MCP connector names without printing tokens or URLs, plus any linked `workspace_path` or `referenced_repos`.

#### 7. CLI-Adaptive Agent View & Boot Order
```bash
./bin/society view --dry-run
```
> **Expected:** Resolves `"view_command": ["agy", "agentview"]` under Antigravity, or boots `atlas` first and `bridge` last under Claude Code.

#### 8. 3D Notice Board Room, Web Hub & Slash Commands
```bash
./bin/society room --port 4747     # 3D sticky-note room
./bin/society hub --port 4410      # 4-tab web dashboard
```
> **Expected:** Browser loads the 3D Notice Room on `:4747` (hold `Ctrl` for HUD, press `L` for Focus Light), the 4-tab dashboard on `:4410`, and `/dashboard`, `/board`, `/tasks`, `/integrations` respond inside any chat.

---

## Safety Guarantees

- **No silent overwrites:** `setup`, `init`, and `import-handover` protect existing `ops/NOW.md`, `GEMINI.md`, and `git`-tracked skills unless `--force` is passed.
- **No broken global settings:** `--enable-agent-view` aborts cleanly on malformed `~/.claude/settings.json` and defaults to **No**. Explicit `--cli claude` leaves `~/.gemini` untouched.
- **Automatic secret hygiene:** `config/society.json`, `config/mcp_registry.json`, `workspaces/`, and `state/` are gitignored, and tokens are scrubbed before indexing or board persistence.

---

## Everyday CLI Reference

| Command | Purpose |
| :--- | :--- |
| `./bin/society discover` | Analyze existing CLI context and sibling repos read-only |
| `./bin/society room` | Launch the 3D White-Box Notice Board Room (`http://127.0.0.1:4747`, `--sync`, `--snapshot`) |
| `./bin/society link` / `unlink` | Attach `--primary` existing workspace or extra `referenced_repos` |
| `./bin/society tasks` / `board` | Manage `ops/NOW.md` tasks and scoped Notice Board cards |
| `./bin/society integrations` | Show `work` vs `personal` Bridge MCP status |
| `./bin/society query "<terms>"` | Search isolated SQLite FTS5 memory (`--scope work\|personal`) |
| `./bin/society adapters` | Regenerate `CLAUDE.md`, `AGENTS.md`, Antigravity agents, `.mcp.json`, and `.codex/` |
| `./bin/society handover-prompt` | Print prompt to move context between machines or servers |
| `./bin/society sync-git --repo <path>` | Back up clean per-agent branches into a private git repo |

---

## Documentation

| Guide | Covers |
| :--- | :--- |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 6-agent architecture, SQLite FTS5 scoping, and module layout |
| [docs/CLI_COMPATIBILITY.md](docs/CLI_COMPATIBILITY.md) | Behavior across `agy`, `claude`, `codex`, and shared servers |
| [docs/AGENTS_CATALOG.md](docs/AGENTS_CATALOG.md) | Responsibilities, built-in skills, and guardrails per agent |
| [docs/SKILLS_AND_MEMORY.md](docs/SKILLS_AND_MEMORY.md) | Auto-discovery filtering and safe skill inheritance |
| [docs/REFERENCED_REPOS.md](docs/REFERENCED_REPOS.md) | Linking existing sibling repos and extra `referenced_repos` |
| [GEMINI.md](GEMINI.md) · [CLAUDE.md](CLAUDE.md) · [AGENTS.md](AGENTS.md) | CLI-specific root guides (`agy`, `claude`, `codex`) |
