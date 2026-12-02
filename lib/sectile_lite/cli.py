"""Unified CLI entrypoint for Sectile Lite."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from sectile_lite import __version__
from sectile_lite.board_server import BoardService, make_board_server
from sectile_lite.config import (
    PROJECT_CONFIG_FILENAME,
    ResolvedConfig,
    daily_config_path,
    read_json,
    global_config_path,
    load_config,
    write_json_atomic,
)
from sectile_lite.models import CheckResult, Ticket, active_step_for, normalize_stage_name
from sectile_lite.scout import format_markdown, rank_tickets
from sectile_lite.state import LocalState
from sectile_lite.trackers import TrackerError, create_tracker

_CONTRACT_FILES: dict[str, str] = {
    "tracker": "tracker-contract.md",
    "workspace": "workspace-contract.md",
    "session": "session-contract.md",
    "pr-policy": "pr-policy.md",
    "scout": "ticket-scout.md",
}


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent


def _emit(payload: Any, pretty: bool = False) -> None:
    if pretty:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(json.dumps(payload, ensure_ascii=False))


def _read_body_arg(body: str | None, body_file: str | None) -> str:
    if body_file:
        if body_file == "-":
            return sys.stdin.read()
        return Path(body_file).expanduser().read_text(encoding="utf-8")
    if body is not None:
        return body
    raise ValueError("Provide --body or --body-file")


def _cmd_config_show(cfg: ResolvedConfig, pretty: bool) -> int:
    _emit(cfg.to_dict(), pretty=pretty)
    return 0


def _cmd_config_init(args: argparse.Namespace, pretty: bool) -> int:
    scope = args.scope
    target = (
        Path(args.cwd).expanduser().resolve() / PROJECT_CONFIG_FILENAME
        if scope == "project"
        else global_config_path()
    )
    t_type = args.tracker_type
    tracker_block: dict[str, Any] = {"type": t_type}
    if t_type == "github":
        tracker_block["github"] = {"repo": args.repo or "", "host": args.host or "github.com"}
    elif t_type == "linear":
        tracker_block["linear"] = {
            "workspace": args.workspace_slug or "",
            "team": args.team or "",
            "apiKeyEnv": "LINEAR_API_KEY",
        }
    elif t_type == "local":
        tracker_block["local"] = {
            "dir": args.dir or "tasks",
            "prefix": (args.prefix or "TASK").upper(),
            "defaultStatus": "Todo",
        }

    payload: dict[str, Any] = {"tracker": tracker_block}
    if args.workspace_path:
        payload["workspace"] = {
            "path": args.workspace_path,
            "sync": bool(args.workspace_sync),
            "framework": args.framework or "speckit",
        }
    if scope == "global":
        payload.setdefault("cache", {"minutes": 15})
        payload.setdefault("prCreationStage", "implemented")

    write_json_atomic(target, payload)
    if t_type == "local":
        tasks_dir = Path(tracker_block["local"]["dir"])
        if not tasks_dir.is_absolute():
            tasks_dir = (target.parent / tasks_dir).resolve()
        tasks_dir.mkdir(parents=True, exist_ok=True)

    _emit({"written": str(target), "config": payload}, pretty=pretty)
    return 0


def _cmd_doctor(cfg: ResolvedConfig, state: LocalState, pretty: bool) -> int:
    checks: list[CheckResult] = []

    # 1. Git check
    if shutil.which("git"):
        ver = subprocess.run(["git", "--version"], capture_output=True, text=True, check=False)
        name = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True, check=False)
        email = subprocess.run(["git", "config", "user.email"], capture_output=True, text=True, check=False)
        if name.stdout.strip() and email.stdout.strip():
            checks.append(CheckResult("git", "passed", ver.stdout.strip()))
        else:
            checks.append(
                CheckResult(
                    "git",
                    "failed",
                    f"{ver.stdout.strip()} (missing git user.name or user.email)",
                    fix='git config --global user.name "Your Name" && git config --global user.email "you@example.com"',
                )
            )
    else:
        checks.append(CheckResult("git", "failed", "git not found in PATH", fix="Install git >= 2.5"))

    # 2. Tracker checks
    tracker = create_tracker(cfg)
    checks.extend(tracker.doctor())

    # 3. Local state checks
    try:
        state.load()
        missing = state.missing_local_paths()
        stale = state.stale_processing_actions()
        if missing or stale:
            detail_parts = []
            if missing:
                detail_parts.append(f"{len(missing)} missing local path(s)")
            if stale:
                detail_parts.append(f"{len(stale)} stale processing action(s)")
            checks.append(CheckResult("local_state", "passed", f"{state.tickets_file} ({', '.join(detail_parts)})"))
        else:
            checks.append(CheckResult("local_state", "passed", f"{state.tickets_file} valid"))
    except RuntimeError as err:
        checks.append(
            CheckResult(
                "local_state",
                "failed",
                str(err),
                fix=f"Inspect or remove malformed {state.tickets_file}",
            )
        )

    all_ok = all(c.status != "failed" for c in checks)
    _emit(
        {
            "ok": all_ok,
            "tracker": cfg.tracker_type,
            "project": tracker.project_id(),
            "checks": [c.to_dict() for c in checks],
        },
        pretty=pretty,
    )
    return 0 if all_ok else 1


def _cmd_list(cfg: ResolvedConfig, state: LocalState, args: argparse.Namespace, pretty: bool) -> int:
    tracker = create_tracker(cfg)
    query = args.query or ""
    if (
        not args.refresh
        and not args.updated_since
        and state.is_fresh(
            cfg.cache_minutes,
            query=query,
            tracker=cfg.tracker_type,
            project=tracker.project_id(),
        )
    ):
        data = state.load()
        cached_tickets = [
            entry["ticket"]
            for entry in data.get("tickets", {}).values()
            if isinstance(entry, dict) and isinstance(entry.get("ticket"), dict)
        ]
        _emit(
            {
                "cached": True,
                "tracker": cfg.tracker_type,
                "project": tracker.project_id(),
                "count": len(cached_tickets),
                "tickets": cached_tickets[: args.limit],
            },
            pretty=pretty,
        )
        return 0

    tickets = tracker.list_tickets(query=args.query, updated_since=args.updated_since, limit=args.limit)
    state.upsert_tickets(
        tickets,
        tracker=cfg.tracker_type,
        project=tracker.project_id(),
        query=query,
        replace_missing=(args.updated_since is None),
    )
    _emit(
        {
            "cached": False,
            "tracker": cfg.tracker_type,
            "project": tracker.project_id(),
            "count": len(tickets),
            "tickets": [t.to_dict() for t in tickets],
        },
        pretty=pretty,
    )
    return 0


def _cmd_get(cfg: ResolvedConfig, state: LocalState, args: argparse.Namespace, pretty: bool) -> int:
    tracker = create_tracker(cfg)
    ticket = tracker.get_ticket(args.key, include_comments=not args.no_comments)
    state.upsert_ticket(ticket)
    _emit(ticket.to_dict(), pretty=pretty)
    return 0


def _cmd_stage(cfg: ResolvedConfig, state: LocalState, args: argparse.Namespace, pretty: bool) -> int:
    tracker = create_tracker(cfg)
    stage_name = normalize_stage_name(args.stage)
    updated = tracker.set_stage(args.key, stage_name)
    comments = []
    if args.comment or args.comment_file:
        body = _read_body_arg(args.comment, args.comment_file)
        comments = [c.to_dict() for c in tracker.add_comment(updated.key, body)]
        updated = tracker.get_ticket(updated.key, include_comments=True)
    state.upsert_ticket(updated)
    _emit({"ticket": updated.to_dict(), "commentsAdded": len(comments)}, pretty=pretty)
    return 0


def _cmd_next(cfg: ResolvedConfig, state: LocalState, args: argparse.Namespace, pretty: bool) -> int:
    """Rank tickets read-only: from the cache when fresh, else from the tracker in memory."""
    daily = read_json(daily_config_path(), {}) or {}
    if not isinstance(daily, dict):
        daily = {}
    tracker = create_tracker(cfg)
    query = args.query if args.query is not None else ""
    read = "cache"
    if not args.refresh and state.is_fresh(
        cfg.cache_minutes, query=query, tracker=cfg.tracker_type, project=tracker.project_id()
    ):
        data = state.load()
        tickets = [
            Ticket.from_dict(entry["ticket"])
            for entry in data.get("tickets", {}).values()
            if isinstance(entry, dict) and isinstance(entry.get("ticket"), dict)
        ]
    else:
        # Never written back: the daily brief owns the cache and compares the
        # tracker with it to tell what moved since its last run.
        tickets = tracker.list_tickets(query=args.query, limit=args.limit)
        read = "tracker"
    sessions_given = args.running is not None or args.queued is not None
    result = rank_tickets(
        tickets,
        count=args.count if args.count is not None else daily.get("recommendations"),
        ranking=daily.get("ranking"),
        stale_days=daily.get("staleDays"),
        work_hours=daily.get("workHours"),
        running=(args.running or []) if sessions_given else None,
        queued=(args.queued or []) if sessions_given else None,
        me=args.me or daily.get("me"),
    )
    result.update({"tracker": cfg.tracker_type, "project": tracker.project_id(), "read": read, "considered": len(tickets)})
    if args.format == "markdown":
        print(format_markdown(result))
        return 0
    result["markdown"] = format_markdown(result)
    _emit(result, pretty=pretty)
    return 0


def _cmd_start(cfg: ResolvedConfig, state: LocalState, args: argparse.Namespace, pretty: bool) -> int:
    """Mark the step that starts from the ticket's current stage as in progress."""
    tracker = create_tracker(cfg)
    if args.from_stage:
        base_stage = normalize_stage_name(args.from_stage)
    else:
        base_stage = tracker.get_ticket(args.key, include_comments=False).stage
    step = active_step_for(base_stage)
    updated = tracker.set_stage(args.key, base_stage, active=True)
    state.upsert_ticket(updated)
    _emit({"ticket": updated.to_dict(), "activeStep": step, "fromStage": base_stage}, pretty=pretty)
    return 0


