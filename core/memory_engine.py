"""Portable SQLite FTS5 memory engine with strict work-vs-personal scope isolation."""

from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from core.discovery import discover_cli_context, format_discovery_summary
from core.paths import SocietyPaths, load_society_config
from core.secret_guard import redact

MAX_INDEX_FILE_BYTES = 220_000
MAX_CHUNK_CHARS = 750
WORK_MEMORY_FILES = {"work-projects.md", "work-rules.md", "work-board.md", "work-room.md"}

STOPWORDS = {
    "a", "about", "after", "all", "also", "an", "and", "any", "are", "as", "at",
    "back", "be", "been", "before", "but", "by", "can", "could", "did", "do",
    "does", "done", "for", "from", "get", "go", "going", "got", "had", "has",
    "have", "here", "how", "i", "if", "in", "into", "is", "it", "its", "just",
    "let", "like", "make", "me", "more", "my", "need", "no", "not", "now", "of",
    "on", "one", "only", "or", "our", "out", "put", "right", "run", "see", "set",
    "should", "so", "some", "still", "such", "take", "tell", "than", "that",
    "the", "their", "them", "then", "there", "these", "they", "this", "those",
    "to", "today", "too", "up", "use", "using", "want", "was", "way", "we",
    "well", "were", "what", "when", "where", "which", "who", "why", "will",
    "with", "would", "yes", "you", "your",
}


def connect_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS files (
            path TEXT PRIMARY KEY,
            scope TEXT NOT NULL,
            mtime_ns INTEGER NOT NULL,
            size INTEGER NOT NULL,
            indexed_at TEXT NOT NULL
        )
        """
    )
    con.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
            path UNINDEXED,
            scope UNINDEXED,
            heading,
            body,
            tokenize='porter unicode61'
        )
        """
    )
    return con


