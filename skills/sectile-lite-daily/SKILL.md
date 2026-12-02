---
name: sectile-lite-daily
description: "Run your morning brief across GitHub, Linear, or Local Markdown tickets (Needs me, Triage, In flight, Moved, Next) and orchestrate ticket sessions for the day."
---
# Daily Brief

## Shared Contracts
Load before executing:
- `sectile-lite contract tracker`
- `sectile-lite contract session`
- `sectile-lite contract scout`

Read customisations (`<workspace>/.sectile-lite/daily.md`, `~/.config/sectile-lite/daily.md`). Support `customize` / `customize team`.

## Goal
Produce a concise, actionable morning brief from the configured tracker (`github`, `linear`, or `local`), propose triage updates, recommend the next tickets to run, and act as the day's orchestrator (`🧭 DAILY · <YYYY-MM-DD>`) via `sectile-lite-dispatch` and `sectile-lite-board`.

## Read first
- `~/.config/sectile-lite/daily.json` (if present; defaults: `limit: 3`, `next: 5`, `staleDays: 5`, `ranking: ["blocking", "due", "in-flight", "priority", "source"]`).
- `sectile-lite config show --cwd "."`.
- Argument: `configure` (edit `daily.json` sources), `dry-run` (brief only, no triage writes, no `lastRunAt` update, no launches), or explicit ticket keys to start after the brief.
- Previous snapshot in `sectile-lite state show` to detect what moved since `lastRunAt`.

## Steps
1. **Title session** `🧭 DAILY · <YYYY-MM-DD>` if host supports session renaming.
2. **Load or configure sources**: if `daily.json` is missing or `configure` was passed, ask once for queries/sources, triage query (optional), `limit`, `next`, and `staleDays`; test queries via `sectile-lite list` and write `daily.json` only after confirmation.
3. **Fetch tickets**: run `sectile-lite list --cwd "." --refresh` (or incrementally with `--updated-since <lastRunAt>` when supported). Read comments (`sectile-lite get <key>`) only for tickets updated since `lastRunAt` or in active flight.
4. **Assemble brief sections**:
   - **Needs me**: comments/questions waiting on the user, open PR reviews, waiting dispatched sessions.
   - **Triage** (max 3 proposals): newcomers outside active sprint/cycle or needing priority adjustment, each with a concrete reason.
   - **In flight**: `#clarified`, `#specified`, `#implemented`, `#reviewed` tickets with PR links and staleness flag (`> staleDays`).
   - **Moved since last brief**: stage/status/assignee changes compared to previous `tickets.json`.
   - **Next**: up to `next` tickets ranked by the ticket scout (`sectile-lite next --cwd "." --count <next> --running <keys> --queued <keys>`, see the scout contract), after what waits on the user, each with its reason and `/sectile-lite-<skill> <key>` command.
5. **Approve & apply triage** (skip in `dry-run`): ask once for batch approval, then apply each approved item with `sectile-lite triage <key> [--priority ...] [--cycle ...] --comment "Daily triage: <reason>"`.
6. **Start selected tickets**: hand user-picked tickets to `sectile-lite-dispatch`, respect `limit`, update `lastRunAt` in `daily.json` (outside `dry-run`), and process any pending local board actions (`sectile-lite state actions list`).
7. **Stay orchestrator**: end every reply with a **🧭 Next** recommendation: user attention items first, then the scout's ranking (`recommendations` tickets, 3 by default). Ask the scout again when something changed (a session reported, a board action was applied, a slot freed) and reuse its last list otherwise. "What's next" (or `/sectile-lite-next`) asks the scout alone, without a full brief; "brief" or "refresh" reruns steps 3 to 6.

## Do not
- Do not perform ticket coding/specification work directly inside the daily session.
- Do not apply triage mutations without user approval.
- Do not start sessions the user did not select or agree to.

## Report
- Brief sections (`Needs me`, `Triage`, `In flight`, `Moved`, `Next`) with clickable ticket links.
- Applied triage updates and any failures.
- **🧭 Next** recommendation.
- End with the mandatory `### 📋 Status Update` block.