def _cmd_comment(cfg: ResolvedConfig, state: LocalState, args: argparse.Namespace, pretty: bool) -> int:
    tracker = create_tracker(cfg)
    body = _read_body_arg(args.body, args.body_file)
    comments = tracker.add_comment(args.key, body)
    ticket = tracker.get_ticket(args.key, include_comments=True)
    state.upsert_ticket(ticket)
    _emit(
        {"key": ticket.key, "parts": len(comments), "comments": [c.to_dict() for c in comments]},
        pretty=pretty,
    )
    return 0


def _cmd_link_pr(cfg: ResolvedConfig, state: LocalState, args: argparse.Namespace, pretty: bool) -> int:
    tracker = create_tracker(cfg)
    res = tracker.link_pr(args.key, args.pr_url, title=args.title)
    ticket = tracker.get_ticket(args.key, include_comments=True)
    state.upsert_ticket(ticket)
    _emit({"key": ticket.key, **res}, pretty=pretty)
    return 0


def _cmd_update_description(cfg: ResolvedConfig, state: LocalState, args: argparse.Namespace, pretty: bool) -> int:
    tracker = create_tracker(cfg)
    body = _read_body_arg(args.body, args.body_file)
    updated = tracker.update_description(args.key, body)
    state.upsert_ticket(updated)
    _emit(updated.to_dict(), pretty=pretty)
    return 0


