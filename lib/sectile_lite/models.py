"""Normalized ticket models, stage helpers, and text utilities."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

STAGES: tuple[str, ...] = (
    "new",
    "clarified",
    "specified",
    "implemented",
    "reviewed",
    "finished",
)

STAGE_ALIASES: dict[str, str] = {
    "new": "new",
    "untouched": "new",
    "clarified": "clarified",
    "specified": "specified",
    "implemented": "implemented",
    "reviewed": "reviewed",
    "finished": "finished",
    "closed": "finished",
    "done": "finished",
}

STAGE_COLORS: dict[str, str] = {
    "new": "7d8590",
    "clarified": "2b7fb3",
    "specified": "7a5cc4",
    "implemented": "c27c0e",
    "reviewed": "2f8a6d",
    "finished": "3d9a4f",
}

# In-progress ("active") step labels. Each one maps to the stage it starts from, so
# ``#implementing`` still routes like ``#specified`` while telling readers that the
# implementation is under way. The canonical stage only advances when the step ends.
ACTIVE_STEPS: dict[str, str] = {
    "clarifying": "new",
    "specifying": "clarified",
    "implementing": "specified",
    "reviewing": "implemented",
    "handing-off": "reviewed",
}

ACTIVE_STEP_FOR_STAGE: dict[str, str] = {base: step for step, base in ACTIVE_STEPS.items()}

ACTIVE_STEP_COLORS: dict[str, str] = {
    "clarifying": "8ec3e6",
    "specifying": "b9a6e8",
    "implementing": "e8b96a",
    "reviewing": "7fc9ae",
    "handing-off": "8fcf9b",
}

NEXT_SKILL: dict[str, str | None] = {
    "new": "sectile-lite-clarify-issue",
    "clarified": "sectile-lite-specify-issue",
    "specified": "sectile-lite-implement-issue",
    "implemented": "sectile-lite-adjust-issue",
    "reviewed": "sectile-lite-handoff-issue",
    "finished": None,
}

_REVIEW_STATUS_RE = re.compile(r"review|revue|validation|qa", re.IGNORECASE)


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format with Z suffix."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalize_stage_name(name: str) -> str:
    """Resolve a stage name or alias (with or without leading #) to a canonical stage."""
    cleaned = name.strip().lstrip("#").lower()
    if cleaned in ACTIVE_STEPS:
        raise ValueError(
            f"{name!r} is an in-progress step label, not a stage; use `sectile-lite start <key>` "
            f"to mark it, or one of {', '.join(STAGES)} to complete a stage"
        )
    if cleaned not in STAGE_ALIASES:
        raise ValueError(f"Unknown stage {name!r}; expected one of {', '.join(STAGES)}")
    return STAGE_ALIASES[cleaned]


def is_stage_label(label: str) -> bool:
    """Return True if label is a Sectile stage label, alias, or in-progress step label."""
    cleaned = label.strip().lstrip("#").lower()
    return cleaned in STAGE_ALIASES or cleaned in ACTIVE_STEPS


def active_step_for(stage: str) -> str:
    """Return the in-progress step label name that starts from ``stage``.

    Raises ``ValueError`` for ``finished`` (nothing left to start) or unknown stages.
    """
    canonical = normalize_stage_name(stage)
    step = ACTIVE_STEP_FOR_STAGE.get(canonical)
    if step is None:
        raise ValueError(f"Stage {canonical!r} has no next step to start")
    return step


def stage_label_token(stage: str, active: bool = False) -> str:
    """Return the label name (without ``#``) for a stage, or for its in-progress step."""
    canonical = normalize_stage_name(stage)
    return active_step_for(canonical) if active else canonical


def stage_label_color(token: str) -> str:
    """Return the hex color (without ``#``) for a stage or in-progress step label name."""
    return STAGE_COLORS.get(token) or ACTIVE_STEP_COLORS.get(token) or "7d8590"


def extract_stage_and_step(
    labels: list[str],
    status: str = "",
    status_category: str = "",
) -> tuple[str, bool, str]:
    """Return ``(stage, inferred, active_step)``.

    ``active_step`` is the in-progress step name (e.g. ``implementing``) when the
    winning stage label is an in-progress label, otherwise an empty string. The
    returned ``stage`` is always canonical: the stage the step started from.
    """
    explicit: tuple[str, str] | None = None
    unprefixed: tuple[str, str] | None = None
    for raw in labels:
        text = str(raw).strip()
        if not text:
            continue
        cleaned = text.lstrip("#").lower()
        if cleaned in STAGE_ALIASES:
            resolved = (STAGE_ALIASES[cleaned], "")
        elif cleaned in ACTIVE_STEPS:
            resolved = (ACTIVE_STEPS[cleaned], cleaned)
        else:
            continue
        if text.startswith("#"):
            explicit = resolved
        else:
            unprefixed = resolved

    if explicit is not None:
        return explicit[0], False, explicit[1]
    if unprefixed is not None:
        return unprefixed[0], False, unprefixed[1]
    stage, _ = _infer_stage_from_status(status, status_category)
    return stage, True, ""


def _infer_stage_from_status(status: str, status_category: str) -> tuple[str, bool]:
    cat = (status_category or "").strip().lower()
    st = (status or "").strip()
    if cat in {"done", "completed", "closed"}:
        return "finished", True
    if _REVIEW_STATUS_RE.search(st):
        return "reviewed", True
    if cat in {"in_progress", "started", "indeterminate"}:
        return "implemented", True
    return "new", True


def extract_stage(
    labels: list[str],
    status: str = "",
    status_category: str = "",
) -> tuple[str, bool]:
    """Determine (stage, inferred) from labels, falling back to status heuristics.

    The last explicit ``#<stage>`` label wins. When no explicit ``#`` stage label is
    present, non-prefixed stage aliases are checked, and finally tracker status is
    used to infer a stage. In-progress labels (``#implementing``) resolve to the
    stage they started from.
    """
    stage, inferred, _ = extract_stage_and_step(labels, status=status, status_category=status_category)
    return stage, inferred


def replace_stage_label(labels: list[str], target_stage: str, active: bool = False) -> list[str]:
    """Replace any existing stage labels with ``#<target_stage>`` preserving other labels.

    With ``active=True`` the new label is the in-progress step that starts from
    ``target_stage`` (e.g. ``specified`` -> ``#implementing``).
    """
    token = stage_label_token(target_stage, active=active)
    kept: list[str] = []
    for raw in labels:
        text = str(raw).strip()
        if text and not is_stage_label(text):
            kept.append(text)
    kept.append(f"#{token}")
    return kept


def slugify(text: str, max_len: int = 48) -> str:
    """Convert text into a lowercase ASCII hyphenated slug."""
    normalized = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower()).strip("-")
    if not cleaned:
        return "task"
    if len(cleaned) <= max_len:
        return cleaned
    truncated = cleaned[:max_len].rstrip("-")
    return truncated or "task"


