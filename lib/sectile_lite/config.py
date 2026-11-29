"""Global and per-project configuration resolution for Sectile Lite."""

from __future__ import annotations

import copy
import json
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TRACKER_TYPES: tuple[str, ...] = ("github", "linear", "local")
PROJECT_CONFIG_FILENAME = ".sectile-lite.json"


def config_dir() -> Path:
    """Return global configuration directory (``$XDG_CONFIG_HOME/sectile-lite`` or ``~/.config/sectile-lite``)."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "sectile-lite"


def state_dir() -> Path:
    """Return global local-state directory (``$XDG_STATE_HOME/sectile-lite`` or ``~/.local/state/sectile-lite``)."""
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "state"
    return base / "sectile-lite"


def global_config_path() -> Path:
    """Return path to ``config.json``."""
    return config_dir() / "config.json"


def daily_config_path() -> Path:
    """Return path to ``daily.json``."""
    return config_dir() / "daily.json"


def repositories_config_path() -> Path:
    """Return path to ``repositories.json``."""
    return config_dir() / "repositories.json"


def read_json(path: Path, default: Any = None) -> Any:
    """Read a JSON file, returning ``default`` if missing."""
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return copy.deepcopy(default)
    except (OSError, json.JSONDecodeError) as err:
        raise RuntimeError(f"Cannot read JSON file {path}: {err}") from err


def write_json_atomic(path: Path, data: Any) -> None:
    """Atomically write JSON data to ``path`` using a temporary file in the same directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def find_project_config(start_dir: Path) -> Path | None:
    """Walk upward from ``start_dir`` for ``.sectile-lite.json``, stopping at git root or fs root."""
    cur = start_dir.resolve()
    while True:
        candidate = cur / PROJECT_CONFIG_FILENAME
        if candidate.is_file():
            return candidate
        if (cur / ".git").exists():
            return None
        parent = cur.parent
        if parent == cur:
            return None
        cur = parent


def _normalize_tracker_section(raw_tracker: dict[str, Any] | None) -> tuple[str | None, dict[str, dict[str, Any]]]:
    """Normalize nested or shorthand tracker configuration into ``(type, per_tracker_dicts)``."""
    if not isinstance(raw_tracker, dict):
        return None, {}

    t_type = raw_tracker.get("type")
    if isinstance(t_type, str):
        t_type = t_type.strip().lower() or None
    else:
        t_type = None

    per_tracker: dict[str, dict[str, Any]] = {}
    for kind in TRACKER_TYPES:
        sub = raw_tracker.get(kind)
        if isinstance(sub, dict):
            per_tracker[kind] = copy.deepcopy(sub)

    # Support shorthand keys directly on `tracker` when `tracker.type` is set, e.g.:
    # {"tracker": {"type": "local", "dir": "tasks", "prefix": "TASK"}}
    reserved = {"type", *TRACKER_TYPES}
    shorthand = {k: copy.deepcopy(v) for k, v in raw_tracker.items() if k not in reserved}
    if shorthand and t_type in TRACKER_TYPES:
        existing = per_tracker.get(t_type, {})
        merged = dict(shorthand)
        merged.update(existing)
        per_tracker[t_type] = merged

    return t_type, per_tracker


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


@dataclass
class ResolvedConfig:
    """Fully resolved Sectile Lite configuration combining global and project settings."""

    tracker_type: str
    tracker_settings: dict[str, Any]
    all_trackers: dict[str, dict[str, Any]]
    workspace: dict[str, Any] = field(default_factory=dict)
    cache_minutes: int = 15
    pr_creation_stage: str = "implemented"
    push_stage_commits: bool = False
    cwd: Path = field(default_factory=Path.cwd)
    global_config_file: Path | None = None
    project_config_file: Path | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "tracker": {
                "type": self.tracker_type,
                self.tracker_type: copy.deepcopy(self.tracker_settings),
            },
            "workspace": copy.deepcopy(self.workspace),
            "cache": {"minutes": self.cache_minutes},
            "prCreationStage": self.pr_creation_stage,
            "pushStageCommits": self.push_stage_commits,
            "sources": {
                "globalConfig": str(self.global_config_file) if self.global_config_file else None,
                "projectConfig": str(self.project_config_file) if self.project_config_file else None,
                "cwd": str(self.cwd),
            },
        }


