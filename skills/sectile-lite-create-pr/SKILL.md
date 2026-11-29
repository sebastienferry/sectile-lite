---
name: sectile-lite-create-pr
description: "Create or reuse a pull/merge request for the current task branch and link it to the ticket without advancing its workflow stage."
---
# Create PR

Standalone utility: preserves the ticket's current `#<stage>` label.

## Shared Contracts
Load before executing:
- `sectile-lite contract tracker`
- `sectile-lite contract session`
- `sectile-lite contract pr-policy`

Read customisations (`<workspace>/.sectile-lite/create-pr.md`, `~/.config/sectile-lite/create-pr.md`). Support `customize` / `customize team`.

## Goal
Publish the current task branch as a clean pull/merge request (draft if creating new, preserving ready state if existing) and record its URL on the ticket via `sectile-lite link-pr` without changing its stage.

## Read first
- `sectile-lite get <key> --cwd "."` (if a ticket key is provided or inferable from the branch).
- Current branch, full diff against `origin/<default-branch>`, and existing PRs for the branch.

## Steps
1. **Verify branch & checks**: confirm we are not on the default branch, fetch `origin`, integrate missing commits from `origin/<default-branch>`, and run build/lint/tests. Fix failures before pushing.
2. **Push safely** per `pr-policy` (`git push -u origin <branch>` or plain `git push` / `--force-with-lease` after rebase).
3. **Create or update PR/MR**:
   - Look up an existing open PR/MR for `<branch>` (`gh pr view` / `glab mr view`).
   - If absent, create a **draft** PR/MR (`gh pr create --draft` / `glab mr create --draft`). If present, update description while preserving draft/ready state.
4. **Record PR on ticket**: run `sectile-lite link-pr <key> <pr-url>` and `sectile-lite state update <key> --patch '{"mr": "<pr-url>"}'`. Do **not** call `sectile-lite stage`.

## Do not
- Do not advance the ticket's `#<stage>` label.
- Do not create duplicate PRs or publish on failing checks.
- Do not merge, approve, or delete branches/worktrees.

## Report
- PR/MR URL and branch.
- Validation command output.
- Confirmation that the ticket stage was preserved.
- End with the mandatory `### 📋 Status Update` block.