def _split_oversized_block(block: str, limit: int) -> list[str]:
    """Split a single oversized paragraph by lines, then by character window."""
    if len(block) <= limit:
        return [block]
    chunks: list[str] = []
    current_lines: list[str] = []
    current_len = 0

    for line in block.splitlines(keepends=True):
        if len(line) > limit:
            if current_lines:
                chunks.append("".join(current_lines).rstrip("\n"))
                current_lines = []
                current_len = 0
            for idx in range(0, len(line), limit):
                piece = line[idx : idx + limit].rstrip("\n")
                if piece:
                    chunks.append(piece)
            continue
        if current_len + len(line) > limit and current_lines:
            chunks.append("".join(current_lines).rstrip("\n"))
            current_lines = [line]
            current_len = len(line)
        else:
            current_lines.append(line)
            current_len += len(line)

    if current_lines:
        tail = "".join(current_lines).rstrip("\n")
        if tail:
            chunks.append(tail)
    return chunks


def split_comment_parts(body: str, max_chars: int = 30000) -> list[str]:
    """Split an oversized comment into numbered Markdown parts without dropping text."""
    text = (body or "").strip()
    if not text:
        return [""]
    if len(text) <= max_chars:
        return [text]

    # Reserve space for "Part 999/999\n\n" header.
    header_reserve = 24
    inner_limit = max(200, max_chars - header_reserve)

    paragraphs = re.split(r"\n{2,}", text)
    raw_parts: list[str] = []
    current: list[str] = []
    current_len = 0

    for para in paragraphs:
        if len(para) > inner_limit:
            if current:
                raw_parts.append("\n\n".join(current))
                current = []
                current_len = 0
            raw_parts.extend(_split_oversized_block(para, inner_limit))
            continue

        added_len = len(para) + (2 if current else 0)
        if current_len + added_len > inner_limit and current:
            raw_parts.append("\n\n".join(current))
            current = [para]
            current_len = len(para)
        else:
            current.append(para)
            current_len += added_len

    if current:
        raw_parts.append("\n\n".join(current))

    total = len(raw_parts)
    if total <= 1:
        return raw_parts
    return [f"**Part {idx}/{total}**\n\n{part}" for idx, part in enumerate(raw_parts, start=1)]


