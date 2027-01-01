#!/usr/bin/env python3
"""Agent Society CLI — portable multi-agent harness for Antigravity, Claude Code, Codex CLI, and shared servers."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from core.cli_adapters import configure_claude_agent_view, sync_adapters  # noqa: E402
from core.discovery import discover_cli_context, format_discovery_summary  # noqa: E402
from core.handover import (  # noqa: E402
    detect_local_timezone,
    hydrate_society,
    interactive_interview,
    parse_handover_bundle,
    split_user_items,
)
from core.hub import serve_hub  # noqa: E402
from core.memory_engine import allowed_scopes_for_agent, connect_db, handle_hook, search_memory, sync_index  # noqa: E402
from core.panel import launch_claude_agent_view, render_panel_snapshot, run_terminal_panel  # noqa: E402
from core.paths import load_society_config, resolve_paths  # noqa: E402
from core.secret_guard import scan_tree_for_secrets  # noqa: E402
from core.sync_git import sync_branches  # noqa: E402


def _build_payload_from_args(args: argparse.Namespace) -> dict[str, Any]:
    work_tasks = split_user_items(args.work_tasks)
    return {
        "user": {
            "display_name": args.name or os.environ.get("USER") or "User",
            "timezone": args.timezone or detect_local_timezone(),
            "communication_style": args.style or "Short plain bullets, outcome-first.",
            "confidentiality_rules": split_user_items(args.confidential),
        },
        "work": {
            "summary": args.work_summary or "",
            "active_tasks": work_tasks,
        },
        "personal": {
            "goals": split_user_items(args.personal_goals),
        },
        "environment": {
            "mode": "server" if getattr(args, "server", False) else "local",
            "preferred_clis": [
                c.strip()
                for c in (getattr(args, "clis", None) or "claude,codex,antigravity,server").split(",")
                if c.strip()
            ],
        },
        "enabled_agents": [
            a.strip()
            for a in (getattr(args, "agents", None) or "atlas,scout,penny,nirvana,studio,bridge").split(",")
            if a.strip()
        ],
    }


def _confirm_overwrite_if_needed(paths: Any, force: bool, interactive_prompt: bool) -> tuple[bool, bool]:
    """Return (should_continue, effective_force) without silently wiping initialized workspaces."""
    cfg = load_society_config(paths)
    if not paths.society_config.is_file() or not bool(cfg.get("onboarded", False)):
        return True, force
    if force:
        return True, True
    if not interactive_prompt:
        raise FileExistsError(
            f"Setup already exists at {paths.society_config}. "
            "Pass --force if you want to overwrite existing config and task lists (workspaces/*/ops/NOW.md)."
        )
    try:
        ans = input(
            f"Setup already exists at {paths.society_config}. Reset and overwrite existing config and task lists? (y/N): "
        ).strip().lower()
    except EOFError as exc:
        raise EOFError(
            f"Setup already exists at {paths.society_config} and stdin has no terminal. Pass --force to overwrite."
        ) from exc
    if ans not in {"y", "yes"}:
        print("Setup cancelled; existing workspaces and task lists kept intact.")
        return False, False
    return True, True


def _cmd_init(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    ok, eff_force = _confirm_overwrite_if_needed(
        paths,
        force=args.force,
        interactive_prompt=not args.non_interactive,
    )
    if not ok:
        return 0
    enable_av = bool(args.enable_agent_view)
    if args.non_interactive:
        payload = _build_payload_from_args(args)
    else:
        payload, prompted_av = interactive_interview()
        enable_av = enable_av or prompted_av
        if args.server:
            payload["environment"]["mode"] = "server"

    res = hydrate_society(
        paths,
        payload,
        enable_claude_agent_view=enable_av,
        force=eff_force,
        inherit_skills=not getattr(args, "no_inherit_skills", False),
    )
    print(json.dumps(res, indent=2))
    return 0


def _cmd_setup(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    ok, eff_force = _confirm_overwrite_if_needed(
        paths,
        force=args.force,
        interactive_prompt=not args.quick,
    )
    if not ok:
        return 0
    enable_av = bool(args.enable_agent_view)
    if args.quick:
        payload = _build_payload_from_args(args)
    else:
        payload, prompted_av = interactive_interview()
        enable_av = enable_av or prompted_av
        if args.server:
            payload["environment"]["mode"] = "server"

    res = hydrate_society(
        paths,
        payload,
        enable_claude_agent_view=enable_av,
        force=eff_force,
        inherit_skills=not getattr(args, "no_inherit_skills", False),
    )
    print("\nSetup complete!")
    print(json.dumps(res, indent=2))
    if not args.quick:
        print("\nNext steps:")
        print("  - Claude Agent View (press Space for side peek): ./bin/society view")
        print("  - Permanent side-by-side split view (tmux):    ./bin/society view --split")
        print("  - Universal terminal left panel:                 ./bin/society panel")
    return 0


def _cmd_onboard(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    interview_file = paths.prompts_dir / "ONBOARDING_INTERVIEW.md"
    if args.show_prompt:
        print(interview_file.read_text(encoding="utf-8"))
        return 0
    ok, eff_force = _confirm_overwrite_if_needed(paths, force=args.force, interactive_prompt=True)
    if not ok:
        return 0
    payload, enable_av = interactive_interview()
    res = hydrate_society(
        paths,
        payload,
        enable_claude_agent_view=enable_av,
        force=eff_force,
        inherit_skills=not getattr(args, "no_inherit_skills", False),
    )
    print(json.dumps(res, indent=2))
    return 0


def _cmd_handover_prompt(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    prompt_file = paths.prompts_dir / "CLI_HANDOVER_PROMPT.md"
    print(prompt_file.read_text(encoding="utf-8"))
    return 0


def _cmd_import_handover(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    ok, eff_force = _confirm_overwrite_if_needed(paths, force=args.force, interactive_prompt=False)
    if not ok:
        return 0
    raw = sys.stdin.read() if args.file == "-" else Path(args.file).expanduser().read_text(encoding="utf-8")
    parsed, secret_hits = parse_handover_bundle(raw, allow_redaction=args.allow_redaction)
    res = hydrate_society(
        paths,
        parsed,
        enable_claude_agent_view=args.enable_agent_view,
        force=eff_force,
        inherit_skills=not getattr(args, "no_inherit_skills", False),
    )
    res["redacted_secret_types"] = secret_hits
    print(json.dumps(res, indent=2))
    return 0


def _cmd_adapters(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    summary = sync_adapters(paths, inherit_skills=not getattr(args, "no_inherit_skills", False))
    out: dict[str, Any] = {"root": str(paths.root), "synced": summary}
    if args.enable_agent_view:
        out["claude_agent_view_settings"] = str(configure_claude_agent_view(enabled=True))
    elif args.disable_agent_view:
        out["claude_agent_view_settings"] = str(configure_claude_agent_view(enabled=False))
    print(json.dumps(out, indent=2))
    return 0


def _cmd_view(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    agents = [a.strip() for a in args.agents.split(",") if a.strip()] if args.agents else None
    res = launch_claude_agent_view(
        paths,
        agents=agents,
        boot=not args.no_boot,
        boot_only=args.boot_only,
        respawn=args.respawn,
        clean=args.clean,
        split=args.split,
        focus=args.focus,
        all_projects=args.all_projects,
        enable_default=args.enable_default,
        dry_run=args.dry_run,
    )
    if args.dry_run or args.boot_only or not res.get("claude_installed", False):
        print(json.dumps(res, indent=2))
        return 0 if res.get("claude_installed", False) else 1
    return int(res.get("exit_code", 0))


def _cmd_panel(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    if args.snapshot:
        print(render_panel_snapshot(paths))
        return 0
    return run_terminal_panel(paths, default_cli=args.cli)


def _cmd_hub(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    serve_hub(paths, host=args.host, port=args.port)
    return 0


def _cmd_index(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    cfg = load_society_config(paths)
    scopes = None if args.scope == "all" else allowed_scopes_for_agent(cfg, "atlas" if args.scope == "work" else "scout")
    con = connect_db(paths.db_path)
    try:
        stats = sync_index(con, paths, cfg, scopes=scopes)
        print(json.dumps(stats, indent=2))
    finally:
        con.close()
    return 0


def _cmd_query(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    cfg = load_society_config(paths)
    scopes = allowed_scopes_for_agent(cfg, "atlas" if args.scope == "work" else ("scout" if args.scope == "personal" else None))
    con = connect_db(paths.db_path)
    try:
        sync_index(con, paths, cfg, scopes=scopes)
        hits = search_memory(con, " ".join(args.text), scopes=scopes, limit=args.limit)
        print(json.dumps({"count": len(hits), "hits": hits}, indent=2, ensure_ascii=False))
    finally:
        con.close()
    return 0


def _cmd_hook(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    try:
        raw_stdin = sys.stdin.read().strip()
        payload = json.loads(raw_stdin) if raw_stdin else {}
        out = handle_hook(paths, args.event, payload if isinstance(payload, dict) else {}, client=args.client)
    except Exception:
        out = {}
    sys.stdout.write(json.dumps(out) + "\n")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    cfg = load_society_config(paths)
    ws = paths.workspace_for(args.agent)
    if not paths.society_config.is_file() or not bool(cfg.get("onboarded", False)) or not ws.is_dir():
        raise FileNotFoundError(
            f"Workspace for '{args.agent}' is not set up yet (expected {ws}). Run `./setup.sh` or `./bin/society init` first."
        )

    cli_choice = args.cli
    if cli_choice == "auto":
        for cand in ("claude", "codex", "agy", "gemini"):
            if shutil.which(cand):
                cli_choice = cand
                break

    cmd_map = {
        "claude": ["claude"],
        "codex": ["codex"],
        "agy": ["agy", str(ws)],
        "gemini": ["gemini"],
    }
    if cli_choice not in cmd_map or not shutil.which(cli_choice):
        print(
            json.dumps(
                {
                    "agent": args.agent,
                    "onboarded": bool(cfg.get("onboarded", False)),
                    "workspace": str(ws),
                    "cli_detected": False,
                    "requested_cli": cli_choice,
                    "next_step": f"cd {ws} && <your-cli>",
                },
                indent=2,
            )
        )
        return 0

    clean_env = dict(os.environ)
    clean_env.pop("CLAUDECODE", None)
    proc = subprocess.run(cmd_map[cli_choice], cwd=str(ws), env=clean_env)
    return proc.returncode


def _cmd_doctor(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    cfg = load_society_config(paths)
    issues: list[str] = []
    checked_files = 0
    skills_per_agent: dict[str, list[str]] = {}

    for agent, meta in (cfg.get("agents") or {}).items():
        if not isinstance(meta, dict) or not meta.get("enabled", True):
            continue
        ws = paths.workspace_for(agent)
        for req in ("CLAUDE.md", "AGENTS.md", ".claude/settings.json", ".mcp.json", ".codex/config.toml"):
            target = ws / req
            if not target.is_file():
                issues.append(f"Missing {target}")
                continue
            checked_files += 1
            if target.suffix == ".json":
                parsed = json.loads(target.read_text(encoding="utf-8"))
                if req == ".claude/settings.json":
                    if (parsed.get("worktree") or {}).get("bgIsolation") != "none":
                        issues.append(f"Missing worktree.bgIsolation='none' in {target}")
            elif target.suffix == ".toml":
                tomllib.loads(target.read_text(encoding="utf-8"))
        c_skills_dir = ws / ".claude" / "skills"
        found_skills = (
            sorted(d.name for d in c_skills_dir.iterdir() if d.is_dir() and (d / "SKILL.md").is_file())
            if c_skills_dir.is_dir()
            else []
        )
        skills_per_agent[agent] = found_skills

    secret_findings = scan_tree_for_secrets(paths.workspaces_dir) if paths.workspaces_dir.exists() else []
    report = {
        "ok": len(issues) == 0 and len(secret_findings) == 0,
        "onboarded": bool(cfg.get("onboarded", False)),
        "root": str(paths.root),
        "checked_adapter_files": checked_files,
        "skills_per_agent": skills_per_agent,
        "detected_clis": [c for c in ("agy", "claude", "codex", "gemini") if shutil.which(c)],
        "issues": issues,
        "secret_findings_in_workspaces": secret_findings,
    }
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


def _cmd_sync_git(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    res = sync_branches(paths, Path(args.repo).expanduser().resolve(), push=args.push)
    print(json.dumps(res, indent=2))
    return 0


def _cmd_discover(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    home = Path(args.home).expanduser().resolve() if args.home else None
    report = discover_cli_context(user_home=home, cwd=paths.root)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_discovery_summary(report))
    return 0


def _add_profile_flags(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--server", action="store_true", help="Configure for shared Linux server CLI usage")
    ap.add_argument("--name")
    ap.add_argument("--timezone")
    ap.add_argument("--style")
    ap.add_argument("--work-summary", help="Work role and summary")
    ap.add_argument("--work-tasks", help="Active work tasks separated by ';'")
    ap.add_argument("--personal-goals", help="Personal goals separated by ';'")
    ap.add_argument("--confidential", help="Private company/client names separated by ';'")
    ap.add_argument("--clis", help="Comma-separated CLI names (e.g. claude,codex)")
    ap.add_argument("--agents", help="Comma-separated agent names")
    ap.add_argument(
        "--enable-agent-view",
        action="store_true",
        help="Set defaultToAgentsView=true globally in ~/.claude/settings.json",
    )
    ap.add_argument("--force", action="store_true", help="Overwrite existing config/workspaces if already set up")
    ap.add_argument("--no-inherit-skills", action="store_true", help="Skip inheriting external skills from $HOME")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Agent Society cross-CLI multi-agent harness")
    ap.add_argument("--root", help="Runtime home (defaults to $AGENT_SOCIETY_HOME or repo root)")
    sub = ap.add_subparsers(dest="cmd")

    p_init = sub.add_parser("init", help="Initialize Agent Society interactively or via flags")
    p_init.add_argument("--non-interactive", action="store_true")
    _add_profile_flags(p_init)

    p_setup = sub.add_parser("setup", help="Simple guided setup (or --quick with smart defaults)")
    p_setup.add_argument("--quick", action="store_true", help="Accept smart OS defaults with zero prompts")
    _add_profile_flags(p_setup)

    p_onb = sub.add_parser("onboard", help="Run onboarding interview or print the interview prompt")
    p_onb.add_argument("--show-prompt", action="store_true")
    p_onb.add_argument("--force", action="store_true", help="Overwrite existing setup")
    p_onb.add_argument("--no-inherit-skills", action="store_true")

    sub.add_parser("handover-prompt", help="Print the copy-paste CLI-to-server handover prompt")

    p_imp = sub.add_parser("import-handover", help="Import structured handover context from another CLI")
    p_imp.add_argument("file", help="Path to handover .md/.json file or '-' for stdin")
    p_imp.add_argument("--allow-redaction", action="store_true", help="Automatically redact secret tokens on import")
    p_imp.add_argument("--enable-agent-view", action="store_true")
    p_imp.add_argument("--force", action="store_true", help="Overwrite existing setup")
    p_imp.add_argument("--no-inherit-skills", action="store_true")

    p_adp = sub.add_parser("adapters", help="Regenerate Claude, Codex, and Antigravity adapters")
    p_adp.add_argument("--enable-agent-view", action="store_true")
    p_adp.add_argument("--disable-agent-view", action="store_true")
    p_adp.add_argument("--no-inherit-skills", action="store_true")

    p_view = sub.add_parser("view", aliases=["agent-view"], help="Boot agents once and open Claude Code Agent View")
    p_view.add_argument("--agents", help="Comma-separated agent list (default: all enabled)")
    p_view.add_argument("--no-boot", action="store_true", help="Open claude agents without spawning background sessions")
    p_view.add_argument("--boot-only", action="store_true", help="Boot background agents and exit without opening TUI")
    p_view.add_argument("--respawn", action="store_true", help="Force re-spawning agents even if already booted")
    p_view.add_argument("--clean", action="store_true", help="Remove old stopped/done background entries before launching")
    p_view.add_argument("--split", action="store_true", help="Open persistent tmux split view: Agent View on left + live chat on right")
    p_view.add_argument("--focus", default="atlas", help="Right-pane agent when using --split (default: atlas)")
    p_view.add_argument("--all-projects", action="store_true", help="Show all Claude background projects, not only --cwd")
    p_view.add_argument(
        "--enable-default",
        action="store_true",
        help="Set defaultToAgentsView=true globally in ~/.claude/settings.json",
    )
    p_view.add_argument("--dry-run", action="store_true", help="Print commands without spawning claude")

    p_panel = sub.add_parser("panel", help="Open universal terminal left-panel agent switcher (works on SSH/Codex/Claude)")
    p_panel.add_argument("--cli", default="auto", choices=["auto", "claude", "codex", "agy", "gemini", "sh"])
    p_panel.add_argument("--snapshot", action="store_true", help="Print non-interactive panel roster summary")

    p_hub = sub.add_parser("hub", help="Start Antigravity-style Side Agent View web UI on localhost")
    p_hub.add_argument("--host", default="127.0.0.1")
    p_hub.add_argument("--port", type=int, default=4410)

    p_idx = sub.add_parser("index", help="Build or refresh FTS5 memory index")
    p_idx.add_argument("--scope", choices=["all", "work", "personal"], default="all")

    p_q = sub.add_parser("query", help="Search FTS5 memory inside work or personal isolation scope")
    p_q.add_argument("text", nargs="+")
    p_q.add_argument("--scope", choices=["all", "work", "personal"], default="all")
    p_q.add_argument("--limit", type=int, default=5)

    p_hook = sub.add_parser("hook", help="Handle lifecycle hook JSON via stdin")
    p_hook.add_argument("event", choices=["SessionStart", "PreInvocation", "PostToolUse"])
    p_hook.add_argument("--client", default="auto", choices=["auto", "claude", "antigravity"])

    p_run = sub.add_parser("run", help="Launch a single agent workspace with Antigravity, Claude, Codex, or shell")
    p_run.add_argument("--agent", default="atlas")
    p_run.add_argument("--cli", default="auto", choices=["auto", "claude", "codex", "agy", "gemini"])

    sub.add_parser("doctor", help="Validate adapters, onboarding state, and secret hygiene")

    p_disc = sub.add_parser("discover", help="Analyze existing Claude/Antigravity/Codex/Git memory read-only")
    p_disc.add_argument("--json", action="store_true", help="Print structured JSON report")
    p_disc.add_argument("--home", help="Override user home directory for scanning")

    p_git = sub.add_parser("sync-git", help="Sync clean per-agent branches into a private git backup repo")
    p_git.add_argument("--repo", required=True)
    p_git.add_argument("--push", action="store_true")

    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 0
    handlers = {
        "init": _cmd_init,
        "setup": _cmd_setup,
        "onboard": _cmd_onboard,
        "handover-prompt": _cmd_handover_prompt,
        "import-handover": _cmd_import_handover,
        "adapters": _cmd_adapters,
        "view": _cmd_view,
        "agent-view": _cmd_view,
        "panel": _cmd_panel,
        "hub": _cmd_hub,
        "index": _cmd_index,
        "query": _cmd_query,
        "hook": _cmd_hook,
        "run": _cmd_run,
        "doctor": _cmd_doctor,
        "discover": _cmd_discover,
        "sync-git": _cmd_sync_git,
    }
    try:
        return handlers[args.cmd](args)
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
    except (ValueError, FileNotFoundError, FileExistsError, RuntimeError, EOFError, json.JSONDecodeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
