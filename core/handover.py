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
DEFAULT_CONFIDENTIALITY_RULE = (
    "Never expose private employer, team, or client names in public repos, resumes, or external outputs."
)

PERSONAL_AGENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "scout": (
        "job", "career", "role", "resume", "cv", "interview", "hire", "hiring",
        "salary", "remote", "company", "product owner", "po ", "switch", "portfolio",
    ),
    "penny": (
        "budget", "finance", "money", "save", "saving", "savings", "runway",
        "debt", "emi", "expense", "invest", "tax", "bank", "income", "spend",
    ),
    "nirvana": (
        "learn", "learning", "read", "reading", "book", "study", "course",
        "research", "paper", "notes", "skill", "mental model",
    ),
    "studio": (
        "content", "post", "video", "reel", "youtube", "instagram", "linkedin",
        "blog", "creator", "social", "newsletter", "script",
    ),
    "bridge": (
        "sync", "cli", "claude", "codex", "antigravity", "mcp", "adapter", "server",
    ),
}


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


def split_user_items(raw: str | None) -> list[str]:
    """Split user-entered list items by semicolon or newline so commas inside sentences stay intact."""
    if not raw:
        return []
    return [part.strip() for part in re.split(r"[;\n]+", raw) if part.strip()]


def format_confidentiality_rules(raw_items: list[str] | None) -> list[str]:
    """Turn bare entity names into explicit rules while always preserving the default baseline rule."""
    formatted: list[str] = []
    seen: set[str] = set()
    rule_starters = ("never ", "do not ", "don't ", "keep ", "avoid ", "mask ", "omit ")

    for raw in raw_items or []:
        item = str(raw).strip()
        if not item:
            continue
        low = item.lower()
        if low.startswith(rule_starters) or len(item.split()) >= 5:
            rule = item if item.endswith((".", "!")) else f"{item}."
        else:
            rule = f"Never mention '{item}' in public repos, resumes, or external outputs."
        if rule not in seen:
            seen.add(rule)
            formatted.append(rule)

    if DEFAULT_CONFIDENTIALITY_RULE not in seen:
        formatted.append(DEFAULT_CONFIDENTIALITY_RULE)
    return formatted


