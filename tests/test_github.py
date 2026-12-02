"""Unit tests for the GitHub Issues tracker adapter (mocked ``gh`` CLI)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parent.parent / "lib"
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))

from sectile_lite.trackers.github import GitHubTracker  # noqa: E402


class _FakeProc:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class TestGitHubTracker(unittest.TestCase):
    def test_list_get_set_stage_comment_and_link_pr(self) -> None:
        tracker = GitHubTracker({"repo": "acme/demo", "host": "github.com"})
        calls: list[tuple[list[str], str | None]] = []

        sample_issue = {
            "number": 42,
            "title": "Fix cache TTL",
            "body": "Initial body",
            "state": "OPEN",
            "labels": [{"name": "bug"}, {"name": "#new"}],
            "assignees": [{"login": "alice"}],
            "milestone": {"number": 3, "title": "v1.0", "state": "open", "dueOn": "2026-12-01"},
            "createdAt": "2026-11-20T10:00:00Z",
            "updatedAt": "2026-11-28T10:00:00Z",
            "url": "https://github.com/acme/demo/issues/42",
            "comments": [],
        }

        def fake_run(cmd: list[str], input: str | None = None, **kwargs) -> _FakeProc:
            calls.append((cmd, input))
            if cmd[:3] == ["gh", "issue", "list"]:
                return _FakeProc(0, json.dumps([sample_issue]))
            if cmd[:3] == ["gh", "issue", "view"]:
                if "--json" in cmd and cmd[cmd.index("--json") + 1] == "labels":
                    return _FakeProc(0, json.dumps({"labels": sample_issue["labels"]}))
                return _FakeProc(0, json.dumps(sample_issue))
            if cmd[:3] == ["gh", "label", "create"]:
                return _FakeProc(0, "")
            if cmd[:3] == ["gh", "issue", "edit"]:
                names = [l["name"] for l in sample_issue["labels"]]
                for flag, value in zip(cmd, cmd[1:]):
                    if flag == "--remove-label" and value in names:
                        names.remove(value)
                    elif flag == "--add-label" and value not in names:
                        names.append(value)
                sample_issue["labels"] = [{"name": n} for n in names]
                if "--body-file" in cmd and input is not None:
                    sample_issue["body"] = input
                return _FakeProc(0, "")
            if cmd[:3] == ["gh", "issue", "comment"]:
                sample_issue["comments"].append(
                    {"id": "c1", "author": {"login": "alice"}, "body": input or "", "createdAt": "2026-11-29T09:00:00Z"}
                )
                return _FakeProc(0, "")
            if cmd[:3] == ["gh", "repo", "view"]:
                return _FakeProc(0, json.dumps({"nameWithOwner": "acme/demo"}))
            if cmd[:2] == ["gh", "--version"]:
                return _FakeProc(0, "gh version 2.50.0")
            if cmd[:3] == ["gh", "auth", "status"]:
                return _FakeProc(0, "Logged in")
            return _FakeProc(0, "")

        with mock.patch("shutil.which", return_value="/opt/homebrew/bin/gh"), mock.patch(
            "subprocess.run", side_effect=fake_run
        ):
            tickets = tracker.list_tickets()
            self.assertEqual(len(tickets), 1)
            self.assertEqual(tickets[0].key, "#42")
            self.assertEqual(tickets[0].stage, "new")

            updated = tracker.set_stage("https://github.com/acme/demo/issues/42", "clarified")
            self.assertEqual(updated.stage, "clarified")
            edit_cmds = [c for c, _ in calls if c[:3] == ["gh", "issue", "edit"]]
            self.assertTrue(any("--remove-label" in c and "#new" in c for c in edit_cmds))

            started = tracker.set_stage("#42", "clarified", active=True)
            self.assertEqual(started.stage, "clarified")
            self.assertEqual(started.activeStep, "specifying")
            label_creates = [c for c, _ in calls if c[:3] == ["gh", "label", "create"]]
            self.assertEqual(label_creates[-1][3], "#specifying")
            self.assertTrue(any("--remove-label" in c and "#clarified" in c for c, _ in calls if c[:3] == ["gh", "issue", "edit"]))

            tracker.add_comment("#42", "Long comment body")
            comment_calls = [(c, inp) for c, inp in calls if c[:3] == ["gh", "issue", "comment"]]
            self.assertEqual(comment_calls[0][1], "Long comment body")

            pr_res = tracker.link_pr("42", "https://github.com/acme/demo/pull/99")
            self.assertTrue(pr_res["linked"])
            self.assertFalse(pr_res["alreadyLinked"])

            # Second link_pr should detect existing PR URL in comments
            pr_res_2 = tracker.link_pr("42", "https://github.com/acme/demo/pull/99")
            self.assertTrue(pr_res_2["alreadyLinked"])

            doc = tracker.doctor()
            self.assertTrue(all(d.status == "passed" for d in doc))


if __name__ == "__main__":
    unittest.main()