def enabled_agents(cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw = cfg.get("agents") or {}
    return {name: meta for name, meta in raw.items() if isinstance(meta, dict) and meta.get("enabled", True)}


def detect_active_agent(
    paths: SocietyPaths,
    cfg: dict[str, Any],
    workspace_paths: list[str] | None,
    cwd: str | None,
) -> str | None:
    """Resolve most specific active agent workspace from workspacePaths or cwd."""
    candidates = [Path(p).resolve() for p in (workspace_paths or []) if p]
    if cwd:
        candidates.append(Path(cwd).resolve())

    best_match: tuple[int, str] | None = None
    for cand in candidates:
        for agent in enabled_agents(cfg):
            root = paths.workspace_for(agent, cfg).resolve()
            if cand == root or root in cand.parents:
                score = len(str(root)) + 10_000
                if best_match is None or score > best_match[0]:
                    best_match = (score, agent)
            for ref_repo in paths.referenced_repos_for(agent, cfg):
                if cand == ref_repo or ref_repo in cand.parents:
                    score = len(str(ref_repo))
                    if best_match is None or score > best_match[0]:
                        best_match = (score, agent)
    return best_match[1] if best_match else None


def allowed_scopes_for_agent(cfg: dict[str, Any], agent: str | None) -> set[str]:
    """Return allowed FTS5 scopes enforcing work-vs-personal isolation."""
    agents = enabled_agents(cfg)
    work_agents = {name for name, meta in agents.items() if meta.get("scope") == "work"}
    personal_agents = {name for name, meta in agents.items() if meta.get("scope") != "work"}

    if agent and agent in work_agents:
        return {"shared_personal", "work_memory"} | work_agents
    if agent and agent in personal_agents:
        return {"shared_personal"} | personal_agents
    return {"shared_personal", "work_memory"} | set(agents.keys())


def iter_scope_files(paths: SocietyPaths, cfg: dict[str, Any], target_scopes: set[str] | None = None) -> list[tuple[Path, str]]:
    """Collect markdown files under state/ and enabled workspaces tagged by scope."""
    items: list[tuple[Path, str]] = []

    def add_file(p: Path, scope: str) -> None:
        if target_scopes is not None and scope not in target_scopes:
            return
        if not p.is_file():
            return
        try:
            if p.stat().st_size > MAX_INDEX_FILE_BYTES:
                return
        except OSError:
            return
        items.append((p, scope))

    def add_tree(root: Path, scope: str) -> None:
        if (target_scopes is not None and scope not in target_scopes) or not root.exists():
            return
        for p in sorted(root.rglob("*.md")):
            if any(part.startswith(".") or part in {"__pycache__", "node_modules", "raw", "processed"} for part in p.parts):
                continue
            add_file(p, scope)

    add_file(paths.rules_file, "shared_personal")
    if paths.memory_dir.is_dir():
        for md in sorted(paths.memory_dir.glob("*.md")):
            scope = "work_memory" if md.name in WORK_MEMORY_FILES else "shared_personal"
            add_file(md, scope)

    for agent in enabled_agents(cfg):
        ws = paths.workspace_for(agent, cfg)
        for top in ("GUIDE.md", "GEMINI.md", "Hub.md", "Atlas Hub.md", "INTEGRATIONS.md", "SETUP.md"):
            add_file(ws / top, agent)
        for sub in ("ops", "projects", "library", "outreach", "resumes", "schedule", "notes"):
            add_tree(ws / sub, agent)
        for ref_repo in paths.referenced_repos_for(agent, cfg):
            for top in ("README.md", "ARCHITECTURE.md", "GUIDE.md", "SETUP.md", "GEMINI.md", "CLAUDE.md", "AGENTS.md"):
                add_file(ref_repo / top, agent)
            for sub in ("docs", "ops"):
                add_tree(ref_repo / sub, agent)

    return items


def chunk_markdown(path: Path, text: str) -> list[tuple[str, str]]:
    """Split markdown into concise searchable chunks by heading."""
    clean = redact(text)
    chunks: list[tuple[str, str]] = []
    heading = path.stem
    buf: list[str] = []

    def flush() -> None:
        body = re.sub(r"\s+", " ", "\n".join(buf)).strip()
        if len(body) < 20:
            return
        for start in range(0, len(body), MAX_CHUNK_CHARS):
            piece = body[start : start + MAX_CHUNK_CHARS].strip()
            if piece:
                chunks.append((heading, piece))

    for line in clean.splitlines():
        if re.match(r"^#{1,3}\s+", line):
            flush()
            buf.clear()
            heading = line.lstrip("#").strip() or path.stem
        else:
            buf.append(line)
    flush()
    return chunks or [(path.stem, re.sub(r"\s+", " ", clean).strip()[:MAX_CHUNK_CHARS])]


def sync_index(con: sqlite3.Connection, paths: SocietyPaths, cfg: dict[str, Any], scopes: set[str] | None = None) -> dict[str, int]:
    """Incrementally re-index changed or removed files inside requested scopes."""
    existing_rows = con.execute("SELECT path, scope, mtime_ns, size FROM files").fetchall()
    existing = {r["path"]: (r["scope"], r["mtime_ns"], r["size"]) for r in existing_rows}

    discovered = iter_scope_files(paths, cfg, target_scopes=scopes)
    seen_paths: set[str] = set()
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    updated = 0

    for p, scope in discovered:
        key = str(p.resolve())
        seen_paths.add(key)
        try:
            st = p.stat()
        except OSError:
            continue
        prev = existing.get(key)
        if prev == (scope, st.st_mtime_ns, st.st_size):
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        chunks = chunk_markdown(p, text)
        with con:
            con.execute("DELETE FROM chunks_fts WHERE path = ?", (key,))
            con.executemany(
                "INSERT INTO chunks_fts(path, scope, heading, body) VALUES (?, ?, ?, ?)",
                [(key, scope, h, b) for h, b in chunks],
            )
            con.execute(
                """
                INSERT INTO files(path, scope, mtime_ns, size, indexed_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    scope = excluded.scope,
                    mtime_ns = excluded.mtime_ns,
                    size = excluded.size,
                    indexed_at = excluded.indexed_at
                """,
                (key, scope, st.st_mtime_ns, st.st_size, now_iso),
            )
        updated += 1

    removed = 0
    for old_path, (old_scope, _, _) in existing.items():
        if scopes is not None and old_scope not in scopes:
            continue
        if old_path not in seen_paths:
            with con:
                con.execute("DELETE FROM chunks_fts WHERE path = ?", (old_path,))
                con.execute("DELETE FROM files WHERE path = ?", (old_path,))
            removed += 1

    return {"indexed": len(discovered), "updated": updated, "removed": removed}


def build_fts_query(raw: str) -> str:
    tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9_.-]{2,}", raw)]
    clean: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        t = tok.strip(".-_")
        if len(t) < 2 or t in STOPWORDS or t in seen:
            continue
        seen.add(t)
        clean.append(f'"{t.replace(chr(34), "")}"')
        if len(clean) >= 8:
            break
    return " OR ".join(clean)


