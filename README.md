# Sectile Lite

Multi-tracker, multi-host **Sectile workflow** (clarify, specify, implement, adjust, handoff), morning brief, session dispatch, and local Kanban board — running on **GitHub Issues**, **Linear**, or **Local Markdown** task files, in **Antigravity** and **Codex**.

Licensed under [MIT](LICENSE). Zero external runtime dependencies (Python 3.9+ standard library).

## Supported Trackers

| Tracker | Transport | Key Format | Stage Storage |
| --- | --- | --- | --- |
| **GitHub Issues** | `gh` CLI | `#42`, `owner/repo#42`, URL | `#<stage>` label on the issue (or an in-progress label such as `#implementing`) |
| **Linear** | `linear api` CLI or `$LINEAR_API_KEY` GraphQL | `ENG-123`, issue URL | `#<stage>` label on the issue (or an in-progress label such as `#implementing`) |
| **Local Markdown** | One `.md` file per task (`tasks/TASK-001-slug.md`) | `TASK-001`, `1`, file path | `stage` + `labels` in YAML frontmatter (labels may hold an in-progress label) |

## Quickstart

### 1. Install for Antigravity and/or Codex

```bash
./scripts/install.sh
```

Select individual targets with `--antigravity`, `--codex`, or `--cli`, pass `--copy` instead of symlinks, or `--uninstall` to remove.

Make sure `~/.local/bin` is in your `PATH`, then verify:

```bash
sectile-lite --version
sectile-lite doctor
```

### 2. Configure a Tracker (Global or Per-Project)

Initialize a per-project `.sectile-lite.json` (overrides global `~/.config/sectile-lite/config.json`):

```bash
# Local Markdown tasks (tasks/TASK-001-*.md)
sectile-lite config init --scope project --type local --dir tasks --prefix TASK

# GitHub Issues (auto-detects origin if omitted)
sectile-lite config init --scope project --type github --repo owner/repo

# Linear
sectile-lite config init --scope project --type linear --team ENG
```

Or run `/sectile-lite-setup` inside Antigravity or Codex for interactive configuration and workspace setup.

### 3. Use the Skills

| Skill | Stage / Purpose |
| --- | --- |
| `/sectile-lite-setup` | Interactive setup & `doctor` diagnostics |
| `/sectile-lite-daily` | Morning brief, triage, and day orchestrator |
| `/sectile-lite-board` | Local Kanban & list board at `http://127.0.0.1:8765/` |
| `/sectile-lite-dispatch` | Open one isolated session/worktree per ticket |
| `/sectile-lite-next` | Which ticket to work on next, with its reason and command; starts the one you pick |
| `/sectile-lite-clarify-issue` | `#new` → `#clarified` iterative clarification rounds |
| `/sectile-lite-specify-issue` | `#clarified` → `#specified` Spec Kit or OpenSpec specs |
| `/sectile-lite-implement-issue` | `#specified` → `#implemented` code, tests, draft PR |
| `/sectile-lite-adjust-issue` | `#implemented` → `#reviewed` peer review, rebase, ready PR |
| `/sectile-lite-handoff-issue` | `#reviewed` → `#finished` verify merge, handover, cleanup |
| `/sectile-lite-pickup-issue` | Autonomous `#new` → `#reviewed` for one ticket |
| `/sectile-lite-pickup-issues` | Autonomous batch in one shared worktree & combined PR |
| `/sectile-lite-create-pr` | Create/reuse draft PR without changing stage |
| `/sectile-lite-rewrite-story` | Reformat ticket description into structured GFM |

## Documentation

- [User & Host Setup Guide](docs/GUIDE.md)
- [Trackers & Configuration Reference](docs/TRACKERS.md)
- [ADR 0001: Unified CLI Adapter & Multi-Host Packaging](docs/adrs/0001-unified-cli-adapter-and-multi-host-packaging.md)
- [Changelog](CHANGELOG.md)
