"""Integration tests for SyncOrchestrator, deduplication, feedback, and FTS5 search."""

from pathlib import Path
from typing import Any

import pytest

from app.config import Settings
from app.db.database import init_db
from app.db.repository import EmailAgentRepository
from app.ingestor.base import BaseEmailIngestor, NeedsLoginError, RawEmail
from app.ingestor.mock_ingestor import MockEmailIngestor
from app.notifications.toast import ToastNotifier
from app.pipeline.ollama_client import ActionItem, DigestSummary, TriageResult
from app.pipeline.sync_orchestrator import SyncOrchestrator


class FakeOllamaClient:
    """Deterministic fake Ollama client returning valid structured Pydantic results."""

    async def triage_email(
        self,
        email: RawEmail,
        stage1: Any,
        feedback_examples: list[dict[str, Any]] | None = None,
    ) -> TriageResult:
        if "quota" in email.subject.lower() or "interview" in email.subject.lower():
            return TriageResult(
                importance_tier="CRITICAL",
                importance_score=94,
                category="eng_ops_alert" if "quota" in email.subject.lower() else "career_recruiting",
                tldr=f"Urgent action needed: {email.subject}",
                action_items=[ActionItem(task="Respond or mitigate immediately", deadline="Today 6 PM")],
                reason="High-urgency operational or career deadline.",
                should_save=True,
            )
        if "review requested" in email.subject.lower():
            return TriageResult(
                importance_tier="IMPORTANT",
                importance_score=78,
                category="github_pr_ci",
                tldr="PR #412 review requested with 1 lint CI failure.",
                action_items=[ActionItem(task="Review PR #412", deadline=None)],
                reason="Direct engineering code review request.",
                should_save=True,
            )
        if "tldr ai" in email.subject.lower():
            return TriageResult(
                importance_tier="AI_SIGNAL",
                importance_score=55,
                category="ai_research_signal",
                tldr="Curated AI engineering benchmarks and arXiv highlights.",
                action_items=[],
                reason="Relevant AI research digest.",
                should_save=False,
            )
        return TriageResult(
            importance_tier="NOT_IMPORTANT",
            importance_score=12,
            category="promo_cold_outreach",
            tldr="Unsolicited B2B sales pitch.",
            action_items=[],
            reason="Cold sales outreach.",
            should_save=False,
        )

    async def build_digest_summary(
        self,
        triaged_emails: list[dict[str, Any]],
        *,
        window_hours: int,
    ) -> DigestSummary:
        return DigestSummary(
            executive_summary=f"Reviewed {len(triaged_emails)} emails over {window_hours}h.",
            highlights=["OpenAI quota at 95%", "Interview scheduling request", "PR #412 review"],
        )


class FailingLoginIngestor(BaseEmailIngestor):
    async def fetch_recent_emails(
        self,
        *,
        window_hours: int,
        max_emails: int,
        search_query: str | None = None,
        ignore_time_cutoff: bool = False,
        on_fetch_progress: Any = None,
    ) -> list[RawEmail]:
        raise NeedsLoginError("Session expired")


@pytest.mark.asyncio
async def test_full_sync_dedup_fts_and_feedback(tmp_path: Path) -> None:
    db_path = tmp_path / "agent.db"
    init_db(db_path)
    repo = EmailAgentRepository(db_path)
    settings = Settings(data_dir=tmp_path, db_path=db_path, ingestor_mode="mock")

    toasts: list[tuple[str, str]] = []
    notifier = ToastNotifier(
        enabled=True,
        sender_fn=lambda title, msg, _url: toasts.append((title, msg)),
    )

    orchestrator = SyncOrchestrator(
        settings=settings,
        repo=repo,
        ingestor=MockEmailIngestor(),
        ollama_client=FakeOllamaClient(),  # type: ignore[arg-type]
        notifier=notifier,
    )

    first = await orchestrator.run_sync()
    assert first["status"] == "completed"
    assert first["new_processed"] == 5
    assert first["critical_count"] == 2
    assert first["important_count"] == 1
    assert first["ai_signal_count"] == 1
    assert first["filtered_count"] == 1
    assert len(toasts) == 1
    assert "CRITICAL" in toasts[0][0]

    # Second run must deduplicate all 5 emails
    second = await orchestrator.run_sync()
    assert second["status"] == "completed"
    assert second["new_processed"] == 0

    # FTS5 search should find the OpenAI quota email along with HTML replica & attachments
    hits = repo.list_emails(saved_only=True, search="quota")
    assert len(hits) == 1
    assert "OpenAI" in hits[0]["sender_name"]
    assert "OpenAI Platform Billing" in hits[0]["body_html"]
    assert hits[0]["attachments"] == [{"name": "usage_report.pdf", "size": "142 KB"}]

    # Backfill should enrich existing rows without HTML and never overwrite populated ones
    pr_hits = repo.list_emails(search="rag-engine")
    assert len(pr_hits) == 1
    assert pr_hits[0]["body_html"] == ""
    repo.backfill_email_html(
        pr_hits[0]["gmail_id"],
        body_html="<div>PR #412 HTML</div>",
        attachments=[{"name": "diff.patch", "size": "4 KB"}],
    )
    refreshed_pr = repo.get_email(pr_hits[0]["id"])
    assert refreshed_pr is not None
    assert refreshed_pr["body_html"] == "<div>PR #412 HTML</div>"
    assert refreshed_pr["attachments"] == [{"name": "diff.patch", "size": "4 KB"}]

    # Rescue the filtered cold outreach via feedback & check learned rule creation
    noise = repo.list_emails(tier="NOT_IMPORTANT")
    assert len(noise) == 1
    updated = repo.apply_feedback(noise[0]["id"], corrected_tier="IMPORTANT", note="Actually a partner")
    assert updated is not None
    assert updated["importance_tier"] == "IMPORTANT"
    assert updated["is_saved"] is True

    rules = repo.list_filter_rules()
    assert any(r["rule_type"] == "vip_sender" and r["pattern"] == noise[0]["sender_email"] for r in rules)


@pytest.mark.asyncio
async def test_needs_login_records_status_and_notifies(tmp_path: Path) -> None:
    db_path = tmp_path / "login.db"
    init_db(db_path)
    repo = EmailAgentRepository(db_path)
    settings = Settings(data_dir=tmp_path, db_path=db_path)

    toasts: list[tuple[str, str]] = []
    notifier = ToastNotifier(
        enabled=True,
        sender_fn=lambda title, msg, _url: toasts.append((title, msg)),
    )
    orchestrator = SyncOrchestrator(
        settings=settings,
        repo=repo,
        ingestor=FailingLoginIngestor(),
        notifier=notifier,
    )

    res = await orchestrator.run_sync()
    assert res["status"] == "needs_login"
    assert len(toasts) == 1
    assert "Expired" in toasts[0][0]