def search_memory(
    con: sqlite3.Connection,
    raw_query: str,
    scopes: set[str],
    limit: int = 5,
    exclude_paths: set[str] | None = None,
) -> list[dict[str, Any]]:
    fts_expr = build_fts_query(raw_query)
    if not fts_expr or not scopes:
        return []
    placeholders = ",".join("?" for _ in scopes)
    rows = con.execute(
        f"""
        SELECT path, scope, heading, body, bm25(chunks_fts, 0.0, 0.0, 2.0, 1.0) AS rank
        FROM chunks_fts
        WHERE chunks_fts MATCH ? AND scope IN ({placeholders})
        ORDER BY rank
        LIMIT ?
        """,
        (fts_expr, *sorted(scopes), max(limit * 6, 30)),
    ).fetchall()

    results: list[dict[str, Any]] = []
    seen_paths: set[str] = set(exclude_paths or set())
    seen_snippets: set[str] = set()
    for row in rows:
        path_str = row["path"]
        if path_str in seen_paths:
            continue
        body = str(row["body"]).strip()
        snippet = body[:240] + ("..." if len(body) > 240 else "")
        norm_sig = re.sub(r"\s+", " ", snippet.lower())[:160]
        if norm_sig and norm_sig in seen_snippets:
            continue
        seen_paths.add(path_str)
        if norm_sig:
            seen_snippets.add(norm_sig)
        results.append(
            {
                "path": path_str,
                "scope": row["scope"],
                "heading": row["heading"],
                "snippet": snippet,
            }
        )
        if len(results) >= limit:
            break
    return results


def _onboarding_message(paths: SocietyPaths, cwd: Path | None = None, client: str = "auto") -> str:
    report = discover_cli_context(cwd=cwd or paths.root)
    summary = format_discovery_summary(report)
    cli_flag = "agy" if client == "antigravity" else ("claude" if client == "claude" else "auto")
    existing_ws = report.get("existing_workspaces") or {}
    link_hint = (
        f"- Sibling repos found ({', '.join(sorted(existing_ws.keys()))}): offer `--link-existing` to use them directly without copying or overwriting files.\n"
        if existing_ws
        else ""
    )
    picker_hint = (
        "- Active CLI is Antigravity (`agy`): ALWAYS call `ask_question` with clickable options (use `AskUserQuestion` in Claude Code) — never dump a raw text wall.\n"
        if client == "antigravity"
        else "- In Claude Code: call `AskUserQuestion` so options appear under the prompt bar (in Antigravity, call `ask_question`) — never dump a raw numbered text wall.\n"
    )
    return (
        "[Onboarding Required — Interactive Option Interview]\n"
        "Hooks, adapters, and CLI docs (`GEMINI.md`, `CLAUDE.md`, `AGENTS.md`, `docs/*.md`) are ALREADY wired. "
        "Do NOT inspect tests or patch hooks.\n\n"
        f"[Existing CLI Memory Discovery]\n{summary}\n\n"
        "HOW TO INTERVIEW THE USER:\n"
        f"{picker_hint}"
        f"{link_hint}"
        "- Pre-fill options from discovered context (Recommended first) for Name/Style, Work focus (`atlas`), Personal goals (`scout`/`penny`/`nirvana`/`studio`), private names, and whether to link existing repos.\n"
        "- Save cleanly in ONE command:\n"
        f"  `./bin/society init --non-interactive --cli {cli_flag} --name \"...\" --style \"...\" --work-summary \"...\" "
        "--work-tasks \"...\" --personal-goals \"...\" --confidential \"...\"` (add `--link-existing` if linking sibling repos; add `--enable-agent-view` ONLY if user wants global Claude Agent View)\n"
        "Then run `./bin/society doctor` and open `./bin/society view` (`agy agentview` in Antigravity, `claude agents` in Claude, or `./bin/society panel`).\n"
        f"Full guide: `{paths.prompts_dir / 'ONBOARDING_INTERVIEW.md'}`."
    )


def resolve_hook_client(client: str, payload: dict[str, Any]) -> str:
    """Detect whether hook caller expects Claude Code schema or Antigravity schema."""
    if client in {"claude", "antigravity"}:
        return client
    if any(k in payload for k in ("hook_event_name", "session_id", "transcript_path", "tool_input", "prompt", "user_prompt")):
        return "claude"
    return "antigravity"


def format_hook_context(client: str, event: str, text: str) -> dict[str, Any]:
    """Wrap injected memory context using the target CLI's hook output contract."""
    if not text.strip():
        return {}
    if client == "claude":
        claude_event = "UserPromptSubmit" if event == "PreInvocation" else event
        return {
            "hookSpecificOutput": {
                "hookEventName": claude_event,
                "additionalContext": text,
            }
        }
    out: dict[str, Any] = {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}
    if event == "PreInvocation":
        out["terminationBehavior"] = ""
    return out


