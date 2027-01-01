"""Onboarding interview, CLI-to-server handover parser, and workspace hydration."""

from __future__ import annotations

import copy
import datetime as dt
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

from core.cli_adapters import configure_claude_agent_view, sync_adapters
from core.memory_engine import connect_db, sync_index
from core.paths import SocietyPaths, load_society_config, save_society_config
from core.secret_guard import find_secret_matches, redact

BEGIN_MARKER = "--- BEGIN AGENT SOCIETY HANDOVER ---"
END_MARKER = "--- END AGENT SOCIETY HANDOVER ---"


def detect_local_timezone() -> str:
    """Best-effort OS timezone detection without external dependencies."""
    if os.environ.get("TZ"):
        return os.environ["TZ"].strip()
    tz_file = Path("/etc/timezone")
    if tz_file.is_file():
        val = tz_file.read_text(encoding="utf-8", errors="ignore").strip()
        if val:
            return val
    localtime = Path("/etc/localtime")
    if localtime.is_symlink():
        parts = localtime.resolve().parts
        if "zoneinfo" in parts:
            idx = parts.index("zoneinfo")
            return "/".join(parts[idx + 1 :])
    try:
        proc = subprocess.run(
            ["timedatectl", "show", "-p", "Timezone", "--value"],
            text=True,
            capture_output=True,
            timeout=2,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return "UTC"


def _strip_fences(raw: str) -> str:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, flags=re.S | re.I)
    return fence.group(1).strip() if fence else text


def _parse_markdown_sections(text: str) -> dict[str, Any]:
    """Fallback parser for structured Markdown handovers exported without JSON."""
    sections: dict[str, list[str]] = {}
    current = "general"
    for line in text.splitlines():
        if re.match(r"^#{1,3}\s+", line):
            current = re.sub(r"[^a-z0-9]+", "_", line.lstrip("#").strip().lower()).strip("_")
            sections.setdefault(current, [])
        elif line.strip():
            sections.setdefault(current, []).append(line.strip().lstrip("-* ").strip())

    def first_matching(*keys: str) -> list[str]:
        for k, vals in sections.items():
            if any(part in k for part in keys):
                return vals
        return []

    user_lines = first_matching("user", "profile", "identity")
    style = "Short plain bullets, outcome-first."
    name = "Society User"
    tz = detect_local_timezone()
    for item in user_lines:
        low = item.lower()
        if low.startswith("name:") or low.startswith("display_name:"):
            name = item.split(":", 1)[1].strip() or name
        elif low.startswith("timezone:"):
            tz = item.split(":", 1)[1].strip() or tz
        elif low.startswith("style:") or low.startswith("communication_style:"):
            style = item.split(":", 1)[1].strip() or style

    return {
        "user": {
            "display_name": name,
            "timezone": tz,
            "communication_style": style,
            "confidentiality_rules": first_matching("confidential", "boundary", "privacy", "guardrail"),
        },
        "work": {
            "summary": "; ".join(first_matching("work", "project", "role")),
            "active_tasks": first_matching("task", "todo", "pending"),
        },
        "personal": {
            "goals": first_matching("personal", "goal", "career", "finance", "learning", "creator"),
        },
        "environment": {
            "mode": "server" if any("server" in s.lower() for s in first_matching("cli", "environment", "server")) else "local",
            "preferred_clis": first_matching("cli", "environment") or ["claude", "codex", "antigravity"],
        },
    }


def parse_handover_bundle(raw_text: str, allow_redaction: bool = False) -> tuple[dict[str, Any], list[str]]:
    """Parse a handover bundle exported from another CLI and check for unredacted secrets."""
    secret_hits = find_secret_matches(raw_text)
    if secret_hits and not allow_redaction:
        raise ValueError(
            "Unredacted secret patterns detected in handover input "
            f"({', '.join(secret_hits)}). Remove them or pass --allow-redaction."
        )

    cleaned = redact(raw_text) if allow_redaction else raw_text
    if BEGIN_MARKER in cleaned and END_MARKER in cleaned:
        body = cleaned.split(BEGIN_MARKER, 1)[1].split(END_MARKER, 1)[0].strip()
    else:
        body = cleaned

    candidate = _strip_fences(body)
    try:
        parsed = json.loads(candidate)
        if not isinstance(parsed, dict):
            raise ValueError("Handover JSON root must be an object.")
        return parsed, secret_hits
    except json.JSONDecodeError:
        return _parse_markdown_sections(body), secret_hits