def _cmd_create(cfg: ResolvedConfig, state: LocalState, args: argparse.Namespace, pretty: bool) -> int:
    tracker = create_tracker(cfg)
    body = ""
    if args.body is not None or args.body_file:
        body = _read_body_arg(args.body, args.body_file)
    labels = [l.strip() for l in args.label] if args.label else []
    created = tracker.create_ticket(
        title=args.title,
        description=body,
        priority=args.priority,
        labels=labels,
        status=args.status,
        issue_type=args.type,
    )
    state.upsert_ticket(created)
    _emit(created.to_dict(), pretty=pretty)
    return 0


def _cmd_triage(cfg: ResolvedConfig, state: LocalState, args: argparse.Namespace, pretty: bool) -> int:
    tracker = create_tracker(cfg)
    updated = tracker.triage_update(
        args.key,
        priority=args.priority,
        cycle=args.cycle,
        comment=args.comment,
    )
    state.upsert_ticket(updated)
    _emit(updated.to_dict(), pretty=pretty)
    return 0


def _cmd_state(state: LocalState, args: argparse.Namespace, pretty: bool) -> int:
    if args.state_cmd == "show":
        _emit(state.load(), pretty=pretty)
        return 0
    if args.state_cmd == "update":
        patch = json.loads(args.patch)
        if not isinstance(patch, dict):
            raise ValueError("--patch must be a JSON object")
        entry = state.update_local(args.key, patch)
        _emit(entry, pretty=pretty)
        return 0
    if args.state_cmd == "actions":
        if args.action_cmd == "list":
            _emit({"bucket": args.bucket, "actions": state.list_actions(args.bucket)}, pretty=pretty)
            return 0
        if args.action_cmd == "claim":
            claimed = state.claim_action(args.id)
            _emit({"claimed": claimed is not None, "action": claimed}, pretty=pretty)
            return 0 if claimed is not None else 1
        if args.action_cmd == "close":
            closed = state.close_action(args.id, args.result)
            _emit(closed, pretty=pretty)
            return 0
    raise ValueError("Unknown state subcommand")


