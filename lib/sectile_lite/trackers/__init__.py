"""Tracker factory for Sectile Lite."""

from __future__ import annotations

from sectile_lite.config import ResolvedConfig
from sectile_lite.trackers.base import TrackerAdapter, TrackerError
from sectile_lite.trackers.github import GitHubTracker
from sectile_lite.trackers.linear import LinearTracker
from sectile_lite.trackers.local_md import LocalMarkdownTracker

__all__ = [
    "TrackerAdapter",
    "TrackerError",
    "GitHubTracker",
    "LinearTracker",
    "LocalMarkdownTracker",
    "create_tracker",
]


def create_tracker(cfg: ResolvedConfig) -> TrackerAdapter:
    """Instantiate the configured tracker adapter."""
    if cfg.tracker_type == "github":
        return GitHubTracker(cfg.tracker_settings, cwd=cfg.cwd)
    if cfg.tracker_type == "linear":
        return LinearTracker(cfg.tracker_settings)
    if cfg.tracker_type == "local":
        return LocalMarkdownTracker(cfg.tracker_settings)
    raise TrackerError(f"Unsupported tracker type {cfg.tracker_type!r}")
