---
name: sectile-lite-board
description: "Serve the multi-tracker Sectile Board locally on 127.0.0.1 for GitHub, Linear, or Local Markdown tickets, and process queued board moves and session starts."
---
# Sectile Board

## Shared Contracts
Load before executing:
- `sectile-lite contract tracker`
- `sectile-lite contract session`

Read customisations (`<workspace>/.sectile-lite/board.md`, `~/.config/sectile-lite/board.md`). Support `customize` / `customize team`.

## Goal
Serve the interactive multi-tracker Sectile Board (`board.html`) on `http://127.0.0.1:<port>/`, refresh tickets from the configured tracker (`github`, `linear`, or `local`), and process queued actions from `~/.local/state/sectile-lite/actions/pending/`.

## Read first
- Argument: optional filter query or `--port <port>` (default `8765`), or `refresh` to force tracker reload.
- `sectile-lite config show --cwd "."`.

## Steps
1. **Check if a board server is already running** on the target port (`curl -sS http://127.0.0.1:8765/health`). If running for a different port/project, pick the next free port (`8766`, etc.).
2. **Refresh tickets and start the server in the background**:
   - Run `sectile-lite board --cwd "." --port <port> --refresh` (use `--auto-apply` if the user wants drag-and-drop moves applied immediately for GitHub/Linear; Local Markdown applies moves immediately by default).
   - Verify `/health` returns `{"ok": true, ...}`.
3. **Open or link the board**:
   - In **Antigravity**, if the user asks to view it or a browser subagent is appropriate, offer or open `http://127.0.0.1:<port>/`; always provide the clickable URL.
   - In **Codex**, print `http://127.0.0.1:<port>/` clearly.
4. **Serve queued board actions** while this session remains active:
   - Poll or inspect `sectile-lite state actions list --bucket pending`.
   - For each action: claim it (`sectile-lite state actions claim <id>`).
   - For `move`: run `sectile-lite stage <ticket> <stage>` and close the action (`sectile-lite state actions close <id> --result applied` or `failed: <err>`).
   - For `start`: delegate to `sectile-lite-dispatch` with the action's `ticket` and `skill`/`command`, then close the action (`started` or `queued`).

## Do not
- Do not bind the board server to any address other than `127.0.0.1`.
- Do not expose tokens or credentials to the browser UI.
- Do not silently drop failed actions; record `failed: <reason>` on close and report it.

## Report
- Board URL (`http://127.0.0.1:<port>/`), active tracker, and project.
- Ticket count loaded and any pending/applied board actions.
- End with the mandatory `### 📋 Status Update` block.