def _cmd_board(cfg: ResolvedConfig, state: LocalState, args: argparse.Namespace) -> int:
    tracker = create_tracker(cfg)
    if args.refresh:
        tickets = tracker.list_tickets(query=args.query)
        state.upsert_tickets(
            tickets,
            tracker=cfg.tracker_type,
            project=tracker.project_id(),
            query=args.query or "",
            replace_missing=True,
        )
    auto_apply = True if args.auto_apply else (False if args.queue_moves else None)
    service = BoardService(
        state=state,
        cfg=cfg,
        port=args.port,
        tracker=tracker,
        auto_apply_moves=auto_apply,
    )
    httpd = make_board_server(service, host="127.0.0.1", port=args.port)
    actual_port = httpd.server_port
    service.port = actual_port
    print(
        f"Sectile Board ({cfg.tracker_type}): http://127.0.0.1:{actual_port}/ (state: {state.root})",
        flush=True,
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


def _cmd_contract(name: str) -> int:
    if name == "all":
        for key, filename in _CONTRACT_FILES.items():
            path = _repo_root() / "references" / filename
            print(f"<!-- contract: {key} -->")
            print(path.read_text(encoding="utf-8").rstrip())
            print()
        return 0
    if name not in _CONTRACT_FILES:
        raise ValueError(f"Unknown contract {name!r}; choose from {', '.join(_CONTRACT_FILES)}, all")
    path = _repo_root() / "references" / _CONTRACT_FILES[name]
    print(path.read_text(encoding="utf-8"), end="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sectile-lite",
        description="Multi-tracker workflow CLI for GitHub Issues, Linear, and Local Markdown tasks.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--cwd", default=".", help="Working directory for project config discovery")
    parser.add_argument("--config", help="Explicit .sectile-lite.json file path")
    parser.add_argument("--tracker", choices=["github", "linear", "local"], help="Override active tracker")
    parser.add_argument("--state-dir", help="Override local state directory")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output")

    sub = parser.add_subparsers(dest="command", required=True)

    # config
    p_cfg = sub.add_parser("config", help="Inspect or initialize configuration")
    cfg_sub = p_cfg.add_subparsers(dest="config_cmd", required=True)
    cfg_sub.add_parser("show", help="Show resolved configuration")
    p_cfg_init = cfg_sub.add_parser("init", help="Write global or per-project config")
    p_cfg_init.add_argument("--scope", choices=["global", "project"], default="project")
    p_cfg_init.add_argument("--type", dest="tracker_type", choices=["github", "linear", "local"], required=True)
    p_cfg_init.add_argument("--repo", help="GitHub owner/repo")
    p_cfg_init.add_argument("--host", default="github.com", help="GitHub host")
    p_cfg_init.add_argument("--workspace-slug", help="Linear workspace slug")
    p_cfg_init.add_argument("--team", help="Linear team key (e.g. ENG)")
    p_cfg_init.add_argument("--dir", default="tasks", help="Local Markdown tasks directory")
    p_cfg_init.add_argument("--prefix", default="TASK", help="Local Markdown task ID prefix")
    p_cfg_init.add_argument("--workspace-path", help="Optional specifications workspace directory")
    p_cfg_init.add_argument("--workspace-sync", action="store_true", help="Mark specifications workspace as git-synced")
    p_cfg_init.add_argument("--framework", choices=["speckit", "openspec"], default="speckit")

    # doctor
    sub.add_parser("doctor", help="Check prerequisites, tracker auth, and local state")

    # list
    p_list = sub.add_parser("list", help="List tickets from cache or active tracker")
    p_list.add_argument("--query", help="Tracker filter/search query")
    p_list.add_argument("--updated-since", help="ISO-8601 timestamp lower bound")
    p_list.add_argument("--limit", type=int, default=100)
    p_list.add_argument("--refresh", action="store_true", help="Bypass cache and query tracker")

    # next
    p_next = sub.add_parser("next", help="Recommend the next tickets to work on (read-only ranking)")
    p_next.add_argument("--count", type=int, help="How many recommendations (default: daily.json recommendations, else 3)")
    p_next.add_argument("--query", help="Tracker filter/search query")
    p_next.add_argument("--limit", type=int, default=100, help="Maximum tickets read from the tracker")
    p_next.add_argument("--refresh", action="store_true", help="Read the tracker even when the cache is fresh")
    p_next.add_argument("--running", nargs="*", metavar="KEY", help="Tickets whose session is working")
    p_next.add_argument("--queued", nargs="*", metavar="KEY", help="Tickets queued for a session")
    p_next.add_argument("--me", nargs="*", metavar="ID", help="Your assignee ids or names (default: daily.json me)")
    p_next.add_argument("--format", choices=["json", "markdown"], default="json")

    # get
    p_get = sub.add_parser("get", help="Get full ticket details")
    p_get.add_argument("key", help="Ticket key or URL")
    p_get.add_argument("--no-comments", action="store_true")

    # stage
    p_stage = sub.add_parser("stage", help="Set ticket workflow stage label")
    p_stage.add_argument("key", help="Ticket key or URL")
    p_stage.add_argument("stage", help="Target stage (new, clarified, specified, implemented, reviewed, finished)")
    p_stage.add_argument("--comment", help="Optional stage report comment")
    p_stage.add_argument("--comment-file", help="Path to stage report Markdown file (or - for stdin)")

    # start
    p_start = sub.add_parser(
        "start",
        help="Mark the next step as in progress (e.g. #specified -> #implementing) without advancing the stage",
    )
    p_start.add_argument("key", help="Ticket key or URL")
    p_start.add_argument(
        "--from-stage",
        help="Stage the step starts from (defaults to the ticket's current stage)",
    )

    # comment
    p_comment = sub.add_parser("comment", help="Add a comment to a ticket")
    p_comment.add_argument("key", help="Ticket key or URL")
    p_comment.add_argument("--body", help="Comment Markdown text")
    p_comment.add_argument("--body-file", help="Path to comment file (or - for stdin)")

    # link-pr
    p_pr = sub.add_parser("link-pr", help="Link a pull/merge request URL to a ticket")
    p_pr.add_argument("key", help="Ticket key or URL")
    p_pr.add_argument("pr_url", help="Pull or merge request URL")
    p_pr.add_argument("--title", help="Optional link title")

    # update-description
    p_desc = sub.add_parser("update-description", help="Update ticket body/description")
    p_desc.add_argument("key", help="Ticket key or URL")
    p_desc.add_argument("--body", help="New description text")
    p_desc.add_argument("--body-file", help="Path to description file (or - for stdin)")

    # create
    p_create = sub.add_parser("create", help="Create a new ticket")
    p_create.add_argument("title", help="Ticket title")
    p_create.add_argument("--body", help="Description text")
    p_create.add_argument("--body-file", help="Path to description file (or - for stdin)")
    p_create.add_argument("--priority", default="Medium")
    p_create.add_argument("--status")
    p_create.add_argument("--type", default="Task")
    p_create.add_argument("--label", action="append", default=[])

    # triage
    p_triage = sub.add_parser("triage", help="Apply priority/cycle triage changes")
    p_triage.add_argument("key", help="Ticket key or URL")
    p_triage.add_argument("--priority", help="New priority (Urgent, High, Medium, Low)")
    p_triage.add_argument("--cycle", help="Cycle/milestone identifier")
    p_triage.add_argument("--comment", help="Optional triage rationale comment")

    # state
    p_state = sub.add_parser("state", help="Inspect or update local workstation state and action queue")
    st_sub = p_state.add_subparsers(dest="state_cmd", required=True)
    st_sub.add_parser("show", help="Show tickets.json")
    p_st_upd = st_sub.add_parser("update", help="Patch local metadata for a ticket")
    p_st_upd.add_argument("key")
    p_st_upd.add_argument("--patch", required=True, help="JSON object merged into local.<field>")
    p_st_act = st_sub.add_parser("actions", help="Manage board action queue")
    act_sub = p_st_act.add_subparsers(dest="action_cmd", required=True)
    p_act_list = act_sub.add_parser("list", help="List queued actions")
    p_act_list.add_argument("--bucket", choices=["pending", "processing", "done"], default="pending")
    p_act_claim = act_sub.add_parser("claim", help="Atomically claim a pending action")
    p_act_claim.add_argument("id")
    p_act_close = act_sub.add_parser("close", help="Mark a claimed action done")
    p_act_close.add_argument("id")
    p_act_close.add_argument("--result", required=True)

    # board
    p_board = sub.add_parser("board", help="Serve the local multi-tracker Sectile Board")
    p_board.add_argument("--port", type=int, default=8765)
    p_board.add_argument("--query", help="Optional filter query when refreshing")
    p_board.add_argument("--refresh", action="store_true", help="Refresh tickets before serving")
    p_board.add_argument("--auto-apply", action="store_true", help="Apply move actions directly to tracker")
    p_board.add_argument("--queue-moves", action="store_true", help="Always queue move actions instead of direct apply")

    # contract
    p_contract = sub.add_parser("contract", help="Print shared workflow contract reference text")
    p_contract.add_argument("name", choices=[*_CONTRACT_FILES.keys(), "all"])

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "contract":
            return _cmd_contract(args.name)
        if args.command == "config" and args.config_cmd == "init":
            return _cmd_config_init(args, pretty=args.pretty)

        cwd = Path(args.cwd).expanduser().resolve()
        config_override = Path(args.config) if args.config else None
        cfg = load_config(cwd=cwd, config_override=config_override, tracker_override=args.tracker)
        state = LocalState(Path(args.state_dir)) if args.state_dir else LocalState()

        if args.command == "config" and args.config_cmd == "show":
            return _cmd_config_show(cfg, pretty=args.pretty)
        if args.command == "doctor":
            return _cmd_doctor(cfg, state, pretty=args.pretty)
        if args.command == "list":
            return _cmd_list(cfg, state, args, pretty=args.pretty)
        if args.command == "next":
            return _cmd_next(cfg, state, args, pretty=args.pretty)
        if args.command == "get":
            return _cmd_get(cfg, state, args, pretty=args.pretty)
        if args.command == "stage":
            return _cmd_stage(cfg, state, args, pretty=args.pretty)
        if args.command == "start":
            return _cmd_start(cfg, state, args, pretty=args.pretty)
        if args.command == "comment":
            return _cmd_comment(cfg, state, args, pretty=args.pretty)
        if args.command == "link-pr":
            return _cmd_link_pr(cfg, state, args, pretty=args.pretty)
        if args.command == "update-description":
            return _cmd_update_description(cfg, state, args, pretty=args.pretty)
        if args.command == "create":
            return _cmd_create(cfg, state, args, pretty=args.pretty)
        if args.command == "triage":
            return _cmd_triage(cfg, state, args, pretty=args.pretty)
        if args.command == "state":
            return _cmd_state(state, args, pretty=args.pretty)
        if args.command == "board":
            return _cmd_board(cfg, state, args)

        parser.print_help()
        return 2
    except (TrackerError, ValueError, RuntimeError, FileNotFoundError) as err:
        _emit({"error": str(err)}, pretty=getattr(args, "pretty", False))
        return 1
