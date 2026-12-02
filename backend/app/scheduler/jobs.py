"""6-hour background scheduler using APScheduler."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.pipeline.sync_orchestrator import SyncOrchestrator

logger = logging.getLogger(__name__)

SYNC_JOB_ID = "gmail_6h_sync"


class EmailScheduler:
    """Manages the recurring 6-hour sync schedule."""

    def __init__(self, orchestrator: SyncOrchestrator, interval_hours: float = 6.0) -> None:
        self.orchestrator = orchestrator
        self.interval_hours = interval_hours
        self.scheduler = AsyncIOScheduler(timezone=timezone.utc)

    def start(self) -> None:
        """Start the interval scheduler."""
        self.scheduler.add_job(
            self.orchestrator.run_sync,
            trigger=IntervalTrigger(hours=self.interval_hours),
            id=SYNC_JOB_ID,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self.scheduler.start()
        logger.info("Scheduled Gmail sync every %.2f hours", self.interval_hours)

    def reschedule(self, interval_hours: float) -> None:
        """Update sync interval dynamically without restarting the server."""
        self.interval_hours = interval_hours
        if self.scheduler.running:
            self.scheduler.reschedule_job(
                SYNC_JOB_ID,
                trigger=IntervalTrigger(hours=interval_hours),
            )

    def get_next_run_iso(self) -> str | None:
        """Return ISO-8601 timestamp of the next scheduled run."""
        job = self.scheduler.get_job(SYNC_JOB_ID)
        if not job or not job.next_run_time:
            return None
        next_dt: datetime = job.next_run_time
        return next_dt.astimezone(timezone.utc).isoformat()

    def shutdown(self) -> None:
        """Shut down the scheduler cleanly."""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
