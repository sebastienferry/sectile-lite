# Sectile Lite User Guide

## Installing by Host

### Antigravity

`./scripts/install.sh --antigravity --cli` links this repository into `~/.gemini/config/plugins/sectile-lite` and exposes `bin/sectile-lite` in `~/.local/bin/sectile-lite`.

Antigravity automatically discovers `plugin.json` and all 13 `skills/sectile-lite-*/SKILL.md` skills. Restart or start a new conversation and verify with `/sectile-lite-setup check`.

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
- Click **+ New Task** to create a ticket directly in the active tracker.
- Click **Refresh** to reload tickets from GitHub, Linear, or Local Markdown.
- Next-step buttons queue `start` actions and copy `/sectile-lite-<skill> <key>` to your clipboard.
