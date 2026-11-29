# ADR 0001: Unified CLI Adapter and Multi-Host Packaging

- **Status**: Accepted
- **Date**: 2026-11-29

## Context

The original `sectile-lite` plugin targeted Claude Code and Jira exclusively via the claude.ai Atlassian MCP connector and claude.ai Artifact pages. We need a portable version that:

1. Supports multiple issue trackers: **GitHub Issues**, **Linear**, and **Local Markdown tasks**, with per-project configuration overrides (`.sectile-lite.json`).
2. Works natively in both **Antigravity** and **Codex** (and optionally Claude Code) without requiring cloud-only connectors or hosted artifacts.
3. Avoids skill name collisions with full Sectile skills already installed in `~/.agents/skills/` or `~/.gemini/config/skills/`.

## Decisions

### 1. Unified Zero-Dependency Python CLI (`sectile-lite`)

Instead of duplicating tracker-specific `gh`, `linear`, and Markdown parsing rules inside all 13 `SKILL.md` files, all tracker I/O, stage-label normalization, cache management, comment splitting, and local board serving are consolidated into a Python 3.9+ standard-library CLI (`bin/sectile-lite` + `lib/sectile_lite/`).

- **Why**: Guarantees deterministic behavior (atomic file writes, YAML `#` quoting, fresh label reads before writes, 30,000-character comment chunking), enables comprehensive `unittest` coverage, and keeps `SKILL.md` prompts focused on engineering workflow rather than API mechanics.
- **Trade-off**: Requires Python 3.9+ on the workstation (already standard on macOS and Linux).

### 2. Multi-Host Packaging & `sectile-lite-*` Skill Namespacing

- Root `plugin.json` targets **Antigravity**, strictly adhering to Antigravity's allowed top-level manifest keys (`name`, `displayName`, `version`, `description`, `author`, `suggestedPrompts`).
- `.codex-plugin/plugin.json` targets **Codex**, accompanied by `scripts/install.sh` which symlinks (or copies) each `skills/sectile-lite-*` directory into `~/.codex/skills/` and `bin/sectile-lite` into `~/.local/bin/sectile-lite`.
- `.claude-plugin/plugin.json` provides compatibility for Claude Code (`claude --plugin-dir`).
- Prefixing every skill with `sectile-lite-` prevents shadowing or colliding with existing standalone `clarify-issue`, `specify-issue`, etc. skills.
- Shared reference docs (`references/*.md`) are exposed through `sectile-lite contract <name>` so individual symlinked skills in Codex can read them reliably regardless of relative directory resolution.

### 3. Per-Project Config Isolation Across Tracker Types

`.sectile-lite.json` is discovered by walking upward from the current working directory up to the Git repository root. When a project sets `tracker.type` to a different tracker than the global `config.json`, only global settings for that *same* tracker type are merged, preventing settings like a GitHub `repo` or Linear `team` from leaking across tracker types.

### 4. One File Per Task for Local Markdown Tracker

Local tasks are stored as `<PREFIX>-<NNN>-<slug>.md` files inside a configurable folder (default `tasks/`).

- **Why**: Eliminates merge conflicts when multiple branches or worktrees create or update tasks, maps cleanly to `file://` links, and remains human-editable.
- **YAML `#` Safety**: Because `#new` unquoted in YAML is parsed as a comment, the serializer double-quotes strings containing `#`, `: `, quotes, or YAML literals, and preserves unknown frontmatter fields across edits.

## Consequences

- Skills remain concise, host-agnostic, and trivial to update.
- Adding another tracker later (e.g., Jira or GitLab Issues) only requires implementing a new `TrackerAdapter` subclass under `lib/sectile_lite/trackers/`.
