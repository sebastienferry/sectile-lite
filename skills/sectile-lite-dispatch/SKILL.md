---
name: sectile-lite-dispatch
description: "Open one isolated Antigravity or Codex session per ticket in its own git worktree at the ticket's current stage, respecting concurrency limits."
---
# Dispatch Tickets

## Shared Contracts
Load before executing:
- `sectile-lite contract tracker`
- `sectile-lite contract session`

Read customisations (`<workspace>/.sectile-lite/dispatch.md`, `~/.config/sectile-lite/dispatch.md`). Support `customize` / `customize team`.

## Goal
Route each requested ticket to its repository/worktree, open one dedicated session per ticket running the skill matching its current stage (or requested override / `auto`), enforce the concurrency limit (default `3`), and relay outcomes without performing ticket work in this session.

## Read first
- Arguments: ticket keys or URLs (e.g. `TASK-001`, `#42`, `ENG-19`), optionally paired with a skill name (`ENG-19 specify-issue`) or `auto` (`sectile-lite-pickup-issue`).
- `sectile-lite config show --cwd "."`.
- Repository map `~/.config/sectile-lite/repositories.json` (if present).
- Local state `sectile-lite state show`.

## Steps
1. **Resolve each ticket & target skill**:
   - Read fresh or cached ticket metadata via `sectile-lite get <key> --cwd "."`.
   - Map stage to skill unless overridden (in-progress labels route like the stage they started from, e.g. `#implementing` -> `implement-issue`, and mean a session may already be working on it): `new` -> `sectile-lite-clarify-issue`, `clarified` -> `sectile-lite-specify-issue`, `specified` -> `sectile-lite-implement-issue`, `implemented` -> `sectile-lite-adjust-issue`, `reviewed` -> `sectile-lite-handoff-issue`; `auto` -> `sectile-lite-pickup-issue`.
   - Skip `finished` tickets and report them.
2. **Resolve repository path** (in order, never guess):
   1. Explicit path given by the user.
   2. Matching rule in `~/.config/sectile-lite/repositories.json` (most specific `project` + `label`/`component` wins).
   3. `local.repo` recorded in `tickets.json` (if path exists).
   4. Current working directory if it is a Git repository.
   - Ask once for any unresolved repositories and offer to save answers to `repositories.json` on confirmation.
3. **Skip already-running sessions**: if `local.session` is still active on the host, do not spawn a duplicate session; report it instead.
4. **Launch up to `limit` (default `3`) sessions**:
   - **Antigravity**: create a dedicated conversation (`ConversationService/CreateConversation`) or launch a subagent (`invoke_subagent` with `Workspace: "share"`), titled `<KEY> · #<current-label> · <title>` (the ticket's current Sectile label, e.g. `#specified`; the ticket session switches it to the in-progress label when it starts), passing `/<skill> <KEY>` as prompt.
   - **Codex**: create/reuse git worktree `<repo>/.tasks/worktrees/<key-slug>` on branch `feat/<key-slug>-<slug>` and launch isolated subagent/worker if available, or output ready-to-paste `codex` / `/<skill> <KEY>` commands if session spawning is unavailable.
   - Record `local.repo`, `local.worktree`, and `local.session` via `sectile-lite state update <key> --patch '...'`.
5. **Queue overflow & relay**: queue tickets beyond `limit`; start the next queued ticket as slots free up and relay summaries/questions without taking over ticket work.

## Do not
- Do not implement code, write specs, or mutate ticket stages in the dispatcher session.
- Do not launch duplicate sessions for active tickets or `#finished` tickets.
- Do not write `repositories.json` without user confirmation.

## Report
- One line per ticket: started (session/worktree), queued, skipped (reason), or finished, with its current label (`#implementing`, `#reviewed`, ...).
- When a ticket session reports a **Stage Complete** block, relay it in one line (`ENG-42 ✅ #specified → #implemented · next: /sectile-lite-adjust-issue`) and offer to launch the next step.
- Active sessions count against `limit`.
- End with the mandatory `### 📋 Status Update` block.
