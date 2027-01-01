# First-Run Onboarding Interview

When Agent Society starts and `config/society.json` is missing or `"onboarded": false`, **ask these 5 short numbered questions once** (all optional after Question 1; defaults apply automatically):

1. **Name & Style:** Display name and preferred reply style (default: short plain bullets).
2. **Work Focus:** Work role & top 1–2 active work tasks for `atlas` (optional).
3. **Personal Focus:** Any career (`scout`), finance (`penny`), learning (`nirvana`), or content (`studio`) goals (optional).
4. **Private Names:** Any employer or client names that must NEVER appear in public repos or personal workspaces (optional).
5. **Claude Left-Panel Agent View:** Should plain `claude` open the left-panel Agent View (`defaultToAgentsView=true` in `~/.claude/settings.json`)? (`y/n`, default `y`)

## Fast Save Commands

### Interactive 30-Second Wizard
```bash
./setup.sh
```

### One-Command Save (No Scratchpad Temp Files Needed)
```bash
./bin/society init --non-interactive \
  --name "<Name>" \
  --style "<Style>" \
  --work-summary "<Role>" \
  --work-tasks "<Task 1, Task 2>" \
  --personal-goals "<Goal 1, Goal 2>" \
  --confidential "<Private names>" \
  --enable-agent-view
```

Then open the left panel:
- Claude Code Agent View: `./bin/society view`
- Universal terminal left panel (SSH / Codex / any shell): `./bin/society panel`
