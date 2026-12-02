# Tracker Access & Local State Contract

Sectile Lite runs without a Sectile server or database. The active issue tracker (`github`, `linear`, or `local` Markdown) is the source of truth for tickets, and **all tracker reads and writes go through the `sectile-lite` CLI** (`sectile-lite` in `PATH`, or `<plugin-root>/bin/sectile-lite`).

## Resolving the CLI

1. Prefer `sectile-lite` if available on `PATH`.
2. Otherwise resolve `<plugin-root>/bin/sectile-lite` relative to the skill directory or installed plugin path (`~/.gemini/config/plugins/sectile-lite/bin/sectile-lite`).
3. Always pass `--cwd "<repo-or-task-dir>"` when invoking from a worktree or subdirectory outside the repository root so `.sectile-lite.json` is discovered accurately.

## Never Bypass Sectile Lite Rules

- Never call a full Sectile MCP server tool (even if one is connected in the session): Sectile Lite manages stages via `#<stage>` labels and CLI commands only.
- Never print, copy, or store tokens or credential files (`GITHUB_TOKEN`, `LINEAR_API_KEY`, `~/.config/gh/`, `~/.config/linear/`).
- If a tracker write fails after one retry, preserve all local code/specification work, report the exact pending write (stage label or comment text), and let the owner apply it manually.

## Tool Mapping

When a workflow step references a conceptual operation, execute the corresponding CLI command:

| Conceptual Operation | CLI Command |
| --- | --- |
| Read configuration | `sectile-lite config show` |
| Run diagnostics | `sectile-lite doctor` |
| List tickets (uses cache if fresh) | `sectile-lite list [--query "..."] [--refresh]` |
| Read full ticket + comments | `sectile-lite get <key>` |
| Mark the next step in progress (e.g. `#specified` → `#implementing`) | `sectile-lite start <key> [--from-stage <stage>]` |
| Advance stage + optional report comment | `sectile-lite stage <key> <stage> [--comment-file <path>]` |
| Post intermediate comment (auto-splits >30k chars) | `sectile-lite comment <key> --body-file <path>` |
| Record PR/MR link on ticket | `sectile-lite link-pr <key> <pr-url>` |
| Update ticket description | `sectile-lite update-description <key> --body-file <path>` |
| Create a new ticket | `sectile-lite create "<title>" --body-file <path>` |
| Apply approved triage updates | `sectile-lite triage <key> [--priority P] [--cycle C] [--comment "..."]` |
| Update local worktree/session metadata | `sectile-lite state update <key> --patch '<json>'` |

## Stage Labels & Verification

- The six canonical stages are: `#new`, `#clarified`, `#specified`, `#implemented`, `#reviewed`, `#finished`. A canonical label means the stage is **complete**.
- While a step runs, the ticket carries its **in-progress label** instead: `#clarifying` (from `#new`), `#specifying` (from `#clarified`), `#implementing` (from `#specified`), `#reviewing` (from `#implemented`), `#handing-off` (from `#reviewed`). It resolves to the stage it started from, so routing is unchanged (`#implementing` still routes to `implement-issue`), and the CLI exposes it as `activeStep`.
- A ticket carries at most one stage or in-progress label; no label means `#new`.
- `sectile-lite start` only writes the in-progress label; it never advances the stage. `sectile-lite stage` always writes a canonical label and clears the in-progress one.
- `sectile-lite stage` automatically re-reads the ticket's labels fresh before replacing every old stage label/alias while preserving all other labels, then reads the ticket back to confirm.
- Never claim a stage transition succeeded unless `sectile-lite stage` returned exit code 0 and the returned JSON shows the expected `stage`.
- Never mutate tracker workflow status columns automatically unless the user explicitly configured or requested it; stage labels own the Sectile Lite workflow.

## Cache & Local State

- Local state lives in `~/.local/state/sectile-lite/tickets.json` (never committed or synced).
- `sectile-lite list` respects `cache.minutes` (default `15`). Pass `--refresh` when fresh tracker data is explicitly required.
- At the end of any ticket stage, update local metadata (`repo`, `worktree`, `branch`, `mr`, `workspace`, `lastStage`) using `sectile-lite state update <key> --patch '...'`.
- Oversized comments (>30,000 characters) are split automatically by `sectile-lite comment` into numbered parts (`**Part 1/N**`). For a final stage report, post preceding parts via `sectile-lite comment` and pass only the final part (or full short report) to `sectile-lite stage --comment-file`.
