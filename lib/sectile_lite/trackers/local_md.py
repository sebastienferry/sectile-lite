"""Local Markdown task tracker (one file per task with YAML frontmatter)."""

from __future__ import annotations

import copy
import os
import re
import secrets
from pathlib import Path
from typing import Any

from sectile_lite.models import (
    Assignee,
    CheckResult,
    Comment,
    Cycle,
    Ticket,
    extract_stage_and_step,
    normalize_stage_name,
    replace_stage_label,
    slugify,
    split_comment_parts,
    utc_now_iso,
)
from sectile_lite.trackers.base import TrackerAdapter, TrackerError

_YAML_BOOL_OR_NUM_RE = re.compile(r"^(true|false|null|~|-?\d+(\.\d+)?)$", re.IGNORECASE)
_COMMENTS_HEADING_RE = re.compile(r"^##\s+Comments\s*$", re.MULTILINE)
_COMMENT_ENTRY_RE = re.compile(r"^###\s+(.+?)\s*(?:—|--)\s*(\d{4}-\d{2}-\d{2}T[^\s]+)\s*$", re.MULTILINE)


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _strip_unquoted_comment(line: str) -> str:
    """Remove trailing YAML ``# comment`` outside single or double quotes."""
    in_single = False
    in_double = False
    escape = False
    for idx, ch in enumerate(line):
        if escape:
            escape = False
            continue
        if in_double and ch == "\\":
            escape = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or line[idx - 1].isspace():
                return line[:idx].rstrip()
    return line


def _parse_scalar(raw: str) -> Any:
    val = raw.strip()
    if val == "" or val in {"null", "~"}:
        return ""
    if val.lower() == "true":
        return True
    if val.lower() == "false":
        return False
    if val.startswith('"') and val.endswith('"') and len(val) >= 2:
        inner = val[1:-1]
        return (
            inner.replace('\\"', '"')
            .replace("\\n", "\n")
            .replace("\\t", "\t")
            .replace("\\\\", "\\")
        )
    if val.startswith("'") and val.endswith("'") and len(val) >= 2:
        return val[1:-1].replace("''", "'")
    return val


def _parse_inline_list(raw: str) -> list[Any]:
    inner = raw.strip()[1:-1].strip()
    if not inner:
        return []
    items: list[str] = []
    cur: list[str] = []
    in_single = False
    in_double = False
    escape = False
    for ch in inner:
        if escape:
            cur.append(ch)
            escape = False
            continue
        if in_double and ch == "\\":
            cur.append(ch)
            escape = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            cur.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            cur.append(ch)
        elif ch == "," and not in_single and not in_double:
            items.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if cur:
        items.append("".join(cur))
    return [_parse_scalar(item) for item in items if item.strip()]


def parse_frontmatter(content: str) -> tuple[dict[str, Any], str]:
    """Parse YAML frontmatter and Markdown body from a task file."""
    if not content.startswith("---"):
        return {}, content
    lines = content.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, content

    end_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, content

    fm_lines = [l.rstrip("\r\n") for l in lines[1:end_idx]]
    body = "".join(lines[end_idx + 1 :]).lstrip("\r\n")
    data: dict[str, Any] = {}
    current_list_key: str | None = None

    for raw_line in fm_lines:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if current_list_key is not None and re.match(r"^\s*-\s+", raw_line):
            item_raw = re.sub(r"^\s*-\s+", "", raw_line, count=1)
            item_clean = _strip_unquoted_comment(item_raw)
            data[current_list_key].append(_parse_scalar(item_clean))
            continue

        current_list_key = None
        if ":" not in raw_line:
            continue
        key, rest = raw_line.split(":", 1)
        key = key.strip()
        val_raw = _strip_unquoted_comment(rest).strip()
        if val_raw == "":
            # Might be followed by block list lines (`  - item`) or empty scalar.
            data[key] = []
            current_list_key = key
        elif val_raw.startswith("[") and val_raw.endswith("]"):
            data[key] = _parse_inline_list(val_raw)
        else:
            data[key] = _parse_scalar(val_raw)

    return data, body


