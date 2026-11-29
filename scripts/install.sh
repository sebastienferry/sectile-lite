#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

INSTALL_AGY=0
INSTALL_CODEX=0
INSTALL_CLI=0
USE_COPY=0
UNINSTALL=0
DRY_RUN=0

usage() {
  cat <<'EOF'
Install or uninstall Sectile Lite for Antigravity, Codex, and local CLI PATH.

Usage:
  scripts/install.sh [options]

Targets (default: --all):
  --all            Install CLI + Antigravity plugin + Codex skills
  --cli            Install bin/sectile-lite into ~/.local/bin/sectile-lite
  --antigravity    Install plugin bundle into $XDG_CONFIG_HOME/.. or ~/.gemini/config/plugins/sectile-lite
  --codex          Install sectile-lite-* skills into ~/.codex/skills/

Modes:
  --copy           Copy files instead of creating symlinks (default: symlink)
  --uninstall      Remove installed links/directories for selected targets
  --dry-run        Print planned actions without modifying the filesystem
  -h, --help       Show this help
EOF
}

if [[ $# -eq 0 ]]; then
  INSTALL_AGY=1
  INSTALL_CODEX=1
  INSTALL_CLI=1
fi

while [[ $# -gt 0 ]]; do
  case "$1" in
    --all)
      INSTALL_AGY=1
      INSTALL_CODEX=1
      INSTALL_CLI=1
      ;;
    --cli)
      INSTALL_CLI=1
      ;;
    --antigravity)
      INSTALL_AGY=1
      ;;
    --codex)
      INSTALL_CODEX=1
      ;;
    --copy)
      USE_COPY=1
      ;;
    --uninstall)
      UNINSTALL=1
      ;;
    --dry-run)
      DRY_RUN=1
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
  shift
done

if [[ $INSTALL_AGY -eq 0 && $INSTALL_CODEX -eq 0 && $INSTALL_CLI -eq 0 ]]; then
  INSTALL_AGY=1
  INSTALL_CODEX=1
  INSTALL_CLI=1
fi

run_cmd() {
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] $*"
  else
    "$@"
  fi
}

install_entry() {
  local src="$1"
  local dst="$2"
  local parent
  parent="$(dirname "$dst")"
  run_cmd mkdir -p "$parent"
  if [[ -L "$dst" || -e "$dst" ]]; then
    run_cmd rm -rf "$dst"
  fi
  if [[ $USE_COPY -eq 1 ]]; then
    if [[ -d "$src" ]]; then
      run_cmd cp -R "$src" "$dst"
    else
      run_cmd cp "$src" "$dst"
      run_cmd chmod +x "$dst"
    fi
  else
    run_cmd ln -s "$src" "$dst"
  fi
}

remove_entry() {
  local dst="$1"
  if [[ -L "$dst" || -e "$dst" ]]; then
    run_cmd rm -rf "$dst"
    echo "Removed $dst"
  else
    echo "Not present: $dst"
  fi
}

CLI_TARGET="${HOME}/.local/bin/sectile-lite"
AGY_PLUGIN_TARGET="${HOME}/.gemini/config/plugins/sectile-lite"
CODEX_SKILLS_DIR="${HOME}/.codex/skills"

if [[ $UNINSTALL -eq 1 ]]; then
  if [[ $INSTALL_CLI -eq 1 ]]; then
    remove_entry "$CLI_TARGET"
  fi
  if [[ $INSTALL_AGY -eq 1 ]]; then
    remove_entry "$AGY_PLUGIN_TARGET"
  fi
  if [[ $INSTALL_CODEX -eq 1 ]]; then
    for skill_dir in "${REPO_ROOT}/skills"/sectile-lite-*; do
      [[ -d "$skill_dir" ]] || continue
      remove_entry "${CODEX_SKILLS_DIR}/$(basename "$skill_dir")"
    done
  fi
  exit 0
fi

if [[ $INSTALL_CLI -eq 1 ]]; then
  install_entry "${REPO_ROOT}/bin/sectile-lite" "$CLI_TARGET"
  echo "Installed CLI -> $CLI_TARGET"
fi

if [[ $INSTALL_AGY -eq 1 ]]; then
  install_entry "${REPO_ROOT}" "$AGY_PLUGIN_TARGET"
  echo "Installed Antigravity plugin -> $AGY_PLUGIN_TARGET"
fi

if [[ $INSTALL_CODEX -eq 1 ]]; then
  for skill_dir in "${REPO_ROOT}/skills"/sectile-lite-*; do
    [[ -d "$skill_dir" ]] || continue
    skill_name="$(basename "$skill_dir")"
    install_entry "$skill_dir" "${CODEX_SKILLS_DIR}/${skill_name}"
  done
  echo "Installed Codex skills (sectile-lite-*) -> $CODEX_SKILLS_DIR"
fi

cat <<'EOF'

Next steps:
1. Ensure ~/.local/bin is on your PATH:
   export PATH="$HOME/.local/bin:$PATH"
2. Verify installation:
   sectile-lite --version
   sectile-lite doctor
3. Start a new Antigravity or Codex session and run /sectile-lite-setup.
EOF
