"""End-to-end unit and integration tests for Agent Society."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from bin.society import main as society_main  # noqa: E402
from core.cli_adapters import sync_adapters  # noqa: E402
from core.handover import BEGIN_MARKER, END_MARKER, hydrate_society, parse_handover_bundle  # noqa: E402
from core.memory_engine import allowed_scopes_for_agent, connect_db, handle_hook, search_memory, sync_index  # noqa: E402
from core.paths import resolve_paths  # noqa: E402


class AgentSocietyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.paths = resolve_paths(self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_first_run_onboarding_hook_fires_before_init(self) -> None:
        out = handle_hook(self.paths, "SessionStart", {"cwd": str(self.root)})
        msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("[Onboarding Required", msg)
        self.assertIn("ONBOARDING_INTERVIEW.md", msg)

    def test_init_adapters_mcp_isolation_and_post_onboarding_hooks(self) -> None:
        self.paths.config_dir.mkdir(parents=True, exist_ok=True)
        self.paths.mcp_registry.write_text(
            json.dumps(
                {
                    "work": {
                        "corp-tracker": {
                            "type": "http",
                            "url": "https://tracker.example.com/mcp",
                            "headers": {"Authorization": "Bearer placeholder-work-token"},
                        }
                    },
                    "personal": {
                        "music-player": {
                            "type": "stdio",
                            "command": "music-mcp",
                            "args": ["--local"],
                        }
                    },
                }
            ),
            encoding="utf-8",
        )

        rc = society_main(
            [
                "--root",
                str(self.root),
                "init",
                "--non-interactive",
                "--server",
                "--name",
                "Alex",
                "--timezone",
                "UTC",
                "--work-summary",
                "ConfidentialWidgetRelease planning",
                "--work-tasks",
                "Verify Q1 widget spec",
                "--personal-goals",
                "GuitarPracticeDaily 20 mins",
                "--confidential",
                "AcmeCorp, WidgetClient",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertEqual(society_main(["--root", str(self.root), "doctor"]), 0)

        # Verify strict MCP split between work (atlas) and personal workspaces.
        atlas_mcp = json.loads((self.paths.workspace_for("atlas") / ".mcp.json").read_text(encoding="utf-8"))
        self.assertIn("corp-tracker", atlas_mcp["mcpServers"])
        self.assertIn("music-player", atlas_mcp["mcpServers"])

        for agent in ("scout", "penny", "nirvana", "studio", "bridge"):
            ws = self.paths.workspace_for(agent)
            mcp_cfg = json.loads((ws / ".mcp.json").read_text(encoding="utf-8"))
            self.assertNotIn("corp-tracker", mcp_cfg["mcpServers"])
            self.assertIn("music-player", mcp_cfg["mcpServers"])

            codex_cfg = tomllib.loads((ws / ".codex" / "config.toml").read_text(encoding="utf-8"))
            self.assertNotIn("corp-tracker", codex_cfg["mcp_servers"])
            self.assertIn("music-player", codex_cfg["mcp_servers"])

            gi_text = (ws / ".gitignore").read_text(encoding="utf-8")
            self.assertIn(".mcp.json", gi_text)
            self.assertIn(".codex/", gi_text)

        # Verify SessionStart switches from onboarding to Society Rules + NOW.md.
        scout_start = handle_hook(
            self.paths,
            "SessionStart",
            {"workspacePaths": [str(self.paths.workspace_for("scout"))]},
        )
        msg = scout_start["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertNotIn("[Onboarding Required", msg)
        self.assertIn("[Hot State (scout/ops/NOW.md)]", msg)

        # Verify FTS5 work-vs-personal isolation.
        cfg = json.loads(self.paths.society_config.read_text(encoding="utf-8"))
        con = connect_db(self.paths.db_path)
        try:
            personal_hits = search_memory(con, "ConfidentialWidgetRelease", scopes=allowed_scopes_for_agent(cfg, "scout"))
            self.assertEqual(personal_hits, [])

            work_hits = search_memory(con, "ConfidentialWidgetRelease", scopes=allowed_scopes_for_agent(cfg, "atlas"))
            self.assertTrue(work_hits)
        finally:
            con.close()

        # Verify PreInvocation in nirvana recalls personal goals cleanly.
        pre = handle_hook(
            self.paths,
            "PreInvocation",
            {
                "workspacePaths": [str(self.paths.workspace_for("nirvana"))],
                "invocationNum": 0,
                "lastUserInput": "<USER_REQUEST>\nHelp me plan GuitarPracticeDaily\n</USER_REQUEST>",
            },
        )
        pre_msg = pre["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("GuitarPracticeDaily", pre_msg)

    def test_handover_import_redacts_secrets_and_supports_markdown_fallback(self) -> None:
        raw_with_secret = (
            f"{BEGIN_MARKER}\n"
            "```json\n"
            + json.dumps(
                {
                    "user": {
                        "display_name": "Jordan",
                        "timezone": "America/New_York",
                        "communication_style": "Crisp bullets.",
                        "confidentiality_rules": ["Mask BlueSkyClient everywhere."],
                    },
                    "environment": {"mode": "server", "preferred_clis": ["claude", "codex"]},
                    "work": {
                        "summary": "PlatformMigrationQ2 with " + ("xoxb" + "-1234567890-fakeunittesttoken")
                    },
                    "personal": {"goals": ["Run half marathon"], "bridge": ["Sync Codex and Claude daily"]},
                }
            )
            + f"\n```\n{END_MARKER}\n"
        )

        # Must fail by default when an unredacted token is present.
        with self.assertRaises(ValueError):
            parse_handover_bundle(raw_with_secret, allow_redaction=False)

        handover_file = self.root / "handover.md"
        handover_file.write_text(raw_with_secret, encoding="utf-8")
        rc = society_main(
            [
                "--root",
                str(self.root),
                "import-handover",
                str(handover_file),
                "--allow-redaction",
            ]
        )
        self.assertEqual(rc, 0)

        work_mem = (self.paths.memory_dir / "work-projects.md").read_text(encoding="utf-8")
        self.assertIn("[REDACTED_SLACK_TOKEN]", work_mem)
        self.assertNotIn("xoxb" + "-1234567890", work_mem)
        self.assertEqual(society_main(["--root", str(self.root), "doctor"]), 0)

        # Also validate Markdown-only fallback format.
        md_fallback = """
