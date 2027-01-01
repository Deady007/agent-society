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
from core.discovery import _detect_timezone as detect_local_timezone  # noqa: F401
from core.discovery import discover_cli_context, format_discovery_summary
from core.memory_engine import connect_db, sync_index
from core.paths import SocietyPaths, load_society_config, save_society_config
from core.room import collect_setup_notes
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
    inherit_skills: bool = True,
    user_home: Path | None = None,
    link_existing: bool = False,
    primary_cli: str = "auto",
    install_agy: bool | None = None,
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
    eff_primary = primary_cli if primary_cli != "auto" else str(env_in.get("primary_cli") or "auto")
    if eff_primary != "auto":
        cfg["environment"]["primary_cli"] = eff_primary

    enabled_list = handover.get("enabled_agents")
    if isinstance(enabled_list, list) and enabled_list:
        wanted = {str(a).strip().lower() for a in enabled_list}
        for name, meta in cfg["agents"].items():
            meta["enabled"] = name in wanted

    eff_home = user_home or claude_user_home
    if link_existing or bool(handover.get("link_existing", False)):
        disc = discover_cli_context(user_home=eff_home, cwd=paths.root)
        for ag_name, sib_path in (disc.get("existing_workspaces") or {}).items():
            if ag_name in cfg["agents"] and not cfg["agents"][ag_name].get("workspace_path"):
                cfg["agents"][ag_name]["workspace_path"] = sib_path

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
        ws = paths.workspace_for(agent, cfg)
        is_external_link = ws.resolve() != (paths.workspaces_dir / agent).resolve()
        (ws / "ops").mkdir(parents=True, exist_ok=True)
        guide_text = redact(_render_agent_guide(agent, meta, cfg))
        if not is_external_link or not (ws / "GUIDE.md").is_file():
            (ws / "GUIDE.md").write_text(guide_text, encoding="utf-8")
        if not is_external_link or not (ws / "GEMINI.md").is_file():
            (ws / "GEMINI.md").write_text(guide_text, encoding="utf-8")
        if not is_external_link or not (ws / "Hub.md").is_file():
            (ws / "Hub.md").write_text(
                f"# {meta.get('title', agent.title())}\n\n- [GUIDE.md](GUIDE.md)\n- [ops/NOW.md](ops/NOW.md)\n",
                encoding="utf-8",
            )
        if not is_external_link or not (ws / "ops" / "NOW.md").is_file():
            (ws / "ops" / "NOW.md").write_text(
                redact(_render_agent_now(agent, meta, handover, routed_goals, unrouted_goals)),
                encoding="utf-8",
            )
        if not is_external_link or not (ws / "ops" / "context-hub.md").is_file():
            (ws / "ops" / "context-hub.md").write_text(
                f"# {agent.title()} Context Hub\n\nManaged by Agent Society (`{paths.root}`).\n",
                encoding="utf-8",
            )

    should_install_agy = (
        install_agy
        if install_agy is not None
        else (
            eff_primary in {"agy", "antigravity"}
            or (eff_primary == "auto" and eff_home is not None and (eff_home / ".gemini").is_dir())
        )
    )
    adapter_summary = (
        sync_adapters(
            paths,
            inherit_skills=inherit_skills,
            user_home=eff_home,
            install_agy=should_install_agy,
        )
        if sync_adapters_flag
        else []
    )

    room_board = collect_setup_notes(paths, cfg=cfg, handover=handover, reindex=False)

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
        "board_room": {"notes_count": len(room_board.get("notes") or []), "port_default": 4747},
        "index": index_stats,
    }
    if claude_settings_path:
        out["claude_agent_view_settings"] = claude_settings_path
    return out


