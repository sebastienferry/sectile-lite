# Host Session, Customisation & Status Contract

Sectile Lite adapts cleanly to both **Antigravity** and **Codex** (as well as terminal/CLI hosts) without ever blocking ticket work on optional UI capabilities.

## Session Title & Links

- Once the ticket is identified, format the session title as `<status-emoji><key> · #<stage-label> · <title>`, where `<stage-label>` is exactly the ticket's current Sectile label (e.g., `ENG-42 · #implementing · Add OAuth login`, `✅ ENG-42 · #implemented · Add OAuth login`, `❓ #47 · #clarifying · Fix cache TTL`).
  - While a step runs, the label is its in-progress label (`#clarifying`, `#specifying`, `#implementing`, `#reviewing`, `#handing-off`), set by `sectile-lite start <key>`.
  - When the step ends, update the title to the completed stage label returned by `sectile-lite stage` (`#clarified`, `#specified`, `#implemented`, `#reviewed`, `#finished`).
  - The title must always match the tracker label, so a person scanning sessions and the board sees the same thing.
- Status emoji prefixes:
  - No prefix while actively running.
  - `❓ ` right before stopping with open questions for the user; remove when work resumes.
  - `✅ ` when the skill reaches its goal.
  - `❌ ` when blocked on an unresolvable failure.
- Nested runs inside `sectile-lite-pickup-issue` or `sectile-lite-pickup-issues`: the outer skill owns the session title and status block, and updates the `#<stage-label>` segment at every step start and end.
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

## Stage Lifecycle (every stage skill)

1. **Start**: right after identifying the ticket and checking preconditions, run `sectile-lite start <key>` and set the session title to the returned in-progress label. Skip it when the ticket is already on that in-progress label (resumed session). If the call fails, continue the work and mention the pending label write in the report.
2. **Stop without finishing** (open questions `❓`, blocker `❌`): leave the in-progress label in place; it tells readers the step started and is not done.
3. **Finish**: `sectile-lite stage <key> <completed-stage>` replaces the in-progress label. Then emit the **Stage Complete block** below.

### Stage Complete block

Every stage skill's final report (when the stage transitioned) contains this block right before the Status Update block:

```markdown
### ✅ Stage complete: #<from-stage> → #<to-stage>

- **Ticket**: [<key>](<url>) is now `#<to-stage>`.
- **Next step**: `/<next-skill> <key>` (<one-line description of what it will do>).
- **Who acts**: <"Agent: run the next step now?" | "You: <human action, e.g. review and merge the PR>">
```

Next-step mapping: `#clarified` → `/sectile-lite-specify-issue`; `#specified` → `/sectile-lite-implement-issue`; `#implemented` → `/sectile-lite-adjust-issue`; `#reviewed` → human review and merge, then `/sectile-lite-handoff-issue`; `#finished` → none (write `Next step: none, the ticket is done`).

- Inside `sectile-lite-pickup-issue` / `pickup-issues`, nested stages do not print this block or ask; the outer skill chains to the next stage and prints one block for the last stage reached.
- When the stage did **not** transition (questions or blocker), replace the block with `### ⏸ Stage paused: #<in-progress-label>` stating what is needed to resume and the exact command to resume (`/<same-skill> <key>`).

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
