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

from core.cli_adapters import sync_adapters  # noqa: E402
from core.handover import hydrate_society, interactive_interview, parse_handover_bundle  # noqa: E402
from core.memory_engine import allowed_scopes_for_agent, connect_db, handle_hook, search_memory, sync_index  # noqa: E402
from core.paths import load_society_config, resolve_paths  # noqa: E402
from core.secret_guard import scan_tree_for_secrets  # noqa: E402
from core.sync_git import sync_branches  # noqa: E402


def _cmd_init(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    if args.non_interactive:
        payload: dict[str, Any] = {
            "user": {
                "display_name": args.name or "User",
                "timezone": args.timezone or "UTC",
                "communication_style": args.style or "Plain spoken English, short sentences, outcome-first.",
                "confidentiality_rules": [c.strip() for c in (args.confidential or "").split(",") if c.strip()]
                or ["Never expose private employer or client names in public repos."],
            },
            "work": {
                "summary": args.work_summary or "",
                "active_tasks": [t.strip() for t in (args.work_tasks or "").split(",") if t.strip()],
            },
            "personal": {
                "goals": [g.strip() for g in (args.personal_goals or "").split(",") if g.strip()],
            },
            "environment": {
                "mode": "server" if args.server else "local",
                "preferred_clis": [c.strip() for c in (args.clis or "antigravity,claude,codex,server").split(",") if c.strip()],
            },
            "enabled_agents": [a.strip() for a in (args.agents or "atlas,scout,penny,nirvana,studio,bridge").split(",") if a.strip()],
        }
    else:
        payload = interactive_interview()
        if args.server:
            payload["environment"]["mode"] = "server"

    res = hydrate_society(paths, payload)
    print(json.dumps(res, indent=2))
    return 0


def _cmd_onboard(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    interview_file = paths.prompts_dir / "ONBOARDING_INTERVIEW.md"
    if args.show_prompt:
        print(interview_file.read_text(encoding="utf-8"))
        return 0
    payload = interactive_interview()
    res = hydrate_society(paths, payload)
    print(json.dumps(res, indent=2))
    return 0


def _cmd_handover_prompt(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    prompt_file = paths.prompts_dir / "CLI_HANDOVER_PROMPT.md"
    print(prompt_file.read_text(encoding="utf-8"))
    return 0


def _cmd_import_handover(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    raw = sys.stdin.read() if args.file == "-" else Path(args.file).expanduser().read_text(encoding="utf-8")
    parsed, secret_hits = parse_handover_bundle(raw, allow_redaction=args.allow_redaction)
    res = hydrate_society(paths, parsed)
    res["redacted_secret_types"] = secret_hits
    print(json.dumps(res, indent=2))
    return 0


def _cmd_adapters(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    summary = sync_adapters(paths)
    print(json.dumps({"root": str(paths.root), "synced": summary}, indent=2))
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
        out = handle_hook(paths, args.event, payload if isinstance(payload, dict) else {})
    except Exception:
        out = {}
    sys.stdout.write(json.dumps(out) + "\n")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    cfg = load_society_config(paths)
    ws = paths.workspace_for(args.agent)
    if not ws.is_dir():
        raise FileNotFoundError(f"Workspace for '{args.agent}' not initialized at {ws}. Run `society init` first.")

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

    proc = subprocess.run(cmd_map[cli_choice], cwd=str(ws))
    return proc.returncode


def _cmd_doctor(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    cfg = load_society_config(paths)
    issues: list[str] = []
    checked_files = 0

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
                json.loads(target.read_text(encoding="utf-8"))
            elif target.suffix == ".toml":
                tomllib.loads(target.read_text(encoding="utf-8"))

    secret_findings = scan_tree_for_secrets(paths.workspaces_dir) if paths.workspaces_dir.exists() else []
    report = {
        "ok": len(issues) == 0 and len(secret_findings) == 0,
        "onboarded": bool(cfg.get("onboarded", False)),
        "root": str(paths.root),
        "checked_adapter_files": checked_files,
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


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Agent Society cross-CLI multi-agent harness")
    ap.add_argument("--root", help="Runtime home (defaults to $AGENT_SOCIETY_HOME or repo root)")
    sub = ap.add_subparsers(dest="cmd")

    p_init = sub.add_parser("init", help="Initialize Agent Society interactively or via flags")
    p_init.add_argument("--non-interactive", action="store_true")
    p_init.add_argument("--server", action="store_true", help="Configure for shared Linux server CLI usage")
    p_init.add_argument("--name")
    p_init.add_argument("--timezone")
    p_init.add_argument("--style")
    p_init.add_argument("--work-summary")
    p_init.add_argument("--work-tasks")
    p_init.add_argument("--personal-goals")
    p_init.add_argument("--confidential")
    p_init.add_argument("--clis")
    p_init.add_argument("--agents")

    p_onb = sub.add_parser("onboard", help="Run onboarding interview or print the interview prompt")
    p_onb.add_argument("--show-prompt", action="store_true")

    sub.add_parser("handover-prompt", help="Print the copy-paste CLI-to-server handover prompt")

    p_imp = sub.add_parser("import-handover", help="Import structured handover context from another CLI")
    p_imp.add_argument("file", help="Path to handover .md/.json file or '-' for stdin")
    p_imp.add_argument("--allow-redaction", action="store_true", help="Automatically redact secret tokens on import")

    sub.add_parser("adapters", help="Regenerate Claude, Codex, and Antigravity adapters")

    p_idx = sub.add_parser("index", help="Build or refresh FTS5 memory index")
    p_idx.add_argument("--scope", choices=["all", "work", "personal"], default="all")

    p_q = sub.add_parser("query", help="Search FTS5 memory inside work or personal isolation scope")
    p_q.add_argument("text", nargs="+")
    p_q.add_argument("--scope", choices=["all", "work", "personal"], default="all")
    p_q.add_argument("--limit", type=int, default=5)

    p_hook = sub.add_parser("hook", help="Handle lifecycle hook JSON via stdin")
    p_hook.add_argument("event", choices=["SessionStart", "PreInvocation", "PostToolUse"])

    p_run = sub.add_parser("run", help="Launch an agent workspace with Antigravity, Claude, Codex, or shell")
    p_run.add_argument("--agent", default="atlas")
    p_run.add_argument("--cli", default="auto", choices=["auto", "claude", "codex", "agy", "gemini"])

    sub.add_parser("doctor", help="Validate adapters, onboarding state, and secret hygiene")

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
        "onboard": _cmd_onboard,
        "handover-prompt": _cmd_handover_prompt,
        "import-handover": _cmd_import_handover,
        "adapters": _cmd_adapters,
        "index": _cmd_index,
        "query": _cmd_query,
        "hook": _cmd_hook,
        "run": _cmd_run,
        "doctor": _cmd_doctor,
        "sync-git": _cmd_sync_git,
    }
    return handlers[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