def _render_agent_guide(agent: str, meta: dict[str, Any], cfg: dict[str, Any]) -> str:
    title = str(meta.get("title") or agent.title())
    role = str(meta.get("role_summary") or "")
    scope = str(meta.get("scope") or "personal")
    user = cfg.get("user") or {}
    style = str(user.get("communication_style") or "Short plain bullets, outcome-first.")
    focus_items = meta.get("focus_areas") or []
    if isinstance(focus_items, str):
        focus_items = [focus_items]

    template_path = Path(__file__).resolve().parent.parent / "agents" / agent / "TEMPLATE.md"
    template_extra = template_path.read_text(encoding="utf-8").strip() if template_path.is_file() else ""

    boundary = (
        "This workspace holds work projects and work connectors only."
        if scope == "work"
        else "Strict isolation: NEVER mix employer emails, work trackers, Slack, or private client names into this workspace."
    )
    focus_lines = "\n".join(f"- {item}" for item in focus_items) or "- Core workspace deliverables"
    extra_block = f"\n## Domain Playbook\n\n{template_extra}\n" if template_extra else ""
    return f"""# {title}

- **Owner:** {user.get('display_name', 'User')}
- **Timezone:** {user.get('timezone', 'UTC')}
- **Style:** {style}
- **Scope:** `{scope}`

## Role
{role}

## Isolation Rule
- {boundary}

## Focus Areas
{focus_lines}
{extra_block}"""


def _render_agent_now(agent: str, meta: dict[str, Any], handover: dict[str, Any]) -> str:
    today = dt.date.today().isoformat()
    scope = str(meta.get("scope") or "personal")
    agent_notes = ((handover.get("agent_notes") or {}).get(agent) or [])
    if isinstance(agent_notes, str):
        agent_notes = [agent_notes]

    if scope == "work":
        work = handover.get("work") or {}
        tasks = list(work.get("active_tasks") or []) + list(agent_notes)
        summary = str(work.get("summary") or meta.get("role_summary") or "").strip()
    else:
        personal = handover.get("personal") or {}
        tasks = list(agent_notes) or list(personal.get(agent) or [])
        if not tasks and agent == "scout":
            tasks = list(personal.get("career") or [])
        elif not tasks and agent == "penny":
            tasks = list(personal.get("finance") or [])
        elif not tasks and agent == "nirvana":
            tasks = list(personal.get("learning") or [])
        elif not tasks and agent == "studio":
            tasks = list(personal.get("creator") or [])
        elif not tasks and agent == "bridge":
            tasks = ["Keep Claude Code, Codex CLI, Antigravity, and server wrappers synced cleanly."]
        summary = str(meta.get("role_summary") or "").strip()

    task_lines = "\n".join(f"- {t}" for t in tasks) if tasks else "- Ready for initial tasks."
    return f"""# {agent.title()} Hot State (`NOW.md`)

**Updated:** {today}

## Current Focus
- {summary}

## Active Queue
{task_lines}
"""


