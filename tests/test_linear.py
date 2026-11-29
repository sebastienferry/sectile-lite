"""Unit tests for the Linear tracker adapter (CLI and HTTP GraphQL fallback)."""

from __future__ import annotations

import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parent.parent / "lib"
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))

from sectile_lite.trackers.linear import LinearTracker  # noqa: E402


class _FakeProc:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class _FakeHttpResponse:
    def __init__(self, payload: dict) -> None:
        self._buf = io.BytesIO(json.dumps(payload).encode("utf-8"))

    def read(self) -> bytes:
        return self._buf.getvalue()

    def __enter__(self) -> _FakeHttpResponse:
        return self

    def __exit__(self, *args) -> None:
        return None


class TestLinearTracker(unittest.TestCase):
    def _sample_node(self, labels: list[dict]) -> dict:
        return {
            "id": "uuid-1",
            "identifier": "ENG-12",
            "title": "Migrate auth middleware",
            "description": "Details",
            "priority": 2,
            "priorityLabel": "High",
            "dueDate": "2026-12-10",
            "url": "https://linear.app/acme/issue/ENG-12/migrate-auth-middleware",
            "createdAt": "2026-11-20T10:00:00Z",
            "updatedAt": "2026-11-28T10:00:00Z",
            "team": {"id": "team-1", "key": "ENG"},
            "state": {"name": "In Progress", "type": "started"},
            "assignee": {"id": "u1", "name": "Bob"},
            "labels": {"nodes": labels},
            "cycle": {"id": "cyc-1", "name": "Cycle 14", "number": 14, "startsAt": "", "endsAt": ""},
            "parent": None,
            "attachments": {"nodes": []},
            "comments": {"nodes": []},
        }

    def test_cli_transport_stage_comment_and_attachment(self) -> None:
        tracker = LinearTracker({"workspace": "acme", "team": "ENG"})
        state_labels = [{"id": "lbl-bug", "name": "Bug"}, {"id": "lbl-new", "name": "#new"}]

        def fake_run(cmd: list[str], **kwargs) -> _FakeProc:
            if cmd[:2] == ["linear", "--version"]:
                return _FakeProc(0, "linear 2.5.0")
            query = cmd[-1]
            if "viewer" in query:
                return _FakeProc(0, json.dumps({"data": {"viewer": {"id": "u1", "name": "Bob"}}}))
            if "GetIssue" in query:
                return _FakeProc(0, json.dumps({"data": {"issues": {"nodes": [self._sample_node(state_labels)]}}}))
            if "FindLabels" in query:
                return _FakeProc(0, json.dumps({"data": {"issueLabels": {"nodes": []}}}))
            if "CreateLabel" in query:
                return _FakeProc(
                    0,
                    json.dumps({"data": {"issueLabelCreate": {"success": True, "issueLabel": {"id": "lbl-spec", "name": "#specified"}}}}),
                )
            if "UpdateStage" in query:
                state_labels[:] = [{"id": "lbl-bug", "name": "Bug"}, {"id": "lbl-spec", "name": "#specified"}]
                return _FakeProc(0, json.dumps({"data": {"issueUpdate": {"success": True, "issue": {"id": "uuid-1", "identifier": "ENG-12"}}}}))
            if "AddComment" in query:
                return _FakeProc(
                    0,
                    json.dumps({"data": {"commentCreate": {"success": True, "comment": {"id": "cm-1", "body": "ok", "createdAt": "2026-11-29T09:00:00Z"}}}}),
                )
            if "AttachPR" in query:
                return _FakeProc(
                    0,
                    json.dumps({"data": {"attachmentCreate": {"success": True, "attachment": {"id": "att-1", "url": "https://github.com/acme/app/pull/5", "title": "PR #5"}}}}),
                )
            return _FakeProc(0, json.dumps({"data": {}}))

        with mock.patch("shutil.which", return_value="/opt/homebrew/bin/linear"), mock.patch(
            "subprocess.run", side_effect=fake_run
        ):
            updated = tracker.set_stage("https://linear.app/acme/issue/ENG-12/migrate-auth", "specified")
            self.assertEqual(updated.stage, "specified")
            self.assertEqual(updated.labels, ["Bug", "#specified"])

            comments = tracker.add_comment("ENG-12", "Spec completed")
            self.assertEqual(len(comments), 1)

            att = tracker.link_pr("ENG-12", "https://github.com/acme/app/pull/5", title="PR #5")
            self.assertTrue(att["linked"])

            doc = tracker.doctor()
            self.assertTrue(all(c.status == "passed" for c in doc))

    def test_http_fallback_when_linear_cli_missing(self) -> None:
        tracker = LinearTracker({"team": "ENG", "apiKeyEnv": "LINEAR_API_KEY"})
        node = self._sample_node([{"id": "lbl-clar", "name": "#clarified"}])

        def fake_urlopen(req, timeout=30):
            return _FakeHttpResponse({"data": {"issues": {"nodes": [node]}}})

        with mock.patch("shutil.which", return_value=None), mock.patch.dict(
            os.environ, {"LINEAR_API_KEY": "lin_api_test_secret"}
        ), mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            tickets = tracker.list_tickets()
            self.assertEqual(len(tickets), 1)
            self.assertEqual(tickets[0].key, "ENG-12")
            self.assertEqual(tickets[0].stage, "clarified")


if __name__ == "__main__":
    unittest.main()