def handle_hook(
    paths: SocietyPaths,
    event: str,
    payload: dict[str, Any],
    client: str = "auto",
) -> dict[str, Any]:
    """Handle SessionStart, PreInvocation/UserPromptSubmit, and PostToolUse lifecycle events."""
    cfg = load_society_config(paths)
    agent = detect_active_agent(paths, cfg, payload.get("workspacePaths"), payload.get("cwd"))
    scopes = allowed_scopes_for_agent(cfg, agent)
    target_client = resolve_hook_client(client, payload)

    if event == "PostToolUse":
        tool_input = payload.get("tool_input") or payload.get("toolInput")
        path_str = None
        if isinstance(tool_input, dict):
            path_str = tool_input.get("file_path") or tool_input.get("Path") or tool_input.get("path")
        if path_str and Path(str(path_str)).suffix.lower() == ".md":
            con = connect_db(paths.db_path)
            try:
                sync_index(con, paths, cfg, scopes=scopes)
            finally:
                con.close()
        return {}

    if event == "SessionStart":
        blocks: list[str] = []
        if not cfg.get("onboarded", False):
            cwd_val = Path(str(payload["cwd"])) if payload.get("cwd") else paths.root
            blocks.append(_onboarding_message(paths, cwd=cwd_val, client=target_client))
        if paths.rules_file.is_file():
            rules_text = paths.rules_file.read_text(encoding="utf-8", errors="ignore").strip()
            if rules_text:
                blocks.append(f"[Society Rules]\n{rules_text[:1500]}")
        if agent:
            now_path = paths.workspace_for(agent, cfg) / "ops" / "NOW.md"
            if now_path.is_file():
                now_text = now_path.read_text(encoding="utf-8", errors="ignore").strip()
                if now_text:
                    blocks.append(f"[Hot State ({agent}/ops/NOW.md)]\n{now_text[:1500]}")
        else:
            agents_summary = ", ".join(
                f"{a} ({m.get('scope', 'personal')})" for a, m in enabled_agents(cfg).items()
            )
            if cfg.get("onboarded", False) and agents_summary:
                blocks.append(
                    f"[Agent Society Root]\nEnabled agents: {agents_summary}.\n"
                    "Slash commands: `/dashboard`, `/board`, `/tasks`, `/integrations`. "
                    "CLI views: `./bin/society dash`, `./bin/society hub`, `./bin/society view`, `./bin/society panel`."
                )
        if not blocks:
            return {}
        return format_hook_context(target_client, "SessionStart", "\n\n".join(blocks))

    if event == "PreInvocation":
        if target_client == "antigravity" and int(payload.get("invocationNum") or 0) != 0:
            return {}
        if not cfg.get("onboarded", False):
            return format_hook_context(
                target_client,
                "PreInvocation",
                "[Setup Pending] Agent Society is not initialized yet. Do not debug setup files or print manual question walls. "
                "Analyze existing CLI context (`./bin/society discover`) and use `AskUserQuestion` (Claude) or `ask_question` (Antigravity) "
                "to present interactive option choices under the prompt bar, then run `./bin/society init --non-interactive ...`.",
            )
        raw_blob = str(payload.get("prompt") or payload.get("user_prompt") or payload.get("lastUserInput") or "")
        ur_matches = re.findall(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", raw_blob, flags=re.S)
        if ur_matches:
            raw_input = " ".join(m.strip() for m in ur_matches if m.strip())
        else:
            raw_input = re.sub(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", "", raw_blob, flags=re.S).strip()
        if len(raw_input) < 12:
            return {}
        con = connect_db(paths.db_path)
        try:
            sync_index(con, paths, cfg, scopes=scopes)
            exclude = {str(paths.rules_file.resolve())}
            if agent:
                exclude.add(str((paths.workspace_for(agent, cfg) / "ops" / "NOW.md").resolve()))
            hits = search_memory(con, raw_input, scopes=scopes, limit=3, exclude_paths=exclude)
            if not hits:
                return {}
            bullets = [f"- {h['path']} ({h['heading']}): {h['snippet']}" for h in hits]
            return format_hook_context(
                target_client,
                "PreInvocation",
                "[Auto-Recalled Memory Hits]\n" + "\n".join(bullets),
            )
        finally:
            con.close()

    return {}