@dataclass
class Assignee:
    """Normalized ticket assignee."""

    id: str = ""
    name: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Assignee | None:
        if not data or not isinstance(data, dict):
            return None
        name = str(data.get("name") or "")
        uid = str(data.get("id") or "")
        if not uid and not name:
            return None
        return cls(id=uid, name=name)


@dataclass
class Cycle:
    """Normalized sprint / cycle / milestone."""

    id: str = ""
    name: str = ""
    state: str = ""
    start: str = ""
    end: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Cycle | None:
        if not data or not isinstance(data, dict):
            return None
        if not data.get("id") and not data.get("name"):
            return None
        return cls(
            id=str(data.get("id") or data.get("name") or ""),
            name=str(data.get("name") or data.get("id") or ""),
            state=str(data.get("state") or ""),
            start=str(data.get("start") or ""),
            end=str(data.get("end") or ""),
        )


@dataclass
class Comment:
    """Normalized ticket comment."""

    id: str = ""
    author: str = ""
    body: str = ""
    createdAt: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Comment:
        return cls(
            id=str(data.get("id") or ""),
            author=str(data.get("author") or ""),
            body=str(data.get("body") or ""),
            createdAt=str(data.get("createdAt") or ""),
        )


@dataclass
class Ticket:
    """Tracker-agnostic normalized ticket representation."""

    id: str
    key: str
    tracker: str
    project: str
    title: str
    description: str = ""
    stage: str = "new"
    stageInferred: bool = False
    activeStep: str = ""
    status: str = ""
    statusCategory: str = "todo"
    priority: str = ""
    labels: list[str] = field(default_factory=list)
    assignee: Assignee | None = None
    type: str = "Task"
    cycle: Cycle | None = None
    dueDate: str = ""
    url: str = ""
    prUrls: list[str] = field(default_factory=list)
    parent: dict[str, str] | None = None
    createdAt: str = ""
    updatedAt: str = ""
    comments: list[Comment] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "key": self.key,
            "tracker": self.tracker,
            "project": self.project,
            "title": self.title,
            "description": self.description,
            "stage": self.stage,
            "stageInferred": self.stageInferred,
            "activeStep": self.activeStep,
            "status": self.status,
            "statusCategory": self.statusCategory,
            "priority": self.priority,
            "labels": list(self.labels),
            "assignee": self.assignee.to_dict() if self.assignee else None,
            "type": self.type,
            "cycle": self.cycle.to_dict() if self.cycle else None,
            "dueDate": self.dueDate,
            "url": self.url,
            "prUrls": list(self.prUrls),
            "parent": dict(self.parent) if self.parent else None,
            "createdAt": self.createdAt,
            "updatedAt": self.updatedAt,
            "comments": [c.to_dict() for c in self.comments],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Ticket:
        return cls(
            id=str(data.get("id") or data.get("key") or ""),
            key=str(data.get("key") or ""),
            tracker=str(data.get("tracker") or ""),
            project=str(data.get("project") or ""),
            title=str(data.get("title") or ""),
            description=str(data.get("description") or ""),
            stage=str(data.get("stage") or "new"),
            stageInferred=bool(data.get("stageInferred", False)),
            activeStep=str(data.get("activeStep") or ""),
            status=str(data.get("status") or ""),
            statusCategory=str(data.get("statusCategory") or "todo"),
            priority=str(data.get("priority") or ""),
            labels=[str(x) for x in (data.get("labels") or [])],
            assignee=Assignee.from_dict(data.get("assignee")),
            type=str(data.get("type") or "Task"),
            cycle=Cycle.from_dict(data.get("cycle")),
            dueDate=str(data.get("dueDate") or ""),
            url=str(data.get("url") or ""),
            prUrls=[str(x) for x in (data.get("prUrls") or [])],
            parent=dict(data["parent"]) if isinstance(data.get("parent"), dict) else None,
            createdAt=str(data.get("createdAt") or ""),
            updatedAt=str(data.get("updatedAt") or ""),
            comments=[Comment.from_dict(c) for c in (data.get("comments") or []) if isinstance(c, dict)],
        )


@dataclass
class CheckResult:
    """Single diagnostic entry emitted by ``doctor``."""

    name: str
    status: str  # "passed" | "failed" | "skipped"
    detail: str
    fix: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
