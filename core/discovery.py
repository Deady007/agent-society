"""Read-only existing CLI memory and config analyzer for frictionless onboarding."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tomllib
from pathlib import Path
from typing import Any

from core.secret_guard import redact

MAX_SCAN_FILES = 40
MAX_FILE_BYTES = 65_536
SKIP_NAME_RE = re.compile(r"(?i)(secret|token|credential|oauth|auth|\.env|settings\.local)")
WORK_ONLY_SKILL_RE = re.compile(
    r"(?i)\b(work_memory|work[-_ ]only|scope\s*:\s*work|sprint|story[-_ ]?writ(?:er|ing)|"
    r"master[-_ ]?po|agile[-_ ]?po|product[-_ ]?owner|backlog|uat|gxp|gamp|gmp|"
    r"part[-_ ]?11|21[-_ ]?cfr|pharma|regulatory|audit[-_ ]?trail|csv|"
    r"validation[-_ ]?review|erp|lims|qms|hrms|jira|confluence|ticket[-_ ]?tracker|stakeholder)\b"
)


def _detect_timezone() -> str:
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


def _read_safe_text(path: Path) -> str | None:
    if not path.is_file() or SKIP_NAME_RE.search(path.name):
        return None
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
        return redact(path.read_text(encoding="utf-8", errors="ignore"))
    except OSError:
        return None


def _git_user_name(cwd: Path | None) -> str:
    try:
        cmd = ["git"]
        if cwd and (cwd / ".git").exists():
            cmd.extend(["-C", str(cwd)])
        cmd.extend(["config", "--get", "user.name"])
        proc = subprocess.run(cmd, text=True, capture_output=True, timeout=2)
        if proc.returncode == 0:
            val = proc.stdout.strip()
            if val and "@" not in val:
                return val
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def _add_unique(target: list[str], value: str, limit: int = 6) -> None:
    clean = re.sub(r"\s+", " ", value).strip(" -*•\t\r\n")
    if not clean or len(clean) < 3 or len(clean) > 140 or clean in target:
        return
    if len(target) < limit:
        target.append(clean)


def _looks_like_human_name(cand: str) -> bool:
    """Reject slugs, filenames, emails, placeholders, and multi-sentence snippets."""
    c = cand.strip()
    if not c or len(c) > 48 or len(c.split()) > 4:
        return False
    low = c.lower()
    if low in {"your name", "user", "society user", "unknown", "none", "n/a"}:
        return False
    if any(ch in c for ch in ("@", "/", "\\", "[", "]", "|", "{", "}")):
        return False
    if low.endswith((".md", ".json", ".py", ".txt")):
        return False
    if len(c.split()) == 1 and ("-" in c or "_" in c):
        return False
    return True


def _extract_hints_from_markdown(
    text: str,
    names: list[str],
    styles: list[str],
    roles: list[str],
    work_items: list[str],
    goal_items: list[str],
    conf_items: list[str],
) -> None:
    current_section = ""
    in_code_block = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block or line.startswith("|") or re.fullmatch(r"[-=*_:| ]{3,}", line):
            continue
        if re.match(r"^#{1,4}\s+", line):
            current_section = line.lstrip("#").strip().lower()
            continue

        stripped = re.sub(r"^\s*[-*•]\s*", "", line)
        cleaned = stripped.replace("*", "").replace("`", "").strip()
        low = cleaned.lower()

        m_name = re.match(r"^(?:display\s*name|name)\s*:\s*(.+)$", cleaned, flags=re.I)
        if m_name:
            cand = m_name.group(1).split("(")[0].strip()
            if _looks_like_human_name(cand):
                _add_unique(names, cand, limit=3)

        m_style = re.match(r"^(?:communication\s*style|reply\s*style|style|tone)\s*:\s*(.+)$", cleaned, flags=re.I)
        if m_style:
            _add_unique(styles, m_style.group(1), limit=3)
        elif any(k in low for k in ("short bullets", "plain spoken", "plain english", "concise", "direct conversation")):
            if len(cleaned) <= 100:
                _add_unique(styles, cleaned, limit=3)

        m_role = re.match(r"^(?:role|current\s*role|job\s*title)\s*:\s*(.+)$", cleaned, flags=re.I)
        if m_role:
            _add_unique(roles, m_role.group(1), limit=3)
            continue

        m_proj = re.match(r"^(?:work\s*focus|project|projects)\s*:\s*(.+)$", cleaned, flags=re.I)
        if m_proj:
            _add_unique(work_items, m_proj.group(1), limit=5)
        elif any(
            k in current_section
            for k in ("active project", "active right now", "active work", "active queue", "current focus", "priority", "todo", "open work")
        ):
            if len(cleaned) >= 6 and not low.startswith(("updated:", "owner:", "scope:")):
                _add_unique(work_items, cleaned, limit=5)

        if any(k in current_section for k in ("goal", "personal", "career", "finance", "budget", "learning", "reading", "creator")):
            if len(cleaned) >= 6 and not low.startswith(("updated:", "owner:", "scope:")):
                _add_unique(goal_items, cleaned, limit=6)
        else:
            m_goal = re.match(r"^(?:goal|goals|career|target\s*role|finance|budget|learning|reading)\s*:\s*(.+)$", cleaned, flags=re.I)
            if m_goal:
                _add_unique(goal_items, m_goal.group(1), limit=6)

        if any(k in current_section for k in ("confidential", "privacy", "guardrail")) or low.startswith(
            ("never mention", "never expose", "do not expose", "keep private")
        ):
            _add_unique(conf_items, cleaned, limit=5)


def discover_cli_context(
    user_home: Path | None = None,
    cwd: Path | None = None,
) -> dict[str, Any]:
    """Scan Claude, Antigravity, Codex, and Git config read-only to pre-fill onboarding context."""
    home = (user_home or Path.home()).expanduser().resolve()
    detected_clis: list[str] = []
    sources: list[str] = []
    existing_agents: list[str] = []

    names: list[str] = []
    styles: list[str] = []
    roles: list[str] = []
    work_items: list[str] = []
    goal_items: list[str] = []
    conf_items: list[str] = []

    claude_dir = home / ".claude"
    claude_meta: dict[str, Any] = {}
    scanned = 0

    def scan_md(path: Path, cli_tag: str) -> None:
        nonlocal scanned
        if scanned >= MAX_SCAN_FILES:
            return
        text = _read_safe_text(path)
        if text is None:
            return
        scanned += 1
        if cli_tag not in detected_clis:
            detected_clis.append(cli_tag)
        sources.append(str(path))
        _extract_hints_from_markdown(text, names, styles, roles, work_items, goal_items, conf_items)

    # 1. Claude Code memory & settings
    if claude_dir.is_dir():
        claude_settings = claude_dir / "settings.json"
        if claude_settings.is_file():
            try:
                loaded = json.loads(claude_settings.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    if "claude" not in detected_clis:
                        detected_clis.append("claude")
                    sources.append(str(claude_settings))
                    claude_meta = {
                        k: loaded[k]
                        for k in ("model", "defaultToAgentsView")
                        if k in loaded
                    }
            except (OSError, json.JSONDecodeError):
                pass
        scan_md(claude_dir / "CLAUDE.md", "claude")
        if (claude_dir / "agents").is_dir():
            for ag in sorted((claude_dir / "agents").glob("*.md")):
                existing_agents.append(ag.stem)
        projects_dir = claude_dir / "projects"
        if projects_dir.is_dir():
            mem_files = sorted(
                projects_dir.glob("*/memory/*.md"),
                key=lambda p: p.stat().st_mtime if p.exists() else 0.0,
                reverse=True,
            )
            for mf in mem_files[:12]:
                scan_md(mf, "claude")

    if cwd and (cwd / "CLAUDE.local.md").is_file():
        scan_md(cwd / "CLAUDE.local.md", "claude")

    # 2. Antigravity / Gemini CLI memory & agents
    gemini_dir = home / ".gemini"
    if gemini_dir.is_dir():
        scan_md(gemini_dir / "GEMINI.md", "antigravity")
        scan_md(gemini_dir / "AGENTS.md", "antigravity")
        pm_dir = gemini_dir / "config" / "plugins" / "personal-memory"
        scan_md(pm_dir / "rules" / "AGENTS.md", "antigravity")
        if (pm_dir / "memory").is_dir():
            for mf in sorted((pm_dir / "memory").glob("*.md"))[:10]:
                scan_md(mf, "antigravity")
        ag_dir = gemini_dir / "config" / "agents"
        if ag_dir.is_dir():
            for d in sorted(ag_dir.iterdir()):
                if d.is_dir() and (d / "agent.md").is_file():
                    if "antigravity" not in detected_clis:
                        detected_clis.append("antigravity")
                    if d.name not in existing_agents:
                        existing_agents.append(d.name)

    # 3. Codex CLI instructions & safe top-level model preference (no secrets)
    codex_dir = home / ".codex"
    if codex_dir.is_dir():
        scan_md(codex_dir / "AGENTS.md", "codex")
        scan_md(codex_dir / "instructions.md", "codex")
        codex_toml = codex_dir / "config.toml"
        if codex_toml.is_file():
            try:
                parsed = tomllib.loads(codex_toml.read_text(encoding="utf-8"))
                if "codex" not in detected_clis:
                    detected_clis.append("codex")
                sources.append(str(codex_toml))
                if parsed.get("model") and "model" not in claude_meta:
                    claude_meta["codex_model"] = parsed["model"]
            except (OSError, tomllib.TOMLDecodeError):
                pass

    # 4. Existing sibling agent workspaces in home dir (e.g., ~/atlas, ~/scout synced from another PC)
    existing_workspaces: dict[str, str] = {}
    for sib in ("atlas", "scout", "penny", "nirvana", "studio", "bridge"):
        sib_dir = home / sib
        if not sib_dir.is_dir():
            continue
        if cwd and sib_dir.resolve() == cwd.resolve():
            continue
        existing_workspaces[sib] = str(sib_dir.resolve())
        for cand_name in ("GEMINI.md", "GUIDE.md", "ops/NOW.md"):
            cand_path = sib_dir / cand_name
            if cand_path.is_file():
                scan_md(cand_path, "workspace")

    # 5. OS / Git fallback name and timezone
    git_name = _git_user_name(cwd)
    if git_name and _looks_like_human_name(git_name):
        _add_unique(names, git_name, limit=3)
    env_user = (os.environ.get("USER") or "").strip()
    timezone = _detect_timezone()

    suggested_name = names[0] if names else (env_user or "User")
    suggested_style = styles[0] if styles else "Short plain bullets, outcome-first."

    gaps: list[str] = []
    if not names:
        gaps.append("display_name")
    if not styles:
        gaps.append("communication_style")
    if not work_items and not roles:
        gaps.append("work_summary")
    if not goal_items:
        gaps.append("personal_goals")
    if not conf_items:
        gaps.append("confidentiality_rules")

    skill_sources = discover_skill_sources(user_home=home, cwd=cwd)
    skill_count = len(skill_sources["work"]) + len(skill_sources["shared"]) + sum(
        len(v) for v in skill_sources["by_agent"].values()
    )

    return {
        "detected_clis": detected_clis,
        "scanned_files_count": len(sources),
        "sources": sources[:12],
        "existing_agents": existing_agents,
        "existing_workspaces": existing_workspaces,
        "discovered_skills_count": skill_count,
        "discovered_skills": {
            "work": [s["name"] for s in skill_sources["work"]],
            "shared": [s["name"] for s in skill_sources["shared"]],
            "by_agent": {k: [s["name"] for s in v] for k, v in skill_sources["by_agent"].items() if v},
        },
        "claude_settings_meta": claude_meta,
        "suggested": {
            "display_name": suggested_name,
            "name_from_memory": bool(names),
            "timezone": timezone,
            "communication_style": suggested_style,
            "work_summary": roles[0] if roles else (work_items[0] if work_items else ""),
            "work_tasks": work_items[:3],
            "personal_goals": goal_items[:5],
            "confidentiality_rules": conf_items[:4],
        },
        "gaps": gaps,
    }


def discover_skill_sources(
    user_home: Path | None = None,
    cwd: Path | None = None,
    extra_work_terms: list[str] | None = None,
) -> dict[str, Any]:
    """Locate reusable skills across ~/.claude, ~/.agents, ~/.gemini, and sibling workspaces."""
    home = (user_home or Path.home()).expanduser().resolve()
    work_skills: list[dict[str, str]] = []
    shared_skills: list[dict[str, str]] = []
    by_agent: dict[str, list[dict[str, str]]] = {
        a: [] for a in ("atlas", "scout", "penny", "nirvana", "studio", "bridge")
    }
    seen_targets: set[tuple[str, str]] = set()
    extra_re: re.Pattern[str] | None = None
    clean_terms = [re.escape(t.strip()) for t in (extra_work_terms or []) if len(t.strip()) >= 3]
    if clean_terms:
        extra_re = re.compile(r"(?i)\b(?:" + "|".join(clean_terms) + r")\b")

    def register(bucket_key: str, skill_dir: Path, target_list: list[dict[str, str]]) -> None:
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.is_file() or SKIP_NAME_RE.search(skill_dir.name):
            return
        dedupe = (bucket_key, skill_dir.name)
        if dedupe in seen_targets:
            return
        seen_targets.add(dedupe)
        target_list.append({"name": skill_dir.name, "path": str(skill_dir)})

    def is_work_skill(name: str, text: str) -> bool:
        hay = f"{name}\n{name.replace('-', ' ').replace('_', ' ')}\n{text}"
        if WORK_ONLY_SKILL_RE.search(hay):
            return True
        if extra_re is not None and extra_re.search(hay):
            return True
        return False

    def scan_global_root(root: Path) -> None:
        if not root.is_dir():
            return
        for d in sorted(root.iterdir()):
            if not d.is_dir() or not (d / "SKILL.md").is_file():
                continue
            text = _read_safe_text(d / "SKILL.md") or ""
            if is_work_skill(d.name, text):
                register("work", d, work_skills)
            else:
                register("shared", d, shared_skills)

    # Global skills roots (Claude, Antigravity, universal .agents)
    for g_root in (
        home / ".claude" / "skills",
        home / ".agents" / "skills",
        home / ".gemini" / "config" / "skills",
        home / ".codex" / "skills",
    ):
        scan_global_root(g_root)

    # Sibling agent workspaces in home dir (e.g. ~/atlas/.agents/skills/*)
    for sib in ("atlas", "scout", "penny", "nirvana", "studio", "bridge"):
        sib_dir = home / sib
        if not sib_dir.is_dir():
            continue
        if cwd and sib_dir.resolve() == cwd.resolve():
            continue
        for sub in (".agents/skills", ".claude/skills"):
            skill_root = sib_dir / sub
            if not skill_root.is_dir():
                continue
            for d in sorted(skill_root.iterdir()):
                if d.is_dir():
                    register(f"agent:{sib}", d, by_agent[sib])

    return {"work": work_skills, "shared": shared_skills, "by_agent": by_agent}


def format_discovery_summary(report: dict[str, Any]) -> str:
    """Render a compact summary block for hooks and CLI setup prompts."""
    s = report["suggested"]
    clis = ", ".join(report["detected_clis"]) or "none"
    lines = [
        f"Detected CLI memory: {clis} ({report['scanned_files_count']} file(s) scanned)",
        f"- Suggested Name: {s['display_name']} (Timezone: {s['timezone']})",
        f"- Suggested Style: {s['communication_style']}",
    ]
    if s["work_tasks"]:
        lines.append(f"- Found Work Hints: {'; '.join(s['work_tasks'])}")
    if s["personal_goals"]:
        lines.append(f"- Found Personal Goals: {'; '.join(s['personal_goals'])}")
    if s["confidentiality_rules"]:
        lines.append(f"- Found Privacy Rules: {'; '.join(s['confidentiality_rules'])}")
    if report["existing_agents"]:
        lines.append(f"- Existing Agent Definitions: {', '.join(report['existing_agents'])}")
    if report.get("existing_workspaces"):
        linked_str = ", ".join(f"{k}={v}" for k, v in sorted(report["existing_workspaces"].items()))
        lines.append(f"- Existing Sibling Workspaces Found: {linked_str}")
    if report.get("discovered_skills_count"):
        lines.append(f"- Inheritable External Skills Found: {report['discovered_skills_count']}")
    if report["gaps"]:
        lines.append(f"- Missing Context to Confirm: {', '.join(report['gaps'])}")
    else:
        lines.append("- Coverage: All core fields detected (quick confirmation only)")
    return "\n".join(lines)
