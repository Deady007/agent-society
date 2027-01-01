"""Optional per-agent branch Git sync for isolated private context backups."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from core.memory_engine import enabled_agents
from core.paths import SocietyPaths, load_society_config
from core.secret_guard import find_secret_matches

IGNORE_DIRS = {".git", ".agents", ".claude", ".codex", "__pycache__", "node_modules", "raw", "processed"}
IGNORE_FILES = {".mcp.json", "mcp_config.json", "settings.local.json", "memory.db"}
IGNORE_SUFFIXES = {".db", ".sqlite", ".sqlite3", ".key", ".csv", ".xls", ".xlsx", ".mp4", ".mp3", ".wav"}


def _run_git(repo_dir: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        text=True,
        capture_output=True,
        check=check,
    )


def _mirror_tree(src_root: Path, dst_root: Path) -> list[str]:
    """Copy clean markdown/script files from workspace to repo working tree, aborting on raw secrets."""
    secret_hits: list[str] = []
    if dst_root.exists():
        for entry in dst_root.iterdir():
            if entry.name == ".git":
                continue
            if entry.is_dir():
                shutil.rmtree(entry)
            else:
                entry.unlink()

    for p in sorted(src_root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(src_root)
        if any(part in IGNORE_DIRS for part in rel.parts):
            continue
        if p.name in IGNORE_FILES or p.suffix.lower() in IGNORE_SUFFIXES:
            continue
        try:
            text = p.read_text(encoding="utf-8")
            if find_secret_matches(text):
                secret_hits.append(str(rel))
                continue
        except (OSError, UnicodeDecodeError):
            pass
        target = dst_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)
    return secret_hits


def sync_branches(paths: SocietyPaths, repo_dir: Path, push: bool = False) -> dict[str, Any]:
    """Mirror each enabled workspace onto its own branch in a separate private git backup repo."""
    if not (repo_dir / ".git").exists():
        raise FileNotFoundError(f"Private backup git repo not found at {repo_dir}")

    cfg = load_society_config(paths)
    results: list[dict[str, Any]] = []
    for agent in enabled_agents(cfg):
        ws = paths.workspace_for(agent, cfg)
        if not ws.is_dir():
            continue
        branch_check = _run_git(repo_dir, "rev-parse", "--verify", agent, check=False)
        if branch_check.returncode == 0:
            _run_git(repo_dir, "checkout", agent)
        else:
            _run_git(repo_dir, "checkout", "-b", agent)

        blocked = _mirror_tree(ws, repo_dir)
        if blocked:
            raise ValueError(f"Blocked unredacted secret patterns in {agent}: {', '.join(blocked)}")

        _run_git(repo_dir, "add", "-A")
        status = _run_git(repo_dir, "status", "--porcelain")
        committed = False
        if status.stdout.strip():
            _run_git(repo_dir, "commit", "-m", f"sync({agent}): update workspace snapshot")
            committed = True
        if push and committed:
            _run_git(repo_dir, "push", "-u", "origin", agent)
        results.append({"agent": agent, "committed": committed, "pushed": bool(push and committed)})

    return {"repo": str(repo_dir), "branches": results, "actor": os.environ.get("USER", "user")}
