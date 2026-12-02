"""Unit tests for normalized ticket models and stage/text helpers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "lib"
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))

from sectile_lite.models import (  # noqa: E402
    Ticket,
    active_step_for,
    extract_stage,
    extract_stage_and_step,
    is_stage_label,
    normalize_stage_name,
    replace_stage_label,
    slugify,
    split_comment_parts,
)


class TestModels(unittest.TestCase):
    def test_stage_extraction_and_aliases(self) -> None:
        self.assertEqual(extract_stage(["bug", "#clarified"]), ("clarified", False))
        self.assertEqual(extract_stage(["#new", "#specified"]), ("specified", False))
        self.assertEqual(extract_stage(["#untouched"]), ("new", False))
        self.assertEqual(extract_stage(["#closed"]), ("finished", False))
        self.assertEqual(extract_stage(["bug"], status="In Review", status_category="in_progress"), ("reviewed", True))
        self.assertEqual(extract_stage(["bug"], status="Closed", status_category="done"), ("finished", True))
        self.assertEqual(extract_stage(["bug"], status="Doing", status_category="in_progress"), ("implemented", True))
        self.assertEqual(extract_stage([]), ("new", True))

    def test_replace_stage_label_preserves_other_labels(self) -> None:
        updated = replace_stage_label(["bug", "#Clarified", "reviewed", "auth", "#done"], "implemented")
        self.assertEqual(updated, ["bug", "auth", "#implemented"])
        self.assertTrue(is_stage_label("#Specified"))
        self.assertFalse(is_stage_label("security"))
        self.assertEqual(normalize_stage_name("CLOSED"), "finished")
        with self.assertRaises(ValueError):
            normalize_stage_name("nonexistent")

    def test_active_step_labels(self) -> None:
        self.assertEqual(extract_stage(["bug", "#implementing"]), ("specified", False))
        self.assertEqual(extract_stage_and_step(["#implementing"]), ("specified", False, "implementing"))
        self.assertEqual(extract_stage_and_step(["#clarified"]), ("clarified", False, ""))
        self.assertEqual(extract_stage_and_step([]), ("new", True, ""))
        self.assertEqual(extract_stage_and_step(["#Handing-Off"]), ("reviewed", False, "handing-off"))
        self.assertTrue(is_stage_label("#reviewing"))
        self.assertEqual(active_step_for("new"), "clarifying")
        self.assertEqual(active_step_for("#implemented"), "reviewing")
        with self.assertRaises(ValueError):
            active_step_for("finished")
        with self.assertRaises(ValueError) as ctx:
            normalize_stage_name("implementing")
        self.assertIn("sectile-lite start", str(ctx.exception))
        self.assertEqual(replace_stage_label(["auth", "#specified"], "specified", active=True), ["auth", "#implementing"])
        self.assertEqual(replace_stage_label(["auth", "#implementing"], "implemented"), ["auth", "#implemented"])
        round_trip = Ticket.from_dict({"key": "X-1", "stage": "specified", "activeStep": "implementing"})
        self.assertEqual(round_trip.to_dict()["activeStep"], "implementing")

    def test_split_comment_parts_preserves_all_text(self) -> None:
        short = "Hello world"
        self.assertEqual(split_comment_parts(short, max_chars=100), [short])

        paras = [f"Paragraph {i}: " + ("x" * 90) for i in range(6)]
        body = "\n\n".join(paras)
        parts = split_comment_parts(body, max_chars=250)
        self.assertGreater(len(parts), 1)
        for idx, part in enumerate(parts, start=1):
            self.assertLessEqual(len(part), 250)
            self.assertTrue(part.startswith(f"**Part {idx}/{len(parts)}**"))
        rejoined = "\n".join(parts)
        for i in range(6):
            self.assertIn(f"Paragraph {i}:", rejoined)

        # Oversized single paragraph without newlines
        giant = "A" * 520
        giant_parts = split_comment_parts(giant, max_chars=240)
        self.assertGreaterEqual(len(giant_parts), 3)
        total_a = sum(p.count("A") for p in giant_parts)
        self.assertEqual(total_a, 520)

    def test_ticket_roundtrip_and_slugify(self) -> None:
        t = Ticket(
            id="1",
            key="TASK-001",
            tracker="local",
            project="/tmp/tasks",
            title="Add OAuth2 & PKCE login!",
            labels=["#new", "auth"],
        )
        restored = Ticket.from_dict(t.to_dict())
        self.assertEqual(restored.key, "TASK-001")
        self.assertEqual(restored.labels, ["#new", "auth"])
        self.assertEqual(slugify("Add OAuth2 & PKCE login!"), "add-oauth2-pkce-login")
        self.assertEqual(slugify("!!!"), "task")


if __name__ == "__main__":
    unittest.main()
