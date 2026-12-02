---
name: sectile-lite-handoff-issue
description: "Confirm merge into the default branch, write the handover and acceptance checklist, clean local worktrees and branches, and transition #reviewed to #finished."
---
# Handoff Issue

Stage: `reviewed` -> `finished`.

## Shared Contracts
Load before executing:
- `sectile-lite contract tracker`
- `sectile-lite contract workspace`
- `sectile-lite contract session`

Read customisations (`<workspace>/.sectile-lite/handoff-issue.md`, `~/.config/sectile-lite/handoff-issue.md`). Support `customize` / `customize team`.

## Goal
Confirm the ticket's changes are merged into the default branch, publish a clear handover and human acceptance checklist, clean up local worktrees/branches safely, and mark the ticket `#finished`.

## Read first
- `sectile-lite get <key> --cwd "."`.
- `git fetch origin` and merge status of the ticket branch / PR against `origin/<default-branch>`.
- Local state `sectile-lite state show` for recorded worktrees (`local.worktree`, `local.workspace`).

## Steps
1. **Confirm merge**: verify via `gh pr view` / `glab mr view` or commit/content check that the ticket branch is merged into `origin/<default-branch>`. If not merged, **stop, report it, and clean nothing** (do not start the step).
   - Once the merge is confirmed, start the step per the session contract's **Stage Lifecycle**: run `sectile-lite start <key>` (`#reviewed` → `#handing-off`) and set the session title to `<key> · #handing-off · <title>`.
2. **Draft handover & acceptance checklist**:
   - Summarize what shipped, user-visible changes, and any open operational notes.
   - Provide a checkbox acceptance checklist (`- [ ] ...`) verifiable in the running product.
   - Identify any follow-up tickets worth creating (only create them if asked).
3. **Clean local workspace safely**:
   - Verify no uncommitted or unpushed work and no other active tickets sharing the worktree.
   - Remove the unused code worktree (`git worktree remove`) and merged local branch (`git branch -d` / `-D` only after confirming squash merge).
   - If a synced specifications workspace worktree was used and its branch is merged, clean it the same way; otherwise keep it and report its path/branch.
4. **Transition & state**:
   - Append final section to `notes/<key-slug>.md` (if kept).
   - Run `sectile-lite stage <key> finished --comment-file <tmp>`.
   - Update local state via `sectile-lite state update <key> --patch '{"lastStage": {"skill": "handoff-issue", "result": "finished"}}'`.

## Do not
- Do not delete remote branches, tags, or releases.
- Do not clean up local worktrees/branches while the merge is unconfirmed.

## Report
- Handover summary and acceptance checklist.
- Cleaned local worktrees/branches (or why preserved).
- Follow-up ticket suggestions.
- The **Stage Complete block** from the session contract (or **Stage paused** if the stage did not transition), naming the next step (none: the ticket is done).
- End with the mandatory `### 📋 Status Update` block.
