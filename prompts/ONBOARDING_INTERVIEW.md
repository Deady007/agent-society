# First-Run Onboarding Interview (`/interview` & `/setup`)

When Agent Society starts and `config/society.json` is missing or `"onboarded": false` (or when `/interview` / `/setup` is invoked):

## 1. Analyze Existing CLI Memory First (Read-Only)

```bash
python3 ./bin/society.py discover --json
```

This safely inspects non-secret files across Claude (`~/.claude/CLAUDE.md`, `settings.json`, `projects/*/memory/*.md`, `agents/*.md`), Antigravity (`~/.gemini/`), Codex (`~/.codex/`), and Git (`user.name`), while automatically ignoring credential files and scrubbing secret patterns.

## 2. Ask With Interactive Option Pickers Under the Prompt Bar

- **In Claude Code:** ALWAYS call **`AskUserQuestion`** so users select or type `"Other"` directly in the prompt bar option UI — do **NOT** print a manual text list of questions.
- **In Antigravity (`agy`):** ALWAYS call **`ask_question`** with selectable option buttons.
- Put discovered defaults first marked `(Recommended)`, and only ask for missing gaps or quick confirmation across:
  1. **Display Name & Reply Style** (defaults: detected name + `Short plain bullets`)
  2. **Work Role & Tasks** (`atlas`)
  3. **Personal Goals & Confidentiality** (`scout`, `penny`, `nirvana`, `studio`, and private names to hide in public repos)
  4. **CLI Mode & Linked Repos** (pass `--cli <agy|claude|codex>`; if sibling `existing_workspaces` were detected, offer `--link-existing`; for Claude Code, keep `~/.claude/settings.json` untouched by default unless global Agent View is requested; `local` vs `--server`)

## 3. Save Commands

### Terminal Option Wizard (For Human Users)
```bash
./setup.sh
```

### One-Command Save + Verify (For AI Assistants)
```bash
./bin/society init --non-interactive \
  --cli <auto|agy|claude|codex> \
  --name "<Name>" \
  --style "<Style>" \
  --work-summary "<Role>" \
  --work-tasks "<Task 1; Task 2>" \
  --personal-goals "<Goal 1; Goal 2>" \
  --confidential "<Private names>"
  # Add --link-existing if user wants existing ~/<agent> repos linked directly
  # Add --enable-agent-view ONLY if user chose Yes to global Claude Agent View; add --server if shared server

./bin/society doctor
# Optional (when using Claude background sessions): ./bin/society view --boot-only
```

Then tell the user how to open the Agent View for their CLI:
- **Antigravity (`agy`):** **`./bin/society view --cli agy`** (`agy agentview`, or `agy --hub` for web sidebar)
- **Claude Code:** **`./bin/society view`** (or `./bin/society view --split` with `tmux`)
- **Codex / Server / Any Terminal:** **`./bin/society panel`** or **`./bin/society hub`**
- Attach extra code or documentation repos anytime with **`./bin/society link --agent <name> --repo <path>`**. See `docs/REFERENCED_REPOS.md` and `docs/CLI_COMPATIBILITY.md`.
