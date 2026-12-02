---
name: sectile-lite-clarify-issue
description: "Analyse a ticket against the codebase, iterate in clarification rounds, and resolve open product questions before moving #new to #clarified."
---
# Clarify Issue

Stage: `new` -> `clarified`.

## Shared Contracts
Load before executing:
- `sectile-lite contract tracker`
- `sectile-lite contract workspace`
- `sectile-lite contract session`
- `sectile-lite contract pr-policy`

Read customisations (`<workspace>/.sectile-lite/clarify-issue.md`, `~/.config/sectile-lite/clarify-issue.md`). Support `customize` / `customize team`.

## Goal
Turn an ambiguous ticket into a settled clarification baseline (`docs/clarifications/<key-slug>.md`) through iterative dialogue until the owner confirms scope or zero open product questions remain in unattended runs.

## Read first
- Ticket details & comments via `sectile-lite get <key> --cwd "."`.
- Existing `docs/clarifications/<key-slug>.md` (in workspace or worktree) and `notes/<key-slug>.md`.
- Target code files and neighbouring features actually inspected in the repository.

## Steps
Before step 1, start the step per the session contract's **Stage Lifecycle**: run `sectile-lite start <key>` (`#new` → `#clarifying`, skipped if already `#clarifying`) and set the session title to `<key> · #clarifying · <title>`.

1. **Identify session**: emit `Ticket: [<key>](<url>)`, inspect existing clarification rounds.
2. **Round 1** (if no report exists yet):
   - Restate the request in two sentences including explicit out-of-scope items.
   - List ambiguities (worst first, only where different readings produce different code).
   - Identify critical dependencies and settle reversible technical choices using existing codebase patterns.
   - Formulate essential product questions with a recommended option for each.
   - Write `docs/clarifications/<key-slug>.md` (commit with `docs(spec): clarify <key> (round 1)` unless `git check-ignore -q` matches).
3. **Round N** (after owner answers):
   - Append `## Round N - answers from the owner (<YYYY-MM-DD>)` to `docs/clarifications/<key-slug>.md` recording settled choices and reversed assumptions.
   - Commit updates with `docs(spec): clarify <key> (round N)` unless git-ignored.
4. **Publish round**:
   - If open product questions remain: publish the full round via `sectile-lite comment <key> --body-file <tmp>`, prefix title with `❓ `, ask the questions, and **stop without transitioning**.
   - Once owner confirms (or zero open product questions remain in unattended `pickup-issue`): write settled decisions into `notes/<key-slug>.md`, handle `prCreationStage == "clarified"` if configured, and transition with `sectile-lite stage <key> clarified --comment-file <tmp>`.
5. **Update local state**: `sectile-lite state update <key> --patch '{"lastStage": {"skill": "clarify-issue", "result": "clarified"}}'`.

## Do not
- Do not transition `new` -> `clarified` while any product question remains open.
- Do not invent answers to essential product questions in unattended runs.
- Do not write production code or technical specification files at this stage.
- Do not discard earlier round sections.

## Report
- Report path (`docs/clarifications/<key-slug>.md`) and commit/local status.
- Current round number, settled decisions, and any numbered open questions.
- The **Stage Complete block** from the session contract (or **Stage paused** if the stage did not transition), naming the next step (`/sectile-lite-specify-issue <key>`).
- End with the mandatory `### 📋 Status Update` block.
