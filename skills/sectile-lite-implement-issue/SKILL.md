---
name: sectile-lite-implement-issue
description: "Implement a specified ticket following its task checklist, prove it with real build/lint/test runs, open a draft PR, and transition #specified to #implemented."
---
# Implement Issue

Stage: `specified` -> `implemented`.

## Shared Contracts
Load before executing:
- `sectile-lite contract tracker`
- `sectile-lite contract workspace`
- `sectile-lite contract session`
- `sectile-lite contract pr-policy`

Read customisations (`<workspace>/.sectile-lite/implement-issue.md`, `~/.config/sectile-lite/implement-issue.md`). Support `customize` / `customize team`.

## Goal
Ship the specified behaviour in clean, idiomatic code with automated tests and passing project checks, then open or update a draft pull/merge request.

## Read first
- `sectile-lite get <key> --cwd "."`.
- Specification and `tasks.md` from workspace or worktree (never recreate missing ignored specs from guesswork—stop and report if missing).
- Surrounding repository conventions and real build/lint/test commands.

## Steps
Before step 1, start the step per the session contract's **Stage Lifecycle**: run `sectile-lite start <key>` (`#specified` → `#implementing`, skipped if already `#implementing`) and set the session title to `<key> · #implementing · <title>`.

1. **Worktree check**: confirm we are on the ticket's worktree and non-default branch.
2. **Implement checklist**: work through `tasks.md` in small, buildable increments; add unit/integration tests covering new behaviour and edge cases; never force-add git-ignored spec files (`git add -f`).
3. **Verify**: run real build, static analysis/linters, and test suite; fix in-scope failures until green and capture exact output.
4. **Commit, push & draft PR**:
   - Review `git diff` against the specification.
   - Commit with conventional commits (`feat(...)` / `fix(...)`).
   - Push safely per `pr-policy` (`git push -u origin <branch>` or plain `git push`).
   - Reuse existing PR/MR or create a **draft** PR/MR via `gh pr create --draft` / `glab mr create --draft` (preserve an existing ready PR).
   - Link PR via `sectile-lite link-pr <key> <pr-url>`.
5. **Transition & state**:
   - Append notes to `notes/<key-slug>.md`.
   - Run `sectile-lite stage <key> implemented --comment-file <tmp>`.
   - Update local state (`branch`, `mr`, `lastStage`) via `sectile-lite state update`.

## Do not
- Do not implement on the default branch.
- Do not mark checks green without running them after the final edit.
- Do not merge or mark the PR ready for review at this stage.

## Report
- Files changed and why.
- Exact build, linter, and test command results.
- Draft PR URL.
- The **Stage Complete block** from the session contract (or **Stage paused** if the stage did not transition), naming the next step (`/sectile-lite-adjust-issue <key>`).
- End with the mandatory `### 📋 Status Update` block.
