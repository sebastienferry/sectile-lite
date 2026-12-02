---
name: sectile-lite-pickup-issues
description: "Sequentially process a batch of tickets autonomously in one shared worktree and branch, producing one combined PR at #reviewed."
---
# Pickup Issues (Batch)

Autonomous batch run: `<key1> <key2> ...` -> `reviewed` (stops before merge).

## Shared Contracts
Load before executing:
- `sectile-lite contract all`

Read customisations for `pickup-issues` AND each stage skill. Support `customize` / `customize team`.

## Goal
Process an ordered list of tickets sequentially inside a single dedicated batch worktree and branch, advancing each ticket through clarify, specify, and implement, then running one combined peer adjustment and ready PR across the whole batch.

## Read first
- Ordered list of ticket keys passed as arguments; fetch each via `sectile-lite get <key> --cwd "."`.
- `sectile-lite config show --cwd "."`.

## Steps
1. **Create or reuse one shared batch worktree & branch** (e.g. `feat/batch-<first-key>-<count>`). Never work on the default branch.
2. **Process each ticket in exact order**:
   - Run clarification (`clarify-issue`), specification (`specify-issue`), and implementation (`implement-issue`) on the shared branch, marking each ticket's step in progress before it runs (`sectile-lite start <key>`) and transitioning each completed stage on its respective ticket (`sectile-lite stage <key> ...`).
   - If any ticket blocks on an essential product question, preserve all completed work, report which tickets finished vs blocked, and stop safely.
3. **Combined adjustment & PR**:
   - Once all tickets in the batch are implemented, integrate `origin/<default-branch>`, review the full combined diff, re-run build/lint/tests, push safely, and open/update **one combined PR** marked ready.
   - Link the combined PR on every ticket in the batch (`sectile-lite link-pr <key> <pr-url>`) and transition each implemented ticket to `reviewed` (`sectile-lite stage <key> reviewed --comment-file <tmp>`).

## Do not
- Do not merge or clean the shared batch worktree until every ticket in the batch is handed off.
- Do not claim blocked or skipped tickets as completed.

## Report
- Per-ticket status table (stage reached, PR link, blockers).
- Combined PR URL and full verification output.
- End with the mandatory `### 📋 Status Update` block.