def hydrate_society(
    paths: SocietyPaths,
    handover: dict[str, Any],
    sync_adapters_flag: bool = True,
    enable_claude_agent_view: bool = False,
    claude_user_home: Path | None = None,
) -> dict[str, Any]:
    """Apply onboarding/handover context to config, workspaces, adapters, and FTS5 index."""
    cfg = load_society_config(paths)
    user_in = handover.get("user") or {}
    cfg["onboarded"] = True
    cfg["user"]["display_name"] = str(user_in.get("display_name") or cfg["user"].get("display_name") or "User")
    cfg["user"]["official_name"] = str(user_in.get("official_name") or cfg["user"].get("official_name") or "")
    cfg["user"]["timezone"] = str(user_in.get("timezone") or detect_local_timezone())
    cfg["user"]["communication_style"] = str(
        user_in.get("communication_style") or cfg["user"].get("communication_style")
    )
    if user_in.get("confidentiality_rules"):
        cfg["user"]["confidentiality_rules"] = [str(r) for r in user_in["confidentiality_rules"]]

    env_in = handover.get("environment") or {}
    if env_in.get("mode"):
        cfg["environment"]["mode"] = str(env_in["mode"])
    if env_in.get("preferred_clis"):
        cfg["environment"]["preferred_clis"] = [str(c) for c in env_in["preferred_clis"]]

    enabled_list = handover.get("enabled_agents")
    if isinstance(enabled_list, list) and enabled_list:
        wanted = {str(a).strip().lower() for a in enabled_list}
        for name, meta in cfg["agents"].items():
            meta["enabled"] = name in wanted

    save_society_config(paths, cfg)

    paths.state_dir.mkdir(parents=True, exist_ok=True)
    paths.memory_dir.mkdir(parents=True, exist_ok=True)

    conf_rules = "\n".join(f"- {r}" for r in cfg["user"].get("confidentiality_rules") or [])
    rules_text = f"""# Agent Society Shared Rules

- **User:** {cfg['user']['display_name']} (Official: {cfg['user'].get('official_name') or cfg['user']['display_name']})
- **Timezone:** {cfg['user']['timezone']}
- **Style:** {cfg['user']['communication_style']}
- **Host Mode:** {cfg['environment']['mode']}

## Confidentiality & Isolation Rules
{conf_rules or '- Keep private work credentials and client names out of public repos and personal workspaces.'}
- Personal workspaces (`scout`, `penny`, `nirvana`, `studio`, `bridge`) never read `work_memory` or work MCP tokens.
"""
    paths.rules_file.write_text(redact(rules_text), encoding="utf-8")

    personal = handover.get("personal") or {}
    personal_goals = "\n".join(f"- {g}" for g in (personal.get("goals") or [])) or "- No personal goals logged yet."
    (paths.memory_dir / "user-profile.md").write_text(
        redact(
            f"# User Profile & Preferences\n\n"
            f"- Display Name: {cfg['user']['display_name']}\n"
            f"- Timezone: {cfg['user']['timezone']}\n"
            f"- Style: {cfg['user']['communication_style']}\n"
            f"- Preferred CLIs: {', '.join(cfg['environment']['preferred_clis'])}\n\n"
            f"## Personal Goals\n{personal_goals}\n"
        ),
        encoding="utf-8",
    )

    work = handover.get("work") or {}
    work_summary = str(work.get("summary") or "").strip()
    work_tasks = "\n".join(f"- {t}" for t in (work.get("active_tasks") or [])) or "- None captured yet."
    work_decisions = "\n".join(f"- {d}" for d in (work.get("key_decisions") or [])) or "- None captured yet."
    if work_summary or work.get("active_tasks") or work.get("key_decisions"):
        (paths.memory_dir / "work-projects.md").write_text(
            redact(
                f"# Work Projects & Active Context (Work Scope Only)\n\n"
                f"## Summary\n{work_summary or 'Active work stream.'}\n\n"
                f"## Key Decisions & Context\n{work_decisions}\n\n"
                f"## Active Tasks\n{work_tasks}\n"
            ),
            encoding="utf-8",
        )

    for agent, meta in cfg["agents"].items():
        if not meta.get("enabled", True):
            continue
        ws = paths.workspace_for(agent)
        (ws / "ops").mkdir(parents=True, exist_ok=True)
        guide_text = redact(_render_agent_guide(agent, meta, cfg))
        (ws / "GUIDE.md").write_text(guide_text, encoding="utf-8")
        (ws / "GEMINI.md").write_text(guide_text, encoding="utf-8")
        (ws / "Hub.md").write_text(
            f"# {meta.get('title', agent.title())}\n\n- [GUIDE.md](GUIDE.md)\n- [ops/NOW.md](ops/NOW.md)\n",
            encoding="utf-8",
        )
        (ws / "ops" / "NOW.md").write_text(redact(_render_agent_now(agent, meta, handover)), encoding="utf-8")
        (ws / "ops" / "context-hub.md").write_text(
            f"# {agent.title()} Context Hub\n\nManaged by Agent Society (`{paths.root}`).\n",
            encoding="utf-8",
        )

    adapter_summary = sync_adapters(paths) if sync_adapters_flag else []
    claude_settings_path = None
    if enable_claude_agent_view:
        claude_settings_path = str(configure_claude_agent_view(user_home=claude_user_home, enabled=True))

    con = connect_db(paths.db_path)
    try:
        index_stats = sync_index(con, paths, cfg)
    finally:
        con.close()

    out: dict[str, Any] = {
        "onboarded": True,
        "root": str(paths.root),
        "enabled_agents": [a for a, m in cfg["agents"].items() if m.get("enabled", True)],
        "adapters": adapter_summary,
        "index": index_stats,
    }
    if claude_settings_path:
        out["claude_agent_view_settings"] = claude_settings_path
    return out


def interactive_interview(defaults: dict[str, Any] | None = None) -> tuple[dict[str, Any], bool]:
    """Run a fast 5-question setup interview (Enter accepts smart defaults)."""
    base = copy.deepcopy(defaults or {})
    default_user = os.environ.get("USER") or "User"
    detected_tz = detect_local_timezone()

    def ask(prompt: str, default: str = "") -> str:
        suffix = f" [{default}]" if default else ""
        val = input(f"{prompt}{suffix}: ").strip()
        return val or default

    print("\n=== Agent Society Quick Setup (press Enter to accept defaults) ===\n")
    display_name = ask("1. Display name", str(base.get("display_name") or default_user))
    style = ask("2. Reply style", "Short plain bullets, outcome-first.")
    work_summary = ask("3. Work role & top task (optional)", "")
    personal_goals = ask("4. Personal goals (career / finance / learning / content, optional)", "")
    confidential = ask("5. Private employer/client names to hide in public repos (optional)", "")
    av_ans = ask("6. Open Claude Code Left-Panel Agent View by default? (y/n)", "y").lower()
    enable_av = av_ans in {"y", "yes", "1", "true"}

    data = {
        "user": {
            "display_name": display_name or default_user,
            "timezone": detected_tz,
            "communication_style": style,
            "confidentiality_rules": [c.strip() for c in confidential.split(",") if c.strip()]
            or ["Never expose private employer or client names in public repos or portfolios."],
        },
        "work": {
            "summary": work_summary,
            "active_tasks": [work_summary] if work_summary else [],
        },
        "personal": {
            "goals": [g.strip() for g in personal_goals.split(",") if g.strip()],
        },
        "environment": {
            "mode": "local",
            "preferred_clis": ["claude", "codex", "antigravity", "server"],
        },
        "enabled_agents": ["atlas", "scout", "penny", "nirvana", "studio", "bridge"],
    }
    return data, enable_av
