"""Linear tracker adapter via ``linear api`` CLI or direct GraphQL API key."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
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

_LINEAR_URL_RE = re.compile(r"^https?://linear\.app/[^/]+/issue/([A-Z][A-Z0-9_]*-\d+)", re.IGNORECASE)
_LINEAR_KEY_RE = re.compile(r"^([A-Z][A-Z0-9_]*)-(\d+)$", re.IGNORECASE)
_LINEAR_GRAPHQL_URL = "https://api.linear.app/graphql"

_PRIORITY_TO_INT = {
    "none": 0,
    "urgent": 1,
    "blocker": 1,
    "critical": 1,
    "high": 2,
    "medium": 3,
    "low": 4,
}


def _map_linear_status_category(state_type: str) -> str:
    low = (state_type or "").strip().lower()
    if low in {"completed", "canceled", "cancelled"}:
        return "done"
    if low == "started":
        return "in_progress"
    return "todo"


class LinearTracker(TrackerAdapter):
    """Adapter for Linear using ``linear api`` CLI with GraphQL HTTP fallback."""

    name = "linear"

    def __init__(self, settings: dict[str, Any]) -> None:
        self.workspace = str(settings.get("workspace") or "").strip()
        self.team = str(settings.get("team") or "").strip().upper()
        self.api_key_env = str(settings.get("apiKeyEnv") or "LINEAR_API_KEY").strip()
        self.default_query = str(settings.get("defaultQuery") or "").strip()

    def project_id(self) -> str:
        return self.team or self.workspace or "linear"

    def _api_key(self) -> str:
        return os.environ.get(self.api_key_env, "").strip()

    def _graphql_via_cli(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        args = ["linear", "api"]
        if self.workspace:
            args.extend(["--workspace", self.workspace])
        if variables:
            args.extend(["--variables-json", json.dumps(variables)])
        args.append(query)
        proc = subprocess.run(args, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise TrackerError(f"linear api failed: {err}")
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError as err:
            raise TrackerError(f"Invalid JSON from linear api: {err}") from err
        if payload.get("errors"):
            raise TrackerError(f"Linear GraphQL error: {payload['errors']}")
        return payload.get("data") or {}

    def _graphql_via_http(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        token = self._api_key()
        if not token:
            raise TrackerError(
                f"Neither authenticated 'linear' CLI nor ${self.api_key_env} is available."
            )
        body = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
        req = urllib.request.Request(
            _LINEAR_GRAPHQL_URL,
            data=body,
            headers={
                "Authorization": token,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            detail = err.read().decode("utf-8", errors="replace")
            raise TrackerError(f"Linear HTTP {err.code}: {detail}") from err
        except urllib.error.URLError as err:
            raise TrackerError(f"Linear request failed: {err.reason}") from err

        if payload.get("errors"):
            raise TrackerError(f"Linear GraphQL error: {payload['errors']}")
        return payload.get("data") or {}

    def _graphql(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        if shutil.which("linear"):
            try:
                return self._graphql_via_cli(query, variables)
            except TrackerError:
                if self._api_key():
                    return self._graphql_via_http(query, variables)
                raise
        return self._graphql_via_http(query, variables)

    def _parse_key(self, raw_key: str) -> tuple[str, int]:
        text = raw_key.strip()
        m_url = _LINEAR_URL_RE.match(text)
        if m_url:
            text = m_url.group(1)
        m_key = _LINEAR_KEY_RE.match(text)
        if not m_key:
            raise TrackerError(f"Invalid Linear key {raw_key!r}; expected TEAM-123 or issue URL")
        return m_key.group(1).upper(), int(m_key.group(2))

    def _to_ticket(self, node: dict[str, Any], include_comments: bool = True) -> Ticket:
        identifier = str(node.get("identifier") or "")
        team_obj = node.get("team") or {}
        team_key = str(team_obj.get("key") or (identifier.split("-", 1)[0] if "-" in identifier else self.team))
        state_obj = node.get("state") or {}
        status = str(state_obj.get("name") or "")
        status_cat = _map_linear_status_category(str(state_obj.get("type") or ""))

        labels_nodes = (node.get("labels") or {}).get("nodes") or []
        labels = [str(l.get("name")) for l in labels_nodes if isinstance(l, dict) and l.get("name")]
        stage, inferred, active_step = extract_stage_and_step(labels, status=status, status_category=status_cat)

        assignee_obj = node.get("assignee")
        assignee = None
        if isinstance(assignee_obj, dict) and (assignee_obj.get("id") or assignee_obj.get("name")):
            assignee = Assignee(
                id=str(assignee_obj.get("id") or ""),
                name=str(assignee_obj.get("name") or assignee_obj.get("id") or ""),
            )

        cycle_obj = node.get("cycle")
        cycle = None
        if isinstance(cycle_obj, dict) and (cycle_obj.get("id") or cycle_obj.get("name")):
            cycle_name = str(cycle_obj.get("name") or f"Cycle {cycle_obj.get('number', '')}".strip())
            cycle = Cycle(
                id=str(cycle_obj.get("id") or ""),
                name=cycle_name,
                start=str(cycle_obj.get("startsAt") or ""),
                end=str(cycle_obj.get("endsAt") or ""),
            )

        attachments = (node.get("attachments") or {}).get("nodes") or []
        pr_urls: list[str] = []
        for att in attachments:
            if isinstance(att, dict) and att.get("url"):
                url = str(att["url"])
                if url not in pr_urls:
                    pr_urls.append(url)

        parent_obj = node.get("parent")
        parent = None
        if isinstance(parent_obj, dict) and parent_obj.get("identifier"):
            parent = {
                "key": str(parent_obj.get("identifier")),
                "title": str(parent_obj.get("title") or ""),
            }

        comments: list[Comment] = []
        if include_comments:
            comment_nodes = (node.get("comments") or {}).get("nodes") or []
            for idx, c in enumerate(comment_nodes, start=1):
                if not isinstance(c, dict):
                    continue
                user_obj = c.get("user") or {}
                comments.append(
                    Comment(
                        id=str(c.get("id") or idx),
                        author=str(user_obj.get("name") or "") if isinstance(user_obj, dict) else "",
                        body=str(c.get("body") or ""),
                        createdAt=str(c.get("createdAt") or ""),
                    )
                )

        return Ticket(
            id=str(node.get("id") or identifier),
            key=identifier,
            tracker=self.name,
            project=team_key,
            title=str(node.get("title") or ""),
            description=str(node.get("description") or ""),
            stage=stage,
            stageInferred=inferred,
            activeStep=active_step,
            status=status,
            statusCategory=status_cat,
            priority=str(node.get("priorityLabel") or ""),
            labels=labels,
            assignee=assignee,
            type="Issue",
            cycle=cycle,
            dueDate=str(node.get("dueDate") or ""),
            url=str(node.get("url") or ""),
            prUrls=pr_urls,
            parent=parent,
            createdAt=str(node.get("createdAt") or ""),
            updatedAt=str(node.get("updatedAt") or ""),
            comments=comments,
        )

    def _fetch_issue_node(self, key: str, include_comments: bool = True) -> dict[str, Any]:
        team_key, number = self._parse_key(key)
        comments_block = "comments { nodes { id body createdAt user { name } } }" if include_comments else ""
        query = f"""
        query GetIssue($team: String!, $number: Float!) {{
          issues(first: 1, filter: {{ team: {{ key: {{ eq: $team }} }}, number: {{ eq: $number }} }}) {{
            nodes {{
              id
              identifier
              title
              description
              priority
              priorityLabel
              dueDate
              url
              createdAt
              updatedAt
              team {{ id key }}
              state {{ name type }}
              assignee {{ id name }}
              labels {{ nodes {{ id name }} }}
              cycle {{ id name number startsAt endsAt }}
              parent {{ identifier title }}
              attachments {{ nodes {{ url title }} }}
              {comments_block}
            }}
          }}
        }}
        """
        data = self._graphql(query, {"team": team_key, "number": number})
        nodes = (data.get("issues") or {}).get("nodes") or []
        if not nodes:
            raise TrackerError(f"Linear issue {team_key}-{number} not found")
        return nodes[0]

    def doctor(self) -> list[CheckResult]:
        results: list[CheckResult] = []
        has_cli = bool(shutil.which("linear"))
        has_env = bool(self._api_key())

        if has_cli:
            ver = subprocess.run(["linear", "--version"], capture_output=True, text=True, check=False)
            results.append(
                CheckResult(
                    name="linear_cli",
                    status="passed",
                    detail=(ver.stdout or "linear installed").strip(),
                )
            )
        elif has_env:
            results.append(
                CheckResult(
                    name="linear_cli",
                    status="skipped",
                    detail=f"linear CLI not found; using ${self.api_key_env} GraphQL fallback",
                )
            )
        else:
            results.append(
                CheckResult(
                    name="linear_cli",
                    status="failed",
                    detail=f"Neither linear CLI nor ${self.api_key_env} is available",
                    fix="Install linear CLI and run 'linear auth login', or export LINEAR_API_KEY",
                )
            )
            return results

        try:
            data = self._graphql("query { viewer { id name email } }")
            viewer = data.get("viewer") or {}
            who = viewer.get("name") or viewer.get("email") or viewer.get("id") or "authenticated"
            results.append(CheckResult(name="linear_auth", status="passed", detail=f"Authenticated as {who}"))
        except TrackerError as err:
            results.append(
                CheckResult(
                    name="linear_auth",
                    status="failed",
                    detail=str(err),
                    fix="Run 'linear auth login' or set LINEAR_API_KEY",
                )
            )
        return results

    def list_tickets(
        self,
        query: str | None = None,
        updated_since: str | None = None,
        limit: int = 100,
    ) -> list[Ticket]:
        flt: dict[str, Any] = {}
        effective_query = (query if query is not None else self.default_query).strip()
        if self.team:
            flt["team"] = {"key": {"eq": self.team}}
        if updated_since:
            flt["updatedAt"] = {"gte": updated_since}
        if "state:all" not in effective_query.lower():
            flt["state"] = {"type": {"nin": ["completed", "canceled"]}}

        gql = """
        query ListIssues($first: Int!, $filter: IssueFilter) {
          issues(first: $first, filter: $filter) {
            nodes {
              id
              identifier
              title
              description
              priority
              priorityLabel
              dueDate
              url
              createdAt
              updatedAt
              team { id key }
              state { name type }
              assignee { id name }
              labels { nodes { id name } }
              cycle { id name number startsAt endsAt }
              parent { identifier title }
              attachments { nodes { url title } }
            }
          }
        }
        """
        data = self._graphql(gql, {"first": limit, "filter": flt})
        nodes = (data.get("issues") or {}).get("nodes") or []
        tickets = [self._to_ticket(n, include_comments=False) for n in nodes]
        if effective_query:
            clean_tokens = [t for t in effective_query.split() if t.lower() != "state:all"]
            if clean_tokens:
                q_str = " ".join(clean_tokens).lower()
                tickets = [
                    t
                    for t in tickets
                    if q_str in " ".join([t.key, t.title, t.description, " ".join(t.labels)]).lower()
                ]
        return tickets

    def get_ticket(self, key: str, include_comments: bool = True) -> Ticket:
        node = self._fetch_issue_node(key, include_comments=include_comments)
        return self._to_ticket(node, include_comments=include_comments)

    def _resolve_or_create_stage_label(self, team_id: str, stage: str) -> str:
        target_name = f"#{stage}"
        q = """
        query FindLabels($name: String!) {
          issueLabels(first: 20, filter: { name: { eqIgnoreCase: $name } }) {
            nodes { id name team { id } }
          }
        }
        """
        data = self._graphql(q, {"name": target_name})
        nodes = (data.get("issueLabels") or {}).get("nodes") or []
        for lbl in nodes:
            lbl_team = (lbl.get("team") or {}).get("id")
            if lbl_team in {None, team_id} and lbl.get("id"):
                return str(lbl["id"])

        create_mut = """
        mutation CreateLabel($input: IssueLabelCreateInput!) {
          issueLabelCreate(input: $input) {
            success
            issueLabel { id name }
          }
        }
        """
        color = f"#{stage_label_color(stage)}"
        created = self._graphql(
            create_mut,
            {"input": {"name": target_name, "color": color, "teamId": team_id}},
        )
        label_obj = (created.get("issueLabelCreate") or {}).get("issueLabel") or {}
        if not label_obj.get("id"):
            raise TrackerError(f"Failed to create Linear stage label {target_name!r}")
        return str(label_obj["id"])

    def set_stage(self, key: str, stage: str, active: bool = False) -> Ticket:
        canonical = normalize_stage_name(stage)
        token = stage_label_token(canonical, active=active)
        node = self._fetch_issue_node(key, include_comments=False)
        issue_id = str(node["id"])
        team_id = str((node.get("team") or {}).get("id") or "")
        current_nodes = (node.get("labels") or {}).get("nodes") or []

        kept_ids = [
            str(lbl["id"])
            for lbl in current_nodes
            if isinstance(lbl, dict) and lbl.get("id") and not is_stage_label(str(lbl.get("name") or ""))
        ]
        stage_label_id = self._resolve_or_create_stage_label(team_id, token)
        if stage_label_id not in kept_ids:
            kept_ids.append(stage_label_id)

        mut = """
        mutation UpdateStage($id: String!, $input: IssueUpdateInput!) {
          issueUpdate(id: $id, input: $input) {
            success
            issue { id identifier }
          }
        }
        """
        self._graphql(mut, {"id": issue_id, "input": {"labelIds": kept_ids}})
        return self.get_ticket(key, include_comments=True)

    def add_comment(self, key: str, body: str) -> list[Comment]:
        node = self._fetch_issue_node(key, include_comments=False)
        issue_id = str(node["id"])
        parts = split_comment_parts(body, 30000)
        mut = """
        mutation AddComment($input: CommentCreateInput!) {
          commentCreate(input: $input) {
            success
            comment { id body createdAt }
          }
        }
        """
        created: list[Comment] = []
        for idx, part in enumerate(parts, start=1):
            data = self._graphql(mut, {"input": {"issueId": issue_id, "body": part}})
            c = (data.get("commentCreate") or {}).get("comment") or {}
            created.append(
                Comment(
                    id=str(c.get("id") or idx),
                    author="",
                    body=str(c.get("body") or part),
                    createdAt=str(c.get("createdAt") or ""),
                )
            )
        return created

    def link_pr(self, key: str, pr_url: str, title: str | None = None) -> dict[str, Any]:
        node = self._fetch_issue_node(key, include_comments=False)
        issue_id = str(node["id"])
        mut = """
        mutation AttachPR($input: AttachmentCreateInput!) {
          attachmentCreate(input: $input) {
            success
            attachment { id url title }
          }
        }
        """
        self._graphql(
            mut,
            {"input": {"issueId": issue_id, "url": pr_url, "title": title or pr_url}},
        )
        return {"linked": True, "url": pr_url}

    def update_description(self, key: str, description: str) -> Ticket:
        node = self._fetch_issue_node(key, include_comments=False)
        issue_id = str(node["id"])
        mut = """
        mutation UpdateDesc($id: String!, $input: IssueUpdateInput!) {
          issueUpdate(id: $id, input: $input) {
            success
          }
        }
        """
        self._graphql(mut, {"id": issue_id, "input": {"description": description}})
        return self.get_ticket(key, include_comments=True)

    def _resolve_team_id(self) -> str:
        if not self.team:
            raise TrackerError("Linear team key is required (tracker.linear.team)")
        q = """
        query FindTeam($key: String!) {
          teams(first: 1, filter: { key: { eq: $key } }) {
            nodes { id key name }
          }
        }
        """
        data = self._graphql(q, {"key": self.team})
        nodes = (data.get("teams") or {}).get("nodes") or []
        if not nodes:
            raise TrackerError(f"Linear team {self.team!r} not found")
        return str(nodes[0]["id"])

    def create_ticket(
        self,
        title: str,
        description: str = "",
        priority: str = "Medium",
        labels: list[str] | None = None,
        status: str | None = None,
        issue_type: str = "Task",
    ) -> Ticket:
        team_id = self._resolve_team_id()
        stage_label_id = self._resolve_or_create_stage_label(team_id, "new")
        prio_int = _PRIORITY_TO_INT.get((priority or "Medium").strip().lower(), 3)
        mut = """
        mutation CreateIssue($input: IssueCreateInput!) {
          issueCreate(input: $input) {
            success
            issue { id identifier }
          }
        }
        """
        data = self._graphql(
            mut,
            {
                "input": {
                    "teamId": team_id,
                    "title": title,
                    "description": description,
                    "priority": prio_int,
                    "labelIds": [stage_label_id],
                }
            },
        )
        issue_obj = (data.get("issueCreate") or {}).get("issue") or {}
        ident = str(issue_obj.get("identifier") or "")
        if not ident:
            raise TrackerError("Linear issueCreate returned no identifier")
        return self.get_ticket(ident, include_comments=True)

    def triage_update(
        self,
        key: str,
        priority: str | None = None,
        cycle: str | None = None,
        comment: str | None = None,
    ) -> Ticket:
        node = self._fetch_issue_node(key, include_comments=False)
        issue_id = str(node["id"])
        update_input: dict[str, Any] = {}
        if priority is not None:
            update_input["priority"] = _PRIORITY_TO_INT.get(priority.strip().lower(), 3)
        if cycle is not None:
            update_input["cycleId"] = cycle
        if update_input:
            mut = """
            mutation TriageIssue($id: String!, $input: IssueUpdateInput!) {
              issueUpdate(id: $id, input: $input) {
                success
              }
            }
            """
            self._graphql(mut, {"id": issue_id, "input": update_input})
        if comment:
            self.add_comment(key, comment)
        return self.get_ticket(key, include_comments=True)
