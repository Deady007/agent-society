"""Left-panel launcher for Claude Agent View and universal terminal curses panel."""

from __future__ import annotations

import curses
import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from core.cli_adapters import configure_claude_agent_view, sync_adapters
from core.memory_engine import enabled_agents
from core.paths import SocietyPaths, load_society_config

DEFAULT_BOOT_PROMPTS: dict[str, str] = {
    "atlas": (
        "Read GUIDE.md, ops/NOW.md, and .mcp.json. Summarize my active work focus in 2 short bullets, "
        "ask what I want to tackle first, and if .mcp.json has no work integrations yet ask whether I want Bridge "
        "to set up work connectors (Slack, Mail/Drive, Issue Tracker, Notion)."
    ),
    "scout": "Read GUIDE.md and ops/NOW.md. Ask for my resume or target role details in 2 short bullets.",
    "penny": "Read GUIDE.md and ops/NOW.md. Ask what budget or runway numbers to review first in 2 short bullets.",
    "nirvana": "Read GUIDE.md and ops/NOW.md. Ask what topic or reading note to study next in 2 short bullets.",
    "studio": "Read GUIDE.md and ops/NOW.md. Ask what post, script, or daily learning log to draft in 2 short bullets.",
    "bridge": (
        "Triggered after Atlas boots: read GUIDE.md, ops/NOW.md, and .mcp.json. Confirm CLI adapters, memory sync, "
        "and current MCP connectors in 2 short bullets, and ask which work (Atlas) or personal integrations to wire up next."
    ),
}


def detected_clis() -> list[str]:
    return [c for c in ("claude", "agy", "codex", "gemini") if shutil.which(c)]


def detect_runtime_cli(cfg: dict[str, Any] | None = None, requested: str = "auto") -> str:
    """Resolve active CLI mode from explicit request, runtime env vars, config, or PATH."""
    norm = requested.strip().lower()
    if norm and norm != "auto":
        return "agy" if norm == "antigravity" else norm
    if "CLAUDECODE" in os.environ or any(k.startswith("CLAUDE_CODE_") for k in os.environ):
        return "claude"
    if any(k.startswith("CODEX_") for k in os.environ):
        return "codex"
    if any(k.startswith(("ANTIGRAVITY_", "AGY_", "GEMINI_CLI")) for k in os.environ):
        return "agy"
    if isinstance(cfg, dict):
        pref = str((cfg.get("environment") or {}).get("primary_cli") or "").strip().lower()
        if pref and pref != "auto":
            return "agy" if pref == "antigravity" else pref
    for cand in ("claude", "agy", "codex"):
        if shutil.which(cand):
            return cand
    return "panel"


def _clean_claude_env() -> dict[str, str]:
    """Return environment safe for spawning nested Claude CLI sessions."""
    env = dict(os.environ)
    env.pop("CLAUDECODE", None)
    return env


def _host_boot_id() -> str:
    boot_file = Path("/proc/sys/kernel/random/boot_id")
    if boot_file.is_file():
        val = boot_file.read_text(encoding="utf-8", errors="ignore").strip()
        if val:
            return val
    return "local"


def _has_external_workspaces(paths: SocietyPaths, cfg: dict[str, Any]) -> bool:
    root_res = paths.root.resolve()
    for agent in enabled_agents(cfg):
        ws_res = paths.workspace_for(agent, cfg).resolve()
        if ws_res != root_res and root_res not in ws_res.parents:
            return True
    return False


def _tmux_split_cmd(session_name: str, right_cmd: str) -> list[str]:
    return ["tmux", "split-window", "-h", "-t", session_name, "-l", "62%", right_cmd]


