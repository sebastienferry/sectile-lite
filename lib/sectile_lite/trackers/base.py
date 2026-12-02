"""Abstract tracker adapter interface and shared errors."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from sectile_lite.models import CheckResult, Comment, Ticket


class TrackerError(RuntimeError):
    """Raised when a tracker operation fails."""


class TrackerAdapter(ABC):
    """Common interface implemented by GitHub, Linear, and Local Markdown adapters."""

    name: str = ""

    @abstractmethod
    def project_id(self) -> str:
        """Return a human-readable identifier for the active project/repository."""

    @abstractmethod
    def doctor(self) -> list[CheckResult]:
        """Run read-only diagnostics for this tracker."""

    @abstractmethod
    def list_tickets(
        self,
        query: str | None = None,
        updated_since: str | None = None,
        limit: int = 100,
    ) -> list[Ticket]:
        """List tickets matching an optional tracker query and timestamp filter."""

    @abstractmethod
    def get_ticket(self, key: str, include_comments: bool = True) -> Ticket:
        """Fetch a single ticket by key or URL."""

    @abstractmethod
    def set_stage(self, key: str, stage: str, active: bool = False) -> Ticket:
        """Update the ticket's stage label cleanly and return the updated ticket.

        With ``active=False`` the label becomes ``#<stage>`` (the stage is complete).
        With ``active=True`` it becomes the in-progress step that starts from
        ``stage`` (e.g. ``specified`` -> ``#implementing``).
        """

    @abstractmethod
    def add_comment(self, key: str, body: str) -> list[Comment]:
        """Post a comment (splitting into numbered parts if oversized)."""

    @abstractmethod
    def link_pr(self, key: str, pr_url: str, title: str | None = None) -> dict[str, Any]:
        """Record a pull/merge request link on the ticket."""

    @abstractmethod
    def update_description(self, key: str, description: str) -> Ticket:
        """Update the ticket's body/description."""

    @abstractmethod
    def create_ticket(
        self,
        title: str,
        description: str = "",
        priority: str = "Medium",
        labels: list[str] | None = None,
        status: str | None = None,
        issue_type: str = "Task",
    ) -> Ticket:
        """Create a new ticket in the active tracker."""

    @abstractmethod
    def triage_update(
        self,
        key: str,
        priority: str | None = None,
        cycle: str | None = None,
        comment: str | None = None,
    ) -> Ticket:
        """Apply approved triage updates (priority, cycle/milestone, optional reason comment)."""
