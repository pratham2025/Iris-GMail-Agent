"""Base types and interface for email ingestion."""

from __future__ import annotations

import hashlib
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class NeedsLoginError(RuntimeError):
    """Raised when the browser Gmail session is unauthenticated or needs user verification."""


@dataclass(slots=True)
class RawEmail:
    """Normalized email payload produced by any ingestor."""

    gmail_id: str
    thread_id: str
    sender_name: str
    sender_email: str
    subject: str
    received_at: str
    snippet: str
    body_text: str
    body_html: str = ""
    attachments: list[dict[str, str]] = field(default_factory=list)
    gmail_url: str = ""
    is_direct_to_me: bool = True
    has_unsubscribe: bool = False
    labels: list[str] = field(default_factory=list)


def make_fallback_gmail_id(sender_email: str, subject: str, received_at: str) -> str:
    """Generate a deterministic ID when Gmail DOM does not expose a legacy message ID."""
    payload = f"{sender_email.lower().strip()}|{subject.strip()}|{received_at.strip()}"
    return f"dom_{hashlib.sha256(payload.encode('utf-8')).hexdigest()[:24]}"


def clean_email_body(raw_text: str, max_chars: int = 2500) -> str:
    """Strip quoted reply chains and excess whitespace while preserving the latest message."""
    if not raw_text:
        return ""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    # Cut common quoted-reply markers to keep 4B model context focused on new content
    reply_markers = [
        r"\nOn .+wrote:\n",
        r"\n-{3,}\s*Forwarded message\s*-{3,}\n",
        r"\nFrom:\s.+\nSent:\s.+\nTo:\s",
    ]
    for pattern in reply_markers:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match and match.start() > 20:
            text = text[: match.start()]
            break

    lines = [line.strip() for line in text.split("\n")]
    compact_lines: list[str] = []
    blank_run = 0
    for line in lines:
        if not line:
            blank_run += 1
            if blank_run <= 1:
                compact_lines.append("")
        else:
            blank_run = 0
            compact_lines.append(line)

    cleaned = "\n".join(compact_lines).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip() + "\n...[truncated]"
    return cleaned


class BaseEmailIngestor(ABC):
    """Abstract interface for fetching emails from the last N hours."""

    @abstractmethod
    async def fetch_recent_emails(
        self,
        *,
        window_hours: int,
        max_emails: int,
        search_query: str | None = None,
        ignore_time_cutoff: bool = False,
        on_fetch_progress: Any = None,
    ) -> list[RawEmail]:
        """Fetch raw emails received within `window_hours` (or top `max_emails` if `ignore_time_cutoff`)."""
