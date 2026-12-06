"""6-hour background scheduler using APScheduler with sleep/wake catch-up."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.db.repository import EmailAgentRepository
from app.pipeline.sync_orchestrator import SyncOrchestrator

logger = logging.getLogger(__name__)

SYNC_JOB_ID = "gmail_6h_sync"


def should_run_startup_catchup(repo: EmailAgentRepository, interval_hours: float) -> bool:
    """Return True if a completed sync exists and >= `interval_hours` have elapsed."""
    latest = repo.get_latest_completed_sync()
    if not latest or not latest.get("finished_at"):
        return False
    try:
        finished = datetime.fromisoformat(latest["finished_at"])
        elapsed_hours = (datetime.now(timezone.utc) - finished).total_seconds() / 3600.0
        return elapsed_hours >= interval_hours
    except Exception:
        return False


class EmailScheduler:
    """Manages the recurring 6-hour sync schedule with sleep/wake misfire recovery."""

    def __init__(
        self,
        orchestrator: SyncOrchestrator,
        interval_hours: float = 6.0,
        repo: EmailAgentRepository | None = None,
    ) -> None:
        self.orchestrator = orchestrator
        self.interval_hours = interval_hours
        self.repo = repo
        self.scheduler = AsyncIOScheduler(timezone=timezone.utc)

    def start(self) -> None:
        """Start the interval scheduler and trigger catch-up if an interval was missed."""
        self.scheduler.add_job(
            self.orchestrator.run_sync,
            trigger=IntervalTrigger(hours=self.interval_hours),
            id=SYNC_JOB_ID,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            # Ensure sleeping past next_run_time executes immediately on wake
            misfire_grace_time=None,
        )
        self.scheduler.start()
        logger.info("Scheduled Gmail sync every %.2f hours (misfire_grace_time=None)", self.interval_hours)

        if self.repo is not None and should_run_startup_catchup(self.repo, self.interval_hours):
            logger.info("Missed sync window detected on startup; running catch-up sync.")
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self.orchestrator.run_sync())
            except RuntimeError:
                pass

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
