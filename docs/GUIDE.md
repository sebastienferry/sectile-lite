# Sectile Lite User Guide

## Installing by Host

### Antigravity

`./scripts/install.sh --antigravity --cli` links this repository into `~/.gemini/config/plugins/sectile-lite` and exposes `bin/sectile-lite` in `~/.local/bin/sectile-lite`.

Antigravity automatically discovers `plugin.json` and all 14 `skills/sectile-lite-*/SKILL.md` skills. Restart or start a new conversation and verify with `/sectile-lite-setup check`.

### Codex

`./scripts/install.sh --codex --cli` links every `skills/sectile-lite-*` directory into `~/.codex/skills/` and `bin/sectile-lite` into `~/.local/bin/sectile-lite`.

Because every skill carries the `sectile-lite-` prefix, existing skills in `~/.agents/skills/` (such as `clarify-issue`) never collide.

### Claude Code (Optional)

You can also load this repository directly in Claude Code:

```bash
claude --plugin-dir /path/to/sectile-lite
```

## Configuration Hierarchy

Sectile Lite resolves configuration in order (highest priority first):

1. Explicit CLI flags (`--tracker`, `--config`, `--cwd`)
2. Nearest `.sectile-lite.json` walking upward from `--cwd` up to the Git repository root
3. Global `~/.config/sectile-lite/config.json` (or `$XDG_CONFIG_HOME/sectile-lite/config.json`)
4. Built-in defaults (`local` tracker in `./tasks`, `cache.minutes = 15`, `prCreationStage = "implemented"`)

Switching `tracker.type` in `.sectile-lite.json` isolates settings to that tracker type so keys from another tracker never leak across projects.

## Local Board

Start the local multi-tracker board:

```bash
sectile-lite board --refresh --port 8765
```

Open `http://127.0.0.1:8765/` in your browser:
- Drag cards across the 6 stage columns (`new`, `clarified`, `specified`, `implemented`, `reviewed`, `finished`).
- A dashed `▶ #implementing`-style tag means that step is running in a ticket session; the card stays in the column of the stage the step started from until the step completes.
- Click **+ New Task** to create a ticket directly in the active tracker.
- Click **Refresh** to reload tickets from GitHub, Linear, or Local Markdown.
- Next-step buttons queue `start` actions and copy `/sectile-lite-<skill> <key>` to your clipboard.

## What to Work on Next

`/sectile-lite-next` (or "what's next" in the `🧭 DAILY` session) recommends the tickets to work on now, each with its reason and command, then starts the one you pick. The ranking comes from the read-only CLI command, which you can also run yourself:

```bash
sectile-lite next --format markdown
sectile-lite next --count 5 --running ENG-42 --queued ENG-50
```

It puts first what blocks others (a `blocker` label), then what is due by tomorrow, then work already in flight (furthest stage first, stale tickets first), then priority. Set `ranking`, `recommendations`, `staleDays`, `workHours` and `me` (your assignee ids or names) in `~/.config/sectile-lite/daily.json` to tune it. It never writes to the tracker or the local cache; see `sectile-lite contract scout`.

## Following a Ticket's Progress

A ticket always carries exactly one Sectile label, and every ticket session shows that same label in its title (`ENG-42 · #implementing · Add OAuth login`), so the tracker, the board, and the session list agree.

| Label while the step runs | Skill | Label once the step is complete | What comes next |
| --- | --- | --- | --- |
| `#clarifying` | `/sectile-lite-clarify-issue` | `#clarified` | `/sectile-lite-specify-issue` |
| `#specifying` | `/sectile-lite-specify-issue` | `#specified` | `/sectile-lite-implement-issue` |
| `#implementing` | `/sectile-lite-implement-issue` | `#implemented` | `/sectile-lite-adjust-issue` |
| `#reviewing` | `/sectile-lite-adjust-issue` | `#reviewed` | You review and merge the PR, then `/sectile-lite-handoff-issue` |
| `#handing-off` | `/sectile-lite-handoff-issue` | `#finished` | Nothing: the ticket is done |

- When a step ends, the session prints a `✅ Stage complete: #<from> → #<to>` block with the next command and who acts.
- When a step stops on open questions (`❓`) or a blocker (`❌`), the in-progress label stays and the session prints a `⏸ Stage paused` block with the command to resume.