def interactive_interview(
    defaults: dict[str, Any] | None = None,
    discovered: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], bool]:
    """Run an interactive option-based 6-question setup pre-filled from detected CLI memory."""
    base = copy.deepcopy(defaults or {})
    report = discovered if discovered is not None else discover_cli_context()
    sug = report.get("suggested") or {}

    default_name = str(base.get("display_name") or sug.get("display_name") or os.environ.get("USER") or "User")
    detected_tz = str(sug.get("timezone") or detect_local_timezone())
    discovered_work = list(sug.get("work_tasks") or [])
    discovered_goals = list(sug.get("personal_goals") or [])
    discovered_conf = list(sug.get("confidentiality_rules") or [])

    def ask(prompt: str, default: str = "") -> str:
        suffix = f" [{default}]" if default else ""
        try:
            val = input(f"{prompt}{suffix}: ").strip()
        except EOFError as exc:
            raise EOFError("Input closed before setup finished. Use `--quick` or `--non-interactive`.") from exc
        return val or default

    print("\n=== Agent Society Guided Setup (Enter selects option [1]; separate multiple items with ';') ===")
    if report.get("scanned_files_count"):
        print(format_discovery_summary(report))
    print()

    display_name = ask("1. Display name", default_name)

    style_choices = {
        "1": "Short plain bullets, outcome-first.",
        "2": "Concise spoken paragraphs, direct and plain.",
        "3": "Detailed step-by-step walkthroughs.",
    }
    print("2. Reply style: [1] Short plain bullets (Default)  [2] Concise prose  [3] Detailed  (or type custom)")
    style_pick = ask("   Choice", "1")
    style = style_choices.get(style_pick, style_pick)

    if discovered_work:
        work_preview = "; ".join(discovered_work)
        print(f"3. Work role & tasks: [1] Use detected ({work_preview})  [2] Skip  (or type role; task)")
        work_raw = ask("   Choice", "1")
        work_items = discovered_work if work_raw == "1" else ([] if work_raw == "2" else split_user_items(work_raw))
    else:
        work_raw = ask("3. Work role & active task(s) (optional, separate with ';')", "")
        work_items = split_user_items(work_raw)

    goal_presets = {
        "2": ["Target next career role and update resume (scout)"],
        "3": ["Track monthly budget and savings runway (penny)"],
        "4": ["Organize reading notes and deep study topics (nirvana)"],
        "5": ["Draft weekly creator posts and learnings (studio)"],
    }
    if discovered_goals:
        print(f"4. Personal goals: [1] Use detected ({'; '.join(discovered_goals)})  [2] Skip  (or type goals with ';')")
        goals_raw = ask("   Choice", "1")
        goals_list = discovered_goals if goals_raw == "1" else ([] if goals_raw == "2" else split_user_items(goals_raw))
    else:
        print("4. Personal goals: [1] Skip  [2] Career  [3] Finance  [4] Study  [5] Creator  (or type custom with ';')")
        goals_raw = ask("   Choice", "1")
        if goals_raw == "1" or not goals_raw:
            goals_list = []
        elif goals_raw in goal_presets:
            goals_list = goal_presets[goals_raw]
        else:
            goals_list = split_user_items(goals_raw)

    conf_default_hint = f"[1] Use detected ({'; '.join(discovered_conf)})" if discovered_conf else "[1] Default privacy rule only"
    print(f"5. Private names to hide publicly: {conf_default_hint}  (or type names with ';')")
    conf_raw = ask("   Choice", "1")
    conf_items = discovered_conf if conf_raw == "1" else split_user_items(conf_raw)

    print("6. Global Claude Agent View for ALL Claude projects (~/.claude/settings.json)? [1] No (Default)  [2] Yes")
    av_ans = ask("   Choice", "1").lower()
    enable_av = av_ans in {"2", "y", "yes", "true"}

    data = {
        "user": {
            "display_name": display_name or default_name,
            "timezone": detected_tz,
            "communication_style": style,
            "confidentiality_rules": conf_items,
        },
        "work": {
            "summary": "; ".join(work_items),
            "active_tasks": work_items,
        },
        "personal": {
            "goals": goals_list,
        },
        "environment": {
            "mode": "local",
            "preferred_clis": ["claude", "codex", "antigravity", "server"],
        },
        "enabled_agents": ["atlas", "scout", "penny", "nirvana", "studio", "bridge"],
    }
    return data, enable_av