def load_config(
    cwd: Path | None = None,
    config_override: Path | None = None,
    tracker_override: str | None = None,
) -> ResolvedConfig:
    """Load and merge global and per-project configuration without leaking cross-tracker settings."""
    work_dir = (cwd or Path.cwd()).resolve()

    g_path = global_config_path()
    g_data = read_json(g_path, {}) if g_path.is_file() else {}
    if not isinstance(g_data, dict):
        raise RuntimeError(f"Invalid global config object in {g_path}")

    if config_override is not None:
        p_path: Path | None = config_override.expanduser().resolve()
        if not p_path.is_file():
            raise RuntimeError(f"Config file not found: {p_path}")
    else:
        p_path = find_project_config(work_dir)

    p_data = read_json(p_path, {}) if p_path else {}
    if not isinstance(p_data, dict):
        raise RuntimeError(f"Invalid project config object in {p_path}")

    g_type, g_trackers = _normalize_tracker_section(g_data.get("tracker"))
    p_type, p_trackers = _normalize_tracker_section(p_data.get("tracker"))

    active_type = (
        tracker_override.strip().lower()
        if tracker_override
        else (p_type or g_type or "local")
    )
    if active_type not in TRACKER_TYPES:
        raise RuntimeError(
            f"Unsupported tracker type {active_type!r}; choose from {', '.join(TRACKER_TYPES)}"
        )

    defaults_by_tracker: dict[str, dict[str, Any]] = {
        "github": {"repo": "", "host": "github.com", "defaultQuery": "is:open"},
        "linear": {"workspace": "", "team": "", "apiKeyEnv": "LINEAR_API_KEY", "defaultQuery": ""},
        "local": {"dir": "tasks", "prefix": "TASK", "defaultStatus": "Todo"},
    }

    # Merge only settings belonging to the active tracker type so switching tracker.type
    # in .sectile-lite.json never inherits keys from another tracker type.
    merged_trackers: dict[str, dict[str, Any]] = {}
    for kind in TRACKER_TYPES:
        combined = copy.deepcopy(defaults_by_tracker[kind])
        if kind in g_trackers:
            combined = _deep_merge(combined, g_trackers[kind])
        if kind in p_trackers:
            combined = _deep_merge(combined, p_trackers[kind])
        merged_trackers[kind] = combined

    active_settings = copy.deepcopy(merged_trackers[active_type])

    # Resolve local tracker directory relative to project config dir (or cwd).
    if active_type == "local":
        raw_dir = Path(str(active_settings.get("dir") or "tasks")).expanduser()
        if not raw_dir.is_absolute():
            anchor = p_path.parent if p_path else work_dir
            raw_dir = (anchor / raw_dir).resolve()
        active_settings["dir"] = str(raw_dir)
        merged_trackers["local"]["dir"] = str(raw_dir)

    # Merge non-tracker scalar/nested keys (workspace, cache, prCreationStage, pushStageCommits).
    g_rest = {k: v for k, v in g_data.items() if k != "tracker"}
    p_rest = {k: v for k, v in p_data.items() if k != "tracker"}
    merged_rest = _deep_merge(g_rest, p_rest)

    cache_cfg = merged_rest.get("cache") if isinstance(merged_rest.get("cache"), dict) else {}
    try:
        cache_minutes = int(cache_cfg.get("minutes", 15))
    except (TypeError, ValueError):
        cache_minutes = 15

    workspace = merged_rest.get("workspace") if isinstance(merged_rest.get("workspace"), dict) else {}
    pr_stage = str(merged_rest.get("prCreationStage") or "implemented")
    push_stage = bool(merged_rest.get("pushStageCommits", False))

    return ResolvedConfig(
        tracker_type=active_type,
        tracker_settings=active_settings,
        all_trackers=merged_trackers,
        workspace=workspace,
        cache_minutes=max(0, cache_minutes),
        pr_creation_stage=pr_stage,
        push_stage_commits=push_stage,
        cwd=work_dir,
        global_config_file=g_path if g_path.is_file() else None,
        project_config_file=p_path,
        raw=merged_rest,
    )
