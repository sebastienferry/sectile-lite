"""Local HTTP server for the multi-tracker Sectile Board."""

from __future__ import annotations

import json
import re
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from sectile_lite import __version__
from sectile_lite.config import ResolvedConfig
from sectile_lite.models import Ticket, normalize_stage_name
from sectile_lite.state import LocalState
from sectile_lite.trackers import TrackerAdapter, TrackerError, create_tracker

MAX_BODY = 64 * 1024
SAFE_KEY_RE = re.compile(r"^[A-Za-z0-9_./#-]{1,120}$")


def default_board_html_path() -> Path:
    """Return path to ``skills/sectile-lite-board/board.html`` relative to repository root."""
    return Path(__file__).resolve().parent.parent.parent / "skills" / "sectile-lite-board" / "board.html"


class BoardService:
    """Backs the HTTP handlers with ``LocalState`` and an active ``TrackerAdapter``."""

    def __init__(
        self,
        state: LocalState,
        cfg: ResolvedConfig,
        port: int,
        html_path: Path | None = None,
        tracker: TrackerAdapter | None = None,
        auto_apply_moves: bool | None = None,
    ) -> None:
        self.state = state
        self.cfg = cfg
        self.port = port
        self.html_path = html_path or default_board_html_path()
        self.tracker = tracker or create_tracker(cfg)
        self.auto_apply_moves = (cfg.tracker_type == "local") if auto_apply_moves is None else auto_apply_moves

    def page(self) -> str:
        html = self.html_path.read_text(encoding="utf-8")
        board_config = {
            "local": True,
            "version": __version__,
            "tracker": self.cfg.tracker_type,
            "project": self.tracker.project_id(),
            "query": str(self.cfg.tracker_settings.get("defaultQuery") or ""),
            "url": f"http://127.0.0.1:{self.port}/",
            "autoApplyMoves": self.auto_apply_moves,
        }
        payload = json.dumps(board_config).replace("<", "\\u003c")
        marker = "const CONFIG = __BOARD_CONFIG__;"
        if marker not in html:
            raise RuntimeError(f"{self.html_path} has no {marker!r} marker")
        return html.replace(marker, f"const CONFIG = {payload};", 1)

    def search(self, query: str = "") -> dict[str, Any]:
        data = self.state.load()
        pending = self.state.list_actions("pending") + self.state.list_actions("processing")
        pending_moves = {a["ticket"]: a for a in pending if a.get("type") == "move" and a.get("ticket")}

        q = query.strip().lower()
        tickets: list[dict[str, Any]] = []
        for key, entry in data.get("tickets", {}).items():
            if not isinstance(entry, dict):
                continue
            raw_ticket = entry.get("ticket")
            if not isinstance(raw_ticket, dict):
                continue
            ticket = json.loads(json.dumps(raw_ticket))
            ticket.setdefault("key", key)
            if key in pending_moves:
                move = pending_moves[key]
                if move.get("stage"):
                    ticket["stage"] = move["stage"]
                    ticket["stageInferred"] = False
                    ticket["activeStep"] = ""
                if isinstance(move.get("labels"), list):
                    ticket["labels"] = move["labels"]
            if q:
                haystack = " ".join(
                    [
                        str(ticket.get("key") or ""),
                        str(ticket.get("title") or ""),
                        str(ticket.get("status") or ""),
                        str((ticket.get("assignee") or {}).get("name") or ""),
                        " ".join(ticket.get("labels") or []),
                    ]
                ).lower()
                if q not in haystack:
                    continue
            tickets.append(ticket)

        tickets.sort(key=lambda t: str(t.get("updatedAt") or t.get("createdAt") or ""), reverse=True)
        return {
            "tickets": tickets,
            "tracker": data.get("tracker") or self.cfg.tracker_type,
            "project": data.get("project") or self.tracker.project_id(),
            "refreshedAt": data.get("refreshedAt") or "",
            "pendingActions": len(pending),
        }

    def handle_action(self, action: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        kind = str(action.get("type") or "")
        ticket_key = str(action.get("ticket") or "").strip()
        if kind not in {"move", "start"}:
            raise ValueError(f"Unknown action type {kind!r}")
        if not SAFE_KEY_RE.fullmatch(ticket_key) or ".." in ticket_key:
            raise ValueError(f"Invalid ticket key {ticket_key!r}")

        if kind == "move":
            raw_stage = str(action.get("stage") or "")
            if not raw_stage and isinstance(action.get("labels"), list):
                for lbl in action["labels"]:
                    if str(lbl).startswith("#"):
                        raw_stage = str(lbl)
            target_stage = normalize_stage_name(raw_stage)
            if self.auto_apply_moves:
                updated = self.tracker.set_stage(ticket_key, target_stage)
                self.state.upsert_ticket(updated)
                return int(HTTPStatus.OK), {
                    "applied": True,
                    "type": "move",
                    "ticket": updated.key,
                    "stage": updated.stage,
                    "labels": updated.labels,
                }
            action = dict(action)
            action["stage"] = target_stage

        queued = self.state.queue_action(action)
        return int(HTTPStatus.ACCEPTED), queued

    def refresh(self, query: str | None = None) -> dict[str, Any]:
        tickets = self.tracker.list_tickets(query=query)
        updated = self.state.upsert_tickets(
            tickets,
            tracker=self.cfg.tracker_type,
            project=self.tracker.project_id(),
            query=query or "",
            replace_missing=True,
        )
        return {
            "count": len(tickets),
            "tracker": self.cfg.tracker_type,
            "project": self.tracker.project_id(),
            "refreshedAt": updated.get("refreshedAt", ""),
        }

    def create_ticket(self, payload: dict[str, Any]) -> dict[str, Any]:
        title = str(payload.get("title") or "").strip()
        if not title:
            raise ValueError("Ticket title is required")
        description = str(payload.get("description") or "")
        priority = str(payload.get("priority") or "Medium")
        issue_type = str(payload.get("type") or "Task")
        labels = [str(x) for x in payload.get("labels", [])] if isinstance(payload.get("labels"), list) else None
        created: Ticket = self.tracker.create_ticket(
            title=title,
            description=description,
            priority=priority,
            labels=labels,
            issue_type=issue_type,
        )
        self.state.upsert_ticket(created)
        return created.to_dict()


class BoardHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the local Sectile Board."""

    service: BoardService
    server_version = f"SectileLiteBoard/{__version__}"

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write(f"{self.log_date_time_string()} {fmt % args}\n")

    def _send_body(self, status: int, body: str | bytes, content_type: str) -> None:
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status: int, obj: Any) -> None:
        self._send_body(status, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def _same_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        port = self.server.server_port  # type: ignore[attr-defined]
        allowed = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
        return origin in allowed

    def _read_json_body(self) -> dict[str, Any]:
        ctype = self.headers.get("Content-Type") or ""
        if not ctype.startswith("application/json"):
            raise PermissionError("unsupported media type")
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            raise ValueError("empty or oversized body")
        raw = self.rfile.read(length)
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("send a JSON object")
        return data

    def do_GET(self) -> None:
        url = urlparse(self.path)
        try:
            if url.path in ("/", "/index.html"):
                self._send_body(HTTPStatus.OK, self.service.page(), "text/html; charset=utf-8")
            elif url.path == "/api/search":
                q = parse_qs(url.query).get("q", [""])[0]
                self._send_json(HTTPStatus.OK, self.service.search(q))
            elif url.path == "/api/state":
                self._send_json(HTTPStatus.OK, self.service.state.load())
            elif url.path == "/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "version": __version__,
                        "tracker": self.service.cfg.tracker_type,
                        "project": self.service.tracker.project_id(),
                    },
                )
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        except RuntimeError as err:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(err)})

    def do_POST(self) -> None:
        url = urlparse(self.path)
        if url.path not in {"/api/actions", "/api/refresh", "/api/tickets"}:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        if not self._same_origin():
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "cross-origin request refused"})
            return
        try:
            if url.path == "/api/refresh":
                ctype = self.headers.get("Content-Type") or ""
                query: str | None = None
                if ctype.startswith("application/json") and int(self.headers.get("Content-Length") or 0) > 0:
                    payload = self._read_json_body()
                    query = payload.get("query")
                self._send_json(HTTPStatus.OK, self.service.refresh(query=query))
                return

            payload = self._read_json_body()
            if url.path == "/api/actions":
                status, result = self.service.handle_action(payload)
                self._send_json(status, result)
            elif url.path == "/api/tickets":
                created = self.service.create_ticket(payload)
                self._send_json(HTTPStatus.CREATED, created)
        except PermissionError as err:
            self._send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": str(err)})
        except (ValueError, json.JSONDecodeError) as err:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(err)})
        except TrackerError as err:
            self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(err)})


def make_board_server(
    service: BoardService,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> ThreadingHTTPServer:
    """Create a bound ``ThreadingHTTPServer`` instance without starting the loop."""

    class _BoundHandler(BoardHandler):
        pass

    _BoundHandler.service = service
    return ThreadingHTTPServer((host, port), _BoundHandler)
