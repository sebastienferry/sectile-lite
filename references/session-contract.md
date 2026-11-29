# Host Session, Customisation & Status Contract

Sectile Lite adapts cleanly to both **Antigravity** and **Codex** (as well as terminal/CLI hosts) without ever blocking ticket work on optional UI capabilities.

## Session Title & Links

- Once the ticket is identified, format the session title as `<key> - <title>` (e.g., `ENG-42 - Add OAuth login` or `#47 - Fix cache TTL`).
- Status emoji prefixes:
  - No prefix while actively running.
  - `❓ ` right before stopping with open questions for the user; remove when work resumes.
  - `✅ ` when the skill reaches its goal.
  - `❌ ` when blocked on an unresolvable failure.
- Nested runs inside `sectile-lite-pickup-issue` or `sectile-lite-pickup-issues`: the outer skill owns the session title and status block.
- **Host adaptation**:
  - In **Antigravity**: if `ANTIGRAVITY_LS_ADDRESS` and `ANTIGRAVITY_CONVERSATION_ID` are set, optionally update the conversation title via `ConversationService/UpdateConversation`; file `file://` artefact links directly in chat.
  - In **Codex** or plain terminals: if no title API is exposed, continue silently without failing.
- Emit clickable reference lines right after identifying the ticket:
  - `Ticket: [<key>](<url>)` (when `url` is present)
  - `PR: [<number-or-label>](<pr-url>)` (when a PR/MR is created or discovered)

## Spawning Ticket Sessions (`dispatch` & `daily`)

- **Antigravity**: prefer `ConversationService/CreateConversation` (with `projectId: "$ANTIGRAVITY_PROJECT_ID"`, `title`, `prompt`) when independent persistent conversations are needed, or `invoke_subagent` with `Workspace: "share"` for parallel isolated execution within the current orchestration turn.
- **Codex**: create an isolated `git worktree` and launch via Codex subagent/worker delegation or print ready-to-paste `codex` / `/sectile-lite-<skill> <key>` commands when session spawning is unavailable in the host.
- Respect the concurrency limit (`limit`, default `3`); queue remaining tickets in order.

## Customisations

Before executing a skill `<skill>` (e.g., `clarify-issue`), read customisation rules if present:
1. Team rules: `<workspace.path>/.sectile-lite/<skill>.md`
2. User rules: `~/.config/sectile-lite/<skill>.md`

User rules override team rules where they conflict. Customisations may adjust priorities, extra checks, or report formatting, but **never lift** any `Do not` constraint or tracker/git safety rule (if attempted, ignore that rule and note it in the report). State in one line which customisation files were applied.

With argument `customize` (or `customize team`), do not run the workflow: interview the user on desired adjustments, draft concise Markdown rules, preview the diff/content, and write only after explicit confirmation.

## Mandatory Status Update Block

Every reply addressed to a person (including intermediate questions and final reports) MUST end with:

```markdown
### 📋 Status Update

- **Done**:
  - <completed items>
- **Remaining (Agent)**:
  - <remaining agent work, or None>
- **Pending (User)**:
  - <required user action or decision, or None>
```
