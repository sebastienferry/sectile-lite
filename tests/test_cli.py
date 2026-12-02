"""End-to-end tests for CLI, installer script, plugin manifests, and skills."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BIN = REPO_ROOT / "bin" / "sectile-lite"
INSTALLER = REPO_ROOT / "scripts" / "install.sh"
VERSION = re.search(r'__version__ = "([^"]+)"', (REPO_ROOT / "lib" / "sectile_lite" / "__init__.py").read_text()).group(1)

EXPECTED_SKILLS = {
    "sectile-lite-setup",
    "sectile-lite-daily",
    "sectile-lite-board",
    "sectile-lite-dispatch",
    "sectile-lite-next",
    "sectile-lite-clarify-issue",
    "sectile-lite-specify-issue",
    "sectile-lite-implement-issue",
    "sectile-lite-adjust-issue",
    "sectile-lite-handoff-issue",
    "sectile-lite-pickup-issue",
    "sectile-lite-pickup-issues",
    "sectile-lite-create-pr",
    "sectile-lite-rewrite-story",
}

ALLOWED_AGY_PLUGIN_FIELDS = {
    "name",
    "displayName",
    "version",
    "description",
    "author",
    "homepage",
    "repository",
    "logo",
    "suggestedPrompts",
    "disabled",
}


class TestCliAndPackaging(unittest.TestCase):
    def test_cli_end_to_end_local_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj = root / "proj"
            proj.mkdir()
            state_dir = root / "state"
            env = dict(os.environ)
            env["XDG_CONFIG_HOME"] = str(root / "xdg_cfg")
            env["XDG_STATE_HOME"] = str(root / "xdg_state")

            def run_cli(*args: str) -> dict:
                proc = subprocess.run(
                    [str(BIN), "--cwd", str(proj), "--state-dir", str(state_dir), *args],
                    capture_output=True,
                    text=True,
                    env=env,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"CLI failed ({args}): {proc.stdout}\n{proc.stderr}")
                return json.loads(proc.stdout)

            init_res = run_cli("config", "init", "--scope", "project", "--type", "local", "--dir", "tasks", "--prefix", "DEV")
            self.assertTrue(Path(init_res["written"]).is_file())

            created = run_cli("create", "Build CLI", "--body", "Support all trackers", "--priority", "High")
            self.assertEqual(created["key"], "DEV-001")

            listed = run_cli("list")
            self.assertEqual(listed["count"], 1)

            staged = run_cli("stage", "DEV-001", "clarified", "--comment", "Sectile · clarified\n\nAll clear.")
            self.assertEqual(staged["ticket"]["stage"], "clarified")
            self.assertEqual(staged["commentsAdded"], 1)

            started = run_cli("start", "DEV-001")
            self.assertEqual(started["activeStep"], "specifying")
            self.assertEqual(started["fromStage"], "clarified")
            self.assertEqual(started["ticket"]["stage"], "clarified")
            self.assertIn("#specifying", started["ticket"]["labels"])
            done = run_cli("stage", "DEV-001", "specified")
            self.assertEqual(done["ticket"]["activeStep"], "")
            self.assertIn("#specified", done["ticket"]["labels"])

            linked = run_cli("link-pr", "DEV-001", "https://github.com/acme/repo/pull/10")
            self.assertTrue(linked["linked"])

            fetched = run_cli("get", "DEV-001")
            self.assertEqual(fetched["prUrls"], ["https://github.com/acme/repo/pull/10"])

            nxt = run_cli("next", "--running", "--queued")
            self.assertTrue(nxt["sessionsKnown"])
            self.assertEqual(nxt["recommendations"][0]["key"], "DEV-001")
            self.assertEqual(nxt["recommendations"][0]["command"], "/sectile-lite-implement-issue DEV-001")
            self.assertIn("🧭 Next", nxt["markdown"])
            busy = run_cli("next", "--running", "DEV-001")
            self.assertEqual(busy["recommendations"], [])
            self.assertEqual(busy["notToday"][0]["key"], "DEV-001")

            doc = run_cli("doctor")
            self.assertTrue(doc["ok"])

            contract_proc = subprocess.run([str(BIN), "contract", "tracker"], capture_output=True, text=True, check=False)
            self.assertEqual(contract_proc.returncode, 0)
            self.assertIn("Tracker Access", contract_proc.stdout)
            scout_proc = subprocess.run([str(BIN), "contract", "scout"], capture_output=True, text=True, check=False)
            self.assertEqual(scout_proc.returncode, 0)
            self.assertIn("Ticket Scout Contract", scout_proc.stdout)

    def test_installer_in_temp_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp) / "home"
            fake_home.mkdir()
            env = dict(os.environ)
            env["HOME"] = str(fake_home)

            proc = subprocess.run([str(INSTALLER)], capture_output=True, text=True, env=env, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)

            cli_link = fake_home / ".local" / "bin" / "sectile-lite"
            agy_link = fake_home / ".gemini" / "config" / "plugins" / "sectile-lite"
            self.assertTrue(cli_link.is_symlink())
            self.assertTrue(agy_link.is_symlink())
            for skill in EXPECTED_SKILLS:
                self.assertTrue((fake_home / ".codex" / "skills" / skill).is_symlink(), f"Missing Codex skill {skill}")

            # Verify installed symlinked CLI resolves lib/ and references/ properly
            ver_proc = subprocess.run([str(cli_link), "--version"], capture_output=True, text=True, env=env, check=False)
            self.assertEqual(ver_proc.returncode, 0)
            self.assertIn(VERSION, ver_proc.stdout)

            # Uninstall
            un_proc = subprocess.run([str(INSTALLER), "--uninstall"], capture_output=True, text=True, env=env, check=False)
            self.assertEqual(un_proc.returncode, 0, un_proc.stderr)
            self.assertFalse(cli_link.exists() or cli_link.is_symlink())
            self.assertFalse(agy_link.exists() or agy_link.is_symlink())
            for skill in EXPECTED_SKILLS:
                s_path = fake_home / ".codex" / "skills" / skill
                self.assertFalse(s_path.exists() or s_path.is_symlink())

    def test_manifests_and_skill_frontmatters(self) -> None:
        agy_manifest = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(agy_manifest["name"], "sectile-lite")
        unknown = set(agy_manifest.keys()) - ALLOWED_AGY_PLUGIN_FIELDS
        self.assertEqual(unknown, set(), f"Disallowed top-level fields in plugin.json: {unknown}")

        codex_manifest = json.loads((REPO_ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(codex_manifest["name"], "sectile-lite")
        self.assertEqual(codex_manifest["license"], "MIT")

        claude_manifest = json.loads((REPO_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(claude_manifest["name"], "sectile-lite")

        board_html = (REPO_ROOT / "skills" / "sectile-lite-board" / "board.html").read_text(encoding="utf-8")
        self.assertIn("const CONFIG = __BOARD_CONFIG__;", board_html)

        found_skills = {p.name for p in (REPO_ROOT / "skills").iterdir() if p.is_dir()}
        self.assertEqual(found_skills, EXPECTED_SKILLS)

        for skill_name in sorted(EXPECTED_SKILLS):
            skill_md = (REPO_ROOT / "skills" / skill_name / "SKILL.md").read_text(encoding="utf-8")
            m = re.match(r"^---\n(.*?)\n---\n", skill_md, re.DOTALL)
            self.assertIsNotNone(m, f"{skill_name}/SKILL.md missing YAML frontmatter")
            fm = m.group(1)
            self.assertIn(f"name: {skill_name}", fm)
            self.assertIn("description:", fm)


if __name__ == "__main__":
    unittest.main()
