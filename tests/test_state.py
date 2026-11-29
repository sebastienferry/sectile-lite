"""Unit tests for local state cache and atomic action queue."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "lib"
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))

from sectile_lite.models import Ticket  # noqa: E402
from sectile_lite.state import LocalState  # noqa: E402


class TestLocalState(unittest.TestCase):
    def test_cache_upsert_preserves_local_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = LocalState(Path(tmp))
            t = Ticket(id="1", key="TASK-001", tracker="local", project="p", title="Initial", stage="new")
            state.upsert_tickets([t], tracker="local", project="p", query="")
            state.update_local("TASK-001", {"branch": "feat/task-001", "repo": "/tmp/repo"})
            self.assertTrue(state.is_fresh(15, query="", tracker="local", project="p"))

            t2 = Ticket(id="1", key="TASK-001", tracker="local", project="p", title="Updated", stage="clarified")
            state.upsert_tickets([t2], tracker="local", project="p", query="", replace_missing=True)
            loaded = state.load()
            self.assertEqual(loaded["tickets"]["TASK-001"]["ticket"]["stage"], "clarified")
            self.assertEqual(loaded["tickets"]["TASK-001"]["local"]["branch"], "feat/task-001")

    def test_action_queue_claim_and_close(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = LocalState(Path(tmp))
            queued = state.queue_action({"type": "move", "ticket": "TASK-001", "stage": "specified"})
            aid = queued["id"]
            self.assertEqual(len(state.list_actions("pending")), 1)

            claimed = state.claim_action(aid)
            self.assertIsNotNone(claimed)
            # Second claim returns None (already moved to processing/)
            self.assertIsNone(state.claim_action(aid))
            self.assertEqual(len(state.list_actions("processing")), 1)

            closed = state.close_action(aid, "applied")
            self.assertEqual(closed["result"], "applied")
            self.assertEqual(len(state.list_actions("processing")), 0)
            self.assertEqual(len(state.list_actions("done")), 1)


if __name__ == "__main__":
    unittest.main()
