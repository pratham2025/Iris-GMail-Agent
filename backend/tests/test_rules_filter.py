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


def test_orders_deliveries_bills_and_travel_bypass_bulk_penalty(tmp_path: Path) -> None:
    db_path = tmp_path / "orders.db"
    init_db(db_path)
    repo = EmailAgentRepository(db_path)
    rules = repo.list_filter_rules(active_only=True)

    amazon_delivery = RawEmail(
        gmail_id="ord1",
        thread_id="t_ord1",
        sender_name="Amazon.in",
        sender_email="shipment-tracking@amazon.in",
        subject="Out for delivery today: Keychron K2 Wireless Keyboard",
        received_at="2026-12-07T09:00:00+00:00",
        snippet="Your package is out for delivery today. Share delivery OTP with the agent.",
        body_text="Your Amazon order is out for delivery today. Delivery OTP: 4821.",
        is_direct_to_me=True,
        has_unsubscribe=True,
    )
    res_order = evaluate_stage1(amazon_delivery, rules)
    assert res_order.category_hint == "orders_deliveries"
    assert "bulk_unsubscribe" not in res_order.tags
    assert res_order.score >= 80
    fb_order = fallback_triage_from_stage1(amazon_delivery, res_order)
    assert fb_order["importance_tier"] == "CRITICAL"

    amazon_shipped = RawEmail(
        gmail_id="ord2",
        thread_id="t_ord2",
        sender_name="Amazon.in",
        sender_email="auto-confirm@amazon.in",
        subject="Your Amazon.in order has been shipped",
        received_at="2026-12-07T08:00:00+00:00",
        snippet="Order confirmed and shipped via Blue Dart.",
        body_text="Your order #404-123 has been shipped.",
        is_direct_to_me=False,
        has_unsubscribe=True,
    )
    res_shipped = evaluate_stage1(amazon_shipped, rules)
    assert res_shipped.category_hint == "orders_deliveries"
    assert res_shipped.score >= 60

    amazon_promo = RawEmail(
        gmail_id="promo1",
        thread_id="t_promo1",
        sender_name="Amazon Deals",
        sender_email="store-news@amazon.in",
        subject="Flash sale: Deal of the day — Limited time offer",
        received_at="2026-12-07T07:00:00+00:00",
        snippet="Shop now for discounts",
        body_text="Mega discounts. Shop now!",
        is_direct_to_me=False,
        has_unsubscribe=True,
    )
    res_promo = evaluate_stage1(amazon_promo, rules)
    assert res_promo.category_hint == "promo_cold_outreach"
    assert fallback_triage_from_stage1(amazon_promo, res_promo)["importance_tier"] == "NOT_IMPORTANT"

    flight = RawEmail(
        gmail_id="trv1",
        thread_id="t_trv1",
        sender_name="IndiGo",
        sender_email="noreply@goindigo.in",
        subject="Boarding pass & e-ticket for Flight 6E-204",
        received_at="2026-12-07T07:00:00+00:00",
        snippet="Web check-in confirmed",
        body_text="Your boarding pass and e-ticket are attached.",
        is_direct_to_me=True,
        has_unsubscribe=True,
    )
    res_flight = evaluate_stage1(flight, rules)
    assert res_flight.category_hint == "travel_bookings"
    assert res_flight.score >= 80


def test_v2_migration_seeds_rules_and_rescues_filtered_orders(tmp_path: Path) -> None:
    db_path = tmp_path / "upgrade.db"
    init_db(db_path)
    repo = EmailAgentRepository(db_path)

    # Simulate an existing v1 database missing v2 rules and having a filtered Amazon order
    with repo._conn() as conn:
        conn.execute("DELETE FROM filter_rules WHERE category_hint IN ('orders_deliveries', 'bills_subscriptions', 'travel_bookings', 'govt_legal')")
        conn.execute("DELETE FROM app_settings WHERE key = 'seed_rules_version'")
        conn.commit()

    repo.save_triaged_email(
        {
            "gmail_id": "legacy_ord",
            "thread_id": "t_leg1",
            "sync_run_id": None,
            "sender_name": "Amazon.in",
            "sender_email": "shipment-tracking@amazon.in",
            "subject": "Arriving today: USB-C Dock",
            "received_at": "2026-12-06T12:00:00+00:00",
            "snippet": "Your order is out for delivery",
            "body_text": "Your order is out for delivery today.",
            "importance_tier": "NOT_IMPORTANT",
            "importance_score": 25,
            "category": "promo_cold_outreach",
            "tldr": "Order arriving today.",
            "action_items": [],
            "triage_reason": "Old bulk rule",
            "is_saved": False,
        }
    )
    manual_id = repo.save_triaged_email(
        {
            "gmail_id": "legacy_manual",
            "thread_id": "t_leg2",
            "sync_run_id": None,
            "sender_name": "Amazon.in",
            "sender_email": "shipment-tracking@amazon.in",
            "subject": "Delivered: Old cable",
            "received_at": "2026-12-05T12:00:00+00:00",
            "snippet": "Delivered",
            "body_text": "Delivered:",
            "importance_tier": "NOT_IMPORTANT",
            "importance_score": 15,
            "category": "promo_cold_outreach",
            "tldr": "User manually marked noise.",
            "action_items": [],
            "triage_reason": "User override",
            "is_saved": False,
        }
    )
    repo.apply_feedback(manual_id, corrected_tier="NOT_IMPORTANT", auto_create_sender_rule=False)

    # Re-run init_db -> triggers v2 upgrade once
    init_db(db_path)

    upgraded_order = repo.list_emails(search="USB-C Dock")[0]
    assert upgraded_order["importance_tier"] == "CRITICAL"
    assert upgraded_order["category"] == "orders_deliveries"
    assert upgraded_order["is_saved"] is True

    untouched_manual = repo.get_email(manual_id)
    assert untouched_manual is not None
    assert untouched_manual["importance_tier"] == "NOT_IMPORTANT"
