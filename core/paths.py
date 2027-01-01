"""Path resolution and configuration loading for Agent Society instances."""

from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class SocietyPaths:
    """Resolved layout for one Agent Society runtime root (local or shared-server user root)."""

    root: Path
    package_root: Path = PACKAGE_ROOT

    @property
    def config_dir(self) -> Path:
        return self.root / "config"

    @property
    def society_config(self) -> Path:
        return self.config_dir / "society.json"

    @property
    def mcp_registry(self) -> Path:
        return self.config_dir / "mcp_registry.json"

    @property
    def example_society_config(self) -> Path:
        return self.package_root / "config" / "society.example.json"

    @property
    def example_mcp_registry(self) -> Path:
        return self.package_root / "config" / "mcp_registry.example.json"

    @property
    def workspaces_dir(self) -> Path:
        return self.root / "workspaces"

    @property
    def state_dir(self) -> Path:
        return self.root / "state"

    @property
    def db_path(self) -> Path:
        return self.state_dir / "memory.db"

    @property
    def memory_dir(self) -> Path:
        return self.state_dir / "memory"

    @property
    def rules_file(self) -> Path:
        return self.state_dir / "RULES.md"

    @property
    def antigravity_agents_dir(self) -> Path:
        return self.state_dir / "antigravity" / "agents"

    @property
    def prompts_dir(self) -> Path:
        return self.package_root / "prompts"

    @property
    def cli_entrypoint(self) -> Path:
        return self.package_root / "bin" / "society.py"

    def workspace_for(self, agent: str, cfg: dict[str, Any] | None = None) -> Path:
        """Return resolved primary workspace directory (external linked repo or workspaces/<agent>)."""
        active_cfg = cfg
        if active_cfg is None and self.society_config.is_file():
            try:
                active_cfg = json.loads(self.society_config.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                active_cfg = None
        if isinstance(active_cfg, dict):
            meta = (active_cfg.get("agents") or {}).get(agent)
            if isinstance(meta, dict) and meta.get("workspace_path"):
                return Path(str(meta["workspace_path"])).expanduser().resolve()
        return self.workspaces_dir / agent

    def referenced_repos_for(self, agent: str, cfg: dict[str, Any] | None = None) -> list[Path]:
        """Return validated external repository directories linked to this agent."""
        active_cfg = cfg
        if active_cfg is None and self.society_config.is_file():
            try:
                active_cfg = json.loads(self.society_config.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                active_cfg = None
        if not isinstance(active_cfg, dict):
            return []
        meta = (active_cfg.get("agents") or {}).get(agent)
        if not isinstance(meta, dict):
            return []
        repos: list[Path] = []
        seen: set[Path] = set()
        for raw in meta.get("referenced_repos") or []:
            p = Path(str(raw)).expanduser().resolve()
            if p.is_dir() and p not in seen:
                seen.add(p)
                repos.append(p)
        return repos


def resolve_paths(root_arg: str | Path | None = None) -> SocietyPaths:
    """Resolve runtime root from explicit argument, AGENT_SOCIETY_HOME env, or repo root."""
    if root_arg:
        root = Path(root_arg).expanduser().resolve()
    elif os.environ.get("AGENT_SOCIETY_HOME"):
        root = Path(os.environ["AGENT_SOCIETY_HOME"]).expanduser().resolve()
    else:
        root = PACKAGE_ROOT
    return SocietyPaths(root=root, package_root=PACKAGE_ROOT)


def load_society_config(paths: SocietyPaths) -> dict[str, Any]:
    """Load runtime config/society.json, falling back to config/society.example.json."""
    target = paths.society_config if paths.society_config.is_file() else paths.example_society_config
    data = json.loads(target.read_text(encoding="utf-8"))
    return copy.deepcopy(data)


def save_society_config(paths: SocietyPaths, cfg: dict[str, Any]) -> None:
    paths.config_dir.mkdir(parents=True, exist_ok=True)
    paths.society_config.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_mcp_registry(paths: SocietyPaths) -> dict[str, dict[str, Any]]:
    """Load work/personal MCP server definitions without touching work creds for personal scopes."""
    if not paths.mcp_registry.is_file():
        return {"work": {}, "personal": {}}
    data = json.loads(paths.mcp_registry.read_text(encoding="utf-8"))
    return {
        "work": dict(data.get("work") or {}),
        "personal": dict(data.get("personal") or {}),
    }
