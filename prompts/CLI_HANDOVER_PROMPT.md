# CLI-to-Server Context Handover Prompt

Use this when moving your existing context from a normal local CLI (`claude`, `codex`, `gemini`, ChatGPT, Cursor, etc.) into **Agent Society** on another machine or a **shared Linux server CLI**.

---

## Step 1: Copy-Paste This Prompt Into Your Current CLI

```text
I am migrating my full working context into an open-source multi-agent harness called "Agent Society" running on a shared server CLI.

Before generating the final handover bundle:
1. Review everything you already know about me from this session, local docs (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `README.md`, `ops/`, notes), and my workflows.
2. Check which details below you do NOT know yet. Ask me a concise, numbered Question List covering ONLY the missing items — keep every question short and direct:
   - Q1 (Profile): Display name, official name (if needed for resumes/docs), timezone, and exact reply-style rules.
   - Q2 (Confidentiality): Employer, client, or private names that must stay strictly inside work agents or never appear in public outputs/git.
   - Q3 (Work Agent — Atlas): Current role, active work projects, blockers, stakeholders, recurring schedules, and immediate tasks.
   - Q4 (Career Agent — Scout): Target roles, compensation expectations, filters, and resume constraints (zero employer/client leaks).
   - Q5 (Finance Agent — Penny): Monthly obligations, savings/runway goals, or budgeting rules (ranges/goals only — NO account numbers or card digits).
   - Q6 (Research Agent — Nirvana): Learning topics, reading queue, and visual/teaching preferences.
   - Q7 (Creator Agent — Studio): Content formats, social goals, and privacy guardrails.
   - Q8 (Integrations & Server — Bridge): Which CLIs I will run (`claude`, `codex`, `antigravity`, `gemini`, plain shell), whether I need per-user isolated `--root` on the shared server, and which MCP tools belong to work vs personal only.
3. Once I answer your missing questions, strictly SCRUB and OMIT all API keys, passwords, OAuth tokens, `.env` secrets, private keys, and bank/card numbers.
4. Output ONE clean JSON block wrapped inside exact markers so I can pipe it straight into `society import-handover`:

--- BEGIN AGENT SOCIETY HANDOVER ---
{
  "user": {
    "display_name": "...",
    "official_name": "...",
    "timezone": "UTC",
    "communication_style": "...",
    "confidentiality_rules": ["..."]
  },
  "environment": {
    "mode": "server",
    "preferred_clis": ["claude", "codex", "antigravity"]
  },
  "enabled_agents": ["atlas", "scout", "penny", "nirvana", "studio", "bridge"],
  "work": {
    "summary": "...",
    "key_decisions": ["..."],
    "active_tasks": ["..."]
  },
  "personal": {
    "goals": ["..."],
    "scout": ["..."],
    "penny": ["..."],
    "nirvana": ["..."],
    "studio": ["..."],
    "bridge": ["..."]
  },
  "agent_notes": {
    "atlas": ["..."],
    "scout": ["..."],
    "penny": ["..."],
    "nirvana": ["..."],
    "studio": ["..."],
    "bridge": ["..."]
  }
}
--- END AGENT SOCIETY HANDOVER ---
```

---

## Step 2: Import Into Agent Society (Laptop or Shared Server CLI)

Save the generated block to `handover.md` on the target server.

If multiple people share the same server checkout, give each user an isolated runtime root:

```bash
export AGENT_SOCIETY_HOME="$HOME/.agent-society"
./bin/society import-handover handover.md --allow-redaction
./bin/society doctor
rm -f handover.md   # remove raw handover scratch file once imported
```

Or pass `--root` explicitly:

```bash
python3 /opt/agent-society/bin/society.py --root "$HOME/.agent-society" import-handover handover.md
python3 /opt/agent-society/bin/society.py --root "$HOME/.agent-society" doctor
```

Then start any agent workspace from any supported CLI:

```bash
./bin/society --root "$HOME/.agent-society" run --agent atlas --cli claude
./bin/society --root "$HOME/.agent-society" run --agent scout --cli codex
./bin/society --root "$HOME/.agent-society" run --agent bridge --cli auto
```
