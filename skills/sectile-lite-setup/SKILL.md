---
name: sectile-lite-setup
description: "Configure Sectile Lite globally or per project for GitHub Issues, Linear, or Local Markdown tasks, set up the specifications workspace, and run read-only diagnostics."
---
# Sectile Lite Setup

## Shared Contracts
Load shared contracts before executing:
- `sectile-lite contract tracker`
- `sectile-lite contract session`

Read customisations if present (`<workspace>/.sectile-lite/setup.md`, `~/.config/sectile-lite/setup.md`). With argument `customize` (or `customize team`), draft and confirm customisation rules instead of running setup.

## Goal
Prepare this workstation or repository for Sectile Lite across **GitHub Issues**, **Linear**, or **Local Markdown** tasks, verify prerequisites with `sectile-lite doctor`, and report a clear pass/fail check table with exact fix commands.

## Read first
- Argument: `check` (diagnose only, ask nothing, write nothing), `project` (write/update `.sectile-lite.json` in the current repository), `global` (write/update `~/.config/sectile-lite/config.json`), or `workspace` (configure specifications workspace only).
- Current resolved configuration: `sectile-lite config show --cwd "."`.
- Current repository git status and `origin` remote (if inside a Git repository).

## Steps
1. **Run diagnostics first** (`sectile-lite doctor --cwd "." --pretty`): inspect Git, active tracker CLI/env (`gh`, `linear` / `$LINEAR_API_KEY`, or local tasks folder), and local state validity.
2. **Choose scope & tracker** (skip when argument is `check`, or when config already exists and no reconfiguration was requested):
   - Ask in one concise message:
     1. Configuration scope: **per-project** (`.sectile-lite.json` in repo root) or **global** (`~/.config/sectile-lite/config.json`).
     2. Tracker type: `github`, `linear`, or `local` (Local Markdown tasks).
     3. Tracker parameters:
        - `github`: `owner/repo` (default inferred from `git remote get-url origin`) and optional `defaultQuery` (`is:open`).
        - `linear`: `team` key (e.g. `ENG`), optional `workspace` slug, `apiKeyEnv` (`LINEAR_API_KEY`).
        - `local`: tasks directory (default `tasks/`) and ticket prefix (default `TASK`).
   - Show the exact configuration JSON and write it via `sectile-lite config init ...` **only after user confirmation**.
3. **Configure specifications workspace** (when missing or when argument is `workspace`):
   - Ask whether to store clarifications/specs in a dedicated ticket workspace (`~/sectile-workspace`) or inside each repository, whether it is Git-synced, and which SDD framework (`speckit` or `openspec`) to initialize.
   - Only run initialization commands (`specify init` / `openspec init`) after explicit approval.
4. **Check host capabilities**:
   - **Antigravity**: check if `ConversationService` (`ANTIGRAVITY_LS_ADDRESS`) and built-in browser/subagent tools are available for `sectile-lite-dispatch` and `sectile-lite-board`.
   - **Codex**: check `codex` / subagent worktree availability. Report unavailable host UI features as informational, never as errors.
5. **Re-run `sectile-lite doctor`** after any approved write and render one summary table (`Check`, `Status`, `Detail`, `Fix`).

## Do not
- Do not install packages, log in to CLIs, or write config files without explicit user confirmation (show commands/files first).
- Do not print, copy, or store tokens or credential files.
- Do not mutate existing tickets during setup.

## Report
- Check table (`✓ passed`, `✗ failed`, `– skipped`) with exact fix commands.
- Configuration written or verified (`.sectile-lite.json` and/or `~/.config/sectile-lite/config.json`).
- Skills ready to run and any pending user fixes.
- End with the mandatory `### 📋 Status Update` block.
