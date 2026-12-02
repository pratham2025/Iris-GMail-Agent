"""Windows Desktop Toast notifications with safe fallback when disabled or unavailable."""

from __future__ import annotations

import logging
import sys
from typing import Callable

logger = logging.getLogger(__name__)


class ToastNotifier:
    """Sends Windows 10/11 desktop toast alerts via `winotify`."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        dashboard_url: str = "http://127.0.0.1:8000",
        sender_fn: Callable[[str, str, str], None] | None = None,
    ) -> None:
        self.enabled = enabled
        self.dashboard_url = dashboard_url
        self._sender_fn = sender_fn

    def send(self, title: str, message: str, *, launch_url: str | None = None) -> bool:
        """Dispatch a Windows Toast notification. Returns True if sent without error."""
        if not self.enabled:
            logger.debug("Toast suppressed (disabled): %s - %s", title, message)
            return False

        target_url = launch_url or self.dashboard_url
        if self._sender_fn is not None:
            self._sender_fn(title, message, target_url)
            return True

        if sys.platform != "win32":
            logger.info("[Toast skipped on %s] %s: %s", sys.platform, title, message)
            return False

        try:
            from winotify import Notification, audio

            toast = Notification(
                app_id="AI Engineer Email Agent",
                title=title[:120],
                msg=message[:240],
                duration="short",
            )
            toast.set_audio(audio.Default, loop=False)
            toast.add_actions(label="Open Dashboard", launch=target_url)
            toast.show()
            return True
        except Exception as exc:
            logger.warning("Failed to display Windows Toast notification: %s", exc)
            return False

    def notify_digest_ready(
        self,
        *,
        critical_count: int,
        important_count: int,
        ai_signal_count: int,
        filtered_count: int,
        top_critical_subject: str | None = None,
    ) -> bool:
        """Notify user after a 6-hour sync finishes."""
        if critical_count > 0:
            title = f"CRITICAL Email Alert ({critical_count} urgent)"
            detail = top_critical_subject or "Action required in your inbox."
            msg = (
                f"{detail}\n"
                f"6h Summary: {critical_count} Critical, {important_count} Important, "
                f"{ai_signal_count} AI Signal ({filtered_count} filtered)."
            )
            return self.send(title, msg)

        if important_count > 0 or ai_signal_count > 0:
            title = "6h Email Digest Ready"
            msg = (
                f"{important_count} Important, {ai_signal_count} AI Signal, "
                f"{filtered_count} filtered out."
            )
            return self.send(title, msg)

        return False

    def notify_needs_login(self) -> bool:
        """Alert user when the persistent Gmail browser session expires."""
        return self.send(
            "Gmail Session Expired",
            "Please open the dashboard and click 'Open Gmail Login' to sign back in.",
        )
