"""Unit tests for Stage 1 AI-engineer deterministic rules and body cleaning."""

from pathlib import Path

from app.db.database import init_db
from app.db.repository import EmailAgentRepository
from app.ingestor.base import RawEmail, clean_email_body
from app.pipeline.rules_filter import evaluate_stage1, fallback_triage_from_stage1


def test_clean_email_body_strips_reply_chains() -> None:
    raw = (
        "Hey Prathmesh,\n\n"
        "Please review PR #412 before 5 PM today. The GPU quota check is failing in staging.\n\n"
        "On Mon, Nov 30, 2026 at 10:00 AM Alice wrote:\n"
        "> Old quoted thread content that should be stripped."
    )
    cleaned = clean_email_body(raw, max_chars=2500)
    assert "Please review PR #412" in cleaned
    assert "Old quoted thread content" not in cleaned


def test_stage1_ai_engineer_rules_scoring(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)
    repo = EmailAgentRepository(db_path)
    rules = repo.list_filter_rules(active_only=True)

    ops_email = RawEmail(
        gmail_id="g1",
        thread_id="t1",
        sender_name="Cloud Ops",
        sender_email="alerts@cloud.example.com",
        subject="Security alert: API key quota exceeded",
        received_at="2026-12-01T10:00:00+00:00",
        snippet="API key quota exceeded",
        body_text="Your production API key hit rate limit and quota.",
        is_direct_to_me=True,
        has_unsubscribe=False,
    )
    res_ops = evaluate_stage1(ops_email, rules)
    assert res_ops.score >= 85
    assert res_ops.category_hint == "eng_ops_alert"

    ai_newsletter = RawEmail(
        gmail_id="g2",
        thread_id="t2",
        sender_name="TLDR AI",
        sender_email="dan@tldrnewsletter.com",
        subject="TLDR AI: New arXiv benchmark and HuggingFace weights",
        received_at="2026-12-01T10:00:00+00:00",
        snippet="arXiv benchmark",
        body_text="HuggingFace release and arXiv digest.",
        is_direct_to_me=False,
        has_unsubscribe=True,
    )
    res_ai = evaluate_stage1(ai_newsletter, rules)
    assert res_ai.category_hint == "ai_research_signal"
    assert "bulk_unsubscribe" not in res_ai.tags

    repo.create_filter_rule(
        rule_type="block_sender",
        pattern="spam@cold-sales.io",
        score_delta=-100,
        category_hint="promo_cold_outreach",
    )
    rules = repo.list_filter_rules(active_only=True)
    spam_email = RawEmail(
        gmail_id="g3",
        thread_id="t3",
        sender_name="Spammer",
        sender_email="spam@cold-sales.io",
        subject="Limited time offer",
        received_at="2026-12-01T10:00:00+00:00",
        snippet="Buy now",
        body_text="Cold outreach.",
        is_direct_to_me=False,
        has_unsubscribe=True,
    )
    res_spam = evaluate_stage1(spam_email, rules)
    assert res_spam.hard_blocked is True
    fb = fallback_triage_from_stage1(spam_email, res_spam)
    assert fb["importance_tier"] == "NOT_IMPORTANT"
