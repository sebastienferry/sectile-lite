# Specifications Workspace Contract

Ticket specification artefacts live in the configured **ticket workspace** (`workspace` in `~/.config/sectile-lite/config.json` or `.sectile-lite.json`) when configured, keeping code branches focused on code.

## Workspace Layout

```text
<workspace.path>/
  docs/clarifications/<key-slug>.md   # Clarification rounds and settled decisions
  specs/<key-slug>-<title-slug>/      # Spec Kit (spec.md, plan.md, tasks.md)
  openspec/changes/<key-slug>-<slug>/ # OpenSpec (proposal.md, design.md, tasks.md, specs/)
  notes/<key-slug>.md                 # Working notes across stages
```

Where `<key-slug>` strips any leading `#` (e.g., `47` for `#47`, `ENG-123` for `ENG-123`, `TASK-001` for `TASK-001`).

## Where to Write

1. **Synced Git workspace** (`workspace.sync: true` and `workspace.path` exists):
   - Work in `<workspace.path>/.tasks/worktrees/<key-slug>` on a branch matching the ticket's code branch.
   - Ensure `.tasks/` is listed in `<workspace.path>/.git/info/exclude`.
   - Create or reuse the worktree from the up-to-date default branch (`origin/<default>`) or existing `origin/<branch>`.
2. **Local workspace** (`workspace.sync: false` and `workspace.path` exists):
   - Write directly in `<workspace.path>` on its current branch. Commit locally if it is a Git repository; do not push.
3. **No workspace configured** (or `workspace.path` missing):
   - Write inside the ticket's code worktree and note this in the final report (suggesting `sectile-lite-setup` to configure a dedicated workspace).

## SDD Framework Selection

Determine `specFramework` in order:
1. Explicit invocation flag (`--framework=speckit` or `--framework=openspec`).
2. `workspace.framework` from `sectile-lite config show`.
3. Repository detection in the workspace/worktree: `openspec/` -> `openspec`, `.specify/` or `specs/` -> `speckit`.

## Working Notes (`notes/<key-slug>.md`)

- Read `notes/<key-slug>.md` at the start of every stage if it exists.
- Append a dated section `## <stage> - <YYYY-MM-DD>` summarizing decisions, open items, and links (PR, ticket URL). Never rewrite or delete prior sections.

## Committing, Ignored Artefacts & Review

- Before staging artefacts in Git, check `git -C "<target>" check-ignore -q <path>`. If ignored (dropped artefacts), keep the files locally in the worktree, never run `git add -f`, and publish the full content in the ticket comment.
- Otherwise stage only the ticket's files (`git add <files>`, never `git add -A`) and commit with a conventional message (`docs(spec): clarify <key>`, `docs(spec): specify <key>`).
- In a synced workspace, push with `git -C "<workspace-wt>" push -u origin <branch>` (never force, never push the default branch).
- Always share clickable `file://` links to written Markdown artefacts so the owner can review them directly.
