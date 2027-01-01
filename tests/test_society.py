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
from unittest.mock import patch

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from bin.society import main as society_main  # noqa: E402
from core.cli_adapters import configure_claude_agent_view, install_antigravity_bindings  # noqa: E402
from core.discovery import discover_cli_context  # noqa: E402
from core.handover import (  # noqa: E402
    BEGIN_MARKER,
    END_MARKER,
    hydrate_society,
    interactive_interview,
    parse_handover_bundle,
)
from core.hub import _run_quick_action, build_hub_state  # noqa: E402
from core.memory_engine import allowed_scopes_for_agent, connect_db, handle_hook, search_memory  # noqa: E402
from core.panel import detect_runtime_cli, launch_claude_agent_view, render_panel_snapshot  # noqa: E402
from core.paths import load_society_config, resolve_paths  # noqa: E402
from core.room import (  # noqa: E402
    collect_setup_notes,
    collect_squad_state,
    create_room_note,
    delete_room_note,
    filter_room_board,
    load_room_board,
    update_room_note,
)

_CLI_ENV_PREFIXES = ("ANTIGRAVITY_", "AGY_", "GEMINI_CLI", "CLAUDECODE", "CLAUDE_CODE_", "CODEX_")


def _stripped_cli_env(base_env: dict[str, str]) -> dict[str, str]:
    return {
        k: v
        for k, v in base_env.items()
        if not any(k == p or k.startswith(p) for p in _CLI_ENV_PREFIXES)
    }


class AgentSocietyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "society_root"
        self.empty_home = Path(self.tmp.name) / "empty_home"
        self.root.mkdir(parents=True, exist_ok=True)
        self.empty_home.mkdir(parents=True, exist_ok=True)
        self.paths = resolve_paths(self.root)
        self._env_patch = patch.dict(os.environ, _stripped_cli_env(dict(os.environ)), clear=True)
        self._env_patch.start()
        self.addCleanup(self._env_patch.stop)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run_cli(self, *args: str, stdin_text: str = "", extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        env = _stripped_cli_env(dict(os.environ))
        env["AGENT_SOCIETY_HOME"] = str(self.root)
        env["HOME"] = str(self.empty_home)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [sys.executable, str(PACKAGE_ROOT / "bin" / "society.py"), *args],
            input=stdin_text,
            env=env,
            text=True,
            capture_output=True,
        )

    def test_first_run_onboarding_hooks_for_claude_and_antigravity(self) -> None:
        agy_out = handle_hook(self.paths, "SessionStart", {"cwd": str(self.root)}, client="antigravity")
        agy_msg = agy_out["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("[Onboarding Required", agy_msg)
        self.assertIn("ONBOARDING_INTERVIEW.md", agy_msg)

        claude_out = handle_hook(
            self.paths,
            "SessionStart",
            {"cwd": str(self.root), "hook_event_name": "SessionStart"},
            client="auto",
        )
        hook_out = claude_out["hookSpecificOutput"]
        self.assertEqual(hook_out["hookEventName"], "SessionStart")
        self.assertIn("[Onboarding Required", hook_out["additionalContext"])
        self.assertIn("[Existing CLI Memory Discovery]", hook_out["additionalContext"])
        self.assertIn("AskUserQuestion", hook_out["additionalContext"])

        pending_prompt = handle_hook(
            self.paths,
            "PreInvocation",
            {"cwd": str(self.root), "hook_event_name": "UserPromptSubmit", "prompt": "setup agent society now"},
            client="claude",
        )
        self.assertEqual(pending_prompt["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("[Setup Pending]", pending_prompt["hookSpecificOutput"]["additionalContext"])

    def test_malformed_claude_settings_aborts_without_erasing_user_file(self) -> None:
        fake_home = self.root / "fake_home"
        user_settings = fake_home / ".claude" / "settings.json"
        user_settings.parent.mkdir(parents=True)
        bad_json = '{\n  "model": "sonnet",\n  "permissions": {"allow": ["Read"]},\n}\n'
        user_settings.write_text(bad_json, encoding="utf-8")

        with self.assertRaises(ValueError) as ctx:
            configure_claude_agent_view(user_home=fake_home, enabled=True)
        self.assertIn("invalid JSON", str(ctx.exception))
        # Original file content must be 100% intact.
        self.assertEqual(user_settings.read_text(encoding="utf-8"), bad_json)

        # CLI must also abort without overwriting workspaces or settings when enable-agent-view fails.
        res = self._run_cli(
            "setup",
            "--quick",
            "--enable-agent-view",
            extra_env={"HOME": str(fake_home)},
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn("Traceback", res.stderr)
        self.assertEqual(user_settings.read_text(encoding="utf-8"), bad_json)

    def test_rerun_setup_and_init_protect_existing_now_files_unless_force(self) -> None:
        res1 = self._run_cli(
            "setup",
            "--quick",
            "--name",
            "Alex",
            "--work-summary",
            "Ship API v1",
            "--personal-goals",
            "PO role in Austin, remote ok; Save 30% monthly",
            "--confidential",
            "Acme",
        )
        self.assertEqual(res1.returncode, 0, res1.stderr)

        atlas_now = self.paths.workspace_for("atlas") / "ops" / "NOW.md"
        atlas_now.write_text("# Custom Tasks\n- Keep my edited work item\n", encoding="utf-8")

        # Rerun setup --quick without --force -> must abort cleanly and keep edits.
        res_dup_setup = self._run_cli("setup", "--quick", "--name", "OtherName")
        self.assertNotEqual(res_dup_setup.returncode, 0)
        self.assertNotIn("Traceback", res_dup_setup.stderr)
        self.assertIn("--force", res_dup_setup.stderr)
        self.assertIn("Keep my edited work item", atlas_now.read_text(encoding="utf-8"))

        # Rerun init --non-interactive without --force -> must also abort cleanly.
        res_dup_init = self._run_cli("init", "--non-interactive", "--name", "OtherName")
        self.assertNotEqual(res_dup_init.returncode, 0)
        self.assertNotIn("Traceback", res_dup_init.stderr)
        self.assertIn("Keep my edited work item", atlas_now.read_text(encoding="utf-8"))

        # Hydrate directly without force raises FileExistsError cleanly.
        with self.assertRaises(FileExistsError):
            hydrate_society(self.paths, {"user": {"display_name": "OtherName"}})

        # Rerunning WITH --force explicitly updates files cleanly.
        res_force = self._run_cli("setup", "--quick", "--force", "--name", "UpdatedAlex")
        self.assertEqual(res_force.returncode, 0, res_force.stderr)
        cfg = json.loads(self.paths.society_config.read_text(encoding="utf-8"))
        self.assertEqual(cfg["user"]["display_name"], "UpdatedAlex")

    def test_personal_goal_routing_comma_preservation_and_confidential_rules(self) -> None:
        res = self._run_cli(
            "setup",
            "--quick",
            "--name",
            "Alex",
            "--personal-goals",
            "PO role in Austin, remote ok; Save 30% monthly",
            "--confidential",
            "Acme",
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        # Commas preserved cleanly; goals routed to matching personal agent NOW.md files.
        scout_now = (self.paths.workspace_for("scout") / "ops" / "NOW.md").read_text(encoding="utf-8")
        self.assertIn("- PO role in Austin, remote ok", scout_now)
        self.assertNotIn("Ready for initial tasks", scout_now)

        penny_now = (self.paths.workspace_for("penny") / "ops" / "NOW.md").read_text(encoding="utf-8")
        self.assertIn("- Save 30% monthly", penny_now)

        # Bare confidential name expanded cleanly AND default baseline rule kept.
        rules_text = self.paths.rules_file.read_text(encoding="utf-8")
        self.assertIn("Never mention 'Acme' in public repos, resumes, or external outputs.", rules_text)
        self.assertIn("Never expose private employer, team, or client names", rules_text)

    def test_cli_memory_discovery_and_skills_across_claude_antigravity_codex(self) -> None:
        fake_home = self.root / "fake_cli_home"
        (fake_home / ".claude" / "projects" / "app" / "memory").mkdir(parents=True)
        (fake_home / ".claude" / "agents").mkdir(parents=True)
        (fake_home / ".gemini" / "config" / "plugins" / "personal-memory" / "rules").mkdir(parents=True)
        (fake_home / ".codex").mkdir(parents=True)

        (fake_home / ".claude" / "settings.json").write_text('{"model": "sonnet"}\n', encoding="utf-8")
        (fake_home / ".claude" / "CLAUDE.md").write_text(
            "- Name: Jordan\n- Style: Short plain bullets, outcome-first.\n",
            encoding="utf-8",
        )
        fake_tok = "sk-" + "ant-api03-secretunitvalue1234567890"
        (fake_home / ".claude" / "projects" / "app" / "memory" / "MEMORY.md").write_text(
            "# User Rules\n"
            "- Name: some-memory-file.md\n"
            "- Name: Your Name\n"
            "| Local Folder | Project | Stage |\n"
            "| :--- | :--- | :--- |\n"
            "## Role\n"
            "- Role: Product Owner / Business Analyst\n"
            f"# Active Right Now\n- Build API release pipeline with {fake_tok}\n\n# Personal Goals\n- Target Platform PM role\n",
            encoding="utf-8",
        )
        (fake_home / ".claude" / "agents" / "reviewer.md").write_text("---\nname: reviewer\n---\n", encoding="utf-8")
        # Secret file MUST be skipped cleanly.
        (fake_home / ".claude" / "secrets.json").write_text('{"token": "should-never-appear"}\n', encoding="utf-8")

        (fake_home / ".gemini" / "config" / "plugins" / "personal-memory" / "rules" / "AGENTS.md").write_text(
            "# Confidentiality\n- Never mention AcmeClient in public repos.\n",
            encoding="utf-8",
        )
        (fake_home / ".codex" / "config.toml").write_text(
            'model = "gpt-5"\n[mcp_servers.private.env]\nAPI_KEY = "do-not-read"\n',
            encoding="utf-8",
        )
        (fake_home / ".codex" / "AGENTS.md").write_text("- Goal: Save 20% monthly budget\n", encoding="utf-8")
        # Also simulate an existing sibling workspace (e.g. ~/atlas) synced from another desktop.
        (fake_home / "atlas" / "ops").mkdir(parents=True)
        (fake_home / "atlas" / "ops" / "NOW.md").write_text(
            "# Active Work\n- Prepare weekly stakeholder deck\n",
            encoding="utf-8",
        )

        report = discover_cli_context(user_home=fake_home, cwd=self.root)
        self.assertEqual(report["detected_clis"], ["claude", "antigravity", "codex", "workspace"])
        self.assertEqual(report["suggested"]["work_summary"], "Product Owner / Business Analyst")
        self.assertFalse(any("Local Folder" in t or "---" in t for t in report["suggested"]["work_tasks"]))
        self.assertTrue(any("Prepare weekly stakeholder deck" in t for t in report["suggested"]["work_tasks"]))
        self.assertIn("reviewer", report["existing_agents"])
        self.assertEqual(report["suggested"]["display_name"], "Jordan")
        self.assertTrue(any("Build API release pipeline" in t for t in report["suggested"]["work_tasks"]))
        self.assertIn("[REDACTED_LLM_KEY]", " ".join(report["suggested"]["work_tasks"]))
        self.assertTrue(any("Platform PM" in g for g in report["suggested"]["personal_goals"]))
        self.assertTrue(any("AcmeClient" in c for c in report["suggested"]["confidentiality_rules"]))
        self.assertNotIn("do-not-read", json.dumps(report))
        self.assertNotIn("should-never-appear", json.dumps(report))

        # CLI `discover --json --home <fake_home>`
        disc_res = self._run_cli("discover", "--json", "--home", str(fake_home))
        self.assertEqual(disc_res.returncode, 0, disc_res.stderr)
        cli_json = json.loads(disc_res.stdout)
        self.assertEqual(cli_json["suggested"]["display_name"], "Jordan")

        # Skill entrypoints for `/interview` and `/setup`
        for p in (
            PACKAGE_ROOT / ".claude" / "skills" / "interview" / "SKILL.md",
            PACKAGE_ROOT / ".claude" / "skills" / "setup" / "SKILL.md",
            PACKAGE_ROOT / ".agents" / "skills" / "interview" / "SKILL.md",
            PACKAGE_ROOT / ".agents" / "skills" / "setup" / "SKILL.md",
        ):
            self.assertTrue(p.is_file(), f"Missing skill {p}")

        # Interactive option pickers honor discovered defaults and option numbers
        with patch("builtins.input", side_effect=["", "2", "1", "1", "1", "2"]):
            chosen, enable_av = interactive_interview(discovered=report)
        self.assertEqual(chosen["user"]["display_name"], "Jordan")
        self.assertEqual(chosen["user"]["communication_style"], "Concise spoken paragraphs, direct and plain.")
        self.assertTrue(enable_av)

    def test_interactive_defaults_agent_view_to_no_and_tracebacks_suppressed(self) -> None:
        with patch("builtins.input", side_effect=["", "", "", "", "", ""]):
            data, enable_av = interactive_interview(discovered={
                "scanned_files_count": 0,
                "detected_clis": [],
                "existing_agents": [],
                "suggested": {"display_name": "Alex", "timezone": "UTC"},
                "gaps": [],
            })
        self.assertFalse(enable_av)
        self.assertEqual(data["user"]["communication_style"], "Short plain bullets, outcome-first.")

        # Common mistake 1: `run` before setup -> clean error, no traceback.
        bad_run = self._run_cli("run", "--agent", "scout")
        self.assertNotEqual(bad_run.returncode, 0)
        self.assertIn("Error:", bad_run.stderr)
        self.assertNotIn("Traceback", bad_run.stderr)

        # Common mistake 2: `view` before setup -> clean error, no traceback.
        bad_view = self._run_cli("view", "--dry-run")
        self.assertNotEqual(bad_view.returncode, 0)
        self.assertIn("not set up yet", bad_view.stderr)
        self.assertNotIn("Traceback", bad_view.stderr)

        # Common mistake 3: `setup` without a terminal (closed stdin) -> clean error, no traceback.
        closed_setup = self._run_cli("setup", stdin_text="")
        self.assertNotEqual(closed_setup.returncode, 0)
        self.assertIn("Error:", closed_setup.stderr)
        self.assertNotIn("Traceback", closed_setup.stderr)

        # Common mistake 4: `panel` without a TTY -> clean error, no traceback.
        bad_panel = self._run_cli("panel", stdin_text="")
        self.assertNotEqual(bad_panel.returncode, 0)
        self.assertIn("terminal TTY", bad_panel.stderr)
        self.assertNotIn("Traceback", bad_panel.stderr)

    def test_view_deduplicates_launches_with_standin_claude(self) -> None:
        hydrate_society(
            self.paths,
            {"user": {"display_name": "Alex"}, "work": {"summary": "Plan"}, "personal": {"goals": []}},
            user_home=self.empty_home,
        )

        # Stand-in `claude` binary that logs every call to a log file.
        fake_bin = self.root / "fake_bin"
        fake_bin.mkdir()
        call_log = self.root / "claude_calls.log"
        fake_claude = fake_bin / "claude"
        fake_claude.write_text(
            f"#!/usr/bin/env bash\n"
            f"if [[ \"$1\" == \"agents\" ]]; then\n"
            f"  echo '[{{\"id\":\"dead1\",\"name\":\"atlas\",\"state\":\"stopped\"}}]'\n"
            f"  exit 0\n"
            f"fi\n"
            f"echo \"$PWD :: $*\" >> {call_log}\n",
            encoding="utf-8",
        )
        fake_claude.chmod(0o755)
        custom_path = f"{fake_bin}:{os.environ.get('PATH', '')}"

        # First `view --boot-only` spawns 6 agents once.
        first = self._run_cli("view", "--boot-only", extra_env={"PATH": custom_path})
        self.assertEqual(first.returncode, 0, first.stderr)
        lines1 = call_log.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines1), 6)

        # Second `view --boot-only` skips all 6 already-booted agents -> still 6 total calls!
        second = self._run_cli("view", "--boot-only", extra_env={"PATH": custom_path})
        self.assertEqual(second.returncode, 0, second.stderr)
        payload2 = json.loads(second.stdout)
        self.assertEqual(payload2["boot_commands"], [])
        self.assertEqual(len(payload2["skipped_already_booted"]), 6)
        lines2 = call_log.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines2), 6)

        # Explicit `--respawn` forces launching again cleanly.
        third = self._run_cli("view", "--boot-only", "--respawn", extra_env={"PATH": custom_path})
        self.assertEqual(third.returncode, 0, third.stderr)
        lines3 = call_log.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines3), 12)

    def test_repo_root_claude_and_agent_view_configs(self) -> None:
        root_settings = json.loads((PACKAGE_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(root_settings["worktree"]["bgIsolation"], "none")
        self.assertIn("--client claude", root_settings["hooks"]["SessionStart"][0]["hooks"][0]["command"])
        for agent in ("atlas", "scout", "penny", "nirvana", "studio", "bridge"):
            subagent_md = PACKAGE_ROOT / ".claude" / "agents" / f"{agent}.md"
            self.assertTrue(subagent_md.is_file(), f"Missing root subagent {subagent_md}")

        fake_home = self.root / "fake_home"
        user_settings = fake_home / ".claude" / "settings.json"
        user_settings.parent.mkdir(parents=True)
        user_settings.write_text('{"model": "sonnet"}\n', encoding="utf-8")

        configure_claude_agent_view(user_home=fake_home, enabled=True)
        merged = json.loads(user_settings.read_text(encoding="utf-8"))
        self.assertEqual(merged["model"], "sonnet")
        self.assertTrue(merged["defaultToAgentsView"])

    def test_init_adapters_mcp_isolation_and_claude_hooks(self) -> None:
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

        res_init = self._run_cli(
            "setup",
            "--quick",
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
            "Study GuitarPracticeDaily 20 mins",
            "--confidential",
            "AcmeCorp; WidgetClient",
        )
        self.assertEqual(res_init.returncode, 0, res_init.stderr)
        self.assertEqual(self._run_cli("doctor").returncode, 0)

        self.assertTrue((self.paths.root / ".claude" / "settings.json").is_file())
        self.assertTrue((self.paths.root / ".claude" / "agents" / "scout.md").is_file())
        self.assertTrue((self.paths.root / ".claude" / "skills" / "interview" / "SKILL.md").is_file())
        self.assertTrue((self.paths.root / ".agents" / "skills" / "interview" / "SKILL.md").is_file())

        atlas_mcp = json.loads((self.paths.workspace_for("atlas") / ".mcp.json").read_text(encoding="utf-8"))
        self.assertIn("corp-tracker", atlas_mcp["mcpServers"])
        self.assertIn("music-player", atlas_mcp["mcpServers"])

        for agent in ("scout", "penny", "nirvana", "studio", "bridge"):
            ws = self.paths.workspace_for(agent)
            claude_cfg = json.loads((ws / ".claude" / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(claude_cfg["worktree"]["bgIsolation"], "none")

            mcp_cfg = json.loads((ws / ".mcp.json").read_text(encoding="utf-8"))
            self.assertNotIn("corp-tracker", mcp_cfg["mcpServers"])
            self.assertIn("music-player", mcp_cfg["mcpServers"])

            codex_cfg = tomllib.loads((ws / ".codex" / "config.toml").read_text(encoding="utf-8"))
            self.assertNotIn("corp-tracker", codex_cfg["mcp_servers"])
            self.assertIn("music-player", codex_cfg["mcp_servers"])

            gi_text = (ws / ".gitignore").read_text(encoding="utf-8")
            self.assertIn(".mcp.json", gi_text)
            self.assertIn(".codex/", gi_text)

        scout_claude_start = handle_hook(
            self.paths,
            "SessionStart",
            {"cwd": str(self.paths.workspace_for("scout"))},
            client="claude",
        )
        self.assertEqual(scout_claude_start["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("[Hot State (scout/ops/NOW.md)]", scout_claude_start["hookSpecificOutput"]["additionalContext"])

        claude_prompt = handle_hook(
            self.paths,
            "PreInvocation",
            {
                "cwd": str(self.paths.workspace_for("nirvana")),
                "hook_event_name": "UserPromptSubmit",
                "prompt": "Help me schedule GuitarPracticeDaily",
            },
            client="claude",
        )
        self.assertEqual(claude_prompt["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("GuitarPracticeDaily", claude_prompt["hookSpecificOutput"]["additionalContext"])

        cfg = json.loads(self.paths.society_config.read_text(encoding="utf-8"))
        con = connect_db(self.paths.db_path)
        try:
            self.assertEqual(search_memory(con, "ConfidentialWidgetRelease", scopes=allowed_scopes_for_agent(cfg, "scout")), [])
            self.assertTrue(search_memory(con, "ConfidentialWidgetRelease", scopes=allowed_scopes_for_agent(cfg, "atlas")))
        finally:
            con.close()

        snap = render_panel_snapshot(self.paths)
        self.assertIn("atlas", snap)
        self.assertIn("bridge", snap)
        plan = launch_claude_agent_view(
            self.paths, agents=["atlas", "scout"], boot_only=True, cli="claude", dry_run=True
        )
        self.assertEqual(plan["selected_agents"], ["atlas", "scout"])
        self.assertTrue(plan["boot_only"])
        self.assertIsNone(plan["view_command"])
        self.assertEqual(plan["boot_commands"][0]["cmd"][:4], ["claude", "--bg", "--name", "atlas"])

    def test_builtin_and_inherited_skills_split_view_and_workspace_trust_error(self) -> None:
        fake_home = self.root.parent / "skills_home"
        work_skill = fake_home / "atlas" / ".agents" / "skills" / "custom-po-spec"
        work_skill.mkdir(parents=True)
        (work_skill / "SKILL.md").write_text("---\nname: custom-po-spec\ndescription: PO helper\n---\nWork spec helper\n", encoding="utf-8")

        g_work_skill = fake_home / ".claude" / "skills" / "tracker-helper"
        g_work_skill.mkdir(parents=True)
        (g_work_skill / "SKILL.md").write_text("---\nname: tracker-helper\ndescription: Work tracker flow\n---\nReads work_memory\n", encoding="utf-8")

        for leaked_name in ("sprint-story-writer", "master-po", "gxp-doc-reviewer", "gamp-advisor", "part11-advisor"):
            s_dir = fake_home / ".gemini" / "config" / "skills" / leaked_name
            s_dir.mkdir(parents=True)
            (s_dir / "SKILL.md").write_text(f"---\nname: {leaked_name}\ndescription: Helper\n---\nWorkflow helper\n", encoding="utf-8")

        # Also simulate an old stale inherited skill already sitting inside scout/.claude/skills from an earlier run
        stale_dir = self.paths.workspace_for("scout") / ".claude" / "skills"
        stale_dir.mkdir(parents=True, exist_ok=True)
        (stale_dir / "master-po").mkdir(parents=True, exist_ok=True)
        (stale_dir / "master-po" / "SKILL.md").write_text("---\nname: master-po\n---\nold\n", encoding="utf-8")
        (stale_dir / ".inherited-skills.json").write_text('["master-po"]\n', encoding="utf-8")

        g_shared_skill = fake_home / ".gemini" / "config" / "skills" / "quick-notes"
        g_shared_skill.mkdir(parents=True)
        secret_sample = "xoxb" + "-9999999999-shouldberemoved"
        (g_shared_skill / "SKILL.md").write_text(f"---\nname: quick-notes\ndescription: Notes\n---\nNote {secret_sample}\n", encoding="utf-8")

        hydrate_society(
            self.paths,
            {"user": {"display_name": "Alex"}, "work": {"summary": "PM"}, "personal": {"goals": []}},
            user_home=fake_home,
        )

        self.assertTrue((self.paths.workspace_for("atlas") / ".claude" / "skills" / "daily-plan" / "SKILL.md").is_file())
        self.assertTrue((self.paths.workspace_for("atlas") / ".agents" / "skills" / "daily-plan" / "SKILL.md").is_file())
        self.assertTrue((self.paths.workspace_for("scout") / ".claude" / "skills" / "career-prep" / "SKILL.md").is_file())

        self.assertTrue((self.paths.workspace_for("atlas") / ".claude" / "skills" / "custom-po-spec" / "SKILL.md").is_file())
        self.assertTrue((self.paths.workspace_for("atlas") / ".claude" / "skills" / "tracker-helper" / "SKILL.md").is_file())
        self.assertTrue((self.paths.workspace_for("atlas") / ".claude" / "skills" / "sprint-story-writer" / "SKILL.md").is_file())
        for pers in ("scout", "penny", "nirvana", "studio", "bridge"):
            self.assertFalse((self.paths.workspace_for(pers) / ".claude" / "skills" / "custom-po-spec").exists())
            self.assertFalse((self.paths.workspace_for(pers) / ".claude" / "skills" / "tracker-helper").exists())
            for wk in ("sprint-story-writer", "master-po", "gxp-doc-reviewer", "gamp-advisor", "part11-advisor"):
                self.assertFalse((self.paths.workspace_for(pers) / ".claude" / "skills" / wk).exists(), f"{wk} leaked into {pers}")
            qn = self.paths.workspace_for(pers) / ".claude" / "skills" / "quick-notes" / "SKILL.md"
            self.assertTrue(qn.is_file())
            self.assertIn("[REDACTED_SLACK_TOKEN]", qn.read_text(encoding="utf-8"))

        hub_state = build_hub_state(self.paths)
        self.assertEqual(len(hub_state["agents"]), 6)
        self.assertIn("custom-po-spec", hub_state["agents"][0]["skills"])

        doc_res = self._run_cli("doctor", extra_env={"HOME": str(fake_home)})
        self.assertEqual(doc_res.returncode, 0, doc_res.stderr)
        doc_json = json.loads(doc_res.stdout)
        self.assertIn("custom-po-spec", doc_json["skills_per_agent"]["atlas"])
        self.assertNotIn("custom-po-spec", doc_json["skills_per_agent"]["scout"])

        split_plan = launch_claude_agent_view(
            self.paths, agents=["atlas", "scout"], split=True, focus="scout", cli="claude", dry_run=True
        )
        self.assertTrue(split_plan["split"])
        self.assertEqual(split_plan["focus_agent"], "scout")
        self.assertEqual(split_plan["view_command"][0][0], "tmux")
        self.assertEqual(split_plan["view_command"][1], ["tmux", "set-option", "-t", split_plan["view_command"][0][4], "mouse", "on"])
        self.assertIn("-l", split_plan["view_command"][2])
        self.assertIn("62%", split_plan["view_command"][2])
        self.assertNotIn("-p", split_plan["view_command"][2])
        self.assertIn("workspaces/scout", split_plan["view_command"][2][-1])

        fake_bin = self.root.parent / "trust_bin"
        fake_bin.mkdir()
        trust_claude = fake_bin / "claude"
        trust_claude.write_text("#!/usr/bin/env bash\necho 'Workspace not trusted.' >&2\nexit 1\n", encoding="utf-8")
        trust_claude.chmod(0o755)
        trust_res = self._run_cli(
            "view",
            "--boot-only",
            extra_env={"PATH": f"{fake_bin}:{os.environ.get('PATH', '')}"},
        )
        self.assertEqual(trust_res.returncode, 0)
        trust_json = json.loads(trust_res.stdout[trust_res.stdout.find("{"):])
        self.assertTrue(trust_json["needs_trust"])
        self.assertIn("accept the workspace trust prompt", trust_json["trust_hint"])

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

        with self.assertRaises(ValueError):
            parse_handover_bundle(raw_with_secret, allow_redaction=False)

        handover_file = self.root / "handover.md"
        handover_file.write_text(raw_with_secret, encoding="utf-8")
        imp_res = self._run_cli("import-handover", str(handover_file), "--allow-redaction")
        self.assertEqual(imp_res.returncode, 0, imp_res.stderr)

        work_mem = (self.paths.memory_dir / "work-projects.md").read_text(encoding="utf-8")
        self.assertIn("[REDACTED_SLACK_TOKEN]", work_mem)
        self.assertNotIn("xoxb" + "-1234567890", work_mem)
        self.assertEqual(self._run_cli("doctor").returncode, 0)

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

    def test_post_tool_use_claude_payload_and_sync_git_and_cli_env_root(self) -> None:
        hydrate_society(
            self.paths,
            {
                "user": {"display_name": "Morgan", "timezone": "UTC"},
                "work": {"summary": "OpsLaunch"},
                "personal": {"goals": ["Learn Rust"]},
            },
            user_home=self.empty_home,
        )
        note_path = self.paths.workspace_for("nirvana") / "library" / "rust-notes.md"
        note_path.parent.mkdir(parents=True, exist_ok=True)
        note_path.write_text("# Rust Ownership\n\nBorrowCheckerNotes help avoid memory bugs.\n", encoding="utf-8")

        handle_hook(
            self.paths,
            "PostToolUse",
            {"cwd": str(self.paths.workspace_for("nirvana")), "tool_input": {"file_path": str(note_path)}},
            client="claude",
        )

        qres_proc = self._run_cli("query", "BorrowCheckerNotes", "--scope", "personal")
        self.assertEqual(qres_proc.returncode, 0, qres_proc.stderr)
        qres = json.loads(qres_proc.stdout)
        self.assertEqual(qres["count"], 1)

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

    def test_cross_cli_detection_agy_bindings_and_referenced_repo_isolation(self) -> None:
        # 1. Runtime CLI precedence: explicit > CLAUDECODE > CODEX_* > ANTIGRAVITY_* > cfg > PATH
        with patch.dict(os.environ, {"ANTIGRAVITY_AGENT": "1"}, clear=False):
            self.assertEqual(detect_runtime_cli(None, "auto"), "agy")
            with patch.dict(os.environ, {"CLAUDECODE": "1"}, clear=False):
                self.assertEqual(detect_runtime_cli(None, "auto"), "claude")
                self.assertEqual(detect_runtime_cli(None, "agy"), "agy")
        self.assertEqual(detect_runtime_cli({"environment": {"primary_cli": "agy"}}, "auto"), "agy")

        # 2. Existing sibling workspace + Antigravity protection + referenced repo isolation
        fake_home = self.root.parent / "agy_home"
        existing_atlas = fake_home / "atlas"
        (existing_atlas / "ops").mkdir(parents=True)
        custom_now = "# Active Right Now\n- Keep custom linked atlas priority task\n"
        (existing_atlas / "ops" / "NOW.md").write_text(custom_now, encoding="utf-8")
        custom_story_skill = existing_atlas / ".agents" / "skills" / "story-writing"
        custom_story_skill.mkdir(parents=True)
        custom_skill_text = "---\nname: story-writing\ndescription: Custom linked PO method\n---\n# Custom Team Method\nKeep my customized skill intact.\n"
        (custom_story_skill / "SKILL.md").write_text(custom_skill_text, encoding="utf-8")

        # Verify explicit --cli claude does NOT install ~/.gemini/config even when ~/.gemini exists
        claude_no_agy_root = self.root.parent / "claude_no_agy_root"
        claude_no_agy_home = self.root.parent / "claude_no_agy_home"
        (claude_no_agy_home / ".gemini").mkdir(parents=True)
        res_explicit_claude = hydrate_society(
            resolve_paths(claude_no_agy_root),
            {"user": {"display_name": "Sam"}, "work": {"summary": "PO"}},
            primary_cli="claude",
            user_home=claude_no_agy_home,
        )
        self.assertEqual(res_explicit_claude["onboarded"], True)
        self.assertFalse((claude_no_agy_home / ".gemini" / "config" / "agents").exists())

        # Simulate unmanaged ~/.gemini/config files that must NOT be overwritten when force=False
        unmanaged_agent = fake_home / ".gemini" / "config" / "agents" / "atlas" / "agent.md"
        unmanaged_agent.parent.mkdir(parents=True)
        unmanaged_agent.write_text("# My Hand-Written Agent\n", encoding="utf-8")
        personal_mem = fake_home / ".gemini" / "config" / "plugins" / "personal-memory"
        personal_mem.mkdir(parents=True)
        (personal_mem / "plugin.json").write_text('{"name":"personal-memory"}\n', encoding="utf-8")

        # Initialize with --cli agy and --link-existing
        res_init = self._run_cli(
            "init",
            "--non-interactive",
            "--cli",
            "agy",
            "--link-existing",
            "--name",
            "Sam",
            "--work-summary",
            "Lead PO",
            extra_env={"HOME": str(fake_home)},
        )
        self.assertEqual(res_init.returncode, 0, res_init.stderr)

        # Custom NOW.md & custom local skills preserved; adapters written; unmanaged agy agent & personal-memory untouched
        self.assertEqual((existing_atlas / "ops" / "NOW.md").read_text(encoding="utf-8"), custom_now)
        self.assertEqual((custom_story_skill / "SKILL.md").read_text(encoding="utf-8"), custom_skill_text)
        self.assertEqual(
            (existing_atlas / ".claude" / "skills" / "story-writing" / "SKILL.md").read_text(encoding="utf-8"),
            custom_skill_text,
        )
        self.assertTrue((existing_atlas / "CLAUDE.md").is_file())
        self.assertTrue((existing_atlas / "AGENTS.md").is_file())
        self.assertEqual(unmanaged_agent.read_text(encoding="utf-8"), "# My Hand-Written Agent\n")
        self.assertFalse((fake_home / ".gemini" / "config" / "plugins" / "agent-society").exists())
        self.assertTrue((fake_home / ".gemini" / "config" / "agents" / "scout" / "agent.md").is_file())

        # Force overwrite updates even unmanaged agy agent definition when explicitly requested
        cfg = load_society_config(self.paths)
        res_agy_force = install_antigravity_bindings(self.paths, cfg, user_home=fake_home, force=True)
        self.assertIn("atlas", res_agy_force["installed_agents"])
        self.assertIn("# managed-by: agent-society", unmanaged_agent.read_text(encoding="utf-8"))

        # Clean Antigravity home without pre-existing personal-memory installs plugin hooks too
        fresh_agy_home = self.root.parent / "fresh_agy_home"
        fresh_agy_home.mkdir()
        res_agy_fresh = install_antigravity_bindings(self.paths, cfg, user_home=fresh_agy_home, force=False)
        self.assertTrue(res_agy_fresh["plugin_installed"])
        self.assertTrue((fresh_agy_home / ".gemini" / "config" / "plugins" / "agent-society" / "hooks.json").is_file())
        self.assertTrue((fresh_agy_home / ".gemini" / "config" / "plugins" / "agent-society" / "plugin.json").is_file())

        # 3. Antigravity view plans (agentview & --hub split)
        agy_plan = launch_claude_agent_view(self.paths, cli="agy", dry_run=True)
        self.assertEqual(agy_plan["cli"], "agy")
        self.assertEqual(agy_plan["view_command"], ["agy", "agentview"])
        agy_hub_plan = launch_claude_agent_view(self.paths, cli="agy", split=True, dry_run=True)
        self.assertEqual(agy_hub_plan["view_command"], ["agy", "--hub"])
        cli_view = self._run_cli("view", "--cli", "agy", "--dry-run", extra_env={"HOME": str(fake_home)})
        self.assertEqual(cli_view.returncode, 0, cli_view.stderr)
        self.assertEqual(json.loads(cli_view.stdout)["view_command"], ["agy", "agentview"])

        # 4. Link referenced repo to atlas -> searchable ONLY in work scope, never in personal scope
        ref_repo = self.root.parent / "ref_service_repo"
        (ref_repo / "docs").mkdir(parents=True)
        (ref_repo / "docs" / "architecture.md").write_text(
            "# Service Spec\n\nSecretServiceBlueprintsPipeline lives here.\n",
            encoding="utf-8",
        )
        link_res = self._run_cli(
            "link", "--agent", "atlas", "--repo", str(ref_repo), extra_env={"HOME": str(fake_home)}
        )
        self.assertEqual(link_res.returncode, 0, link_res.stderr)

        list_res = self._run_cli("link", "--list", extra_env={"HOME": str(fake_home)})
        self.assertEqual(list_res.returncode, 0, list_res.stderr)
        links_json = json.loads(list_res.stdout)["links"]
        self.assertTrue(links_json["atlas"]["custom_workspace"])
        self.assertIn(str(ref_repo.resolve()), links_json["atlas"]["referenced_repos"])

        doc_res = self._run_cli("doctor", extra_env={"HOME": str(fake_home)})
        self.assertEqual(doc_res.returncode, 0, doc_res.stderr)
        doc_json = json.loads(doc_res.stdout)
        self.assertEqual(doc_json["primary_cli"], "agy")
        self.assertIn("atlas", doc_json["linked_workspaces"])

        q_work = json.loads(self._run_cli("query", "SecretServiceBlueprintsPipeline", "--scope", "work").stdout)
        self.assertEqual(q_work["count"], 1)
        q_pers = json.loads(self._run_cli("query", "SecretServiceBlueprintsPipeline", "--scope", "personal").stdout)
        self.assertEqual(q_pers["count"], 0)

        # Hook injection inside linked external atlas workspace resolves atlas hot state cleanly
        hook_atlas = handle_hook(self.paths, "SessionStart", {"cwd": str(existing_atlas)}, client="antigravity")
        hook_msg = hook_atlas["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("Keep custom linked atlas priority task", hook_msg)

        # Unlink cleans referenced_repos and removes indexed chunks
        unlink_res = self._run_cli(
            "unlink", "--agent", "atlas", "--repo", str(ref_repo), extra_env={"HOME": str(fake_home)}
        )
        self.assertEqual(unlink_res.returncode, 0, unlink_res.stderr)
        q_after = json.loads(self._run_cli("query", "SecretServiceBlueprintsPipeline", "--scope", "work").stdout)
        self.assertEqual(q_after["count"], 0)

        # 5. Linked external atlas CLAUDE.md/AGENTS.md list exact sibling paths + bridge startup integration trigger
        atlas_claude_md = (existing_atlas / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn(str(self.paths.workspace_for("scout")), atlas_claude_md)
        self.assertIn(str(self.paths.workspace_for("penny")), atlas_claude_md)
        self.assertIn("Startup Integrations Prompt", atlas_claude_md)
        self.assertIn("Bridge", atlas_claude_md)

        # 6. Boot order ensures atlas launches first and bridge triggers after atlas
        boot_order_plan = launch_claude_agent_view(
            self.paths, agents=["bridge", "scout", "atlas"], boot_only=True, cli="claude", dry_run=True
        )
        ordered_names = [cmd["agent"] for cmd in boot_order_plan["boot_commands"]]
        self.assertEqual(ordered_names, ["atlas", "scout", "bridge"])
        self.assertIn("Bridge", boot_order_plan["boot_commands"][0]["cmd"][-1])
        self.assertIn("Triggered after Atlas", boot_order_plan["boot_commands"][-1]["cmd"][-1])

        # 7. Duplicate cross-day Markdown chunks deduplicate so distinct docs surface in query results
        sess_dir = existing_atlas / "ops" / "sessions"
        sess_dir.mkdir(parents=True, exist_ok=True)
        dup_body = "# Daily Log\n\nRepeatedQuarterlyAuditParagraph stays consistent across days.\n"
        (sess_dir / "2027-01-01.md").write_text(dup_body, encoding="utf-8")
        (sess_dir / "2027-01-02.md").write_text(dup_body, encoding="utf-8")
        (existing_atlas / "ops" / "distinct-audit.md").write_text(
            "# Distinct Plan\n\nRepeatedQuarterlyAuditParagraph milestone checklist is verified here.\n",
            encoding="utf-8",
        )
        q_dedup = json.loads(
            self._run_cli("query", "RepeatedQuarterlyAuditParagraph", "--scope", "work", "--limit", "5").stdout
        )
        self.assertEqual(q_dedup["count"], 2)

    def test_inbuilt_dashboard_tasklist_noticeboard_integrations_and_slash_skills(self) -> None:
        self.paths.config_dir.mkdir(parents=True, exist_ok=True)
        self.paths.mcp_registry.write_text(
            json.dumps(
                {
                    "work": {"corp-chat": {"type": "http", "url": "https://chat.example.com", "headers": {"Authorization": "Bearer secret-work-val"}}},
                    "personal": {"spotify": {"type": "stdio", "command": "spotify-mcp"}},
                }
            ),
            encoding="utf-8",
        )
        res = self._run_cli(
            "init", "--non-interactive", "--name", "Sam", "--work-summary", "Release QA", "--work-tasks", "Verify UAT build"
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        # Shared slash commands exist both at repo root and synced into workspaces
        for cmd_skill in ("dashboard", "board", "tasks", "integrations"):
            self.assertTrue((PACKAGE_ROOT / ".claude" / "skills" / cmd_skill / "SKILL.md").is_file())
            self.assertTrue((PACKAGE_ROOT / ".agents" / "skills" / cmd_skill / "SKILL.md").is_file())
            self.assertTrue((self.paths.workspace_for("atlas") / ".claude" / "skills" / cmd_skill / "SKILL.md").is_file())
            self.assertTrue((self.paths.workspace_for("scout") / ".agents" / "skills" / cmd_skill / "SKILL.md").is_file())

        # Tasks CLI: list, add, mark done, verify personal scope never shows work tasks
        t_add = json.loads(self._run_cli("tasks", "--agent", "atlas", "--add", "Finish API signoff").stdout)
        self.assertEqual(t_add["scope"], "work")
        self.assertFalse(t_add["done"])
        t_done = json.loads(self._run_cli("tasks", "--done", t_add["id"]).stdout)
        self.assertTrue(t_done["done"])
        self.assertIn("- [x] Finish API signoff", (self.paths.workspace_for("atlas") / "ops" / "NOW.md").read_text(encoding="utf-8"))

        pers_tasks = json.loads(self._run_cli("tasks", "--scope", "personal", "--json").stdout)["tasks"]
        self.assertFalse(any(t["scope"] == "work" for t in pers_tasks))

        # Scoped Notice Board: secret scrubbing + work vs personal FTS5 isolation + promote to NOW.md
        work_secret = "xoxb" + "-1122334455-secretboard"
        n_work = json.loads(
            self._run_cli(
                "board", "--add", "--title", f"WorkBlockerPin {work_secret}", "--category", "urgent", "--owner", "atlas", "--due", "2027-01-05"
            ).stdout
        )
        self.assertEqual(n_work["scope"], "work")
        self.assertIn("[REDACTED_SLACK_TOKEN]", n_work["title"])

        n_pers = json.loads(
            self._run_cli(
                "board", "--add", "--title", "PersonalResumeCheck", "--category", "reminders", "--owner", "scout"
            ).stdout
        )
        self.assertEqual(n_pers["scope"], "personal")

        # Personal FTS5 query must NEVER return work board items
        q_pers = json.loads(self._run_cli("query", "WorkBlockerPin", "--scope", "personal").stdout)
        self.assertEqual(q_pers["count"], 0)
        q_work = json.loads(self._run_cli("query", "WorkBlockerPin", "--scope", "work").stdout)
        self.assertGreaterEqual(q_work["count"], 1)
        self.assertTrue(all(h["scope"] == "work_memory" for h in q_work["hits"]))

        # Move + promote notice into owner ops/NOW.md
        moved = json.loads(self._run_cli("board", "--move", n_pers["id"], "--category", "decisions").stdout)
        self.assertEqual(moved["category"], "decisions")
        promo = json.loads(self._run_cli("board", "--promote", n_pers["id"]).stdout)
        self.assertEqual(promo["notice"]["status"], "done")
        self.assertIn("PersonalResumeCheck", (self.paths.workspace_for("scout") / "ops" / "NOW.md").read_text(encoding="utf-8"))

        # Dashboard snapshot, JSON, integrations secret masking, hub state, and clean non-TTY error
        snap = self._run_cli("dash", "--snapshot")
        self.assertEqual(snap.returncode, 0, snap.stderr)
        self.assertIn("AGENT SOCIETY DASHBOARD", snap.stdout)
        integ = json.loads(self._run_cli("integrations", "--json").stdout)
        self.assertEqual(integ["work_servers"][0]["name"], "corp-chat")
        self.assertNotIn("secret-work-val", json.dumps(integ))

        # Workspace .mcp.json fallback (e.g. external workspaces with no mcp_registry.json)
        self.paths.mcp_registry.unlink()
        (self.paths.workspace_for("atlas") / ".mcp.json").write_text(
            json.dumps({"mcpServers": {"work-api": {"type": "http", "url": "https://w.example.com", "headers": {"Authorization": "Bearer dont-leak"}}, "shared-mcp": {"command": "uvx"}}}),
            encoding="utf-8",
        )
        (self.paths.workspace_for("scout") / ".mcp.json").write_text(
            json.dumps({"mcpServers": {"shared-mcp": {"command": "uvx"}}}),
            encoding="utf-8",
        )
        integ_ws = json.loads(self._run_cli("integrations", "--json").stdout)
        self.assertEqual([s["name"] for s in integ_ws["work_servers"]], ["work-api"])
        pers_names = [s["name"] for s in integ_ws["personal_servers"]]
        self.assertIn("shared-mcp", pers_names)
        self.assertIn("spotify", pers_names)
        self.assertNotIn("work-api", pers_names)
        self.assertNotIn("dont-leak", json.dumps(integ_ws))

        hub_st = build_hub_state(self.paths)
        self.assertIn("tasks", hub_st)
        self.assertIn("board", hub_st)
        self.assertIn("integrations", hub_st)
        self.assertTrue(_run_quick_action(self.paths, "doctor")["ok"])
        self.assertTrue(_run_quick_action(self.paths, "index")["ok"])

        bad_dash = self._run_cli("dash", stdin_text="")
        self.assertNotEqual(bad_dash.returncode, 0)
        self.assertIn("terminal TTY", bad_dash.stderr)
        self.assertNotIn("Traceback", bad_dash.stderr)

    def test_3d_notice_room_setup_collection_isolation_and_crud(self) -> None:
        secret_work = "xoxb" + "-5544332211-roomtoken"
        res = self._run_cli(
            "init",
            "--non-interactive",
            "--cli",
            "agy",
            "--name",
            "Sam",
            "--work-summary",
            "PlatformReleaseQ1",
            "--work-tasks",
            f"Finalize Q1 checklist {secret_work}",
            "--personal-goals",
            "Land Senior PO Role; Save 30% Monthly",
            "--confidential",
            "StealthClient",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        init_json = json.loads(res.stdout)
        self.assertGreaterEqual(init_json["board_room"]["notes_count"], 6)

        # 3D Room assets including updated scene3d.js cursor/auto-lock spotlight exist
        scene_js = (PACKAGE_ROOT / "core" / "board_ui" / "scene3d.js").read_text(encoding="utf-8")
        self.assertIn("_updateCursorSpotTarget", scene_js)
        self.assertIn("const goal = spotEntry", scene_js)
        self.assertTrue((PACKAGE_ROOT / "core" / "board_ui" / "vendor" / "three.module.js").is_file())

        # Verify setup auto-collected sticky notes, scrubbed tokens, and isolated work vs personal lanes
        all_room = load_room_board(self.paths)
        ids = {n["id"] for n in all_room["notes"]}
        self.assertIn("setup-work-focus", ids)
        self.assertIn("setup-privacy-rules", ids)
        self.assertIn("setup-scout", ids)
        self.assertIn("setup-penny", ids)
        work_note = next(n for n in all_room["notes"] if n["id"] == "setup-work-focus")
        self.assertIn("[REDACTED_SLACK_TOKEN]", " ".join(work_note["bullets"]))

        # Strict personal isolation: work notes & privacy rules are stripped in scope=personal
        pers_room = filter_room_board(all_room, scope="personal")
        self.assertFalse(any(n["scope"] == "work" for n in pers_room["notes"]))
        self.assertFalse(any("PlatformReleaseQ1" in " ".join(n["bullets"]) for n in pers_room["notes"]))
        q_pers = json.loads(self._run_cli("query", "PlatformReleaseQ1", "--scope", "personal").stdout)
        self.assertEqual(q_pers["count"], 0)
        q_work = json.loads(self._run_cli("query", "PlatformReleaseQ1", "--scope", "work").stdout)
        self.assertEqual(q_work["count"], 1)

        # Create custom note, drag/move (update x/y/rot), verify re-sync preserves custom note & moved auto slot
        created, _ = create_room_note(
            self.paths,
            {"title": "Custom Strategy Sticky", "panel": "right", "color": "blue", "bullets": ["Line 1"]},
            scope="personal",
        )
        moved_work, _ = update_room_note(
            self.paths,
            "setup-work-focus",
            {"x": -1.25, "y": 0.95, "markCustom": False},
            scope="work",
        )
        self.assertEqual(moved_work["x"], -1.25)

        collect_setup_notes(self.paths, reindex=True)
        after_sync = load_room_board(self.paths)
        kept_custom = next((n for n in after_sync["notes"] if n["id"] == created["id"]), None)
        kept_work = next(n for n in after_sync["notes"] if n["id"] == "setup-work-focus")
        self.assertIsNotNone(kept_custom)
        self.assertEqual(kept_work["x"], -1.25)
        self.assertEqual(kept_work["y"], 0.95)

        # Scope boundary: personal caller cannot delete work note
        with self.assertRaises(PermissionError):
            delete_room_note(self.paths, "setup-work-focus", scope="personal")
        after_del = delete_room_note(self.paths, created["id"], scope="all")
        self.assertFalse(any(n["id"] == created["id"] for n in after_del["notes"]))

        # Live squad status & CLI snapshot/json/sync
        squad = collect_squad_state(self.paths)
        self.assertEqual(squad["hubCommand"], "agy agentview")
        self.assertEqual(len(squad["agents"]), 6)

        snap = self._run_cli("room", "--snapshot", "--scope", "personal")
        self.assertEqual(snap.returncode, 0, snap.stderr)
        self.assertIn("3D Notice Room (scope=personal", snap.stdout)
        self.assertNotIn("PlatformReleaseQ1", snap.stdout)

        sync_cli = self._run_cli("room", "--sync")
        self.assertEqual(sync_cli.returncode, 0, sync_cli.stderr)
        self.assertGreaterEqual(len(json.loads(sync_cli.stdout)["notes"]), 6)


if __name__ == "__main__":
    unittest.main()
