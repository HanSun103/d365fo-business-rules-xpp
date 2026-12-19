"""Suggestions for unknown titles (section 6). Nothing happens until a person accepts one."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .model import PayData, Refused, TitleEntry, title_key

NEW = "New"
ACCEPTED = "Accepted"
REJECTED = "Rejected"


@dataclass
class Suggestion:
    raw_title: str
    role: str  # blank = no idea
    reason: str
    status: str = NEW
    decided_by: str = ""
    decided_at: datetime | None = None

    def accept(self, data: PayData, user: str, time: datetime) -> None:
        """Add the title to the title map, where it is an entry like any other."""
        if not self.role.strip():
            raise Refused("a suggestion without a role cannot be accepted")
        if not self.raw_title.strip():
            raise Refused("a blank title cannot be mapped")
        if title_key(self.raw_title) in data.title_map:
            raise Refused(f"'{self.raw_title}' is already mapped")
        self._decide(ACCEPTED, user, time)
        data.title_map[title_key(self.raw_title)] = TitleEntry(self.raw_title, self.role, user, time)

    def reject(self, user: str, time: datetime) -> None:
        self._decide(REJECTED, user, time)

    def _decide(self, status: str, user: str, time: datetime) -> None:
        if self.status != NEW:
            raise Refused(f"the suggestion is already {self.status.lower()}")
        self.status, self.decided_by, self.decided_at = status, user, time
