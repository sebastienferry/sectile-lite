"""Integration tests for the local multi-tracker Sectile Board HTTP server."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "lib"
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))

from sectile_lite.board_server import BoardService, make_board_server  # noqa: E402
from sectile_lite.config import ResolvedConfig  # noqa: E402
from sectile_lite.state import LocalState  # noqa: E402
from sectile_lite.trackers.local_md import LocalMarkdownTracker  # noqa: E402


class TestBoardServer(unittest.TestCase):
    def _request(self, url: str, method: str = "GET", body: dict | None = None, headers: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req_headers = dict(headers or {})
        if body is not None:
            req_headers.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8")
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode("utf-8")

    def test_board_server_endpoints_and_security(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks_dir = root / "tasks"
            state = LocalState(root / "state")
            cfg = ResolvedConfig(
                tracker_type="local",
                tracker_settings={"dir": str(tasks_dir), "prefix": "TASK", "defaultStatus": "Todo"},
                all_trackers={"local": {"dir": str(tasks_dir), "prefix": "TASK", "defaultStatus": "Todo"}},
            )
            tracker = LocalMarkdownTracker(cfg.tracker_settings)
            tracker.create_ticket("First board ticket", "Initial desc", priority="High")

            service = BoardService(state=state, cfg=cfg, port=0, tracker=tracker)
            service.refresh()
            httpd = make_board_server(service, host="127.0.0.1", port=0)
            port = httpd.server_port
            service.port = port
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()

            try:
                base = f"http://127.0.0.1:{port}"
                st, html = self._request(f"{base}/")
                self.assertEqual(st, 200)
                self.assertIn("Sectile Board", html)
                self.assertNotIn("__BOARD_CONFIG__", html)

                st, health = self._request(f"{base}/health")
                self.assertEqual(st, 200)
                self.assertTrue(json.loads(health)["ok"])

                st, search_raw = self._request(f"{base}/api/search")
                self.assertEqual(st, 200)
                search = json.loads(search_raw)
                self.assertEqual(len(search["tickets"]), 1)
                self.assertEqual(search["tickets"][0]["key"], "TASK-001")

                # Local tracker applies moves immediately
                st, move_raw = self._request(
                    f"{base}/api/actions",
                    method="POST",
                    body={"type": "move", "ticket": "TASK-001", "stage": "specified"},
                )
                self.assertEqual(st, 200)
                self.assertTrue(json.loads(move_raw)["applied"])
                self.assertEqual(tracker.get_ticket("TASK-001").stage, "specified")

                # Start action is queued (202 Accepted)
                st, start_raw = self._request(
                    f"{base}/api/actions",
                    method="POST",
                    body={"type": "start", "ticket": "TASK-001", "skill": "sectile-lite-implement-issue"},
                )
                self.assertEqual(st, 202)
                self.assertEqual(len(state.list_actions("pending")), 1)

                # Create ticket via POST /api/tickets
                st, created_raw = self._request(
                    f"{base}/api/tickets",
                    method="POST",
                    body={"title": "Second task from board", "priority": "Medium"},
                )
                self.assertEqual(st, 201)
                self.assertEqual(json.loads(created_raw)["key"], "TASK-002")

                # Cross-origin POST refused with 403
                st, _ = self._request(
                    f"{base}/api/actions",
                    method="POST",
                    body={"type": "start", "ticket": "TASK-001"},
                    headers={"Origin": "https://evil.example.com"},
                )
                self.assertEqual(st, 403)

                # Invalid ticket key rejected with 400
                st, _ = self._request(
                    f"{base}/api/actions",
                    method="POST",
                    body={"type": "move", "ticket": "../etc/passwd", "stage": "new"},
                )
                self.assertEqual(st, 400)
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
