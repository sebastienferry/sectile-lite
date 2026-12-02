# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-02

### Added
- In-progress step labels `#clarifying`, `#specifying`, `#implementing`, `#reviewing`, and `#handing-off`, written by the new `sectile-lite start <key> [--from-stage S]` command while a stage skill runs. They resolve to the stage they started from (so routing is unchanged) and are exposed as `activeStep` on tickets, across GitHub, Linear, and Local Markdown.
- Board shows an in-progress step as a dashed `▶ #implementing` tag on the card and in the list view.
- Session contract **Stage Lifecycle** and standard **Stage Complete** / **Stage paused** report blocks naming the next step and who acts.

### Changed
- Session titles now carry the current Sectile label: `<emoji><key> · #<label> · <title>`, kept in sync with the tracker at every step start and end. Dispatch names new sessions the same way instead of `<KEY> · <skill>`.
- Every stage skill (clarify, specify, implement, adjust, handoff) and the pickup skills mark their step in progress before working and end with the Stage Complete block.
- `sectile-lite stage` rejects in-progress label names with a hint to use `sectile-lite start`.

## [0.1.0] - 2026-11-29

### Added
- Multi-tracker Python CLI (`sectile-lite`) with zero external dependencies (Python 3.9+ standard library):
  - **GitHub Issues** adapter powered by `gh` CLI.
  - **Linear** adapter powered by `linear api` CLI with HTTPS GraphQL (`LINEAR_API_KEY`) fallback.
  - **Local Markdown** adapter storing one file per task (`<PREFIX>-<NNN>-<slug>.md`) with strict YAML frontmatter and chronological comment sections.
- Hierarchical configuration loader combining global `~/.config/sectile-lite/config.json` and per-project `.sectile-lite.json` overrides without leaking settings across tracker types.
- Local state cache (`~/.local/state/sectile-lite/tickets.json`) and atomic action queue (`actions/{pending,processing,done}/`).
- Multi-tracker local Kanban & list board (`sectile-lite board` / `board.html`) with drag-and-drop stage transitions, live search/filters, manual refresh, and in-board task creation.
- 13 workflow and workstation skills under `skills/sectile-lite-*` backed by shared reference contracts (`sectile-lite contract <name>`).
- Multi-host plugin manifests (`plugin.json` for Antigravity, `.codex-plugin/plugin.json` for Codex, `.claude-plugin/plugin.json` for Claude Code) and `scripts/install.sh`.
- Full standard-library `unittest` suite covering models, config, all three trackers, state queue, board server, CLI, manifests, and installer.
