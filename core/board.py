"""Inbuilt Tasklist, Scoped Virtual Notice Board, Integrations Matrix, and Terminal Dashboard."""

from __future__ import annotations

import curses
import datetime as dt
import json
import re
import uuid
from pathlib import Path
from typing import Any

from core.memory_engine import allowed_scopes_for_agent, connect_db, enabled_agents, sync_index
from core.paths import SocietyPaths, load_mcp_registry, load_society_config
from core.secret_guard import redact

BOARD_COLUMNS: tuple[tuple[str, str], ...] = (
    ("urgent", "Urgent / Blockers"),
    ("waiting", "Waiting On"),
    ("decisions", "Decisions Needed"),
    ("reminders", "Pinned Reminders"),
)
BOARD_COLUMN_KEYS = {k for k, _ in BOARD_COLUMNS}
BOARD_COLUMN_LABELS = dict(BOARD_COLUMNS)

_CHECKBOX_RE = re.compile(r"^(\s*[-*]\s+)\[([ xX])\]\s+(.+?)\s*$")
_BULLET_RE = re.compile(r"^(\s*[-*]\s+)(.+?)\s*$")


def _board_file(paths: SocietyPaths) -> Path:
    return paths.state_dir / "board.json"


def _agent_scope(cfg: dict[str, Any], agent: str) -> str:
    meta = (cfg.get("agents") or {}).get(agent) or {}
    return "work" if meta.get("scope") == "work" else "personal"


def _scope_matches(item_scope: str, requested_scope: str) -> bool:
    if requested_scope == "work":
        return item_scope == "work"
    if requested_scope == "personal":
        return item_scope != "work"
    return True


def _days_left(due: str) -> int | None:
    raw = due.strip()
    if not raw:
        return None
    try:
        target = dt.date.fromisoformat(raw[:10])
    except ValueError:
        return None
    return (target - dt.date.today()).days


def _parse_task_file(ws: Path, agent: str, scope: str, path: Path, include_done: bool = True) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rel = str(path.relative_to(ws))
    tasks: list[dict[str, Any]] = []
    in_code_block = False
    for idx, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block or not stripped or stripped.startswith("#"):
            continue

        m_cb = _CHECKBOX_RE.match(line)
        if m_cb:
            done = m_cb.group(2).lower() == "x"
            text = m_cb.group(3).strip()
        else:
            m_b = _BULLET_RE.match(line)
            if not m_b or rel != "ops/NOW.md":
                continue
            done = False
            text = m_b.group(2).strip()

        if text.lower().startswith(("ready for initial tasks", "role:", "style:", "updated:")):
            continue
        if not include_done and done:
            continue
        tasks.append(
            {
                "id": f"{agent}:{rel}:{idx}",
                "agent": agent,
                "scope": scope,
                "file": rel,
                "line": idx,
                "done": done,
                "text": text,
            }
        )
    return tasks


def list_tasks(
    paths: SocietyPaths,
    cfg: dict[str, Any] | None = None,
    scope: str = "all",
    agent: str | None = None,
    include_done: bool = True,
) -> list[dict[str, Any]]:
    """Collect tasks from enabled workspaces' ops/NOW.md and ops/tasks.md safely under scope filter."""
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    active = enabled_agents(cfg_data)
    out: list[dict[str, Any]] = []
    for ag in active:
        if agent and ag != agent:
            continue
        ag_scope = _agent_scope(cfg_data, ag)
        if not _scope_matches(ag_scope, scope):
            continue
        ws = paths.workspace_for(ag, cfg_data)
        for rel in ("ops/NOW.md", "ops/tasks.md"):
            out.extend(_parse_task_file(ws, ag, ag_scope, ws / rel, include_done=include_done))
    return out


