"""Unit tests for the Local Markdown task tracker."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "lib"
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))

from sectile_lite.trackers.local_md import (  # noqa: E402
    LocalMarkdownTracker,
    dump_frontmatter,
    parse_frontmatter,
)


class TestLocalMarkdownTracker(unittest.TestCase):
    def test_yaml_hash_quoting_and_unknown_field_preservation(self) -> None:
        fm = {
            "id": "TASK-001",
            "title": "Fix #42: colon & \"quotes\"",
            "stage": "new",
            "labels": ["#new", "bug", "team:core"],
            "customOwnerField": "keep-me",
        }
        serialized = dump_frontmatter(fm, "Initial description.")
        self.assertIn('"#new"', serialized)
        parsed_fm, parsed_body = parse_frontmatter(serialized)
        self.assertEqual(parsed_fm["title"], 'Fix #42: colon & "quotes"')
        self.assertEqual(parsed_fm["labels"], ["#new", "bug", "team:core"])
        self.assertEqual(parsed_fm["customOwnerField"], "keep-me")
        self.assertEqual(parsed_body.strip(), "Initial description.")

    def test_full_lifecycle_create_stage_comment_pr_triage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tasks_dir = Path(tmp) / "tasks"
            tracker = LocalMarkdownTracker({"dir": str(tasks_dir), "prefix": "TASK"})

            t1 = tracker.create_ticket(
                title="Add OAuth2: login flow",
                description="Support PKCE flow.",
                priority="High",
                labels=["auth", "#untouched"],
            )
            self.assertEqual(t1.key, "TASK-001")
            self.assertEqual(t1.stage, "new")
            self.assertEqual(t1.labels, ["auth", "#new"])
            self.assertTrue(t1.url.startswith("file://"))

            # Add custom frontmatter field manually and ensure stage transition preserves it
            md_path = next(tasks_dir.glob("TASK-001-*.md"))
            raw = md_path.read_text(encoding="utf-8")
            md_path.write_text(raw.replace("stage: new\n", "stage: new\ncustomTag: alpha\n"), encoding="utf-8")

            t1_clar = tracker.set_stage("TASK-001", "clarified")
            self.assertEqual(t1_clar.stage, "clarified")
            self.assertEqual(t1_clar.labels, ["auth", "#clarified"])
            fm_after, _ = parse_frontmatter(md_path.read_text(encoding="utf-8"))
            self.assertEqual(fm_after["customTag"], "alpha")

            self.assertEqual(t1_clar.activeStep, "")

            t1_spec = tracker.set_stage("TASK-001", "clarified", active=True)
            self.assertEqual(t1_spec.stage, "clarified")
            self.assertEqual(t1_spec.activeStep, "specifying")
            self.assertEqual(t1_spec.labels, ["auth", "#specifying"])
            fm_active, _ = parse_frontmatter(md_path.read_text(encoding="utf-8"))
            self.assertEqual(fm_active["stage"], "clarified")
            self.assertEqual(tracker.get_ticket("TASK-001").activeStep, "specifying")
            t1_back = tracker.set_stage("TASK-001", "clarified")
            self.assertEqual(t1_back.labels, ["auth", "#clarified"])
            self.assertEqual(t1_back.activeStep, "")

            tracker.add_comment("1", "Sectile · clarified\n\nSettled PKCE choices.")
            tracker.link_pr("TASK-001", "https://github.com/acme/app/pull/17")
            tracker.update_description("TASK-001", "Updated description.")
            tracker.triage_update("TASK-001", priority="Urgent", cycle="Sprint-12", comment="Daily triage: critical")

            fetched = tracker.get_ticket("TASK-001")
            self.assertEqual(fetched.description, "Updated description.")
            self.assertEqual(fetched.priority, "Urgent")
            self.assertEqual(fetched.cycle.name, "Sprint-12")
            self.assertEqual(fetched.prUrls, ["https://github.com/acme/app/pull/17"])
            self.assertEqual(len(fetched.comments), 2)

            filtered = tracker.list_tickets(query="stage:clarified priority:urgent")
            self.assertEqual([t.key for t in filtered], ["TASK-001"])

            checks = tracker.doctor()
            self.assertTrue(all(c.status == "passed" for c in checks))


if __name__ == "__main__":
    unittest.main()
