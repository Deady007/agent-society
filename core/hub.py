"""Unified Web Dashboard UI: Left Agent Sidebar, Chat, Tasklist, Scoped Notice Board & Bridge Status."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from core.board import (
    BOARD_COLUMNS,
    add_notice,
    add_task,
    integrations_summary,
    list_tasks,
    load_board,
    promote_notice_to_task,
    toggle_task,
    update_notice,
)
from core.cli_adapters import sync_adapters
from core.memory_engine import allowed_scopes_for_agent, connect_db, enabled_agents, search_memory, sync_index
from core.panel import _clean_claude_env, detected_clis, detect_runtime_cli, list_live_claude_sessions
from core.paths import SocietyPaths, load_society_config
from core.secret_guard import scan_tree_for_secrets

ANSI_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")


def _strip_ansi(raw: str) -> str:
    return ANSI_RE.sub("", raw).replace("\r", "")


def build_hub_state(paths: SocietyPaths) -> dict[str, Any]:
    """Return live status, NOW.md preview, tasks, Notice Board, integrations, and recent output."""
    cfg = load_society_config(paths)
    active = enabled_agents(cfg)
    live = list_live_claude_sessions(paths, include_all=True)
    claude_bin = shutil.which("claude")
    agents_out: list[dict[str, Any]] = []

    for agent, meta in active.items():
        ws = paths.workspace_for(agent, cfg)
        now_file = ws / "ops" / "NOW.md"
        now_text = now_file.read_text(encoding="utf-8", errors="ignore").strip() if now_file.is_file() else ""
        skills_dir = ws / ".claude" / "skills"
        skills = (
            sorted(d.name for d in skills_dir.iterdir() if d.is_dir() and (d / "SKILL.md").is_file())
            if skills_dir.is_dir()
            else []
        )
        sess = live.get(agent) or {}
        logs_text = ""
        if claude_bin and sess.get("id"):
            try:
                proc = subprocess.run(
                    ["claude", "logs", str(sess["id"])],
                    env=_clean_claude_env(),
                    text=True,
                    capture_output=True,
                    timeout=5,
                )
                logs_text = _strip_ansi(proc.stdout or "")[-3500:]
            except (OSError, subprocess.SubprocessError):
                logs_text = ""

        agents_out.append(
            {
                "name": agent,
                "title": meta.get("title") or agent.title(),
                "scope": meta.get("scope") or "personal",
                "role_summary": meta.get("role_summary") or "",
                "workspace": str(ws),
                "referenced_repos": [str(p) for p in paths.referenced_repos_for(agent, cfg)],
                "skills": skills,
                "now_md": now_text,
                "session": sess,
                "logs": logs_text,
            }
        )

    return {
        "root": str(paths.root),
        "user": (cfg.get("user") or {}).get("display_name") or "User",
        "onboarded": bool(cfg.get("onboarded", False)),
        "primary_cli": detect_runtime_cli(cfg, "auto"),
        "detected_clis": detected_clis(),
        "claude_installed": bool(claude_bin),
        "agents": agents_out,
        "tasks": list_tasks(paths, cfg=cfg, scope="all"),
        "board_columns": [{"key": k, "label": lbl} for k, lbl in BOARD_COLUMNS],
        "board": load_board(paths, scope="all", include_done=False),
        "integrations": integrations_summary(paths, cfg),
    }


def send_agent_prompt(paths: SocietyPaths, agent: str, message: str, cli: str = "auto") -> dict[str, Any]:
    """Send a turn to an agent workspace cleanly via Claude, Antigravity, or Codex CLI."""
    cfg = load_society_config(paths)
    ws = paths.workspace_for(agent, cfg)
    if not ws.is_dir():
        raise FileNotFoundError(f"Workspace missing for '{agent}'.")

    chosen = detect_runtime_cli(cfg, cli)
    if chosen not in {"claude", "agy", "codex"} or not shutil.which(chosen):
        for cand in ("claude", "agy", "codex"):
            if shutil.which(cand):
                chosen = cand
                break

    if not shutil.which(chosen):
        raise RuntimeError("No supported CLI (`claude`, `agy`, or `codex`) is installed on PATH.")

    refs = paths.referenced_repos_for(agent, cfg)
    if chosen == "agy":
        cmd = ["agy", "--no-server", "-p"]
        for r in refs:
            cmd.extend(["--add-dir", str(r)])
        cmd.append(message)
    elif chosen == "codex":
        cmd = ["codex", "exec", message]
    else:
        live = list_live_claude_sessions(paths, include_all=True)
        sess_id = (live.get(agent) or {}).get("sessionId")
        cmd = ["claude", "-p"]
        for r in refs:
            cmd.extend(["--add-dir", str(r)])
        if sess_id:
            cmd.extend(["--resume", str(sess_id)])
        cmd.append(message)

    proc = subprocess.run(cmd, cwd=str(ws), env=_clean_claude_env(), text=True, capture_output=True, timeout=180)
    return {
        "agent": agent,
        "cli": chosen,
        "returncode": proc.returncode,
        "reply": _strip_ansi(proc.stdout or proc.stderr or "").strip(),
    }


def _run_quick_action(paths: SocietyPaths, action: str) -> dict[str, Any]:
    cfg = load_society_config(paths)
    if action == "index":
        con = connect_db(paths.db_path)
        try:
            stats = sync_index(con, paths, cfg)
        finally:
            con.close()
        return {"action": "index", "ok": True, "stats": stats}
    if action == "adapters":
        res = sync_adapters(paths)
        return {"action": "adapters", "ok": True, "synced_count": len(res)}
    if action == "doctor":
        issues: list[str] = []
        for ag, meta in enabled_agents(cfg).items():
            ws = paths.workspace_for(ag, cfg)
            for req in ("CLAUDE.md", "AGENTS.md", ".claude/settings.json", ".mcp.json", ".codex/config.toml"):
                if not (ws / req).is_file():
                    issues.append(f"Missing {ws / req}")
        secrets = scan_tree_for_secrets(paths.workspaces_dir) if paths.workspaces_dir.exists() else []
        return {"action": "doctor", "ok": not issues and not secrets, "issues": issues, "secrets": secrets}
    raise ValueError(f"Unknown action '{action}'.")


_HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Agent Society — Command Dashboard</title>
<style>
  :root { color-scheme: dark; --bg:#0d1117; --panel:#161b22; --card:#1b212b; --border:#30363d; --text:#e6edf3; --muted:#8b949e; --accent:#58a6ff; --work:#d29922; --ok:#3fb950; --danger:#f85149; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:ui-sans-serif,system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); height:100vh; display:flex; }
  aside { width:290px; border-right:1px solid var(--border); background:var(--panel); display:flex; flex-direction:column; }
  header { padding:14px 16px; border-bottom:1px solid var(--border); font-weight:600; display:flex; justify-content:space-between; align-items:center; }
  .scope-bar { display:flex; gap:4px; padding:8px; border-bottom:1px solid var(--border); }
  .scope-btn { flex:1; background:var(--bg); color:var(--muted); border:1px solid var(--border); border-radius:6px; padding:5px 8px; font-size:12px; cursor:pointer; }
  .scope-btn.active { color:var(--text); border-color:var(--accent); background:#1c2533; font-weight:600; }
  #agent-list { flex:1; overflow:auto; padding:8px; }
  .item { padding:10px 12px; border-radius:8px; cursor:pointer; margin-bottom:4px; border:1px solid transparent; }
  .item:hover { background:#1f242c; }
  .item.active { background:#1c2533; border-color:var(--accent); }
  .row { display:flex; justify-content:space-between; align-items:center; font-size:14px; font-weight:600; }
  .badge { font-size:11px; padding:2px 6px; border-radius:999px; background:#21262d; color:var(--muted); }
  .badge.work { color:var(--work); }
  .badge.personal { color:var(--accent); }
  .badge.blocked, .badge.running, .badge.ok { color:var(--ok); }
  .badge.warn { color:var(--danger); }
  .sub { font-size:12px; color:var(--muted); margin-top:4px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .side-foot { padding:8px; border-top:1px solid var(--border); display:grid; grid-template-columns:1fr 1fr; gap:6px; }
  .ghost-btn { background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:6px; padding:6px 8px; font-size:12px; cursor:pointer; }
  .ghost-btn:hover { border-color:var(--accent); }
  main { flex:1; display:flex; flex-direction:column; overflow:hidden; }
  #top { padding:12px 20px; border-bottom:1px solid var(--border); display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; }
  .tabs { display:flex; gap:6px; }
  .tab { background:var(--panel); color:var(--muted); border:1px solid var(--border); border-radius:6px; padding:6px 12px; font-size:13px; cursor:pointer; }
  .tab.active { color:#0d1117; background:var(--accent); border-color:var(--accent); font-weight:600; }
  #skills { padding:8px 20px; border-bottom:1px solid var(--border); display:flex; flex-wrap:wrap; gap:6px; background:#0f141b; }
  .chip { font-size:11px; padding:2px 8px; border-radius:12px; background:#21262d; color:var(--accent); }
  .view { flex:1; overflow:auto; padding:16px 20px; display:none; }
  .view.active { display:block; }
  .grid-2 { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
  .board-cols { display:grid; grid-template-columns:repeat(4,minmax(190px,1fr)); gap:12px; margin-top:12px; }
  .col { background:var(--panel); border:1px solid var(--border); border-radius:8px; padding:10px; min-height:240px; }
  .col h4 { margin:0 0 10px 0; font-size:12px; color:var(--muted); text-transform:uppercase; }
  .note { background:var(--card); border:1px solid var(--border); border-radius:6px; padding:8px 10px; margin-bottom:8px; }
  .note-actions { display:flex; gap:6px; margin-top:6px; flex-wrap:wrap; }
  .mini-btn { font-size:11px; background:#21262d; color:var(--text); border:1px solid var(--border); border-radius:4px; padding:2px 6px; cursor:pointer; }
  .card { background:var(--panel); border:1px solid var(--border); border-radius:8px; padding:12px 14px; overflow:auto; margin-bottom:14px; }
  .card h3 { margin:0 0 8px 0; font-size:13px; color:var(--muted); text-transform:uppercase; }
  pre { white-space:pre-wrap; font-family:ui-monospace,monospace; font-size:12px; margin:0; line-height:1.45; }
  .task-row { display:flex; align-items:center; gap:8px; padding:6px 4px; border-bottom:1px solid #21262d; font-size:13px; }
  .task-row.done span.txt { text-decoration:line-through; color:var(--muted); }
  .inline-form { display:flex; gap:8px; flex-wrap:wrap; margin-bottom:12px; }
  input, select { background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:6px; padding:8px 10px; font-size:13px; }
  .grow { flex:1; min-width:160px; }
  .primary-btn { background:var(--accent); color:#0d1117; border:0; border-radius:6px; padding:8px 14px; font-weight:600; cursor:pointer; }
  .primary-btn:disabled { opacity:.5; cursor:wait; }
  form#chat-form { padding:10px 20px; border-top:1px solid var(--border); display:flex; gap:8px; background:var(--panel); }
  @media (max-width:960px) { .grid-2,.board-cols { grid-template-columns:1fr; } aside { width:220px; } }
</style>
</head>
<body>
  <aside>
    <header><span>Agent Society</span><span id="user-tag" class="badge"></span></header>
    <div class="scope-bar">
      <button class="scope-btn active" onclick="setScope('all',this)">All</button>
      <button class="scope-btn" onclick="setScope('work',this)">Work</button>
      <button class="scope-btn" onclick="setScope('personal',this)">Personal</button>
    </div>
    <div id="agent-list"></div>
    <div class="side-foot">
      <button class="ghost-btn" onclick="runAction('doctor')">Doctor</button>
      <button class="ghost-btn" onclick="runAction('index')">Re-Index</button>
    </div>
  </aside>
  <main>
    <div id="top">
      <div><strong id="agent-title">Select an agent</strong> <span id="agent-meta" class="sub"></span></div>
      <div class="tabs">
        <button class="tab active" onclick="setTab(0)">[1] Overview</button>
        <button class="tab" onclick="setTab(1)">[2] Tasklist</button>
        <button class="tab" onclick="setTab(2)">[3] Notice Board</button>
        <button class="tab" onclick="setTab(3)">[4] Memory &amp; Bridge</button>
        <a class="tab" href="http://127.0.0.1:4747" target="_blank" rel="noopener" style="text-decoration:none" title="Start with: ./bin/society room">3D Room (:4747) ↗</a>
      </div>
    </div>
    <div id="skills"></div>

    <section class="view active" id="tab-0">
      <div class="grid-2">
        <div class="card"><h3>Hot State (ops/NOW.md)</h3><pre id="now-md"></pre></div>
        <div class="card"><h3>Live Output / Reply</h3><pre id="live-out"></pre></div>
      </div>
    </section>

    <section class="view" id="tab-1">
      <div class="card">
        <h3>Add Task Directly Into ops/NOW.md</h3>
        <div class="inline-form">
          <select id="task-agent"></select>
          <input id="task-text" class="grow" placeholder="Task description..." />
          <button class="primary-btn" onclick="addTask()">Add Task</button>
        </div>
        <div id="task-list"></div>
      </div>
    </section>

    <section class="view" id="tab-2">
      <div class="card">
        <h3>Pin to Notice Board (Isolated by Work vs Personal · 3D Room: <code>./bin/society room</code> on :4747)</h3>
        <div class="inline-form">
          <input id="note-title" class="grow" placeholder="Title or reminder..." />
          <select id="note-owner"></select>
          <select id="note-cat">
            <option value="urgent">Urgent / Blockers</option>
            <option value="waiting">Waiting On</option>
            <option value="decisions">Decisions Needed</option>
            <option value="reminders" selected>Pinned Reminders</option>
          </select>
          <input id="note-due" type="date" />
          <button class="primary-btn" onclick="addNotice()">Pin Note</button>
        </div>
      </div>
      <div class="board-cols" id="board-cols"></div>
    </section>

    <section class="view" id="tab-3">
      <div class="card">
        <h3>Scoped FTS5 Memory Search (/)</h3>
        <div class="inline-form">
          <input id="mem-q" class="grow" placeholder="Search notes, docs, linked repos..." />
          <button class="primary-btn" onclick="searchMem()">Search</button>
        </div>
        <pre id="mem-out">(Enter terms to search inside active scope.)</pre>
      </div>
      <div class="card">
        <h3>Bridge MCP Integrations &amp; Linked Repos</h3>
        <pre id="bridge-out"></pre>
      </div>
    </section>

    <form id="chat-form">
      <select id="chat-cli">
        <option value="auto">CLI: Auto</option>
        <option value="claude">Claude</option>
        <option value="agy">Antigravity (agy)</option>
        <option value="codex">Codex</option>
      </select>
      <input id="prompt-in" class="grow" placeholder="Message selected agent..." autocomplete="off" />
      <button id="send-btn" class="primary-btn" type="submit">Send</button>
    </form>
  </main>
<script>
let state = { agents: [], tasks: [], board: [], board_columns: [], integrations: {} };
let current = null, curTab = 0, curScope = 'all', customReply = {};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const matchesScope = sc => curScope === 'all' || (curScope === 'work' ? sc === 'work' : sc !== 'work');

function setScope(sc, btn) {
  curScope = sc;
  document.querySelectorAll('.scope-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  const firstVisible = state.agents.find(a => matchesScope(a.scope));
  if (firstVisible && (!current || !matchesScope((state.agents.find(x=>x.name===current)||{}).scope))) current = firstVisible.name;
  render();
}
function setTab(i) {
  curTab = i;
  document.querySelectorAll('.tab').forEach((b, idx) => b.classList.toggle('active', idx === i));
  document.querySelectorAll('.view').forEach((v, idx) => v.classList.toggle('active', idx === i));
}
async function load() {
  const res = await fetch('/api/state');
  state = await res.json();
  document.getElementById('user-tag').textContent = state.user || 'User';
  if (!current && state.agents.length) current = state.agents[0].name;
  render();
}
function render() {
  const list = document.getElementById('agent-list');
  list.innerHTML = '';
  const visibleAgents = state.agents.filter(a => matchesScope(a.scope));
  for (const a of visibleAgents) {
    const el = document.createElement('div');
    el.className = 'item' + (a.name === current ? ' active' : '');
    const st = (a.session && a.session.state) || 'idle';
    const openCnt = (state.tasks || []).filter(t => t.agent === a.name && !t.done).length;
    el.innerHTML = `<div class="row"><span>${esc(a.name)}</span><span class="badge ${a.scope==='work'?'work':st}">${a.scope==='work'?'WORK':esc(st)}${openCnt?` · ${openCnt}`:''}</span></div><div class="sub">${esc(a.role_summary)}</div>`;
    el.onclick = () => { current = a.name; render(); };
    list.appendChild(el);
  }

  for (const selId of ['task-agent', 'note-owner']) {
    const selEl = document.getElementById(selId);
    const prev = selEl.value;
    selEl.innerHTML = visibleAgents.map(a => `<option value="${esc(a.name)}">${esc(a.name)} (${esc(a.scope)})</option>`).join('');
    if (visibleAgents.some(a => a.name === prev)) selEl.value = prev;
    else if (current && visibleAgents.some(a => a.name === current)) selEl.value = current;
  }

  const sel = state.agents.find(x => x.name === current) || visibleAgents[0];
  if (sel) {
    document.getElementById('agent-title').textContent = sel.title;
    document.getElementById('agent-meta').textContent = sel.workspace;
    document.getElementById('now-md').textContent = sel.now_md || '(empty)';
    document.getElementById('live-out').textContent = customReply[sel.name] || sel.logs || '(no background logs yet — send a prompt below or run ./bin/society view)';
    document.getElementById('skills').innerHTML = (sel.skills || []).map(s => `<span class="chip">/${esc(s)}</span>`).join('');
  }

  const tl = document.getElementById('task-list');
  const tFiltered = (state.tasks || []).filter(t => matchesScope(t.scope));
  tl.innerHTML = tFiltered.length ? tFiltered.map(t =>
    `<div class="task-row ${t.done?'done':''}">` +
    `<input type="checkbox" ${t.done?'checked':''} onchange="toggleTask('${esc(t.id)}')" />` +
    `<span class="badge ${t.scope==='work'?'work':'personal'}">${esc(t.agent)}</span>` +
    `<span class="txt grow">${esc(t.text)}</span></div>`
  ).join('') : '<div class="sub">No tasks in this scope yet.</div>';

  const bc = document.getElementById('board-cols');
  const cols = state.board_columns || [];
  const pins = (state.board || []).filter(n => matchesScope(n.scope));
  bc.innerHTML = cols.map(c => {
    const cards = pins.filter(n => n.category === c.key);
    const nextCol = cols[(cols.findIndex(x=>x.key===c.key)+1) % cols.length].key;
    return `<div class="col"><h4>${esc(c.label)} (${cards.length})</h4>` +
      cards.map(n => {
        const dl = typeof n.days_left === 'number' ? `<span class="badge ${n.days_left<0?'warn':'ok'}">${n.days_left}d</span>` : '';
        return `<div class="note"><div class="row"><span>${esc(n.title)}</span><span class="badge ${n.scope==='work'?'work':'personal'}">${esc(n.owner)}</span></div>` +
          `<div class="sub">${n.due?esc(n.due)+' ':''}${dl}</div>` +
          `<div class="note-actions"><button class="mini-btn" onclick="boardOp('move','${esc(n.id)}','${esc(nextCol)}')">Move</button>` +
          `<button class="mini-btn" onclick="boardOp('promote','${esc(n.id)}')">To Task</button>` +
          `<button class="mini-btn" onclick="boardOp('done','${esc(n.id)}')">Done</button></div></div>`;
      }).join('') + `</div>`;
  }).join('');

  const integ = state.integrations || {};
  const lines = [
    `Registry: ${integ.registry_path || 'missing'} (${integ.registry_exists ? 'exists' : 'using defaults'})`,
    `Doctor/Primary CLI: ${state.primary_cli} | Installed: ${(state.detected_clis||[]).join(', ') || 'none'}`,
    '',
  ];
  if (matchesScope('work')) {
    lines.push('Work MCP Servers (atlas only):');
    const ws = integ.work_servers || [];
    lines.push(...(ws.length ? ws.map(s => `  - ${s.name} [${s.transport}] (${s.enabled?'enabled':'disabled'})`) : ['  - None configured yet']));
  }
  if (matchesScope('personal')) {
    lines.push('', 'Personal MCP Servers:');
    const ps = integ.personal_servers || [];
    lines.push(...(ps.length ? ps.map(s => `  - ${s.name} [${s.transport}] (${s.enabled?'enabled':'disabled'})`) : ['  - None configured yet']));
  }
  lines.push('', 'Linked External Workspaces: ' + JSON.stringify(integ.linked_workspaces || {}));
  lines.push('Referenced Repos: ' + JSON.stringify(integ.referenced_repos || {}));
  document.getElementById('bridge-out').textContent = lines.join('\\n');
}

async function addTask() {
  const agent = document.getElementById('task-agent').value;
  const text = document.getElementById('task-text').value.trim();
  if (!text) return;
  await fetch('/api/task', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action:'add', agent, text}) });
  document.getElementById('task-text').value = '';
  await load();
}
async function toggleTask(id) {
  await fetch('/api/task', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action:'toggle', id}) });
  await load();
}
async function addNotice() {
  const title = document.getElementById('note-title').value.trim();
  if (!title) return;
  const owner = document.getElementById('note-owner').value;
  const category = document.getElementById('note-cat').value;
  const due = document.getElementById('note-due').value;
  await fetch('/api/board', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action:'add', title, owner, category, due}) });
  document.getElementById('note-title').value = '';
  await load();
}
async function boardOp(action, id, category) {
  await fetch('/api/board', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action, id, category}) });
  await load();
}
async function searchMem() {
  const q = document.getElementById('mem-q').value.trim();
  if (!q) return;
  const res = await fetch(`/api/query?q=${encodeURIComponent(q)}&scope=${encodeURIComponent(curScope)}`);
  const d = await res.json();
  document.getElementById('mem-out').textContent = (d.hits || []).length
    ? d.hits.map(h => `- [${h.scope}] ${h.path} (${h.heading})\\n  ${h.snippet}`).join('\\n\\n')
    : '(No matches in active scope.)';
}
async function runAction(action) {
  const res = await fetch('/api/action', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action}) });
  const d = await res.json();
  if (current) customReply[current] = JSON.stringify(d, null, 2);
  await load();
}

document.addEventListener('keydown', e => {
  if (['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName)) return;
  if (['1','2','3','4'].includes(e.key)) setTab(Number(e.key) - 1);
  if (e.key === '/') { e.preventDefault(); setTab(3); document.getElementById('mem-q').focus(); }
});
document.getElementById('chat-form').onsubmit = async (e) => {
  e.preventDefault();
  const inp = document.getElementById('prompt-in');
  const btn = document.getElementById('send-btn');
  const cli = document.getElementById('chat-cli').value;
  const msg = inp.value.trim();
  if (!msg || !current) return;
  btn.disabled = true;
  document.getElementById('live-out').textContent = 'Running turn...';
  try {
    const res = await fetch('/api/send', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({agent:current, message:msg, cli}) });
    const out = await res.json();
    customReply[current] = out.reply || out.error || 'Done.';
    inp.value = '';
    await load();
  } finally { btn.disabled = false; }
};
load();
setInterval(load, 8000);
</script>
</body>
</html>
"""


