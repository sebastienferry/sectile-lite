"""Unit tests for global and per-project configuration loading."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parent.parent / "lib"
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))

from sectile_lite.config import load_config, write_json_atomic  # noqa: E402


class TestConfig(unittest.TestCase):
    def test_project_overrides_global_without_cross_tracker_leak(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xdg_cfg = root / "xdg_cfg"
            repo = root / "repo"
            subdir = repo / "packages" / "api"
            subdir.mkdir(parents=True)
            (repo / ".git").mkdir()

            global_cfg = xdg_cfg / "sectile-lite" / "config.json"
            write_json_atomic(
                global_cfg,
                {
                    "tracker": {
                        "type": "github",
                        "github": {"repo": "global/repo", "host": "github.com"},
                        "linear": {"workspace": "acme", "team": "CORE"},
                    },
                    "cache": {"minutes": 20},
                    "prCreationStage": "specified",
                },
            )

            project_cfg = repo / ".sectile-lite.json"
            write_json_atomic(
                project_cfg,
                {
                    "tracker": {
                        "type": "linear",
                        "team": "PAY",
                    },
                },
            )

            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg_cfg)}):
                cfg = load_config(cwd=subdir)

            self.assertEqual(cfg.tracker_type, "linear")
            self.assertEqual(cfg.tracker_settings["team"], "PAY")
            self.assertEqual(cfg.tracker_settings["workspace"], "acme")
            self.assertNotIn("repo", cfg.tracker_settings)
            self.assertEqual(cfg.cache_minutes, 20)
            self.assertEqual(cfg.pr_creation_stage, "specified")
            self.assertEqual(cfg.project_config_file, project_cfg.resolve())

    def test_local_relative_dir_resolves_against_project_config_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xdg_cfg = root / "xdg_cfg"
            repo = root / "my-proj"
            nested = repo / "src"
            nested.mkdir(parents=True)
            (repo / ".git").mkdir()

            write_json_atomic(
                repo / ".sectile-lite.json",
                {"tracker": {"type": "local", "dir": "docs/tasks", "prefix": "DEV"}},
            )
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg_cfg)}):
                cfg = load_config(cwd=nested)

            self.assertEqual(cfg.tracker_type, "local")
            self.assertEqual(cfg.tracker_settings["prefix"], "DEV")
            self.assertEqual(cfg.tracker_settings["dir"], str((repo / "docs" / "tasks").resolve()))

    def test_search_stops_at_git_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xdg_cfg = root / "xdg_cfg"
            outer = root / "outer"
            repo = outer / "repo"
            repo.mkdir(parents=True)
            (repo / ".git").mkdir()
            write_json_atomic(outer / ".sectile-lite.json", {"tracker": {"type": "github", "repo": "bad/leak"}})

            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg_cfg)}):
                cfg = load_config(cwd=repo)
            self.assertEqual(cfg.tracker_type, "local")
            self.assertIsNone(cfg.project_config_file)


if __name__ == "__main__":
    unittest.main()