def _quote_yaml_string(value: str) -> str:
    """Serialize string safely for YAML, always quoting `#...` or special characters."""
    if value == "":
        return '""'
    needs_quote = (
        value.startswith("#")
        or "#" in value
        or ": " in value
        or value.endswith(":")
        or any(ch in value for ch in ('"', "'", "[", "]", "{", "}", "\n", "\t", "\\"))
        or value != value.strip()
        or bool(_YAML_BOOL_OR_NUM_RE.match(value))
        or value[0] in "-?:,&*!|>%@`"
    )
    if not needs_quote:
        return value
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def _serialize_yaml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return '""'
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        if not value:
            return "[]"
        inner = ", ".join(_serialize_yaml_value(v) for v in value)
        return f"[{inner}]"
    return _quote_yaml_string(str(value))


_PREFERRED_KEY_ORDER = [
    "id",
    "title",
    "stage",
    "status",
    "priority",
    "type",
    "labels",
    "assignee",
    "cycle",
    "dueDate",
    "prs",
    "parent",
    "created",
    "updated",
]


def dump_frontmatter(data: dict[str, Any], body: str) -> str:
    """Serialize frontmatter mapping + Markdown body cleanly."""
    ordered_keys = [k for k in _PREFERRED_KEY_ORDER if k in data]
    for k in data:
        if k not in ordered_keys:
            ordered_keys.append(k)

    lines = ["---"]
    for key in ordered_keys:
        val = data[key]
        lines.append(f"{key}: {_serialize_yaml_value(val)}")
    lines.append("---")
    body_clean = body.rstrip() + "\n" if body.strip() else ""
    if body_clean:
        return "\n".join(lines) + "\n\n" + body_clean
    return "\n".join(lines) + "\n"


def _split_description_and_comments(body: str) -> tuple[str, list[Comment]]:
    match = _COMMENTS_HEADING_RE.search(body)
    if not match:
        return body.strip(), []
    desc = body[: match.start()].strip()
    comments_block = body[match.end() :].strip()
    if not comments_block:
        return desc, []

    matches = list(_COMMENT_ENTRY_RE.finditer(comments_block))
    if not matches:
        return desc, [Comment(id="1", author="", body=comments_block, createdAt="")]

    comments: list[Comment] = []
    for idx, m in enumerate(matches):
        heading = m.group(1).strip()
        ts = m.group(2).strip()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(comments_block)
        chunk = comments_block[start:end].strip()
        comments.append(
            Comment(
                id=str(idx + 1),
                author=heading,
                body=f"### {heading}\n\n{chunk}" if chunk else heading,
                createdAt=ts,
            )
        )
    return desc, comments


def _rebuild_body(description: str, existing_comments_raw: str, new_entries: list[tuple[str, str, str]]) -> str:
    parts: list[str] = []
    if description.strip():
        parts.append(description.strip())

    comment_sections: list[str] = []
    if existing_comments_raw.strip():
        comment_sections.append(existing_comments_raw.strip())
    for heading, ts, body in new_entries:
        comment_sections.append(f"### {heading} — {ts}\n\n{body.strip()}")

    if comment_sections:
        parts.append("## Comments\n\n" + "\n\n".join(comment_sections))
    return "\n\n".join(parts)


def _status_category(status: str) -> str:
    low = (status or "").strip().lower()
    if low in {"done", "closed", "finished", "completed"}:
        return "done"
    if low in {"in progress", "in_progress", "doing", "active", "in review", "review"}:
        return "in_progress"
    return "todo"


