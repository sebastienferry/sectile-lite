# Ticket Scout Contract

The ticket scout answers one question: which ticket should the user work on next, and with which command. `sectile-lite-next` and `sectile-lite-daily` both use it, so they always recommend the same thing. The scout is read-only: it never writes to the tracker, the configuration or the local state.

## Two layers

1. **The ranking, in the CLI.** `sectile-lite next` ranks the tickets deterministically and returns JSON (add `--format markdown` for the 🧭 Next block alone). It reads the cache when it is fresh, otherwise the tracker in memory only: the daily brief owns the cache and compares the tracker with it to tell what moved.
2. **The judgment, in the calling skill.** What a tracker query cannot tell, the skill adds on top, before the ranked tickets:
   - sessions waiting on the user (an open question, a `⏸ Stage paused` block, a `✅ Stage complete` block whose next step has not started);
   - pull requests waiting on the user's review;
   - comments since `lastRunAt` that mention the user or ask them a question (`sectile-lite get <key>` only for the tickets updated since then).

   Each becomes an **attention** item, with the gesture to make ("answer the question in <session>", "review <PR link>"). A ticket session waiting on the user is capacity lost, so attention items always come first.

When the host can run a read-only subagent (Antigravity `invoke_subagent`, a Codex worker), the skill may delegate both layers to it so the tracker reads stay out of the master session's context. Otherwise it runs them itself.

## Calling the CLI

```bash
sectile-lite next --cwd "." [--count N] [--query Q] [--refresh] \
  [--running KEY ...] [--queued KEY ...] [--me ID ...] [--format json|markdown]
```

- Pass `--running` and `--queued` whenever the session knows its ticket sessions (the daily master session, a dispatcher), even empty (`--running --queued`). Without them, `sessionsKnown` is false and a listed ticket may already be running: say so.
- `--me` (or `me` in `daily.json`) sets the user's assignee ids or names; tickets assigned to someone else are set aside.
- Settings come from `~/.config/sectile-lite/daily.json`: `ranking`, `recommendations` (the default count, 3), `staleDays` (5) and `workHours`.

## Ranking

A ticket is a candidate when it is not finished, not done, not running and not queued. It is set aside ("not today", with the reason) when its cycle or milestone has not started, or when it is assigned to someone else. The candidates are ordered by the criteria of `ranking`, first one first; by default:

| Criterion | First |
| --- | --- |
| `blocking` | A ticket labelled `blocker`, `blocking` or `blocks-others`. |
| `due` | A due date, or the end of its cycle or milestone, today, tomorrow or overdue; the earliest first. |
| `in-flight` | Finish before starting: `#reviewed`, then `#implemented`, `#specified`, `#clarified`, `#new`. Within a stage, a ticket without an update for `staleDays` comes first. |
| `priority` | Urgent, then High, Medium, Low. |
| `source` | The order the tracker returned. |

Outside `workHours`, or in their last hour, `in-flight` moves first and a recommendation that would start new work says to finish what is in flight instead.

A ticket on an in-progress step label (`#implementing`, ...) whose session is not running is a **resume** recommendation: its command resumes the step it stopped in. Its stage, for the command, is the one the step starts from:

| Stage | Command |
| --- | --- |
| `#new` (or none) | `/sectile-lite-clarify-issue <key>` |
| `#clarified` | `/sectile-lite-specify-issue <key>` |
| `#specified` | `/sectile-lite-implement-issue <key>` |
| `#implemented` | `/sectile-lite-adjust-issue <key>` |
| `#reviewed` | `/sectile-lite-handoff-issue <key>` |

## Output

The CLI returns `recommendations` (`rank`, `kind` (`start` or `resume`), `key`, `url`, `label`, `title`, `skill`, `command`, `reason`), `notToday` (`key`, `reason`), `more` (candidates beyond the count), `sessionsKnown`, `withinWorkHours`, `read` (`cache` or `tracker`) and `markdown`, the ready 🧭 Next block. The skill shows the attention items, then that block, keys as links.

## Do not

- Do not write anything while scouting: no tracker write, no `daily.json`, no `tickets.json`.
- Do not recommend a finished, running or queued ticket, or one the CLI did not return.
- Do not reorder the CLI's ranking by hand, except to apply a customisation rule the user or team wrote, and name it when you do.
