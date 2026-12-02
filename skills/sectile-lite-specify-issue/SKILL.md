---
name: sectile-lite-specify-issue
description: "Write an executable specification and task checklist in Spec Kit or OpenSpec before any code, transitioning #clarified to #specified."
---
# Specify Issue

Stage: `clarified` -> `specified`.

## Shared Contracts
Load before executing:
- `sectile-lite contract tracker`
- `sectile-lite contract workspace`
- `sectile-lite contract session`
- `sectile-lite contract pr-policy`

Read customisations (`<workspace>/.sectile-lite/specify-issue.md`, `~/.config/sectile-lite/specify-issue.md`). Support `customize` / `customize team`.

## Goal
Produce a complete, verifiable specification separating behaviour and acceptance criteria from technical design and implementation tasks before writing code.

## Read first
- `sectile-lite get <key> --cwd "."` and clarification decisions (`docs/clarifications/<key-slug>.md` or published rounds).
- `sectile-lite config show --cwd "."` for workspace and SDD framework (`speckit` or `openspec`).
- `notes/<key-slug>.md` if present.

## Steps
Before step 1, start the step per the session contract's **Stage Lifecycle**: run `sectile-lite start <key>` (`#clarified` → `#specifying`, skipped if already `#specifying`) and set the session title to `<key> · #specifying · <title>`.

1. **Prepare worktree & workspace**: reuse assigned work branch/worktree (create `feat/<key-slug>-<slug>` only if none exists; never write on default branch). Prepare specification workspace per `workspace-contract`.
2. **Author SDD artefacts**:
   - **Spec Kit** (`specs/<key-slug>-<slug>/`): write `spec.md` (prioritised user stories, functional requirements, Given/When/Then acceptance criteria), `plan.md` (architecture, contracts, target files), and `tasks.md` (ordered implementation + test plan).
   - **OpenSpec** (`openspec/changes/<key-slug>-<slug>/`): write `proposal.md`, `design.md`, `tasks.md`, and `specs/<capability>/spec.md`; validate with `openspec validate <change-id> --strict` if available.
3. **Commit & optional PR**:
   - Check `git check-ignore -q`; commit artefacts if tracked (`docs(spec): specify <key>`), otherwise include full requirements in the stage report and defer PR creation to `implemented`.
   - Follow `prCreationStage == "specified"` and `pushStageCommits` per `pr-policy`.
4. **Transition & state**:
   - Append summary to `notes/<key-slug>.md`.
   - Run `sectile-lite stage <key> specified --comment-file <tmp>` (and `sectile-lite link-pr` if a draft PR was created).
   - Update local state via `sectile-lite state update`.

## Do not
- Do not decide questions left open by clarification; mark them open and block if critical.
- Do not mix implementation details into the behaviour `spec.md` file.
- Do not implement production code at this stage.

## Report
- Written specification file paths and committed vs git-ignored status.
- Branch / draft PR URL (if created) and any open items.
- The **Stage Complete block** from the session contract (or **Stage paused** if the stage did not transition), naming the next step (`/sectile-lite-implement-issue <key>`).
- End with the mandatory `### 📋 Status Update` block.
