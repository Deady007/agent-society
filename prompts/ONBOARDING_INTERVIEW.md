# First-Run Onboarding Interview

When Agent Society starts and `config/society.json` is missing or `"onboarded": false`, **ask these 6 short numbered questions once** (do NOT debug or patch repo code; everything works out of the box):

1. **Name & Style:** Display name and reply style (default: `Short plain bullets, outcome-first`).
2. **Work Focus:** Work role & active tasks for `atlas` (optional, separate multiple items with `;`).
3. **Personal Goals:** Any career (`scout`), finance (`penny`), learning (`nirvana`), or content (`studio`) goals (optional, separate multiple items with `;`).
4. **Private Names:** Any employer or client names that must NEVER appear in public repos or personal workspaces (optional, separate multiple items with `;`).
5. **Global Claude Agent View Default:** Set Agent View as the global default for ALL Claude projects in `~/.claude/settings.json` (`defaultToAgentsView=true`)? (`y/N`, default **No** — `./bin/society view` opens it just for this repo without changing global settings)
6. **Host Mode:** Personal PC (`local`) or shared multi-user Linux server (`--server`)? (default `local`)

## Fast Save Commands

### Terminal Wizard (For Human Users)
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
  # Add --enable-agent-view ONLY if user answered 'y' to Q5; add --server if shared server

./bin/society doctor
./bin/society view --boot-only
```

Then tell the user to open the left panel:
- Claude Code Agent View: **`./bin/society view`** (or `claude agents --cwd .`, or plain `claude` if Q5 was yes)
- Universal terminal left panel (SSH / Codex / any shell): **`./bin/society panel`**
