# First-Run Onboarding Interview

When Agent Society starts and `config/society.json` is missing or `"onboarded": false`, **do not guess user context**. Run this short interview first (2 quick rounds, plain spoken questions) and save the answers cleanly.

## Questions to Ask the User

Ask these 5 grouped questions cleanly in plain text:

1. **Identity & Tone:** What name should agents call you, what is your timezone, and how do you want replies phrased (short bullets, direct conversational prose, formal vs casual)?
2. **Work Context:** What is your job/role, and what active work projects or immediate deadlines are on your plate right now?
3. **Personal Focus Areas:** Which personal workspaces matter to you (career/interviews with `scout`, budgeting/runway with `penny`, learning/research with `nirvana`, creator workflow with `studio`, cross-CLI sync with `bridge`)?
4. **Confidentiality Boundaries:** Which company names, client names, or personal details must NEVER appear in public repos, resumes, or personal agents?
5. **CLIs & Environment:** Are you running locally on a laptop or on a shared Linux server (`local` vs `server`), and which CLIs do you use (`antigravity`, `claude`, `codex`, `gemini`)?

## Saving the Result

### Option A — Interactive Terminal Wizard
```bash
python3 bin/society.py init
```

### Option B — Non-Interactive Save (After Conversational Interview)
```bash
python3 bin/society.py init --non-interactive \
  --name "<Name>" \
  --timezone "<TZ>" \
  --work-summary "<Role and active work>" \
  --work-tasks "<Task 1, Task 2>" \
  --personal-goals "<Goal 1, Goal 2>" \
  --confidential "<Client A, Employer B>" \
  --clis "claude,codex,antigravity"
```

After running either command, all 6 workspaces, CLI adapters, and the FTS5 memory database are ready immediately, and `SessionStart` switches from onboarding mode to live hot context (`ops/NOW.md`).
