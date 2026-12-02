---
name: sectile-lite-pickup-issue
description: "Autonomously execute all Sectile Lite stages for one ticket (#new through #reviewed), stopping before merge with a ready PR."
---
# Pickup Issue

Autonomous end-to-end run: current stage -> `reviewed` (stops before merge).

## Shared Contracts
Load before executing:
- `sectile-lite contract all`

Read customisations for `pickup-issue` AND each executed stage (`clarify-issue`, `specify-issue`, `implement-issue`, `adjust-issue`). Support `customize` / `customize team`.

## Goal
Take a single ticket from its current stage through clarification, specification, implementation, testing, and peer adjustment all the way to a ready pull/merge request at `#reviewed`, pausing only if an essential product decision requires owner input.

## Read first
- `sectile-lite get <key> --cwd "."` and `sectile-lite config show --cwd "."`.
- Repository code, conventions, and SDD framework (`speckit` or `openspec`).

## Steps
1. **Inspect ticket & existing work**: read current stage (`new`, `clarified`, `specified`, `implemented`, `reviewed`, `finished`), existing branch/worktree, specifications, and PRs. Verify existing artefacts before skipping any stage.
2. **Prepare isolated worktree & branch**: reuse or create `feat/<key-slug>-<slug>` in its own worktree; never work on the default branch.
3. **Run remaining stages sequentially**. Before each stage, run `sectile-lite start <key>` and set the title's stage segment to the in-progress label; after each `sectile-lite stage`, set it to the completed label (session contract **Stage Lifecycle**). Print progress as one line per finished stage (`✅ #specified → #implemented`) instead of a full Stage Complete block:
   - **If `new`**: run `clarify-issue` rules. If essential product questions remain open, publish the round via `sectile-lite comment`, mark session title `❓ `, ask the owner, and **stop without transitioning**. Otherwise commit/record decisions and advance via `sectile-lite stage <key> clarified`.
   - **If `clarified`**: run `specify-issue` rules (Spec Kit or OpenSpec), commit or record ignored specs, apply `prCreationStage == "specified"` if configured, and advance via `sectile-lite stage <key> specified`.
   - **If `specified`**: run `implement-issue` rules, implement checklist with tests, run build/lint/tests until green, push, open/reuse draft PR, run `sectile-lite link-pr`, and advance via `sectile-lite stage <key> implemented`.
   - **If `implemented`**: run `adjust-issue` rules, integrate `origin/<default-branch>`, self-review and fix findings, re-run checks, push safely, mark PR ready (never merge), and advance via `sectile-lite stage <key> reviewed`.
4. **Update local state** once at completion (`repo`, `worktree`, `branch`, `mr`, `lastStage`).

## Do not
- Do not invent answers to essential product questions; stop and ask (`❓`).
- Do not merge, approve, or clean up the worktree (that belongs to `handoff-issue` after human merge).
- Do not run nested stage session renames or duplicate `### 📋 Status Update` blocks; this outer skill owns the title and final status update.

## Report
- Stages completed and verified (`clarified` -> `specified` -> `implemented` -> `reviewed`), or exact blocker with the in-progress label left in place.
- One **Stage Complete block** for the last stage reached (or **Stage paused**), per the session contract.
- Ready PR URL, test evidence, and next human step (review & merge, then `/sectile-lite-handoff-issue <key>`).
- End with the mandatory `### 📋 Status Update` block.
