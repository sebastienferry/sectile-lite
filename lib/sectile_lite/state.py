"""Local workstation state cache and atomic action queue."""

from __future__ import annotations

import copy
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sectile_lite.config import read_json, state_dir, write_json_atomic
from sectile_lite.models import Ticket, utc_now_iso


def _parse_iso(ts: str) -> datetime | None:
    if not ts:
        return None
    try:
        normalized = ts.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


class LocalState:
    """Manages ``tickets.json`` and ``actions/{pending,processing,done}/``."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or state_dir()).expanduser().resolve()
        self.tickets_file = self.root / "tickets.json"
        self.pending_dir = self.root / "actions" / "pending"
        self.processing_dir = self.root / "actions" / "processing"
        self.done_dir = self.root / "actions" / "done"

    def load(self) -> dict[str, Any]:
        data = read_json(
            self.tickets_file,
            {
                "version": 2,
                "tracker": "",
                "project": "",
                "query": "",
                "refreshedAt": "",
                "tickets": {},
            },
        )
        if not isinstance(data, dict) or not isinstance(data.get("tickets"), dict):
            raise RuntimeError(f"{self.tickets_file} is malformed: missing 'tickets' mapping")
        return data

    def save(self, data: dict[str, Any]) -> None:
        write_json_atomic(self.tickets_file, data)

    def is_fresh(
        self,
        ttl_minutes: int,
        key: str | None = None,
        query: str | None = None,
        tracker: str | None = None,
        project: str | None = None,
    ) -> bool:
        if ttl_minutes <= 0 or not self.tickets_file.is_file():
            return False
        data = self.load()
        if tracker and data.get("tracker") and data.get("tracker") != tracker:
            return False
        if project is not None and data.get("project") and data.get("project") != project:
            return False
        if key is not None:
            entry = data["tickets"].get(key)
            if not isinstance(entry, dict):
                return False
            ts = _parse_iso(str(entry.get("fetchedAt") or ""))
        else:
            if query is not None and data.get("query", "") != query:
                return False
            ts = _parse_iso(str(data.get("refreshedAt") or ""))
        if ts is None:
            return False
        age_seconds = (datetime.now(timezone.utc) - ts).total_seconds()
        return age_seconds < ttl_minutes * 60

    def upsert_tickets(
        self,
        tickets: list[Ticket],
        tracker: str,
        project: str,
        query: str = "",
        replace_missing: bool = False,
    ) -> dict[str, Any]:
        data = self.load()
        existing = data.get("tickets", {})
        now = utc_now_iso()
        next_tickets = {} if replace_missing else copy.deepcopy(existing)

        for t in tickets:
            prev = existing.get(t.key) if isinstance(existing.get(t.key), dict) else {}
            local_meta = copy.deepcopy(prev.get("local") or {})
            next_tickets[t.key] = {
                "ticket": t.to_dict(),
                "fetchedAt": now,
                "local": local_meta,
            }

        # When replace_missing is True, preserve orphaned entries that have active local metadata?
        # Keep only active entries returned by the query; caller can still inspect local worktrees.
        data["version"] = 2
        data["tracker"] = tracker
        data["project"] = project
        data["query"] = query
        data["refreshedAt"] = now
        data["tickets"] = next_tickets
        self.save(data)
        return data

    def upsert_ticket(self, ticket: Ticket) -> dict[str, Any]:
        data = self.load()
        existing = data["tickets"].get(ticket.key)
        local_meta = copy.deepcopy(existing.get("local") or {}) if isinstance(existing, dict) else {}
        data["tickets"][ticket.key] = {
            "ticket": ticket.to_dict(),
            "fetchedAt": utc_now_iso(),
            "local": local_meta,
        }
        if not data.get("tracker"):
            data["tracker"] = ticket.tracker
        if not data.get("project"):
            data["project"] = ticket.project
        self.save(data)
        return data

    def update_local(self, key: str, patch: dict[str, Any]) -> dict[str, Any]:
        data = self.load()
        entry = data["tickets"].setdefault(key, {"ticket": {"key": key}, "fetchedAt": "", "local": {}})
        local_meta = entry.setdefault("local", {})
        for k, v in patch.items():
            if isinstance(v, dict) and isinstance(local_meta.get(k), dict):
                local_meta[k].update(v)
            else:
                local_meta[k] = copy.deepcopy(v)
        self.save(data)
        return entry

    def _bucket_dir(self, bucket: str) -> Path:
        mapping = {
            "pending": self.pending_dir,
            "processing": self.processing_dir,
            "done": self.done_dir,
        }
        if bucket not in mapping:
            raise ValueError(f"Unknown action bucket {bucket!r}")
        return mapping[bucket]

    def list_actions(self, bucket: str = "pending") -> list[dict[str, Any]]:
        folder = self._bucket_dir(bucket)
        if not folder.is_dir():
            return []
        items: list[dict[str, Any]] = []
        for path in sorted(folder.glob("*.json")):
            try:
                obj = read_json(path, None)
            except RuntimeError:
                continue
            if isinstance(obj, dict):
                items.append(obj)
        return items

    def queue_action(self, action: dict[str, Any]) -> dict[str, Any]:
        kind = str(action.get("type") or "")
        if kind not in {"move", "start"}:
            raise ValueError(f"Unsupported action type {kind!r}")
        ticket = str(action.get("ticket") or "").strip()
        if not ticket:
            raise ValueError("Action requires a ticket key")

        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        record: dict[str, Any] = {
            "id": f"{now_ms}-{secrets.token_hex(3)}",
            "type": kind,
            "ticket": ticket,
            "createdAt": utc_now_iso(),
        }
        for key in ("stage", "labels", "skill", "command", "autonomous", "title", "url", "label"):
            if key in action:
                record[key] = action[key]

        write_json_atomic(self.pending_dir / f"{record['id']}.json", record)
        return record

    def claim_action(self, action_id: str) -> dict[str, Any] | None:
        src = self.pending_dir / f"{action_id}.json"
        dst = self.processing_dir / f"{action_id}.json"
        self.processing_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(src, dst)
        except FileNotFoundError:
            return None
        obj = read_json(dst, None)
        return obj if isinstance(obj, dict) else None

    def close_action(self, action_id: str, result: str) -> dict[str, Any]:
        src = self.processing_dir / f"{action_id}.json"
        if not src.exists():
            src = self.pending_dir / f"{action_id}.json"
        obj = read_json(src, None)
        if not isinstance(obj, dict):
            raise FileNotFoundError(f"Action {action_id!r} not found")
        obj["result"] = result
        obj["doneAt"] = utc_now_iso()
        dst = self.done_dir / f"{action_id}.json"
        write_json_atomic(dst, obj)
        try:
            src.unlink()
        except FileNotFoundError:
            pass
        return obj

    def stale_processing_actions(self, older_than_seconds: int = 3600) -> list[dict[str, Any]]:
        now = datetime.now(timezone.utc).timestamp()
        stale: list[dict[str, Any]] = []
        if not self.processing_dir.is_dir():
            return stale
        for path in sorted(self.processing_dir.glob("*.json")):
            try:
                mtime = path.stat().st_mtime
                if now - mtime >= older_than_seconds:
                    obj = read_json(path, {})
                    if isinstance(obj, dict):
                        obj.setdefault("id", path.stem)
                        stale.append(obj)
            except (OSError, RuntimeError):
                continue
        return stale

    def missing_local_paths(self) -> list[dict[str, str]]:
        if not self.tickets_file.is_file():
            return []
        data = self.load()
        issues: list[dict[str, str]] = []
        for key, entry in data.get("tickets", {}).items():
            if not isinstance(entry, dict):
                continue
            local_meta = entry.get("local")
            if not isinstance(local_meta, dict):
                continue
            for field in ("repo", "worktree", "workspace"):
                val = local_meta.get(field)
                if isinstance(val, str) and val and not Path(val).exists():
                    issues.append({"key": key, "field": field, "path": val})
        return issues