def add_task(
    paths: SocietyPaths,
    agent: str,
    text: str,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append a Markdown checkbox task to the target agent's ops/NOW.md and refresh FTS5."""
    clean_text = redact(text).strip()
    if not clean_text:
        raise ValueError("Task text cannot be empty.")
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    active = enabled_agents(cfg_data)
    if agent not in active:
        raise ValueError(f"Unknown or disabled agent '{agent}'.")
    ws = paths.workspace_for(agent, cfg_data)
    now_path = ws / "ops" / "NOW.md"
    now_path.parent.mkdir(parents=True, exist_ok=True)

    if now_path.is_file():
        lines = now_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    else:
        lines = [f"# {agent.title()} Active Now", ""]

    filtered = [ln for ln in lines if ln.strip() != "- Ready for initial tasks."]
    filtered.append(f"- [ ] {clean_text}")
    now_path.write_text("\n".join(filtered).rstrip() + "\n", encoding="utf-8")

    con = connect_db(paths.db_path)
    try:
        sync_index(con, paths, cfg_data, scopes=allowed_scopes_for_agent(cfg_data, agent))
    finally:
        con.close()

    return {
        "id": f"{agent}:ops/NOW.md:{len(filtered)}",
        "agent": agent,
        "scope": _agent_scope(cfg_data, agent),
        "file": "ops/NOW.md",
        "line": len(filtered),
        "done": False,
        "text": clean_text,
    }


def toggle_task(
    paths: SocietyPaths,
    task_id: str,
    done: bool | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Toggle a checklist line in ops/NOW.md or ops/tasks.md by ID (<agent>:<rel>:<line>)."""
    parts = task_id.split(":", 2)
    if len(parts) != 3 or parts[1] not in {"ops/NOW.md", "ops/tasks.md"}:
        raise ValueError(f"Invalid task ID '{task_id}'. Expected <agent>:<ops/NOW.md|ops/tasks.md>:<line>.")
    agent, rel, raw_line = parts
    try:
        lineno = int(raw_line)
    except ValueError as exc:
        raise ValueError(f"Invalid line number in task ID '{task_id}'.") from exc

    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    if agent not in enabled_agents(cfg_data):
        raise ValueError(f"Unknown or disabled agent '{agent}'.")
    ws = paths.workspace_for(agent, cfg_data)
    target = ws / rel
    if not target.is_file():
        raise FileNotFoundError(f"Task file does not exist: {target}")

    lines = target.read_text(encoding="utf-8", errors="ignore").splitlines()
    if lineno < 1 or lineno > len(lines):
        raise ValueError(f"Line {lineno} out of range in {target}.")

    orig = lines[lineno - 1]
    m_cb = _CHECKBOX_RE.match(orig)
    if m_cb:
        cur_done = m_cb.group(2).lower() == "x"
        next_done = (not cur_done) if done is None else bool(done)
        mark = "x" if next_done else " "
        text = m_cb.group(3).strip()
        lines[lineno - 1] = f"{m_cb.group(1)}[{mark}] {text}"
    else:
        m_b = _BULLET_RE.match(orig)
        if not m_b:
            raise ValueError(f"Line {lineno} in {target} is not a Markdown task item.")
        next_done = True if done is None else bool(done)
        mark = "x" if next_done else " "
        text = m_b.group(2).strip()
        lines[lineno - 1] = f"{m_b.group(1)}[{mark}] {text}"

    target.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    con = connect_db(paths.db_path)
    try:
        sync_index(con, paths, cfg_data, scopes=allowed_scopes_for_agent(cfg_data, agent))
    finally:
        con.close()

    return {
        "id": task_id,
        "agent": agent,
        "scope": _agent_scope(cfg_data, agent),
        "file": rel,
        "line": lineno,
        "done": next_done,
        "text": text,
    }


def _read_raw_board(paths: SocietyPaths) -> list[dict[str, Any]]:
    bf = _board_file(paths)
    if not bf.is_file():
        return []
    try:
        data = json.loads(bf.read_text(encoding="utf-8"))
        items = data.get("items") if isinstance(data, dict) else data
        if isinstance(items, list):
            return [dict(x) for x in items if isinstance(x, dict)]
    except (OSError, json.JSONDecodeError):
        pass
    return []


def _write_raw_board(paths: SocietyPaths, items: list[dict[str, Any]], cfg: dict[str, Any] | None = None) -> None:
    paths.state_dir.mkdir(parents=True, exist_ok=True)
    paths.memory_dir.mkdir(parents=True, exist_ok=True)
    _board_file(paths).write_text(json.dumps({"items": items}, indent=2) + "\n", encoding="utf-8")
    sync_board_markdown(paths, items, cfg=cfg)


def sync_board_markdown(
    paths: SocietyPaths,
    items: list[dict[str, Any]] | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Mirror board cards into isolated state/memory Markdown files and index FTS5."""
    all_items = _read_raw_board(paths) if items is None else items
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    paths.memory_dir.mkdir(parents=True, exist_ok=True)

    def render_scope_md(heading: str, target_scope: str) -> str:
        lines = [f"# {heading}", ""]
        scoped = [it for it in all_items if it.get("status", "active") != "done" and _scope_matches(str(it.get("scope") or "personal"), target_scope)]
        if not scoped:
            lines.append("- No active pinned notices.")
            return "\n".join(lines) + "\n"
        for col_key, col_label in BOARD_COLUMNS:
            col_items = [it for it in scoped if it.get("category") == col_key]
            if not col_items:
                continue
            lines.append(f"## {col_label}")
            for it in col_items:
                due_s = f" (due {it['due']})" if it.get("due") else ""
                body_s = f" — {it['body']}" if it.get("body") else ""
                lines.append(f"- **[{it.get('id')}]** ({it.get('owner')}) {it.get('title')}{due_s}{body_s}")
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    work_md = paths.memory_dir / "work-board.md"
    pers_md = paths.memory_dir / "personal-board.md"
    work_md.write_text(render_scope_md("Work Notice Board", "work"), encoding="utf-8")
    pers_md.write_text(render_scope_md("Personal Notice Board", "personal"), encoding="utf-8")

    con = connect_db(paths.db_path)
    try:
        sync_index(con, paths, cfg_data)
    finally:
        con.close()
    return {"work_board": str(work_md), "personal_board": str(pers_md)}


def load_board(
    paths: SocietyPaths,
    scope: str = "all",
    include_done: bool = False,
) -> list[dict[str, Any]]:
    """Return scoped Notice Board cards enriched with day countdowns."""
    out: list[dict[str, Any]] = []
    for item in _read_raw_board(paths):
        it_scope = str(item.get("scope") or "personal")
        if not _scope_matches(it_scope, scope):
            continue
        status = str(item.get("status") or "active")
        if not include_done and status == "done":
            continue
        enriched = dict(item)
        enriched["days_left"] = _days_left(str(item.get("due") or ""))
        out.append(enriched)
    return out


def add_notice(
    paths: SocietyPaths,
    title: str,
    category: str = "reminders",
    owner: str = "atlas",
    due: str = "",
    body: str = "",
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a secret-scrubbed Notice Board card strictly tagged work or personal."""
    clean_title = redact(title).strip()
    if not clean_title:
        raise ValueError("Notice title cannot be empty.")
    cat = category.strip().lower()
    if cat not in BOARD_COLUMN_KEYS:
        raise ValueError(f"Unknown category '{category}'. Choose: {', '.join(BOARD_COLUMN_KEYS)}.")
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    active = enabled_agents(cfg_data)
    norm_owner = owner.strip().lower()
    if norm_owner not in active:
        raise ValueError(f"Unknown owner '{owner}'. Choose: {', '.join(sorted(active.keys()))}.")

    scope = _agent_scope(cfg_data, norm_owner)
    item = {
        "id": uuid.uuid4().hex[:6],
        "title": clean_title,
        "body": redact(body).strip(),
        "category": cat,
        "owner": norm_owner,
        "scope": scope,
        "due": due.strip()[:10],
        "status": "active",
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    items = _read_raw_board(paths)
    items.append(item)
    _write_raw_board(paths, items, cfg=cfg_data)
    enriched = dict(item)
    enriched["days_left"] = _days_left(item["due"])
    return enriched


def update_notice(
    paths: SocietyPaths,
    item_id: str,
    category: str | None = None,
    status: str | None = None,
    title: str | None = None,
    due: str | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Move a Notice Board card between columns or mark it done/active."""
    items = _read_raw_board(paths)
    found: dict[str, Any] | None = None
    for it in items:
        if str(it.get("id")) == item_id.strip():
            if category is not None:
                cat = category.strip().lower()
                if cat not in BOARD_COLUMN_KEYS:
                    raise ValueError(f"Unknown category '{category}'.")
                it["category"] = cat
            if status is not None:
                st = status.strip().lower()
                if st not in {"active", "done"}:
                    raise ValueError(f"Invalid status '{status}'. Use active or done.")
                it["status"] = st
            if title is not None and title.strip():
                it["title"] = redact(title).strip()
            if due is not None:
                it["due"] = due.strip()[:10]
            found = dict(it)
            break
    if found is None:
        raise FileNotFoundError(f"Notice '{item_id}' not found.")
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    _write_raw_board(paths, items, cfg=cfg_data)
    found["days_left"] = _days_left(str(found.get("due") or ""))
    return found


def promote_notice_to_task(
    paths: SocietyPaths,
    item_id: str,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Promote a pinned Notice Board card into its owner workspace's ops/NOW.md checklist."""
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    items = _read_raw_board(paths)
    match = next((it for it in items if str(it.get("id")) == item_id.strip()), None)
    if match is None:
        raise FileNotFoundError(f"Notice '{item_id}' not found.")
    owner = str(match.get("owner") or "atlas")
    due_s = f" (due {match['due']})" if match.get("due") else ""
    body_s = f" — {match['body']}" if match.get("body") else ""
    task = add_task(paths, owner, f"{match['title']}{due_s}{body_s}", cfg=cfg_data)
    updated_notice = update_notice(paths, item_id, status="done", cfg=cfg_data)
    return {"notice": updated_notice, "task": task}


def _read_ws_mcp_entries(ws: Path) -> dict[str, dict[str, Any]]:
    for cand in (ws / ".mcp.json", ws / ".agents" / "mcp_config.json"):
        if not cand.is_file():
            continue
        try:
            data = json.loads(cand.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        servers = data.get("mcpServers") if isinstance(data, dict) else None
        if isinstance(servers, dict) and servers:
            return {str(k): v for k, v in servers.items() if isinstance(v, dict)}
    return {}


def integrations_summary(paths: SocietyPaths, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return secret-free MCP/connector matrix partitioned strictly across work vs personal."""
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    reg = load_mcp_registry(paths)
    work_list: list[dict[str, Any]] = []
    personal_list: list[dict[str, Any]] = []

    for bucket, dst in (("work", work_list), ("personal", personal_list)):
        raw_map = reg.get(bucket) or {}
        if not isinstance(raw_map, dict):
            continue
        for name in sorted(raw_map):
            entry = raw_map[name]
            if not isinstance(entry, dict):
                continue
            transport = "http" if ("url" in entry or "serverUrl" in entry or entry.get("type") == "http") else "stdio"
            dst.append(
                {
                    "name": name,
                    "scope": bucket,
                    "transport": transport,
                    "enabled": not bool(entry.get("disabled", False)),
                }
            )

    active = enabled_agents(cfg_data)
    if not work_list and not personal_list:
        ws_personal: dict[str, dict[str, Any]] = {}
        ws_work: dict[str, dict[str, Any]] = {}
        for ag, meta in active.items():
            entries = _read_ws_mcp_entries(paths.workspace_for(ag, cfg_data))
            if meta.get("scope") == "work":
                ws_work.update(entries)
            else:
                ws_personal.update(entries)
        for name in sorted(ws_personal):
            entry = ws_personal[name]
            personal_list.append(
                {
                    "name": name,
                    "scope": "personal",
                    "transport": "http" if ("url" in entry or "serverUrl" in entry or entry.get("type") == "http") else "stdio",
                    "enabled": not bool(entry.get("disabled", False)),
                }
            )
        for name in sorted(ws_work):
            if name in ws_personal:
                continue
            entry = ws_work[name]
            work_list.append(
                {
                    "name": name,
                    "scope": "work",
                    "transport": "http" if ("url" in entry or "serverUrl" in entry or entry.get("type") == "http") else "stdio",
                    "enabled": not bool(entry.get("disabled", False)),
                }
            )
    return {
        "registry_exists": paths.mcp_registry.is_file(),
        "registry_path": str(paths.mcp_registry),
        "work_servers": work_list,
        "personal_servers": personal_list,
        "linked_workspaces": {
            a: str(paths.workspace_for(a, cfg_data))
            for a, m in active.items()
            if m.get("workspace_path")
        },
        "referenced_repos": {
            a: [str(p) for p in paths.referenced_repos_for(a, cfg_data)]
            for a in active
            if paths.referenced_repos_for(a, cfg_data)
        },
    }


def render_tasks_text(paths: SocietyPaths, scope: str = "all", agent: str | None = None) -> str:
    cfg = load_society_config(paths)
    tasks = list_tasks(paths, cfg=cfg, scope=scope, agent=agent)
    lines = [f"Agent Society Tasks (scope={scope})", ""]
    if not tasks:
        lines.append("- No tasks recorded yet. Add one with `./bin/society tasks --agent atlas --add \"...\"`.")
        return "\n".join(lines)
    for t in tasks:
        box = "[x]" if t["done"] else "[ ]"
        lines.append(f"- {box} ({t['agent']}/{t['scope']}) {t['text']}  [{t['id']}]")
    return "\n".join(lines)


def render_board_text(paths: SocietyPaths, scope: str = "all", include_done: bool = False) -> str:
    items = load_board(paths, scope=scope, include_done=include_done)
    lines = [f"Agent Society Notice Board (scope={scope})", ""]
    if not items:
        lines.append("- Board is empty. Pin a note with `./bin/society board --add --title \"...\" --category urgent --owner atlas`.")
        return "\n".join(lines)
    for col_key, col_label in BOARD_COLUMNS:
        col_items = [it for it in items if it.get("category") == col_key]
        if not col_items:
            continue
        lines.append(f"{col_label}:")
        for it in col_items:
            dl = it.get("days_left")
            due_s = f" | due {it['due']}" + (f" ({dl}d)" if dl is not None else "") if it.get("due") else ""
            lines.append(f"  - [{it['id']}] ({it['owner']}/{it['scope']}) {it['title']}{due_s}")
    return "\n".join(lines)


def render_integrations_text(paths: SocietyPaths, scope: str = "all") -> str:
    cfg = load_society_config(paths)
    info = integrations_summary(paths, cfg)
    lines = [f"Bridge Integrations Status (registry={info['registry_path']})", ""]
    if _scope_matches("work", scope):
        w = info["work_servers"]
        lines.append(f"Work MCP Connectors (atlas only): {len(w)}")
        for s in w:
            lines.append(f"  - {s['name']} [{s['transport']}] ({'enabled' if s['enabled'] else 'disabled'})")
        if not w:
            lines.append("  - None configured yet (Slack, Mail/Drive, Issue Tracker, Notion go here).")
    if _scope_matches("personal", scope):
        p = info["personal_servers"]
        lines.append(f"Personal MCP Connectors (shared): {len(p)}")
        for s in p:
            lines.append(f"  - {s['name']} [{s['transport']}] ({'enabled' if s['enabled'] else 'disabled'})")
        if not p:
            lines.append("  - None configured yet.")
    return "\n".join(lines)


def render_dashboard_text(paths: SocietyPaths, scope: str = "all") -> str:
    cfg = load_society_config(paths)
    active = enabled_agents(cfg)
    tasks = list_tasks(paths, cfg=cfg, scope=scope)
    open_tasks = [t for t in tasks if not t["done"]]
    board_items = load_board(paths, scope=scope)
    info = integrations_summary(paths, cfg)

    lines = [
        f"=== AGENT SOCIETY DASHBOARD | User: {(cfg.get('user') or {}).get('display_name') or 'User'} | Scope: {scope} ===",
        f"Root: {paths.root} | Open Tasks: {len(open_tasks)} | Active Pins: {len(board_items)} | Work MCPs: {len(info['work_servers'])} | Personal MCPs: {len(info['personal_servers'])}",
        "",
        "Workspaces:",
    ]
    for ag, meta in active.items():
        ag_sc = str(meta.get("scope") or "personal")
        if not _scope_matches(ag_sc, scope):
            continue
        ag_open = sum(1 for t in open_tasks if t["agent"] == ag)
        lines.append(f"  - {ag:<8} [{ag_sc:<8}] open_tasks={ag_open:<2}  {paths.workspace_for(ag, cfg)}")
    lines.append("")
    lines.append(render_board_text(paths, scope=scope))
    lines.append("")
    lines.append(render_tasks_text(paths, scope=scope))
    return "\n".join(lines)


def run_terminal_dashboard(paths: SocietyPaths, scope: str = "all") -> int:
    """Launch an interactive curses dashboard with tabs for Overview, Tasks, Notice Board, and Bridge."""
    import sys

    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise RuntimeError(
            "Interactive dashboard requires a terminal TTY. Run `./bin/society dash --snapshot` for text output."
        )

    cur_scope = scope
    cur_tab = 0
    selected_idx = 0
    status_msg = "1:Overview 2:Tasks 3:Board 4:Bridge | a:Add x:Toggle m:Move p:Promote f:Scope v:View q:Quit"

    def _prompt_line(stdscr: Any, prompt: str) -> str:
        max_y, max_x = stdscr.getmaxyx()
        curses.echo()
        curses.curs_set(1)
        stdscr.move(max_y - 1, 0)
        stdscr.clrtoeol()
        stdscr.addnstr(max_y - 1, 0, prompt, max_x - 1)
        stdscr.refresh()
        try:
            raw = stdscr.getstr(max_y - 1, min(len(prompt), max_x - 2), 180)
            return raw.decode("utf-8", errors="ignore").strip()
        finally:
            curses.noecho()
            curses.curs_set(0)

    while True:
        action: dict[str, Any] = {"type": "quit"}

        def _tui(stdscr: Any) -> None:
            nonlocal cur_scope, cur_tab, selected_idx, status_msg
            curses.curs_set(0)
            stdscr.keypad(True)
            tab_names = ("1:Overview", "2:Tasklist", "3:Notice Board", "4:Bridge")

            while True:
                cfg = load_society_config(paths)
                tasks = list_tasks(paths, cfg=cfg, scope=cur_scope)
                pins = load_board(paths, scope=cur_scope)
                info = integrations_summary(paths, cfg)
                agents_items = [
                    (a, m) for a, m in enabled_agents(cfg).items()
                    if _scope_matches(str(m.get("scope") or "personal"), cur_scope)
                ]

                rows: list[tuple[str, Any]] = []
                if cur_tab == 0:
                    rows = [(f"[{m.get('scope','personal').upper()}] {a:<8} {paths.workspace_for(a, cfg)}", a) for a, m in agents_items]
                elif cur_tab == 1:
                    rows = [(f"[{'x' if t['done'] else ' '}] ({t['agent']}) {t['text']}", t) for t in tasks]
                elif cur_tab == 2:
                    rows = [(f"[{p['id']}] {BOARD_COLUMN_LABELS.get(p['category'], p['category'])} | ({p['owner']}) {p['title']}", p) for p in pins]
                else:
                    all_mcps = (info["work_servers"] if _scope_matches("work", cur_scope) else []) + (info["personal_servers"] if _scope_matches("personal", cur_scope) else [])
                    rows = [(f"[{s['scope'].upper()}] {s['name']} ({s['transport']})", s) for s in all_mcps] or [("(No MCP integrations configured yet)", None)]

                selected_idx = min(selected_idx, max(0, len(rows) - 1))
                stdscr.erase()
                max_y, max_x = stdscr.getmaxyx()
                hdr = f" AGENT SOCIETY DASHBOARD | {' '.join(f'[{t}]' if i == cur_tab else t for i, t in enumerate(tab_names))} | scope={cur_scope} "
                stdscr.addnstr(0, 0, hdr.ljust(max_x - 1), max_x - 1, curses.A_REVERSE)

                for i, (label, _) in enumerate(rows):
                    y = 2 + i
                    if y >= max_y - 2:
                        break
                    attr = curses.A_REVERSE if i == selected_idx else curses.A_NORMAL
                    stdscr.addnstr(y, 1, label.ljust(max_x - 3), max_x - 3, attr)

                stdscr.addnstr(max_y - 1, 0, f" {status_msg} ".ljust(max_x - 1), max_x - 1, curses.A_REVERSE)
                stdscr.refresh()

                ch = stdscr.getch()
                if ch in (ord("q"), ord("Q"), 27):
                    action["type"] = "quit"
                    return
                if ch in (ord("1"), ord("2"), ord("3"), ord("4")):
                    cur_tab = int(chr(ch)) - 1
                    selected_idx = 0
                elif ch in (curses.KEY_UP, ord("k")):
                    selected_idx = (selected_idx - 1) % max(1, len(rows))
                elif ch in (curses.KEY_DOWN, ord("j")):
                    selected_idx = (selected_idx + 1) % max(1, len(rows))
                elif ch == ord("f"):
                    order = ("all", "work", "personal")
                    cur_scope = order[(order.index(cur_scope) + 1) % len(order)]
                    selected_idx = 0
                elif ch == ord("a"):
                    if cur_tab == 2:
                        title = _prompt_line(stdscr, "New Notice title: ")
                        if title:
                            owner = "scout" if cur_scope == "personal" else "atlas"
                            created = add_notice(paths, title, owner=owner, cfg=cfg)
                            status_msg = f"Pinned [{created['id']}] for {owner}."
                    else:
                        text = _prompt_line(stdscr, "New Task text: ")
                        if text:
                            ag = "scout" if cur_scope == "personal" else "atlas"
                            add_task(paths, ag, text, cfg=cfg)
                            status_msg = f"Added task to {ag}/ops/NOW.md."
                elif ch == ord("x") and rows:
                    payload = rows[selected_idx][1]
                    if cur_tab == 1 and isinstance(payload, dict) and payload.get("id"):
                        upd = toggle_task(paths, payload["id"], cfg=cfg)
                        status_msg = f"Marked {'done' if upd['done'] else 'open'}: {upd['text'][:40]}"
                    elif cur_tab == 2 and isinstance(payload, dict) and payload.get("id"):
                        update_notice(paths, payload["id"], status="done", cfg=cfg)
                        status_msg = f"Cleared notice {payload['id']}."
                elif ch == ord("m") and cur_tab == 2 and rows:
                    payload = rows[selected_idx][1]
                    if isinstance(payload, dict) and payload.get("id"):
                        col_keys = [k for k, _ in BOARD_COLUMNS]
                        nxt = col_keys[(col_keys.index(payload["category"]) + 1) % len(col_keys)]
                        update_notice(paths, payload["id"], category=nxt, cfg=cfg)
                        status_msg = f"Moved {payload['id']} -> {BOARD_COLUMN_LABELS[nxt]}."
                elif ch == ord("p") and cur_tab == 2 and rows:
                    payload = rows[selected_idx][1]
                    if isinstance(payload, dict) and payload.get("id"):
                        res = promote_notice_to_task(paths, payload["id"], cfg=cfg)
                        status_msg = f"Promoted {payload['id']} to {res['task']['agent']}/ops/NOW.md."
                elif ch == ord("v"):
                    action["type"] = "view"
                    return

        curses.wrapper(_tui)
        if action["type"] == "quit":
            return 0
        if action["type"] == "view":
            from core.panel import launch_claude_agent_view

            launch_claude_agent_view(paths)
            return 0