def list_live_claude_sessions(paths: SocietyPaths, include_all: bool = False) -> dict[str, dict[str, Any]]:
    """Query `claude agents --json [--all]` cleanly when claude CLI is installed."""
    claude_bin = shutil.which("claude")
    if not claude_bin:
        return {}
    cfg = load_society_config(paths)
    has_external = _has_external_workspaces(paths, cfg)
    root_res = paths.root.resolve()
    expected_by_cwd = {str(paths.workspace_for(a, cfg).resolve()): a for a in enabled_agents(cfg)}

    cmd = ["claude", "agents", "--json"]
    if include_all:
        cmd.append("--all")
    if not has_external:
        cmd.extend(["--cwd", str(paths.root)])
    try:
        proc = subprocess.run(
            cmd,
            env=_clean_claude_env(),
            text=True,
            capture_output=True,
            timeout=5,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {}
        data = json.loads(proc.stdout)
        if not isinstance(data, list):
            return {}
        by_agent: dict[str, dict[str, Any]] = {}
        for item in data:
            if not isinstance(item, dict):
                continue
            cwd_raw = str(item.get("cwd") or "").strip()
            cwd_res_str = ""
            if cwd_raw:
                try:
                    cwd_res = Path(cwd_raw).resolve()
                    cwd_res_str = str(cwd_res)
                    in_root = cwd_res == root_res or root_res in cwd_res.parents
                    if cwd_res_str not in expected_by_cwd and (not in_root or not item.get("id")):
                        continue
                except OSError:
                    continue
            name = expected_by_cwd.get(cwd_res_str) or str(item.get("name") or "").strip().lower()
            if not name and cwd_raw:
                name = Path(cwd_raw).name.lower()
            if name and name not in by_agent:
                by_agent[name] = item
        return by_agent
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return {}


def clean_stale_claude_sessions(paths: SocietyPaths) -> list[str]:
    """Remove completed/stopped Claude background session entries under paths.root via `claude rm`."""
    claude_bin = shutil.which("claude")
    if not claude_bin:
        return []
    removed: list[str] = []
    for agent, sess in list_live_claude_sessions(paths, include_all=True).items():
        sid = sess.get("id")
        state = str(sess.get("state") or "").lower()
        if sid and state in {"stopped", "done", "exited", "killed"}:
            proc = subprocess.run(["claude", "rm", str(sid)], env=_clean_claude_env(), capture_output=True, check=False)
            if proc.returncode == 0:
                removed.append(f"{agent}:{sid}")
    return removed


def _running_claude_bg_names() -> set[str]:
    """Inspect active OS process command lines for running `claude --bg --name <agent>` sessions."""
    names: set[str] = set()
    proc_root = Path("/proc")
    if not proc_root.is_dir():
        return names
    for pid_dir in proc_root.iterdir():
        if not pid_dir.name.isdigit():
            continue
        try:
            raw = (pid_dir / "cmdline").read_bytes()
        except OSError:
            continue
        if not raw:
            continue
        parts = [p.decode("utf-8", errors="ignore") for p in raw.split(b"\x00") if p]
        joined = " ".join(parts)
        if "claude" in joined and "--bg" in parts:
            for idx, tok in enumerate(parts[:-1]):
                if tok == "--name":
                    names.add(parts[idx + 1])
    return names


def _load_boot_state(paths: SocietyPaths) -> dict[str, Any]:
    state_path = paths.state_dir / "agent_view_state.json"
    boot_id = _host_boot_id()
    if state_path.is_file():
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("boot_id") == boot_id:
                booted = data.get("booted")
                return {"boot_id": boot_id, "booted": dict(booted) if isinstance(booted, dict) else {}}
        except (OSError, json.JSONDecodeError):
            pass
    return {"boot_id": boot_id, "booted": {}}


def _save_boot_state(paths: SocietyPaths, state: dict[str, Any]) -> None:
    paths.state_dir.mkdir(parents=True, exist_ok=True)
    state_path = paths.state_dir / "agent_view_state.json"
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def launch_claude_agent_view(
    paths: SocietyPaths,
    agents: list[str] | None = None,
    boot: bool = True,
    boot_only: bool = False,
    respawn: bool = False,
    clean: bool = False,
    split: bool = False,
    focus: str = "atlas",
    cli: str = "auto",
    all_projects: bool = False,
    enable_default: bool = False,
    dry_run: bool = False,
    user_home: Path | None = None,
) -> dict[str, Any]:
    """Launch CLI-appropriate Agent View (Antigravity agentview/--hub, Claude agents/tmux split, or panel)."""
    cfg = load_society_config(paths)
    if not paths.society_config.is_file() or not bool(cfg.get("onboarded", False)):
        raise RuntimeError("Agent Society is not set up yet. Run `./setup.sh` or `./bin/society init` first.")

    target_cli = detect_runtime_cli(cfg, cli)
    active = enabled_agents(cfg)
    raw_selected = [a for a in (agents or list(active.keys())) if a in active]
    # Ensure Atlas always boots first and Bridge triggers after Atlas.
    selected = sorted(raw_selected, key=lambda a: (0 if a == "atlas" else (2 if a == "bridge" else 1)))
    focus_agent = focus if focus in active else (selected[0] if selected else "atlas")

    if any(not (paths.workspace_for(a, cfg) / "CLAUDE.md").is_file() for a in selected):
        sync_adapters(paths, user_home=user_home, install_agy=(target_cli == "agy"))

    if target_cli == "agy":
        agy_bin = shutil.which("agy")
        agy_cmd = ["agy", "--hub"] if split else ["agy", "agentview"]
        plan: dict[str, Any] = {
            "cli": "agy",
            "agy_installed": bool(agy_bin),
            "split": split,
            "selected_agents": selected,
            "boot_only": boot_only,
            "boot_commands": [],
            "view_command": None if boot_only else agy_cmd,
        }
        if dry_run or boot_only or not agy_bin:
            return plan
        proc = subprocess.run(agy_cmd, cwd=str(paths.root), env=_clean_claude_env())
        plan["exit_code"] = proc.returncode
        return plan

    if target_cli == "panel" or (target_cli == "codex" and not shutil.which("claude")):
        if dry_run or boot_only:
            return {
                "cli": target_cli,
                "selected_agents": selected,
                "view_command": [sys.executable, str(paths.cli_entrypoint), "--root", str(paths.root), "panel"],
            }
        rc = run_terminal_panel(paths, default_cli=target_cli if target_cli != "panel" else "auto")
        return {"cli": target_cli, "exit_code": rc}

    claude_settings_path = None
    if enable_default:
        claude_settings_path = str(configure_claude_agent_view(user_home=user_home, enabled=True))

    claude_bin = shutil.which("claude")
    tmux_bin = shutil.which("tmux")
    if split and not dry_run and not tmux_bin:
        raise RuntimeError(
            "Side-by-side split view requires `tmux` (e.g. `sudo apt install tmux`). "
            "Without tmux, run `./bin/society view` and press Space on an agent to open Claude's peek side panel."
        )

    cleaned_stale: list[str] = []
    if clean and claude_bin and not dry_run:
        cleaned_stale = clean_stale_claude_sessions(paths)

    state = _load_boot_state(paths)
    live_sessions = list_live_claude_sessions(paths, include_all=False) if claude_bin and not dry_run else {}
    live_active_names = {
        name
        for name, sess in live_sessions.items()
        if str(sess.get("state") or "").lower() not in {"stopped", "exited", "killed", "done"}
    }
    already_booted = set(state.get("booted", {}).keys()) | _running_claude_bg_names() | live_active_names

    boot_cmds: list[dict[str, Any]] = []
    skipped_already_booted: list[str] = []
    if boot:
        for agent in selected:
            if not respawn and agent in already_booted:
                skipped_already_booted.append(agent)
                continue
            ws = paths.workspace_for(agent, cfg)
            prompt = DEFAULT_BOOT_PROMPTS.get(agent, "Read ops/NOW.md and reply in 2 short bullets when ready.")
            boot_cmds.append(
                {
                    "agent": agent,
                    "cwd": str(ws),
                    "cmd": ["claude", "--bg", "--name", agent, prompt],
                }
            )

    view_cmd = ["claude", "agents"] if (all_projects or _has_external_workspaces(paths, cfg)) else ["claude", "agents", "--cwd", str(paths.root)]
    session_name = f"agent-society-{abs(hash(str(paths.root))) % 10000}"
    focus_ws = paths.workspace_for(focus_agent, cfg)
    focus_sess_id = (live_sessions.get(focus_agent) or {}).get("id")
    split_cmds: list[list[str]] = []
    if split:
        cols, rows = shutil.get_terminal_size((180, 50))
        left_cmd = f"cd {shlex.quote(str(paths.root))} && {' '.join(shlex.quote(x) for x in view_cmd)}"
        right_cmd = (
            f"env -u CLAUDECODE claude attach {shlex.quote(str(focus_sess_id))}"
            if focus_sess_id
            else f"cd {shlex.quote(str(focus_ws))} && env -u CLAUDECODE claude"
        )
        split_cmds = [
            ["tmux", "new-session", "-d", "-s", session_name, "-x", str(max(cols, 120)), "-y", str(max(rows, 36)), left_cmd],
            ["tmux", "set-option", "-t", session_name, "mouse", "on"],
            _tmux_split_cmd(session_name, right_cmd),
            ["tmux", "select-pane", "-t", f"{session_name}:0.0"],
            ["tmux", "attach-session", "-t", session_name],
        ]

    plan: dict[str, Any] = {
        "cli": "claude",
        "claude_installed": bool(claude_bin),
        "tmux_installed": bool(tmux_bin),
        "split": split,
        "focus_agent": focus_agent,
        "selected_agents": selected,
        "boot_only": boot_only,
        "cleaned_stale": cleaned_stale,
        "boot_commands": boot_cmds,
        "skipped_already_booted": skipped_already_booted,
        "view_command": None if boot_only else (split_cmds if split else view_cmd),
        "claude_agent_view_settings": claude_settings_path,
    }
    if dry_run or not claude_bin:
        return plan

    clean_env = _clean_claude_env()
    boot_results: list[dict[str, Any]] = []
    needs_trust = False
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for item in boot_cmds:
        proc_b = subprocess.run(
            item["cmd"],
            cwd=item["cwd"],
            env=clean_env,
            text=True,
            capture_output=True,
            check=False,
        )
        combined = f"{proc_b.stdout or ''}\n{proc_b.stderr or ''}".strip()
        if combined:
            sys.stdout.write(combined + "\n")
        if "not trusted" in combined.lower():
            needs_trust = True
        boot_results.append({"agent": item["agent"], "returncode": proc_b.returncode})
        if proc_b.returncode == 0:
            state["booted"][item["agent"]] = {"cwd": item["cwd"], "booted_at": now_iso}
    if boot_cmds:
        _save_boot_state(paths, state)
    plan["boot_results"] = boot_results
    if needs_trust:
        plan["needs_trust"] = True
        plan["trust_hint"] = f"Run `cd {paths.root} && claude` once to accept the workspace trust prompt, then retry `./bin/society view`."

    if boot_only:
        return plan

    if split:
        subprocess.run(["tmux", "kill-session", "-t", session_name], env=clean_env, capture_output=True, check=False)
        live_after = list_live_claude_sessions(paths, include_all=True)
        focus_entry = live_after.get(focus_agent) or {}
        focus_state = str(focus_entry.get("state") or "").lower()
        focus_after_id = focus_entry.get("id") if focus_state not in {"stopped", "exited", "killed"} else None
        if focus_after_id:
            right_attach = f"env -u CLAUDECODE claude attach {shlex.quote(str(focus_after_id))}"
            split_cmds[2] = _tmux_split_cmd(session_name, right_attach)
        for cmd in split_cmds[:-1]:
            subprocess.run(cmd, env=clean_env, check=True)
        proc = subprocess.run(split_cmds[-1], env=clean_env)
        plan["exit_code"] = proc.returncode
        return plan

    print(
        "Tip: Press Space on an agent row for the side peek/reply panel, Enter to open full chat, "
        "Left-Arrow on empty line to return, or Ctrl+X to remove an entry.\n"
        "For permanent side-by-side panes with live chat, run `./bin/society view --split`."
    )
    proc = subprocess.run(view_cmd, cwd=str(paths.root), env=clean_env)
    plan["exit_code"] = proc.returncode
    return plan


def _read_preview(paths: SocietyPaths, agent: str, cfg: dict[str, Any] | None = None) -> str:
    ws = paths.workspace_for(agent, cfg)
    now_p = ws / "ops" / "NOW.md"
    guide_p = ws / "GUIDE.md"
    parts: list[str] = [f"Workspace: {ws}"]
    if now_p.is_file():
        parts.append("")
        parts.append(now_p.read_text(encoding="utf-8", errors="ignore").strip())
    elif guide_p.is_file():
        parts.append("")
        parts.append(guide_p.read_text(encoding="utf-8", errors="ignore").strip()[:800])
    else:
        parts.append("\n(Not initialized yet — run `./setup.sh` first)")
    return "\n".join(parts)


def render_panel_snapshot(paths: SocietyPaths) -> str:
    """Return a plain-text preview of the left-panel agent roster and active CLI availability."""
    cfg = load_society_config(paths)
    active = enabled_agents(cfg)
    clis = detected_clis()
    lines = [
        f"Agent Society Panel — Root: {paths.root}",
        f"Onboarded: {bool(cfg.get('onboarded', False))} | Detected CLIs: {', '.join(clis) or 'none'}",
        "",
        "Agents:",
    ]
    for agent, meta in active.items():
        scope = str(meta.get("scope") or "personal").upper()
        ws = paths.workspace_for(agent, cfg)
        status = "ready" if (ws / "ops" / "NOW.md").is_file() else "uninitialized"
        lines.append(f"  - {agent:<8} [{scope:<8}] {status:<13} {meta.get('role_summary', '')}")
    return "\n".join(lines)


def _launch_selected_cli(
    paths: SocietyPaths,
    agent: str,
    cli_choice: str,
    cfg: dict[str, Any] | None = None,
) -> None:
    ws = paths.workspace_for(agent, cfg)
    cmd_map = {
        "claude": ["claude"],
        "codex": ["codex"],
        "agy": ["agy", str(ws)],
        "gemini": ["gemini"],
    }
    if cli_choice == "sh" or cli_choice not in cmd_map or not shutil.which(cli_choice):
        shell = shutil.which("bash") or shutil.which("sh") or "/bin/sh"
        subprocess.run([shell], cwd=str(ws))
        return
    subprocess.run(cmd_map[cli_choice], cwd=str(ws), env=_clean_claude_env())


def run_terminal_panel(paths: SocietyPaths, default_cli: str = "auto") -> int:
    """Open an interactive 2-pane curses left-panel switcher for all terminals and SSH servers."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise RuntimeError("Interactive panel requires a terminal TTY. Run `./bin/society panel --snapshot` for text output.")

    cfg = load_society_config(paths)
    agents = list(enabled_agents(cfg).items())
    if not agents:
        raise RuntimeError("No enabled agents configured. Run `./setup.sh` first.")

    avail = detected_clis()
    cli_cycle = (avail + ["sh"]) if default_cli == "auto" else [default_cli, *[c for c in avail if c != default_cli], "sh"]
    cli_idx = 0
    selected_idx = 0
    status_msg = "Enter: open agent | c: switch CLI | b: claude --bg | v: claude agents | q: quit"

    while True:
        action: dict[str, Any] = {"type": "quit"}

        def _tui(stdscr: Any) -> None:
            nonlocal selected_idx, cli_idx, status_msg
            curses.curs_set(0)
            stdscr.keypad(True)
            while True:
                stdscr.erase()
                max_y, max_x = stdscr.getmaxyx()
                left_w = min(32, max(24, max_x // 3))
                right_x = left_w + 1

                header = f" AGENT SOCIETY PANEL  |  CLI: {cli_cycle[cli_idx]}  |  {paths.root} "
                stdscr.addnstr(0, 0, header.ljust(max_x - 1), max_x - 1, curses.A_REVERSE)

                for y in range(1, max_y - 2):
                    if right_x - 1 < max_x:
                        stdscr.addch(y, left_w, "|")

                stdscr.addnstr(1, 1, "AGENTS (Left Panel)", left_w - 2, curses.A_BOLD)
                for idx, (ag_name, meta) in enumerate(agents):
                    row_y = 3 + idx
                    if row_y >= max_y - 2:
                        break
                    scope_tag = "W" if meta.get("scope") == "work" else "P"
                    label = f" [{scope_tag}] {ag_name}"
                    attr = curses.A_REVERSE if idx == selected_idx else curses.A_NORMAL
                    stdscr.addnstr(row_y, 1, label.ljust(left_w - 2), left_w - 2, attr)

                cur_agent, cur_meta = agents[selected_idx]
                right_w = max(10, max_x - right_x - 2)
                stdscr.addnstr(1, right_x + 1, str(cur_meta.get("title") or cur_agent), right_w, curses.A_BOLD)
                preview_lines = _read_preview(paths, cur_agent, cfg).splitlines()
                for offset, line in enumerate(preview_lines):
                    row_y = 3 + offset
                    if row_y >= max_y - 2:
                        break
                    stdscr.addnstr(row_y, right_x + 1, line, right_w)

                stdscr.addnstr(max_y - 1, 0, f" {status_msg} ".ljust(max_x - 1), max_x - 1, curses.A_REVERSE)
                stdscr.refresh()

                ch = stdscr.getch()
                if ch in (ord("q"), ord("Q"), 27):
                    action["type"] = "quit"
                    return
                if ch in (curses.KEY_UP, ord("k")):
                    selected_idx = (selected_idx - 1) % len(agents)
                elif ch in (curses.KEY_DOWN, ord("j")):
                    selected_idx = (selected_idx + 1) % len(agents)
                elif ch == ord("c"):
                    cli_idx = (cli_idx + 1) % len(cli_cycle)
                elif ch in (10, 13, curses.KEY_ENTER):
                    action["type"] = "launch"
                    action["agent"] = cur_agent
                    action["cli"] = cli_cycle[cli_idx]
                    return
                elif ch == ord("b"):
                    action["type"] = "bg"
                    action["agent"] = cur_agent
                    return
                elif ch == ord("v"):
                    action["type"] = "view"
                    return

        curses.wrapper(_tui)
        act_type = action["type"]
        if act_type == "quit":
            return 0
        if act_type == "launch":
            _launch_selected_cli(paths, action["agent"], action["cli"], cfg)
        elif act_type == "bg":
            if shutil.which("claude"):
                ag = action["agent"]
                ws = paths.workspace_for(ag, cfg)
                prompt = DEFAULT_BOOT_PROMPTS.get(ag, "Read ops/NOW.md and reply briefly when ready.")
                subprocess.run(["claude", "--bg", "--name", ag, prompt], cwd=str(ws), env=_clean_claude_env(), check=False)
                status_msg = f"Started {ag} in Claude background mode (press 'v' for Agent View)."
            else:
                status_msg = "claude CLI not found on PATH."
        elif act_type == "view":
            launch_claude_agent_view(paths, boot=False)
