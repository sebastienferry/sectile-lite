"""Unit tests for the ticket scout ranking."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "lib"
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))

from sectile_lite.models import Assignee, Cycle, Ticket  # noqa: E402
from sectile_lite.scout import format_markdown, rank_tickets  # noqa: E402

NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)


def _t(key: str, stage: str = "new", **kw) -> Ticket:
    base = dict(id=key, key=key, tracker="local", project="DEV", title=f"Title {key}", stage=stage, url=f"https://x/{key}")
    base.update(kw)
    return Ticket(**base)


class TestScout(unittest.TestCase):
    def test_default_ranking_order(self) -> None:
        tickets = [
            _t("A-1", "new", priority="Low", updatedAt="2026-12-01T00:00:00Z"),
            _t("A-2", "specified", priority="Medium", updatedAt="2026-12-01T00:00:00Z"),
            _t("A-3", "new", labels=["blocker"]),
            _t("A-4", "clarified", dueDate="2026-12-03"),
            _t("A-5", "reviewed", updatedAt="2026-12-01T00:00:00Z"),
        ]
        res = rank_tickets(tickets, now=NOW, count=5)
        self.assertEqual([r["key"] for r in res["recommendations"]], ["A-3", "A-4", "A-5", "A-2", "A-1"])
        self.assertEqual(res["recommendations"][1]["reason"].split(";")[0], "Due tomorrow")
        self.assertEqual(res["recommendations"][2]["command"], "/sectile-lite-handoff-issue A-5")
        self.assertFalse(res["sessionsKnown"])
        self.assertEqual(res["more"], 0)

    def test_custom_ranking_and_count(self) -> None:
        tickets = [_t("B-1", "reviewed", priority="Low"), _t("B-2", "new", priority="Urgent")]
        res = rank_tickets(tickets, now=NOW, count=1, ranking=["priority", "in-flight"])
        self.assertEqual([r["key"] for r in res["recommendations"]], ["B-2"])
        self.assertEqual(res["more"], 1)

    def test_stale_in_flight_moves_up_within_stage(self) -> None:
        tickets = [
            _t("C-1", "specified", updatedAt="2026-12-01T00:00:00Z"),
            _t("C-2", "specified", updatedAt="2026-11-20T00:00:00Z"),
        ]
        res = rank_tickets(tickets, now=NOW, count=2)
        self.assertEqual(res["recommendations"][0]["key"], "C-2")
        self.assertIn("no update for 12 days", res["recommendations"][0]["reason"])

    def test_set_aside_running_queued_finished_future_cycle_and_others(self) -> None:
        tickets = [
            _t("D-1", "finished"),
            _t("D-2", "specified"),
            _t("D-3", "clarified"),
            _t("D-4", "new", cycle=Cycle(id="c", name="Sprint 9", start="2026-12-08", end="2026-12-19")),
            _t("D-5", "new", assignee=Assignee(id="u2", name="bob")),
            _t("D-6", "new", assignee=Assignee(id="u1", name="alice")),
        ]
        res = rank_tickets(tickets, now=NOW, running=["d-2"], queued=["D-3"], me=["alice"])
        self.assertTrue(res["sessionsKnown"])
        self.assertEqual([r["key"] for r in res["recommendations"]], ["D-6"])
        reasons = {n["key"]: n["reason"] for n in res["notToday"]}
        self.assertEqual(set(reasons), {"D-2", "D-3", "D-4", "D-5"})
        self.assertIn("Sprint 9", reasons["D-4"])
        self.assertIn("bob", reasons["D-5"])

    def test_active_step_is_a_resume(self) -> None:
        res = rank_tickets([_t("E-1", "specified", activeStep="implementing")], now=NOW)
        rec = res["recommendations"][0]
        self.assertEqual(rec["kind"], "resume")
        self.assertEqual(rec["label"], "#implementing")
        self.assertEqual(rec["command"], "/sectile-lite-implement-issue E-1")

    def test_outside_work_hours_prefers_in_flight(self) -> None:
        tickets = [_t("F-1", "new", labels=["blocker"]), _t("F-2", "implemented")]
        res = rank_tickets(tickets, now=NOW, work_hours={"start": "00:00", "end": "00:30"})
        self.assertFalse(res["withinWorkHours"])
        self.assertEqual(res["ranking"][0], "in-flight")
        self.assertEqual(res["recommendations"][0]["key"], "F-2")
        self.assertIn("outside working hours", res["recommendations"][1]["reason"])

    def test_markdown(self) -> None:
        md = format_markdown(rank_tickets([_t("G-1", "clarified")], now=NOW))
        self.assertIn("🧭 Next", md)
        self.assertIn("**[G-1](https://x/G-1)** · `#clarified`", md)
        self.assertIn("/sectile-lite-specify-issue G-1", md)
        self.assertIn("Sessions unknown", md)
        self.assertIn("Nothing to start", format_markdown(rank_tickets([], now=NOW)))


if __name__ == "__main__":
    unittest.main()
