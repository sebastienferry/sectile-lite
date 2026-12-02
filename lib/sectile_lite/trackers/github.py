"""GitHub Issues tracker adapter backed by the ``gh`` CLI."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from sectile_lite.models import (
    Assignee,
    CheckResult,
    Comment,
    Cycle,
    Ticket,
    extract_stage_and_step,
    is_stage_label,
    normalize_stage_name,
    stage_label_color,
    stage_label_token,
    split_comment_parts,
)
from sectile_lite.trackers.base import TrackerAdapter, TrackerError

_GITHUB_URL_RE = re.compile(r"^https?://[^/]+/([^/]+/[^/]+)/issues/(\d+)")
_GITHUB_KEY_RE = re.compile(r"^(?:([^/#]+/[^/#]+))?#?(\d+)$")
_GITHUB_REMOTE_RE = re.compile(r"(?:git@|https?://)([^/:]+)[:/]([^/]+/[^/.]+?)(?:\.git)?/?$")
_PR_URL_RE = re.compile(r"https?://[^\s)>\]\"']+/(?:pull|merge_requests)/\d+")


def _infer_github_repo(cwd: Path, expected_host: str = "github.com") -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(cwd), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return ""
    if proc.returncode != 0:
        return ""
    remote = proc.stdout.strip()
    m = _GITHUB_REMOTE_RE.match(remote)
    if not m:
        return ""
    host, slug = m.group(1), m.group(2)
    if expected_host and host.lower() != expected_host.lower():
        return ""
    return slug


def _priority_from_labels(labels: list[str]) -> str:
    for label in labels:
        low = label.lower()
        if low.startswith("priority:"):
            return label.split(":", 1)[1].strip().capitalize()
        if low in {"p0", "critical", "blocker", "urgent"}:
            return "Urgent"
        if low in {"p1", "high"}:
            return "High"
        if low in {"p2", "medium"}:
            return "Medium"
        if low in {"p3", "low"}:
            return "Low"
    return ""


def _type_from_labels(labels: list[str]) -> str:
    for label in labels:
        low = label.lower()
        if low in {"bug", "defect"}:
            return "Bug"
        if low in {"feature", "enhancement"}:
            return "Feature"
        if low in {"chore", "maintenance"}:
            return "Chore"
    return "Issue"


class GitHubTracker(TrackerAdapter):
    """Adapter reading and mutating GitHub Issues through ``gh``."""

    name = "github"

    def __init__(self, settings: dict[str, Any], cwd: Path | None = None) -> None:
        self.host = str(settings.get("host") or "github.com")
        self.default_query = str(settings.get("defaultQuery") or "is:open")
        self.cwd = (cwd or Path.cwd()).resolve()
        self.repo = str(settings.get("repo") or "").strip() or _infer_github_repo(self.cwd, self.host)

    def project_id(self) -> str:
        return self.repo or "github"

    def _run_gh(self, args: list[str], stdin_text: str | None = None) -> str:
        if not shutil.which("gh"):
            raise TrackerError("GitHub CLI ('gh') not found in PATH")
        cmd = ["gh", *args]
        proc = subprocess.run(
            cmd,
            input=stdin_text,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise TrackerError(f"gh command failed ({' '.join(args[:3])}): {err}")
        return proc.stdout

    def _parse_key(self, raw_key: str) -> tuple[str, str]:
        text = raw_key.strip()
        m_url = _GITHUB_URL_RE.match(text)
        if m_url:
            return m_url.group(1), m_url.group(2)
        m_key = _GITHUB_KEY_RE.match(text)
        if m_key:
            repo = m_key.group(1) or self.repo
            if not repo:
                raise TrackerError(
                    "GitHub repository is not configured. Set tracker.github.repo in .sectile-lite.json or run inside a GitHub clone."
                )
            return repo, m_key.group(2)
        raise TrackerError(f"Invalid GitHub issue key {raw_key!r}; expected #42, 42, owner/repo#42, or issue URL")

    def _to_ticket(self, raw: dict[str, Any], repo: str, include_comments: bool = True) -> Ticket:
        num = str(raw.get("number") or "")
        labels = [str(l.get("name")) for l in (raw.get("labels") or []) if isinstance(l, dict) and l.get("name")]
        gh_state = str(raw.get("state") or "OPEN").upper()
        status = "Closed" if gh_state == "CLOSED" else "Open"
        status_cat = "done" if gh_state == "CLOSED" else "todo"
        stage, inferred, active_step = extract_stage_and_step(labels, status=status, status_category=status_cat)

        assignees = raw.get("assignees") or []
        assignee = None
        if assignees and isinstance(assignees[0], dict):
            login = str(assignees[0].get("login") or assignees[0].get("name") or "")
            if login:
                assignee = Assignee(id=login, name=login)

        milestone = raw.get("milestone")
        cycle = None
        if isinstance(milestone, dict) and milestone.get("title"):
            cycle = Cycle(
                id=str(milestone.get("number") or milestone.get("title")),
                name=str(milestone.get("title")),
                state=str(milestone.get("state") or ""),
                end=str(milestone.get("dueOn") or ""),
            )

        comments: list[Comment] = []
        pr_urls: list[str] = []
        if include_comments:
            for idx, c in enumerate(raw.get("comments") or [], start=1):
                if not isinstance(c, dict):
                    continue
                author_obj = c.get("author") or {}
                author = str(author_obj.get("login") or "") if isinstance(author_obj, dict) else ""
                body_text = str(c.get("body") or "")
                for url in _PR_URL_RE.findall(body_text):
                    if url not in pr_urls:
                        pr_urls.append(url)
                comments.append(
                    Comment(
                        id=str(c.get("id") or idx),
                        author=author,
                        body=body_text,
                        createdAt=str(c.get("createdAt") or ""),
                    )
                )

        canonical_key = f"#{num}" if repo == self.repo else f"{repo}#{num}"
        return Ticket(
            id=num,
            key=canonical_key,
            tracker=self.name,
            project=repo,
            title=str(raw.get("title") or ""),
            description=str(raw.get("body") or ""),
            stage=stage,
            stageInferred=inferred,
            activeStep=active_step,
            status=status,
            statusCategory=status_cat,
            priority=_priority_from_labels(labels),
            labels=labels,
            assignee=assignee,
            type=_type_from_labels(labels),
            cycle=cycle,
            dueDate=cycle.end if cycle else "",
            url=str(raw.get("url") or f"https://{self.host}/{repo}/issues/{num}"),
            prUrls=pr_urls,
            parent=None,
            createdAt=str(raw.get("createdAt") or ""),
            updatedAt=str(raw.get("updatedAt") or ""),
            comments=comments,
        )

    def doctor(self) -> list[CheckResult]:
        results: list[CheckResult] = []
        if not shutil.which("gh"):
            results.append(
                CheckResult(
                    name="github_cli",
                    status="failed",
                    detail="gh CLI is not installed",
                    fix="brew install gh && gh auth login",
                )
            )
            return results

        ver = subprocess.run(["gh", "--version"], capture_output=True, text=True, check=False)
        first_line = (ver.stdout or "").splitlines()[0] if ver.stdout else "gh installed"
        results.append(CheckResult(name="github_cli", status="passed", detail=first_line))

        auth = subprocess.run(["gh", "auth", "status", "--hostname", self.host], capture_output=True, text=True, check=False)
        if auth.returncode != 0:
            results.append(
                CheckResult(
                    name="github_auth",
                    status="failed",
                    detail=f"Not logged in to {self.host}",
                    fix=f"gh auth login --hostname {self.host}",
                )
            )
            return results
        results.append(CheckResult(name="github_auth", status="passed", detail=f"Authenticated on {self.host}"))

        if not self.repo:
            results.append(
                CheckResult(
                    name="github_repo",
                    status="failed",
                    detail="No GitHub repository configured or detected from git origin",
                    fix='Set "tracker": {"type": "github", "repo": "owner/repo"} in .sectile-lite.json',
                )
            )
            return results

        repo_check = subprocess.run(
            ["gh", "repo", "view", self.repo, "--json", "nameWithOwner"],
            capture_output=True,
            text=True,
            check=False,
        )
        if repo_check.returncode != 0:
            results.append(
                CheckResult(
                    name="github_repo",
                    status="failed",
                    detail=f"Cannot read {self.repo}: {(repo_check.stderr or '').strip()}",
                    fix=f"Verify access to {self.repo} or run gh auth login",
                )
            )
        else:
            results.append(CheckResult(name="github_repo", status="passed", detail=f"Repository {self.repo} reachable"))
        return results

    def list_tickets(
        self,
        query: str | None = None,
        updated_since: str | None = None,
        limit: int = 100,
    ) -> list[Ticket]:
        if not self.repo:
            raise TrackerError("GitHub repository is not configured")
        effective_query = (query if query is not None else self.default_query).strip()
        state_flag = "all"
        if "is:open" in effective_query and "is:closed" not in effective_query:
            state_flag = "open"
        elif "is:closed" in effective_query and "is:open" not in effective_query:
            state_flag = "closed"

        args = [
            "issue",
            "list",
            "-R",
            self.repo,
            "--limit",
            str(limit),
            "--state",
            state_flag,
            "--json",
            "number,title,body,state,labels,assignees,milestone,createdAt,updatedAt,url",
        ]
        cleaned_search = re.sub(r"\bis:(open|closed)\b", "", effective_query).strip()
        if cleaned_search:
            args.extend(["--search", cleaned_search])

        raw_list = json.loads(self._run_gh(args) or "[]")
        tickets: list[Ticket] = []
        for item in raw_list:
            ticket = self._to_ticket(item, self.repo, include_comments=False)
            if updated_since and ticket.updatedAt and ticket.updatedAt < updated_since:
                continue
            tickets.append(ticket)
        return tickets

    def get_ticket(self, key: str, include_comments: bool = True) -> Ticket:
        repo, num = self._parse_key(key)
        fields = "number,title,body,state,labels,assignees,milestone,createdAt,updatedAt,url"
        if include_comments:
            fields += ",comments"
        raw = json.loads(self._run_gh(["issue", "view", num, "-R", repo, "--json", fields]))
        return self._to_ticket(raw, repo, include_comments=include_comments)

    def _ensure_stage_label(self, repo: str, stage: str) -> None:
        label = f"#{stage}"
        color = stage_label_color(stage)
        subprocess.run(
            [
                "gh",
                "label",
                "create",
                label,
                "-R",
                repo,
                "--color",
                color,
                "--description",
                f"Sectile workflow stage: {stage}",
                "--force",
            ],
            capture_output=True,
            text=True,
            check=False,
        )

    def set_stage(self, key: str, stage: str, active: bool = False) -> Ticket:
        canonical = normalize_stage_name(stage)
        token = stage_label_token(canonical, active=active)
        repo, num = self._parse_key(key)

        fresh = json.loads(self._run_gh(["issue", "view", num, "-R", repo, "--json", "labels"]))
        current_labels = [str(l.get("name")) for l in (fresh.get("labels") or []) if isinstance(l, dict) and l.get("name")]

        target_label = f"#{token}"
        to_remove = [l for l in current_labels if is_stage_label(l) and l != target_label]
        self._ensure_stage_label(repo, token)

        edit_args = ["issue", "edit", num, "-R", repo]
        if target_label not in current_labels:
            edit_args.extend(["--add-label", target_label])
        for old_label in to_remove:
            edit_args.extend(["--remove-label", old_label])

        if len(edit_args) > 4:
            self._run_gh(edit_args)

        return self.get_ticket(f"{repo}#{num}", include_comments=True)

    def add_comment(self, key: str, body: str) -> list[Comment]:
        repo, num = self._parse_key(key)
        parts = split_comment_parts(body, 30000)
        created: list[Comment] = []
        for idx, part in enumerate(parts, start=1):
            self._run_gh(["issue", "comment", num, "-R", repo, "--body-file", "-"], stdin_text=part)
            created.append(Comment(id=str(idx), author="", body=part, createdAt=""))
        return created

    def link_pr(self, key: str, pr_url: str, title: str | None = None) -> dict[str, Any]:
        ticket = self.get_ticket(key, include_comments=True)
        if pr_url in ticket.prUrls:
            return {"linked": True, "url": pr_url, "alreadyLinked": True}
        label = title or pr_url
        self.add_comment(key, f"Sectile · PR linked: [{label}]({pr_url})")
        return {"linked": True, "url": pr_url, "alreadyLinked": False}

    def update_description(self, key: str, description: str) -> Ticket:
        repo, num = self._parse_key(key)
        self._run_gh(["issue", "edit", num, "-R", repo, "--body-file", "-"], stdin_text=description)
        return self.get_ticket(f"{repo}#{num}", include_comments=True)

    def create_ticket(
        self,
        title: str,
        description: str = "",
        priority: str = "Medium",
        labels: list[str] | None = None,
        status: str | None = None,
        issue_type: str = "Task",
    ) -> Ticket:
        if not self.repo:
            raise TrackerError("GitHub repository is not configured")
        self._ensure_stage_label(self.repo, "new")
        args = [
            "issue",
            "create",
            "-R",
            self.repo,
            "--title",
            title,
            "--body-file",
            "-",
            "--label",
            "#new",
        ]
        for label in labels or []:
            if not is_stage_label(label):
                args.extend(["--label", label])
        out = self._run_gh(args, stdin_text=description or "")
        url = out.strip().splitlines()[-1].strip() if out.strip() else ""
        return self.get_ticket(url, include_comments=True)

    def triage_update(
        self,
        key: str,
        priority: str | None = None,
        cycle: str | None = None,
        comment: str | None = None,
    ) -> Ticket:
        repo, num = self._parse_key(key)
        edit_args = ["issue", "edit", num, "-R", repo]
        if priority:
            prio_label = f"priority:{priority.strip().lower()}"
            subprocess.run(
                ["gh", "label", "create", prio_label, "-R", repo, "--color", "005eda", "--force"],
                capture_output=True,
                text=True,
                check=False,
            )
            edit_args.extend(["--add-label", prio_label])
        if cycle:
            edit_args.extend(["--milestone", cycle])
        if len(edit_args) > 4:
            self._run_gh(edit_args)
        if comment:
            self.add_comment(f"{repo}#{num}", comment)
        return self.get_ticket(f"{repo}#{num}", include_comments=True)
