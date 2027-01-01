"""Lightweight Antigravity-style Web Hub UI with persistent Left Agent View and live chat/logs."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from core.memory_engine import enabled_agents
from core.panel import _clean_claude_env, list_live_claude_sessions
from core.paths import SocietyPaths, load_society_config

ANSI_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")


def _strip_ansi(raw: str) -> str:
    return ANSI_RE.sub("", raw).replace("\r", "")


def build_hub_state(paths: SocietyPaths) -> dict[str, Any]:
    """Return live status, NOW.md preview, skills, and recent output for all enabled agents."""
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
        "claude_installed": bool(claude_bin),
        "agents": agents_out,
    }


def send_agent_prompt(paths: SocietyPaths, agent: str, message: str) -> dict[str, Any]:
    """Send a turn to an agent workspace cleanly via Claude Code or return helpful error."""
    cfg = load_society_config(paths)
    ws = paths.workspace_for(agent, cfg)
    if not ws.is_dir():
        raise FileNotFoundError(f"Workspace missing for '{agent}'.")
    claude_bin = shutil.which("claude")
    if not claude_bin:
        raise RuntimeError("`claude` CLI is not installed on PATH.")
    live = list_live_claude_sessions(paths, include_all=True)
    sess_id = (live.get(agent) or {}).get("sessionId")
    cmd = ["claude", "-p"]
    if sess_id:
        cmd.extend(["--resume", str(sess_id)])
    cmd.append(message)
    proc = subprocess.run(cmd, cwd=str(ws), env=_clean_claude_env(), text=True, capture_output=True, timeout=180)
    return {
        "agent": agent,
        "returncode": proc.returncode,
        "reply": _strip_ansi(proc.stdout or proc.stderr or "").strip(),
    }


_HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Agent Society — Side Agent View</title>
<style>
  :root { color-scheme: dark; --bg:#0d1117; --panel:#161b22; --border:#30363d; --text:#e6edf3; --muted:#8b949e; --accent:#58a6ff; --work:#d29922; --ok:#3fb950; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:ui-sans-serif,system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); height:100vh; display:flex; }
  aside { width:290px; border-right:1px solid var(--border); background:var(--panel); display:flex; flex-direction:column; }
  header { padding:14px 16px; border-bottom:1px solid var(--border); font-weight:600; display:flex; justify-content:space-between; align-items:center; }
  #agent-list { flex:1; overflow:auto; padding:8px; }
  .item { padding:10px 12px; border-radius:8px; cursor:pointer; margin-bottom:4px; border:1px solid transparent; }
  .item:hover { background:#1f242c; }
  .item.active { background:#1c2533; border-color:var(--accent); }
  .row { display:flex; justify-content:space-between; align-items:center; font-size:14px; font-weight:600; }
  .badge { font-size:11px; padding:2px 6px; border-radius:999px; background:#21262d; color:var(--muted); }
  .badge.work { color:var(--work); }
  .badge.blocked, .badge.running { color:var(--ok); }
  .sub { font-size:12px; color:var(--muted); margin-top:4px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  main { flex:1; display:flex; flex-direction:column; overflow:hidden; }
  #top { padding:14px 20px; border-bottom:1px solid var(--border); display:flex; justify-content:space-between; align-items:center; }
  #skills { padding:8px 20px; border-bottom:1px solid var(--border); display:flex; flex-wrap:wrap; gap:6px; background:#0f141b; }
  .chip { font-size:11px; padding:2px 8px; border-radius:12px; background:#21262d; color:var(--accent); }
  #body { flex:1; overflow:auto; padding:16px 20px; display:grid; grid-template-columns:1fr 1fr; gap:16px; }
  .card { background:var(--panel); border:1px solid var(--border); border-radius:8px; padding:12px 14px; overflow:auto; }
  .card h3 { margin:0 0 8px 0; font-size:13px; color:var(--muted); text-transform:uppercase; }
  pre { white-space:pre-wrap; font-family:ui-monospace,monospace; font-size:12px; margin:0; line-height:1.45; }
  form { padding:12px 20px; border-top:1px solid var(--border); display:flex; gap:8px; background:var(--panel); }
  input { flex:1; background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:6px; padding:10px 12px; font-size:14px; }
  button { background:var(--accent); color:#0d1117; border:0; border-radius:6px; padding:10px 16px; font-weight:600; cursor:pointer; }
  button:disabled { opacity:.5; cursor:wait; }
  @media (max-width:900px) { #body { grid-template-columns:1fr; } aside { width:220px; } }
</style>
</head>
<body>
  <aside>
    <header><span>Agent Society</span><span id="user-tag" class="badge"></span></header>
    <div id="agent-list"></div>
  </aside>
  <main>
    <div id="top"><strong id="agent-title">Select an agent</strong><span id="agent-meta" class="sub"></span></div>
    <div id="skills"></div>
    <div id="body">
      <div class="card"><h3>Hot State (ops/NOW.md)</h3><pre id="now-md"></pre></div>
      <div class="card"><h3>Live Output / Reply</h3><pre id="live-out"></pre></div>
    </div>
    <form id="chat-form">
      <input id="prompt-in" placeholder="Message selected agent..." autocomplete="off" />
      <button id="send-btn" type="submit">Send</button>
    </form>
  </main>
<script>
let state = { agents: [] }, current = null, customReply = {};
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
  for (const a of state.agents) {
    const el = document.createElement('div');
    el.className = 'item' + (a.name === current ? ' active' : '');
    const st = (a.session && a.session.state) || 'idle';
    el.innerHTML = `<div class="row"><span>${a.name}</span><span class="badge ${a.scope==='work'?'work':st}">${a.scope==='work'?'WORK · '+st:st}</span></div><div class="sub">${a.role_summary}</div>`;
    el.onclick = () => { current = a.name; render(); };
    list.appendChild(el);
  }
  const sel = state.agents.find(x => x.name === current);
  if (!sel) return;
  document.getElementById('agent-title').textContent = sel.title;
  document.getElementById('agent-meta').textContent = sel.workspace;
  document.getElementById('now-md').textContent = sel.now_md || '(empty)';
  document.getElementById('live-out').textContent = customReply[sel.name] || sel.logs || '(no background logs yet — send a prompt below or run ./bin/society view)';
  const sk = document.getElementById('skills');
  sk.innerHTML = sel.skills.map(s => `<span class="chip">/${s}</span>`).join('');
}
document.getElementById('chat-form').onsubmit = async (e) => {
  e.preventDefault();
  const inp = document.getElementById('prompt-in');
  const btn = document.getElementById('send-btn');
  const msg = inp.value.trim();
  if (!msg || !current) return;
  btn.disabled = true;
  document.getElementById('live-out').textContent = 'Running turn...';
  try {
    const res = await fetch('/api/send', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({agent:current, message:msg}) });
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
    """Serve the local Antigravity-style Side Agent View Web UI on localhost."""

    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, obj: Any) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            p = urlparse(self.path).path
            if p == "/api/state":
                self._send_json(200, build_hub_state(paths))
                return
            raw = _HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self) -> None:  # noqa: N802
            if urlparse(self.path).path != "/api/send":
                self._send_json(404, {"error": "Not found"})
                return
            length = int(self.headers.get("Content-Length") or "0")
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            try:
                res = send_agent_prompt(paths, str(body.get("agent") or ""), str(body.get("message") or ""))
                self._send_json(200, res)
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
