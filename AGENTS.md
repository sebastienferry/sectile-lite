# Sectile Lite Maintainer Guide

This repository contains the multi-tracker, multi-host **Sectile Lite** plugin for **Antigravity** and **Codex** (with a bonus Claude Code manifest), licensed under MIT.

## Core Principles

- **English-only production**: All code, identifiers, comments, docstrings, skill instructions, documentation, ADRs, and commit messages must be authored strictly in English.
- **Zero external runtime dependencies**: The Python package under `lib/sectile_lite/` and `bin/sectile-lite` must use only the Python 3.9+ standard library.
- **Host portability**: Skills live in `skills/sectile-lite-*/SKILL.md` and interact with trackers exclusively through the `sectile-lite` CLI rather than host-specific MCP connectors. Shared contracts live in `references/` and are exposed via `sectile-lite contract <name>` so symlinked skills always find them.
- **Safety boundaries**: Never print, copy, or store tokens/credentials. Never force-push or merge pull requests autonomously. Never modify user home directories during automated tests.

## Repository Layout

- `bin/sectile-lite` — Executable CLI entrypoint resolving `lib/` via symlink-safe path resolution.
- `lib/sectile_lite/` — Core library (`models.py`, `config.py`, `state.py`, `scout.py`, `board_server.py`, `cli.py`, and `trackers/`).
- `references/` — Shared workflow contracts (`tracker-contract.md`, `workspace-contract.md`, `session-contract.md`, `pr-policy.md`, `ticket-scout.md`).
- `skills/sectile-lite-*/` — 14 workflow and workstation skills (`SKILL.md` + `board.html`).
- `scripts/install.sh` — Cross-host installer for Antigravity, Codex, and `~/.local/bin`.
- `plugin.json`, `.codex-plugin/plugin.json`, `.claude-plugin/plugin.json` — Host manifests.
- `docs/` — User guide, tracker reference, and ADRs.
- `tests/` — Standard library `unittest` suite.

## Development & Verification

Run the full test suite before committing:

```bash
python3 -m unittest discover -s tests -v
bash -n scripts/install.sh
./bin/sectile-lite --help
```

## Versioning & Manifests

Keep the semantic version `X.Y.Z` synchronized across:
- `lib/sectile_lite/__init__.py` (`__version__`)
- `plugin.json` (`version`)
- `.codex-plugin/plugin.json` (`version`)
- `.claude-plugin/plugin.json` (`version`)
- `skills/sectile-lite-board/board.html` (footer version)
- `CHANGELOG.md`