def route_personal_goals(goals: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    """Route personal goals to matching personal agents; return (routed_by_agent, unrouted_goals)."""
    routed: dict[str, list[str]] = {k: [] for k in PERSONAL_AGENT_KEYWORDS}
    unrouted: list[str] = []

    for goal in goals:
        g = str(goal).strip()
        if not g:
            continue
        padded = f" {g.lower()} "
        matched_any = False
        for agent, keywords in PERSONAL_AGENT_KEYWORDS.items():
            if any(
                (kw if kw.endswith(" ") else kw) in padded
                and (re.search(rf"\b{re.escape(kw.strip())}\b", padded) if " " not in kw.strip() else kw.strip() in padded)
                for kw in keywords
            ):
                routed[agent].append(g)
                matched_any = True
        if not matched_any:
            unrouted.append(g)

    return routed, unrouted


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


def _dedupe_preserve(items: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        clean = str(item).strip()
        if clean and clean not in seen:
            seen.add(clean)
            out.append(clean)
    return out


def _render_agent_now(
    agent: str,
    meta: dict[str, Any],
    handover: dict[str, Any],
    routed_goals: dict[str, list[str]],
    unrouted_goals: list[str],
) -> str:
    today = dt.date.today().isoformat()
    scope = str(meta.get("scope") or "personal")
    agent_notes = ((handover.get("agent_notes") or {}).get(agent) or [])
    if isinstance(agent_notes, str):
        agent_notes = [agent_notes]

    if scope == "work":
        work = handover.get("work") or {}
        tasks = _dedupe_preserve(list(work.get("active_tasks") or []) + list(agent_notes))
        summary = str(work.get("summary") or meta.get("role_summary") or "").strip()
    else:
        personal = handover.get("personal") or {}
        explicit = list(agent_notes) + list(personal.get(agent) or [])
        alias_map = {"scout": "career", "penny": "finance", "nirvana": "learning", "studio": "creator"}
        if agent in alias_map:
            explicit.extend(list(personal.get(alias_map[agent]) or []))
        explicit.extend(routed_goals.get(agent) or [])
        if agent != "bridge":
            explicit.extend(unrouted_goals)
        elif not explicit:
            explicit = ["Keep Claude Code, Codex CLI, Antigravity, and server wrappers synced cleanly."]
        tasks = _dedupe_preserve(explicit)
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
    force: bool = False,
) -> dict[str, Any]:
    """Apply onboarding/handover context to config, workspaces, adapters, and FTS5 index."""
    existing_cfg = load_society_config(paths)
    if paths.society_config.is_file() and bool(existing_cfg.get("onboarded", False)) and not force:
        raise FileExistsError(
            f"Agent Society is already initialized at {paths.society_config}. "
            "Pass --force if you want to overwrite existing config and task lists (workspaces/*/ops/NOW.md)."
        )

    # Validate global Claude settings FIRST so a malformed file aborts before mutating workspaces.
    claude_settings_path = None
    if enable_claude_agent_view:
        claude_settings_path = str(configure_claude_agent_view(user_home=claude_user_home, enabled=True))

    cfg = copy.deepcopy(existing_cfg)
    user_in = handover.get("user") or {}
    cfg["onboarded"] = True
    cfg["user"]["display_name"] = str(user_in.get("display_name") or cfg["user"].get("display_name") or "User")
    cfg["user"]["official_name"] = str(user_in.get("official_name") or cfg["user"].get("official_name") or "")
    cfg["user"]["timezone"] = str(user_in.get("timezone") or detect_local_timezone())
    cfg["user"]["communication_style"] = str(
        user_in.get("communication_style") or cfg["user"].get("communication_style")
    )
    raw_conf = user_in.get("confidentiality_rules")
    cfg["user"]["confidentiality_rules"] = format_confidentiality_rules(
        list(raw_conf) if isinstance(raw_conf, list) else ([str(raw_conf)] if raw_conf else [])
    )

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
{conf_rules}
- Personal workspaces (`scout`, `penny`, `nirvana`, `studio`, `bridge`) never read `work_memory` or work MCP tokens.
"""
    paths.rules_file.write_text(redact(rules_text), encoding="utf-8")

    personal = handover.get("personal") or {}
    goals_list = [str(g).strip() for g in (personal.get("goals") or []) if str(g).strip()]
    personal_goals = "\n".join(f"- {g}" for g in goals_list) or "- No personal goals logged yet."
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

    routed_goals, unrouted_goals = route_personal_goals(goals_list)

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
        (ws / "ops" / "NOW.md").write_text(
            redact(_render_agent_now(agent, meta, handover, routed_goals, unrouted_goals)),
            encoding="utf-8",
        )
        (ws / "ops" / "context-hub.md").write_text(
            f"# {agent.title()} Context Hub\n\nManaged by Agent Society (`{paths.root}`).\n",
            encoding="utf-8",
        )

    adapter_summary = sync_adapters(paths) if sync_adapters_flag else []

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
    """Run a fast 6-question setup interview (Enter accepts safe defaults)."""
    base = copy.deepcopy(defaults or {})
    default_user = os.environ.get("USER") or "User"
    detected_tz = detect_local_timezone()

    def ask(prompt: str, default: str = "") -> str:
        suffix = f" [{default}]" if default else ""
        try:
            val = input(f"{prompt}{suffix}: ").strip()
        except EOFError as exc:
            raise EOFError("Input closed before setup finished. Use `--quick` or `--non-interactive`.") from exc
        return val or default

    print("\n=== Agent Society Quick Setup (Enter accepts default; separate multiple items with ';') ===\n")
    display_name = ask("1. Display name", str(base.get("display_name") or default_user))
    style = ask("2. Reply style", "Short plain bullets, outcome-first.")
    work_summary = ask("3. Work role & active task(s) (optional, separate multiple with ';')", "")
    personal_goals = ask("4. Personal goals (career / finance / learning / content, optional, separate with ';')", "")
    confidential = ask("5. Private employer/client names to never expose publicly (optional, separate with ';')", "")
    av_ans = ask(
        "6. Set Agent View as global default for all Claude projects (~/.claude/settings.json)? (y/N)",
        "n",
    ).lower()
    enable_av = av_ans in {"y", "yes", "1", "true"}

    work_items = split_user_items(work_summary)
    data = {
        "user": {
            "display_name": display_name or default_user,
            "timezone": detected_tz,
            "communication_style": style,
            "confidentiality_rules": split_user_items(confidential),
        },
        "work": {
            "summary": "; ".join(work_items),
            "active_tasks": work_items,
        },
        "personal": {
            "goals": split_user_items(personal_goals),
        },
        "environment": {
            "mode": "local",
            "preferred_clis": ["claude", "codex", "antigravity", "server"],
        },
        "enabled_agents": ["atlas", "scout", "penny", "nirvana", "studio", "bridge"],
    }
    return data, enable_av
