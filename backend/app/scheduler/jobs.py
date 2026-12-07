"""Recurring background scheduler using APScheduler anchored to last completed sync."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.db.repository import EmailAgentRepository
from app.pipeline.sync_orchestrator import SyncOrchestrator

logger = logging.getLogger(__name__)

SYNC_JOB_ID = "gmail_6h_sync"


def _parse_utc(iso_ts: str | None) -> datetime | None:
    if not iso_ts:
        return None
    try:
        dt = datetime.fromisoformat(iso_ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def compute_schedule_anchor(
    repo: EmailAgentRepository | None,
    interval_hours: float,
    *,
    now: datetime | None = None,
) -> tuple[datetime, bool]:
    """Compute `(next_run_utc, catchup_due)` anchored to the latest completed sync.

    If a completed sync exists and `last_finished + interval_hours` is in the future,
    schedule the next run at that exact deadline. If it is already in the past,
    mark `catchup_due = True` and provisionally schedule `now + interval_hours`
    until the catch-up sync finishes and re-anchors the timer.
    """
    now_utc = now or datetime.now(timezone.utc)
    delta = timedelta(hours=interval_hours)
    latest = repo.get_latest_completed_sync() if repo is not None else None
    last_finished = _parse_utc(latest.get("finished_at")) if latest else None

    if last_finished is None:
        return now_utc + delta, False

    target_next = last_finished + delta
    if target_next > now_utc:
        return target_next, False

    return now_utc + delta, True


def should_run_startup_catchup(repo: EmailAgentRepository, interval_hours: float) -> bool:
    """Return True if a completed sync exists and >= `interval_hours` have elapsed."""
    _, catchup_due = compute_schedule_anchor(repo, interval_hours)
    return catchup_due


class EmailScheduler:
    """Manages the recurring sync schedule anchored to the last completed sync."""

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
        self.orchestrator.add_on_sync_completed(self.sync_timer_from_last_run)

    def _build_trigger(self, *, now: datetime | None = None) -> tuple[IntervalTrigger, bool]:
        start_date, catchup_due = compute_schedule_anchor(
            self.repo,
            self.interval_hours,
            now=now,
        )
        return IntervalTrigger(hours=self.interval_hours, start_date=start_date), catchup_due

    def _maybe_trigger_catchup(self, reason: str) -> None:
        if self.orchestrator.progress.get("running"):
            return
        logger.info("%s; triggering immediate catch-up sync.", reason)
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.orchestrator.run_sync())
        except RuntimeError:
            pass

    def start(self) -> None:
        """Start the interval scheduler anchored to last sync and trigger catch-up if due."""
        trigger, catchup_due = self._build_trigger()
        self.scheduler.add_job(
            self.orchestrator.run_sync,
            trigger=trigger,
            id=SYNC_JOB_ID,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            # Ensure sleeping past next_run_time executes immediately on wake
            misfire_grace_time=None,
        )
        self.scheduler.start()
        logger.info(
            "Scheduled Gmail sync every %.2f hours (next run: %s, misfire_grace_time=None)",
            self.interval_hours,
            self.get_next_run_iso(),
        )

        if catchup_due:
            self._maybe_trigger_catchup("Missed sync window detected on startup")

    def reschedule(self, interval_hours: float) -> None:
        """Update sync interval dynamically, anchored to the latest completed sync."""
        self.interval_hours = interval_hours
        if self.scheduler.running:
            trigger, catchup_due = self._build_trigger()
            self.scheduler.reschedule_job(SYNC_JOB_ID, trigger=trigger)
            logger.info(
                "Rescheduled sync to every %.2f hours (next run: %s)",
                self.interval_hours,
                self.get_next_run_iso(),
            )
            if catchup_due:
                self._maybe_trigger_catchup("Interval reduction made sync immediately due")

    def sync_timer_from_last_run(self) -> None:
        """Re-anchor the countdown to `last_completed_sync + interval_hours`."""
        if not self.scheduler.running:
            return
        trigger, _ = self._build_trigger()
        self.scheduler.reschedule_job(SYNC_JOB_ID, trigger=trigger)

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
