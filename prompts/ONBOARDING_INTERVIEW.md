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
  4. **Global Agent View & Host Mode** (`Keep global ~/.claude/settings.json untouched (Recommended)` vs `Enable defaultToAgentsView=true globally`, `local` vs `--server`)

## 3. Save Commands

### Terminal Option Wizard (For Human Users)
```bash
./setup.sh
```

### One-Command Save + Background Boot (For AI Assistants)
```bash
./bin/society init --non-interactive \
  --name "<Name>" \
  --style "<Style>" \
  --work-summary "<Role>" \
  --work-tasks "<Task 1; Task 2>" \
  --personal-goals "<Goal 1; Goal 2>" \
  --confidential "<Private names>"
  # Add --enable-agent-view ONLY if user chose Yes to global Agent View; add --server if shared server

./bin/society doctor
./bin/society view --boot-only
```

Then tell the user to open the left panel:
- Claude Code Agent View: **`./bin/society view`** (or `claude agents --cwd .`, or plain `claude` if global Agent View was enabled)
- Universal terminal left panel (SSH / Codex / any shell): **`./bin/society panel`**
