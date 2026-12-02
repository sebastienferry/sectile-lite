"""Ticket scout: rank tickets and recommend what to work on next.

The ranking is deterministic and read-only. It is shared by ``sectile-lite next``,
the ``sectile-lite-next`` skill and the daily brief, so they always agree. The
judgment calls a tracker cannot answer (sessions waiting on the user, comments
that ask them something) are left to the calling skill, as the scout contract
(``sectile-lite contract scout``) describes.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable

from sectile_lite.models import NEXT_SKILL, STAGES, Ticket

DEFAULT_RANKING: tuple[str, ...] = ("blocking", "due", "in-flight", "priority", "source")
DEFAULT_COUNT = 3
DEFAULT_STALE_DAYS = 5

BLOCKING_LABELS = frozenset({"blocker", "blocking", "blocks-others"})

_PRIORITY_ORDER: dict[str, int] = {
    "urgent": 0,
    "critical": 0,
    "highest": 0,
    "high": 1,
    "medium": 2,
    "normal": 2,
    "low": 3,
    "lowest": 4,
}

# Furthest stage first: finishing beats starting.
_STAGE_ORDER: dict[str, int] = {"reviewed": 0, "implemented": 1, "specified": 2, "clarified": 3, "new": 4}


def _parse_dt(value: str) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _parse_day(value: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _priority_rank(priority: str) -> int:
    return _PRIORITY_ORDER.get(priority.strip().lower(), 5)


def _label_text(ticket: Ticket) -> str:
    return f"#{ticket.activeStep}" if ticket.activeStep else f"#{ticket.stage}"


def _norm_keys(keys: Iterable[str] | None) -> set[str]:
    return {k.strip().upper() for k in (keys or []) if k and k.strip()}


def _sentence(parts: list[str]) -> str:
    text = "; ".join(parts)
    return (text[:1].upper() + text[1:] + ".") if text else ""


def _within_work_hours(now: datetime, work_hours: dict[str, Any] | None) -> bool:
    if not isinstance(work_hours, dict):
        return True
    try:
        start = datetime.strptime(str(work_hours.get("start", "00:00")), "%H:%M").time()
        end = datetime.strptime(str(work_hours.get("end", "23:59")), "%H:%M").time()
    except ValueError:
        return True
    local = now.astimezone().time()
    minutes = local.hour * 60 + local.minute
    start_m = start.hour * 60 + start.minute
    # The last hour of the day counts as outside: finish rather than start.
    last_m = max(start_m, end.hour * 60 + end.minute - 60)
    return start_m <= minutes < last_m


def rank_tickets(
    tickets: list[Ticket],
    *,
    now: datetime | None = None,
    count: int | None = None,
    ranking: Iterable[str] | None = None,
    stale_days: int | None = None,
    work_hours: dict[str, Any] | None = None,
    running: Iterable[str] | None = None,
    queued: Iterable[str] | None = None,
    me: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Rank ``tickets`` and return the scout's answer as a JSON-serialisable dict.

    ``running`` and ``queued`` are ticket keys whose session is working or waiting
    for a slot; ``me`` are the user's own assignee ids or names. When ``running``
    and ``queued`` are both ``None`` the sessions are unknown (``sessionsKnown``).
    """
    now = now or datetime.now(timezone.utc)
    today = now.astimezone().date()
    tomorrow = today + timedelta(days=1)
    count = DEFAULT_COUNT if count is None else max(0, int(count))
    stale_days = DEFAULT_STALE_DAYS if stale_days is None else int(stale_days)
    criteria = [c for c in (ranking or DEFAULT_RANKING) if c in DEFAULT_RANKING] or list(DEFAULT_RANKING)
    sessions_known = running is not None or queued is not None
    running_keys = _norm_keys(running)
    queued_keys = _norm_keys(queued)
    my_names = {m.strip().lower() for m in (me or []) if m and m.strip()}
    in_hours = _within_work_hours(now, work_hours)
    if not in_hours and "in-flight" in criteria:
        criteria = ["in-flight"] + [c for c in criteria if c != "in-flight"]

    candidates: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    not_today: list[dict[str, str]] = []

    for index, ticket in enumerate(tickets):
        key = ticket.key
        if ticket.stage == "finished" or ticket.statusCategory == "done":
            continue
        if key.upper() in running_keys:
            not_today.append({"key": key, "reason": "Its session is working."})
            continue
        if key.upper() in queued_keys:
            not_today.append({"key": key, "reason": "Already queued for a session."})
            continue
        if ticket.cycle and ticket.cycle.start:
            start_day = _parse_day(ticket.cycle.start)
            if start_day and start_day > today:
                not_today.append({"key": key, "reason": f"Its cycle {ticket.cycle.name or ''} starts on {start_day}.".replace("  ", " ")})
                continue
        if my_names and ticket.assignee:
            ids = {ticket.assignee.id.strip().lower(), ticket.assignee.name.strip().lower()} - {""}
            if ids and not ids & my_names:
                not_today.append({"key": key, "reason": f"Assigned to {ticket.assignee.name or ticket.assignee.id}."})
                continue

        labels = {str(l).strip().lstrip("#").lower() for l in ticket.labels}
        blocking = bool(labels & BLOCKING_LABELS)
        due_day = _parse_day(ticket.dueDate) or (_parse_day(ticket.cycle.end) if ticket.cycle else None)
        due_soon = bool(due_day and due_day <= tomorrow)
        in_flight = ticket.stage != "new" or bool(ticket.activeStep)
        updated = _parse_dt(ticket.updatedAt)
        stale_for = (now - updated).days if updated else 0
        stale = in_flight and stale_days > 0 and stale_for >= stale_days

        reasons: list[str] = []
        if blocking:
            reasons.append("blocks other work")
        if due_soon and due_day:
            reasons.append("overdue since " + str(due_day) if due_day < today else f"due {'today' if due_day == today else 'tomorrow'}")
        if ticket.activeStep:
            reasons.append(f"#{ticket.activeStep} stopped: resume it")
        elif in_flight:
            reasons.append(f"in flight at #{ticket.stage}")
        if stale:
            reasons.append(f"no update for {stale_for} days")
        if ticket.priority and _priority_rank(ticket.priority) <= 1:
            reasons.append(f"priority {ticket.priority}")
        if not reasons:
            reasons.append("next in the queue")

        keys_by_criterion = {
            "blocking": 0 if blocking else 1,
            "due": (0, due_day.toordinal()) if due_soon and due_day else (1, 0),
            "in-flight": (_STAGE_ORDER.get(ticket.stage, 5), 0 if stale else 1),
            "priority": _priority_rank(ticket.priority),
            "source": index,
        }
        sort_key = tuple(keys_by_criterion[c] for c in criteria) + (index,)
        skill = NEXT_SKILL.get(ticket.stage) or ""
        candidates.append(
            (
                sort_key,
                {
                    "kind": "resume" if ticket.activeStep else "start",
                    "key": key,
                    "url": ticket.url,
                    "label": _label_text(ticket),
                    "title": ticket.title,
                    "skill": skill,
                    "command": f"/{skill} {key}" if skill else "",
                    "reason": _sentence(reasons),
                    "startsNewWork": not in_flight,
                },
            )
        )

    candidates.sort(key=lambda item: item[0])
    recommendations = []
    for rank, (_, rec) in enumerate(candidates[:count], start=1):
        if not in_hours and rec["startsNewWork"]:
            rec["reason"] = rec["reason"][:-1] + "; outside working hours, prefer finishing what is in flight."
        recommendations.append({"rank": rank, **rec})

    return {
        "generatedAt": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "ranking": criteria,
        "withinWorkHours": in_hours,
        "sessionsKnown": sessions_known,
        "recommendations": recommendations,
        "more": max(0, len(candidates) - count),
        "notToday": not_today,
    }


def format_markdown(result: dict[str, Any]) -> str:
    """Render the scout's answer as the 🧭 Next block the skills show."""
    lines = ["🧭 Next"]
    for rec in result.get("recommendations", []):
        key = f"[{rec['key']}]({rec['url']})" if rec.get("url") else rec["key"]
        lines.append(f"{rec['rank']}. **{key}** · `{rec['label']}` · {rec['title']}")
        run = f" Run: `{rec['command']}`" if rec.get("command") else ""
        lines.append(f"   Why: {rec['reason']}{run}")
    if not result.get("recommendations"):
        lines.append("Nothing to start: every open ticket is running, queued or set aside.")
    if result.get("notToday"):
        lines.append("Not today: " + " · ".join(f"{n['key']} ({n['reason'].rstrip('.')})" for n in result["notToday"]))
    if not result.get("sessionsKnown"):
        lines.append("Sessions unknown: a ticket listed here may already be running.")
    return "\n".join(lines)


__all__ = ["DEFAULT_RANKING", "STAGES", "format_markdown", "rank_tickets"]