## User Profile
- name: Taylor
- timezone: Europe/London
- style: Short plain updates.

## Confidentiality Guardrails
- Keep HiddenEmployer out of public repos.

## Work Projects
- Ship onboarding API

## Personal Goals
- Read two systems papers monthly
"""
        parsed_md, secret_hits = parse_handover_bundle(md_fallback)
        self.assertEqual(secret_hits, [])
        self.assertEqual(parsed_md["user"]["display_name"], "Taylor")
        self.assertEqual(parsed_md["user"]["timezone"], "Europe/London")

    def test_post_tool_use_and_sync_git_and_cli_env_root(self) -> None:
        hydrate_society(
            self.paths,
            {
                "user": {"display_name": "Morgan", "timezone": "UTC"},
                "work": {"summary": "OpsLaunch"},
                "personal": {"goals": ["Learn Rust"]},
            },
        )
        note_path = self.paths.workspace_for("nirvana") / "library" / "rust-notes.md"
        note_path.parent.mkdir(parents=True, exist_ok=True)
        note_path.write_text("# Rust Ownership\n\nBorrowCheckerNotes help avoid memory bugs.\n", encoding="utf-8")

        handle_hook(
            self.paths,
            "PostToolUse",
            {"cwd": str(self.paths.workspace_for("nirvana")), "toolInput": {"Path": str(note_path)}},
        )

        # CLI query via AGENT_SOCIETY_HOME env var.
        env = dict(os.environ)
        env["AGENT_SOCIETY_HOME"] = str(self.root)
        proc = subprocess.run(
            [sys.executable, str(PACKAGE_ROOT / "bin" / "society.py"), "query", "BorrowCheckerNotes", "--scope", "personal"],
            env=env,
            text=True,
            capture_output=True,
            check=True,
        )
        qres = json.loads(proc.stdout)
        self.assertEqual(qres["count"], 1)

        # Verify sync-git mirrors clean per-agent branches without secrets.
        backup_repo = self.root / "backup-git"
        backup_repo.mkdir()
        subprocess.run(["git", "-C", str(backup_repo), "init"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(backup_repo), "config", "user.name", "Test"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(backup_repo), "config", "user.email", "test@example.com"], check=True, capture_output=True)
        rc = society_main(["--root", str(self.root), "sync-git", "--repo", str(backup_repo)])
        self.assertEqual(rc, 0)

        branches = subprocess.run(
            ["git", "-C", str(backup_repo), "branch", "--format=%(refname:short)"],
            text=True,
            capture_output=True,
            check=True,
        ).stdout.splitlines()
        for agent in ("atlas", "scout", "penny", "nirvana", "studio", "bridge"):
            self.assertIn(agent, branches)

        hp = subprocess.run(
            [str(PACKAGE_ROOT / "bin" / "society"), "handover-prompt"],
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertIn(BEGIN_MARKER, hp.stdout)

        onb = subprocess.run(
            [str(PACKAGE_ROOT / "bin" / "society"), "onboard", "--show-prompt"],
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertIn("First-Run Onboarding Interview", onb.stdout)


if __name__ == "__main__":
    unittest.main()