def serve_hub(paths: SocietyPaths, host: str = "127.0.0.1", port: int = 4410) -> None:
    """Serve the unified Agent Society Dashboard, Tasklist, Notice Board & Chat Web UI."""

    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, obj: Any) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(length).decode("utf-8") if length else "{}"
            parsed = json.loads(raw or "{}")
            return parsed if isinstance(parsed, dict) else {}

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/api/state":
                self._send_json(200, build_hub_state(paths))
                return
            if parsed.path == "/api/query":
                qs = parse_qs(parsed.query)
                q = (qs.get("q") or [""])[0]
                sc = (qs.get("scope") or ["all"])[0]
                cfg = load_society_config(paths)
                scopes = allowed_scopes_for_agent(cfg, "atlas" if sc == "work" else ("scout" if sc == "personal" else None))
                con = connect_db(paths.db_path)
                try:
                    sync_index(con, paths, cfg, scopes=scopes)
                    hits = search_memory(con, q, scopes=scopes, limit=8)
                finally:
                    con.close()
                self._send_json(200, {"count": len(hits), "hits": hits})
                return
            raw = _HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            try:
                body = self._read_body()
                if path == "/api/send":
                    res = send_agent_prompt(
                        paths,
                        str(body.get("agent") or ""),
                        str(body.get("message") or ""),
                        cli=str(body.get("cli") or "auto"),
                    )
                    self._send_json(200, res)
                    return
                if path == "/api/task":
                    act = str(body.get("action") or "")
                    if act == "add":
                        self._send_json(200, add_task(paths, str(body.get("agent") or "atlas"), str(body.get("text") or "")))
                        return
                    if act == "toggle":
                        self._send_json(200, toggle_task(paths, str(body.get("id") or "")))
                        return
                    raise ValueError(f"Unknown task action '{act}'.")
                if path == "/api/board":
                    act = str(body.get("action") or "")
                    if act == "add":
                        self._send_json(
                            200,
                            add_notice(
                                paths,
                                str(body.get("title") or ""),
                                category=str(body.get("category") or "reminders"),
                                owner=str(body.get("owner") or "atlas"),
                                due=str(body.get("due") or ""),
                                body=str(body.get("body") or ""),
                            ),
                        )
                        return
                    if act == "move":
                        self._send_json(
                            200,
                            update_notice(paths, str(body.get("id") or ""), category=str(body.get("category") or "reminders")),
                        )
                        return
                    if act == "done":
                        self._send_json(200, update_notice(paths, str(body.get("id") or ""), status="done"))
                        return
                    if act == "promote":
                        self._send_json(200, promote_notice_to_task(paths, str(body.get("id") or "")))
                        return
                    raise ValueError(f"Unknown board action '{act}'.")
                if path == "/api/action":
                    self._send_json(200, _run_quick_action(paths, str(body.get("action") or "")))
                    return
                self._send_json(404, {"error": "Not found"})
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Agent Society Side-View Hub running on http://{host}:{port} (Ctrl+C to stop)")
    print(f"SSH port-forward hint: ssh -L {port}:{host}:{port} <user>@<host>")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nHub stopped.")
    finally:
        server.server_close()
