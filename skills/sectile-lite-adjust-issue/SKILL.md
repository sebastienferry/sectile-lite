---
name: sectile-lite-adjust-issue
description: "Peer-review the branch against the spec and default branch, fix findings, update the PR and mark it ready without merging, transitioning #implemented to #reviewed."
---
# Adjust Issue

Stage: `implemented` -> `reviewed`.

## Shared Contracts
Load before executing:
- `sectile-lite contract tracker`
- `sectile-lite contract workspace`
- `sectile-lite contract session`
- `sectile-lite contract pr-policy`

Read customisations (`<workspace>/.sectile-lite/adjust-issue.md`, `~/.config/sectile-lite/adjust-issue.md`). Support `customize` / `customize team`.

## Goal
Deliver a clean, up-to-date, reviewer-ready pull/merge request with all review findings fixed, documentation updated, and checks verified green after integrating the remote default branch.

## Read first
- `sectile-lite get <key> --cwd "."`.
- Specification and clarification baseline.
- Full diff against `origin/<default-branch>` after `git fetch origin`.
- Existing PR/MR comments and review feedback (`gh pr view` / `glab mr view`).

## Steps
Before step 1, start the step per the session contract's **Stage Lifecycle**: run `sectile-lite start <key>` (`#implemented` → `#reviewing`, skipped if already `#reviewing`) and set the session title to `<key> · #reviewing · <title>`.

1. **Verify existing PR/MR**: confirm a PR/MR exists for the branch (open, or already merged by human). Never create a new PR during adjustment.
2. **Integrate base commits**: fetch `origin` and rebase onto (or merge, per repo policy) `origin/<default-branch>` so the branch is never behind default.
3. **Peer review & fix**: audit the full diff against the specification for correctness, security, edge cases, missing tests, and affected docs. Fix actionable findings now.
4. **Re-verify checks**: re-run build, static analysis, and full tests on the final integrated state.
5. **Push & mark ready**:
   - Commit fixes with conventional messages (never force-add ignored spec files).
   - Push safely per `pr-policy` (`git push` or `git push --force-with-lease` after rebase; never unguarded `--force`).
   - Update PR/MR description with summary, reviewer focus points, and test checklist; mark ready (`gh pr ready` / `glab mr update --ready`).
6. **Transition & state**:
   - Append notes to `notes/<key-slug>.md`.
   - Run `sectile-lite stage <key> reviewed --comment-file <tmp>`.
   - Update local state via `sectile-lite state update`.

## Do not
- Do not merge, approve, or close the ticket/PR.
- Do not create a new PR during adjustment.
- Do not mark a PR ready while checks are red or the branch is behind `origin/<default-branch>`.

## Report
- Review findings and fixes applied.
- Ready PR/MR URL and replayable test checklist.
- The **Stage Complete block** from the session contract (or **Stage paused** if the stage did not transition), naming the next step: the human reviews and merges the PR, then `/sectile-lite-handoff-issue <key>`.
- End with the mandatory `### 📋 Status Update` block.
