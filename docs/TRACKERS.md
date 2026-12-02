# Trackers & Configuration Reference

## `.sectile-lite.json` Examples

### GitHub Issues

```json
{
  "tracker": {
    "type": "github",
    "github": {
      "repo": "owner/repo",
      "host": "github.com",
      "defaultQuery": "is:open"
    }
  },
  "prCreationStage": "implemented",
  "pushStageCommits": false
}
```

Prerequisites: `gh` CLI installed and authenticated (`gh auth login`). If `repo` is omitted, Sectile Lite infers `owner/repo` from `git remote get-url origin`.

### Linear

```json
{
  "tracker": {
    "type": "linear",
    "linear": {
      "workspace": "acme",
      "team": "ENG",
      "apiKeyEnv": "LINEAR_API_KEY",
      "defaultQuery": ""
    }
  }
}
```

Prerequisites: either `linear` CLI authenticated (`linear auth login`) or `$LINEAR_API_KEY` exported in the environment. PR links are attached natively as Linear sidebar attachments (`attachmentCreate`).

### Local Markdown Tasks

```json
{
  "tracker": {
    "type": "local",
    "local": {
      "dir": "tasks",
      "prefix": "TASK",
      "defaultStatus": "Todo"
    }
  }
}
```

Shorthand form is also supported:

```json
{
  "tracker": {
    "type": "local",
    "dir": "tasks",
    "prefix": "TASK"
  }
}
```

#### Local Task File Format

Files are stored as `<dir>/<PREFIX>-<NNN>-<slug>.md`:

```markdown
---
id: TASK-001
title: "Add OAuth2 login"
stage: new
status: Todo
priority: High
type: Feature
labels: ["#new", "auth"]
assignee: ""
cycle: ""
dueDate: ""
prs: []
created: "2026-11-29T09:00:00Z"
updated: "2026-11-29T09:00:00Z"
---

Problem description and acceptance criteria.

## Comments

### Sectile · clarified — 2026-11-29T10:15:00Z

Settled decisions from round 1.
```

## CLI Subcommands

- `sectile-lite config show`
- `sectile-lite config init --scope <project|global> --type <github|linear|local> ...`
- `sectile-lite doctor`
- `sectile-lite list [--query Q] [--updated-since ISO] [--limit N] [--refresh]`
- `sectile-lite get <key> [--no-comments]`
- `sectile-lite start <key> [--from-stage STAGE]`: mark the step that starts from the current stage as in progress (`#specified` → `#implementing`) without advancing the stage
- `sectile-lite stage <key> <stage> [--comment TEXT | --comment-file PATH]`: complete a stage (writes the canonical label and clears any in-progress label)
- `sectile-lite comment <key> (--body TEXT | --body-file PATH)`
- `sectile-lite link-pr <key> <pr-url> [--title TITLE]`
- `sectile-lite update-description <key> (--body TEXT | --body-file PATH)`
- `sectile-lite create <title> [--body TEXT | --body-file PATH] [--priority P] [--label L]`
- `sectile-lite triage <key> [--priority P] [--cycle C] [--comment TEXT]`
- `sectile-lite state show | update <key> --patch JSON | actions list/claim/close`
- `sectile-lite board [--port 8765] [--refresh] [--auto-apply | --queue-moves]`
- `sectile-lite contract <tracker|workspace|session|pr-policy|all>`
