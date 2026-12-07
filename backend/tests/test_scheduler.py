"""Unit tests for scheduler sleep/wake catch-up and Iris tray icon export."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.config import Settings
from app.db.database import init_db
from app.db.repository import EmailAgentRepository
from app.pipeline.sync_orchestrator import SyncOrchestrator
from app.scheduler.jobs import SYNC_JOB_ID, EmailScheduler, should_run_startup_catchup
from app.tray import export_iris_ico


def test_should_run_startup_catchup_after_sleep(tmp_path: Path) -> None:
    db_path = tmp_path / "sched.db"
    init_db(db_path)
    repo = EmailAgentRepository(db_path)

    # No syncs yet -> no automatic catch-up required
    assert should_run_startup_catchup(repo, 6.0) is False

    # Simulate a completed sync 8 hours ago (e.g., laptop slept past the 6h interval)
    old_time = (datetime.now(timezone.utc) - timedelta(hours=8)).isoformat()
    run_id = repo.create_sync_run(old_time, old_time)
    repo.complete_sync_run(run_id, status="completed")
    with repo._conn() as conn:
        conn.execute("UPDATE sync_runs SET finished_at = ? WHERE id = ?", (old_time, run_id))
        conn.commit()

    assert should_run_startup_catchup(repo, 6.0) is True
    assert should_run_startup_catchup(repo, 12.0) is False


@pytest.mark.asyncio
async def test_reschedule_anchors_timer_from_last_completed_sync(tmp_path: Path) -> None:
    db_path = tmp_path / "anchor.db"
    init_db(db_path)
    repo = EmailAgentRepository(db_path)

    last_finished = datetime.now(timezone.utc) - timedelta(hours=1)
    run_id = repo.create_sync_run(last_finished.isoformat(), last_finished.isoformat())
    repo.complete_sync_run(run_id, status="completed")
    with repo._conn() as conn:
        conn.execute(
            "UPDATE sync_runs SET finished_at = ? WHERE id = ?",
            (last_finished.isoformat(), run_id),
        )
        conn.commit()

    settings = Settings(data_dir=tmp_path, db_path=db_path, ingestor_mode="mock")
    orchestrator = SyncOrchestrator(settings=settings, repo=repo)
    sched = EmailScheduler(orchestrator, interval_hours=6.0, repo=repo)
    sched.start()
    try:
        # Changing interval to 3h must schedule next run at last_finished + 3h (~2h from now)
        sched.reschedule(3.0)
        next_iso = sched.get_next_run_iso()
        assert next_iso is not None
        next_dt = datetime.fromisoformat(next_iso)
        expected = last_finished + timedelta(hours=3)
        assert abs((next_dt - expected).total_seconds()) < 2.0
    finally:
        sched.shutdown()


@pytest.mark.asyncio
async def test_reschedule_triggers_catchup_when_elapsed_exceeds_new_interval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "catchup.db"
    init_db(db_path)
    repo = EmailAgentRepository(db_path)

    last_finished = datetime.now(timezone.utc) - timedelta(hours=4)
    run_id = repo.create_sync_run(last_finished.isoformat(), last_finished.isoformat())
    repo.complete_sync_run(run_id, status="completed")
    with repo._conn() as conn:
        conn.execute(
            "UPDATE sync_runs SET finished_at = ? WHERE id = ?",
            (last_finished.isoformat(), run_id),
        )
        conn.commit()

    settings = Settings(data_dir=tmp_path, db_path=db_path, ingestor_mode="mock")
    orchestrator = SyncOrchestrator(settings=settings, repo=repo)

    called = 0

    async def fake_run_sync(**kwargs):
        nonlocal called
        called += 1
        new_id = repo.create_sync_run(
            datetime.now(timezone.utc).isoformat(),
            datetime.now(timezone.utc).isoformat(),
        )
        repo.complete_sync_run(new_id, status="completed")
        for cb in orchestrator._on_sync_completed:
            cb()
        return {"status": "completed"}

    monkeypatch.setattr(orchestrator, "run_sync", fake_run_sync)

    sched = EmailScheduler(orchestrator, interval_hours=6.0, repo=repo)
    sched.start()
    try:
        assert called == 0
        # Shrinking from 6h to 3h when 4h already elapsed should fire catch-up immediately
        sched.reschedule(3.0)
        await __import__("asyncio").sleep(0.05)
        assert called == 1
        next_dt = datetime.fromisoformat(sched.get_next_run_iso())
        remaining_hours = (next_dt - datetime.now(timezone.utc)).total_seconds() / 3600.0
        assert 2.95 <= remaining_hours <= 3.01
    finally:
        sched.shutdown()


@pytest.mark.asyncio
async def test_scheduler_sets_unlimited_misfire_grace(tmp_path: Path) -> None:
    db_path = tmp_path / "jobs.db"
    init_db(db_path)
    repo = EmailAgentRepository(db_path)
    settings = Settings(data_dir=tmp_path, db_path=db_path, ingestor_mode="mock")
    orchestrator = SyncOrchestrator(settings=settings, repo=repo)
    sched = EmailScheduler(orchestrator, interval_hours=6.0, repo=repo)
    sched.start()
    try:
        job = sched.scheduler.get_job(SYNC_JOB_ID)
        assert job is not None
        assert job.misfire_grace_time is None
    finally:
        sched.shutdown()


def test_export_iris_ico_creates_valid_icon(tmp_path: Path) -> None:
    ico_path = tmp_path / "iris.ico"
    out = export_iris_ico(ico_path)
    assert out.exists()
    assert out.stat().st_size > 500
