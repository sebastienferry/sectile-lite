---
name: sectile-lite-next
description: "Recommend which ticket to work on next across GitHub, Linear, or Local Markdown, each with its reason and the command that runs it, ranked as the daily brief ranks them; then start the one you pick. Read-only on the tracker."
---
# Next Tickets

## Shared Contracts
Load before executing:
- `sectile-lite contract scout`
- `sectile-lite contract session`

Read customisations (`<workspace>/.sectile-lite/next.md`, `~/.config/sectile-lite/next.md`). Support `customize` / `customize team`.

## Goal
Tell the user, when they ask, which ticket to work on next and the command that runs it, ranked exactly as `sectile-lite-daily` ranks them, then start the one they pick in a session of its own through `sectile-lite-dispatch`.

## Read first
- Argument, every part optional: a number (how many recommendations), a tracker query, `refresh` to read the tracker even when the cache is fresh, or `customize`.
- The ticket sessions this session started or tracks, when there are any (in the `🧭 DAILY` master session or a dispatcher): which are working, queued, or waiting on the user.

## Steps
1. **Gather what only this session knows** (scout contract, "The judgment"): the sessions waiting on the user and on what, the pull requests waiting on their review, and, for the tickets updated since `lastRunAt` of `daily.json`, the comments that mention or ask them something. In any other session, leave sessions out rather than guess.
2. **Rank** with `sectile-lite next --cwd "." [--count N] [--query Q] [--refresh]`, adding `--running <keys>` and `--queued <keys>` when this session knows its ticket sessions (even empty). When the host can run a read-only subagent, steps 1 and 2 may run there.
3. **Show** the attention items first, each with its gesture, then the CLI's `markdown` block as it is (keys as links), the tickets set aside, and, when `sessionsKnown` is false, one line saying a listed ticket may already be running and that `sectile-lite-daily` keeps track of sessions.
4. **Ask once** which recommendation to act on now, the first one offered first, with "none" as an answer. An attention item is the user's own gesture: say where to make it, start nothing.
5. **Start what the user picked** through `sectile-lite-dispatch` with the picked keys and their commands; its limit and queue apply. In the daily master session, use the dispatch already running.

## Do not
- Do not write to the tracker, `daily.json` or `tickets.json`; only `sectile-lite-dispatch` records the sessions it starts.
- Do not start a session the user did not pick, for a finished ticket, for one already running, or beyond the dispatch limit.
- Do not rank tickets by hand when `sectile-lite next` can run.

## Report
- Attention items, then the 🧭 Next list: each ticket as a link with its label, reason and command; the tickets set aside, with why.
- Where the tickets were read (`cache` or `tracker`), and the sessions started, queued or skipped after a pick.
- End with the mandatory `### 📋 Status Update` block.