class LocalMarkdownTracker(TrackerAdapter):
    """Stores one Markdown file per task under ``tracker.local.dir``."""

    name = "local"

    def __init__(self, settings: dict[str, Any]) -> None:
        self.tasks_dir = Path(str(settings.get("dir") or "tasks")).expanduser().resolve()
        self.prefix = str(settings.get("prefix") or "TASK").strip().upper() or "TASK"
        self.default_status = str(settings.get("defaultStatus") or "Todo")
        self._key_re = re.compile(rf"^({re.escape(self.prefix)}-\d+)\b", re.IGNORECASE)

    def project_id(self) -> str:
        return str(self.tasks_dir)

    def _task_files(self) -> list[Path]:
        if not self.tasks_dir.is_dir():
            return []
        return sorted(p for p in self.tasks_dir.glob("*.md") if p.is_file() and not p.name.startswith("."))

    def _extract_key_from_path(self, path: Path) -> str:
        m = self._key_re.match(path.stem)
        if m:
            return m.group(1).upper()
        return path.stem

    def _normalize_key(self, raw_key: str) -> str:
        text = raw_key.strip()
        if text.startswith("file://"):
            text = Path(text[7:]).stem
        elif text.endswith(".md") and "/" in text:
            text = Path(text).stem
        m = self._key_re.match(text)
        if m:
            return m.group(1).upper()
        if re.fullmatch(r"\d+", text):
            return f"{self.prefix}-{int(text):03d}"
        return text

    def _resolve_file(self, raw_key: str) -> Path:
        target = self._normalize_key(raw_key)
        for path in self._task_files():
            fm, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
            fm_id = str(fm.get("id") or "").strip()
            file_key = self._extract_key_from_path(path)
            if target.upper() in {fm_id.upper(), file_key.upper(), path.stem.upper()}:
                return path
        raise TrackerError(f"Local task {raw_key!r} not found in {self.tasks_dir}")

    def _read_ticket(self, path: Path, include_comments: bool = True) -> Ticket:
        raw = path.read_text(encoding="utf-8")
        fm, body = parse_frontmatter(raw)
        key = str(fm.get("id") or self._extract_key_from_path(path)).strip()
        title = str(fm.get("title") or path.stem).strip()
        status = str(fm.get("status") or self.default_status)
        status_cat = _status_category(status)

        raw_labels = fm.get("labels")
        labels: list[str] = [str(x) for x in raw_labels] if isinstance(raw_labels, list) else []
        fm_stage = str(fm.get("stage") or "").strip()
        fm_canonical = ""
        if fm_stage:
            try:
                fm_canonical = normalize_stage_name(fm_stage)
            except ValueError:
                fm_canonical = ""
        # Front matter ``stage`` is authoritative; labels only add the in-progress step
        # when they agree with it (``stage: specified`` + ``#implementing``).
        label_stage, label_inferred, _ = extract_stage_and_step(labels)
        if fm_canonical and (label_inferred or label_stage != fm_canonical):
            labels = replace_stage_label(labels, fm_canonical)

        stage, inferred, active_step = extract_stage_and_step(labels, status=status, status_category=status_cat)
        if fm_canonical:
            stage = fm_canonical
            inferred = False

        assignee_raw = str(fm.get("assignee") or "").strip()
        assignee = Assignee(id=assignee_raw, name=assignee_raw) if assignee_raw else None
        cycle_raw = str(fm.get("cycle") or "").strip()
        cycle = Cycle(id=cycle_raw, name=cycle_raw) if cycle_raw else None
        prs_raw = fm.get("prs")
        pr_urls = [str(x) for x in prs_raw] if isinstance(prs_raw, list) else []

        desc, comments = _split_description_and_comments(body)
        if not include_comments:
            comments = []

        parent_val = fm.get("parent")
        parent = {"key": str(parent_val)} if isinstance(parent_val, str) and parent_val else None

        return Ticket(
            id=key,
            key=key,
            tracker=self.name,
            project=str(self.tasks_dir),
            title=title,
            description=desc,
            stage=stage,
            stageInferred=inferred,
            activeStep=active_step,
            status=status,
            statusCategory=status_cat,
            priority=str(fm.get("priority") or ""),
            labels=labels,
            assignee=assignee,
            type=str(fm.get("type") or "Task"),
            cycle=cycle,
            dueDate=str(fm.get("dueDate") or ""),
            url=f"file://{path.resolve()}",
            prUrls=pr_urls,
            parent=parent,
            createdAt=str(fm.get("created") or ""),
            updatedAt=str(fm.get("updated") or ""),
            comments=comments,
        )

    def _matches_query(self, ticket: Ticket, query: str | None) -> bool:
        if not query or not query.strip():
            return True
        tokens = query.strip().split()
        for token in tokens:
            if ":" in token:
                field, val = token.split(":", 1)
                field = field.lower()
                val_low = val.lower()
                if field == "stage" and ticket.stage.lower() != val_low.lstrip("#"):
                    return False
                elif field == "priority" and ticket.priority.lower() != val_low:
                    return False
                elif field == "status" and ticket.status.lower() != val_low and ticket.statusCategory.lower() != val_low:
                    return False
                elif field == "label" and not any(l.lower() == val_low or l.lstrip("#").lower() == val_low.lstrip("#") for l in ticket.labels):
                    return False
                elif field == "assignee":
                    name = (ticket.assignee.name if ticket.assignee else "").lower()
                    if val_low not in name:
                        return False
                elif field == "cycle":
                    cname = (ticket.cycle.name if ticket.cycle else "").lower()
                    if val_low not in cname:
                        return False
            else:
                q_low = token.lower()
                haystack = " ".join([ticket.key, ticket.title, ticket.description, " ".join(ticket.labels)]).lower()
                if q_low not in haystack:
                    return False
        return True

    def doctor(self) -> list[CheckResult]:
        results: list[CheckResult] = []
        if not self.tasks_dir.exists():
            results.append(
                CheckResult(
                    name="local_tasks_dir",
                    status="failed",
                    detail=f"Tasks directory does not exist: {self.tasks_dir}",
                    fix=f"mkdir -p {self.tasks_dir}",
                )
            )
            return results
        if not os.access(self.tasks_dir, os.W_OK):
            results.append(
                CheckResult(
                    name="local_tasks_dir",
                    status="failed",
                    detail=f"Tasks directory is not writable: {self.tasks_dir}",
                    fix=f"chmod u+w {self.tasks_dir}",
                )
            )
            return results

        files = self._task_files()
        malformed: list[str] = []
        for path in files:
            try:
                fm, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
                if not fm:
                    malformed.append(path.name)
            except OSError:
                malformed.append(path.name)

        if malformed:
            results.append(
                CheckResult(
                    name="local_tasks_parse",
                    status="failed",
                    detail=f"Task files missing YAML frontmatter: {', '.join(malformed)}",
                    fix="Add YAML frontmatter (--- ... ---) to the listed files.",
                )
            )
        else:
            results.append(
                CheckResult(
                    name="local_tasks_dir",
                    status="passed",
                    detail=f"{self.tasks_dir} ({len(files)} task file(s))",
                )
            )
        return results

    def list_tickets(
        self,
        query: str | None = None,
        updated_since: str | None = None,
        limit: int = 100,
    ) -> list[Ticket]:
        tickets: list[Ticket] = []
        for path in self._task_files():
            ticket = self._read_ticket(path, include_comments=False)
            if updated_since and ticket.updatedAt and ticket.updatedAt < updated_since:
                continue
            if not self._matches_query(ticket, query):
                continue
            tickets.append(ticket)
        tickets.sort(key=lambda t: (t.updatedAt or t.createdAt or "", t.key), reverse=True)
        return tickets[:limit]

    def get_ticket(self, key: str, include_comments: bool = True) -> Ticket:
        path = self._resolve_file(key)
        return self._read_ticket(path, include_comments=include_comments)

    def set_stage(self, key: str, stage: str, active: bool = False) -> Ticket:
        canonical = normalize_stage_name(stage)
        path = self._resolve_file(key)
        fm, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        labels = [str(x) for x in fm.get("labels", [])] if isinstance(fm.get("labels"), list) else []
        fm["stage"] = canonical
        fm["labels"] = replace_stage_label(labels, canonical, active=active)
        fm["updated"] = utc_now_iso()
        _atomic_write_text(path, dump_frontmatter(fm, body))
        return self._read_ticket(path, include_comments=True)

    def add_comment(self, key: str, body: str) -> list[Comment]:
        path = self._resolve_file(key)
        fm, raw_body = parse_frontmatter(path.read_text(encoding="utf-8"))
        match = _COMMENTS_HEADING_RE.search(raw_body)
        if match:
            desc = raw_body[: match.start()].strip()
            existing_comments = raw_body[match.end() :].strip()
        else:
            desc = raw_body.strip()
            existing_comments = ""

        parts = split_comment_parts(body, 30000)
        ts = utc_now_iso()
        new_entries: list[tuple[str, str, str]] = []
        created_comments: list[Comment] = []

        for idx, part in enumerate(parts, start=1):
            heading = "Sectile Note"
            first_line = part.splitlines()[0].strip() if part else ""
            if first_line.startswith("Sectile · "):
                heading = first_line
                part_body = "\n".join(part.splitlines()[1:]).strip()
            else:
                part_body = part
            if len(parts) > 1 and not part_body.startswith("**Part "):
                heading = f"{heading} (Part {idx}/{len(parts)})"
            new_entries.append((heading, ts, part_body or part))
            created_comments.append(Comment(id=str(idx), author=heading, body=part, createdAt=ts))

        fm["updated"] = ts
        updated_body = _rebuild_body(desc, existing_comments, new_entries)
        _atomic_write_text(path, dump_frontmatter(fm, updated_body))
        return created_comments

    def link_pr(self, key: str, pr_url: str, title: str | None = None) -> dict[str, Any]:
        path = self._resolve_file(key)
        fm, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        prs = [str(x) for x in fm.get("prs", [])] if isinstance(fm.get("prs"), list) else []
        if pr_url not in prs:
            prs.append(pr_url)
        fm["prs"] = prs
        fm["updated"] = utc_now_iso()
        _atomic_write_text(path, dump_frontmatter(fm, body))
        return {"linked": True, "url": pr_url, "prs": prs}

    def update_description(self, key: str, description: str) -> Ticket:
        path = self._resolve_file(key)
        fm, raw_body = parse_frontmatter(path.read_text(encoding="utf-8"))
        match = _COMMENTS_HEADING_RE.search(raw_body)
        existing_comments = raw_body[match.end() :].strip() if match else ""
        fm["updated"] = utc_now_iso()
        new_body = _rebuild_body(description, existing_comments, [])
        _atomic_write_text(path, dump_frontmatter(fm, new_body))
        return self._read_ticket(path, include_comments=True)

    def create_ticket(
        self,
        title: str,
        description: str = "",
        priority: str = "Medium",
        labels: list[str] | None = None,
        status: str | None = None,
        issue_type: str = "Task",
    ) -> Ticket:
        self.tasks_dir.mkdir(parents=True, exist_ok=True)
        highest = 0
        num_re = re.compile(rf"^{re.escape(self.prefix)}-(\d+)\b", re.IGNORECASE)
        for path in self._task_files():
            m = num_re.match(path.stem)
            if m:
                highest = max(highest, int(m.group(1)))
            else:
                fm, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
                m2 = num_re.match(str(fm.get("id") or ""))
                if m2:
                    highest = max(highest, int(m2.group(1)))

        next_num = highest + 1
        key = f"{self.prefix}-{next_num:03d}"
        filename = f"{key}-{slugify(title)}.md"
        path = self.tasks_dir / filename
        now = utc_now_iso()
        normalized_labels = replace_stage_label(list(labels or []), "new")
        fm: dict[str, Any] = {
            "id": key,
            "title": title.strip(),
            "stage": "new",
            "status": status or self.default_status,
            "priority": priority or "Medium",
            "type": issue_type or "Task",
            "labels": normalized_labels,
            "assignee": "",
            "cycle": "",
            "dueDate": "",
            "prs": [],
            "created": now,
            "updated": now,
        }
        _atomic_write_text(path, dump_frontmatter(fm, description))
        return self._read_ticket(path, include_comments=True)

    def triage_update(
        self,
        key: str,
        priority: str | None = None,
        cycle: str | None = None,
        comment: str | None = None,
    ) -> Ticket:
        path = self._resolve_file(key)
        fm, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        if priority is not None:
            fm["priority"] = priority
        if cycle is not None:
            fm["cycle"] = cycle
        fm["updated"] = utc_now_iso()
        _atomic_write_text(path, dump_frontmatter(fm, body))
        if comment:
            self.add_comment(key, comment)
        return self._read_ticket(path, include_comments=True)
