"""SQLite schema initialization, FTS5 indexing, and default AI-Engineer seed rules."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS sync_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    window_start TEXT,
    window_end TEXT,
    total_fetched INTEGER NOT NULL DEFAULT 0,
    new_processed INTEGER NOT NULL DEFAULT 0,
    critical_count INTEGER NOT NULL DEFAULT 0,
    important_count INTEGER NOT NULL DEFAULT 0,
    ai_signal_count INTEGER NOT NULL DEFAULT 0,
    filtered_count INTEGER NOT NULL DEFAULT 0,
    executive_summary TEXT NOT NULL DEFAULT '',
    highlights_json TEXT NOT NULL DEFAULT '[]',
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    gmail_id TEXT NOT NULL UNIQUE,
    thread_id TEXT NOT NULL DEFAULT '',
    sync_run_id INTEGER REFERENCES sync_runs(id) ON DELETE SET NULL,
    sender_name TEXT NOT NULL DEFAULT '',
    sender_email TEXT NOT NULL,
    subject TEXT NOT NULL,
    received_at TEXT NOT NULL,
    snippet TEXT NOT NULL DEFAULT '',
    body_text TEXT NOT NULL DEFAULT '',
    body_html TEXT NOT NULL DEFAULT '',
    attachments_json TEXT NOT NULL DEFAULT '[]',
    gmail_url TEXT NOT NULL DEFAULT '',
    is_direct_to_me INTEGER NOT NULL DEFAULT 1,
    has_unsubscribe INTEGER NOT NULL DEFAULT 0,
    stage1_score INTEGER NOT NULL DEFAULT 0,
    stage1_tags_json TEXT NOT NULL DEFAULT '[]',
    importance_tier TEXT NOT NULL,
    importance_score INTEGER NOT NULL,
    category TEXT NOT NULL,
    tldr TEXT NOT NULL DEFAULT '',
    action_items_json TEXT NOT NULL DEFAULT '[]',
    triage_reason TEXT NOT NULL DEFAULT '',
    is_saved INTEGER NOT NULL DEFAULT 0,
    is_read_in_dashboard INTEGER NOT NULL DEFAULT 0,
    user_override_tier TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_emails_tier ON emails(importance_tier);
CREATE INDEX IF NOT EXISTS idx_emails_saved ON emails(is_saved);
CREATE INDEX IF NOT EXISTS idx_emails_received ON emails(received_at DESC);
CREATE INDEX IF NOT EXISTS idx_emails_sync_run ON emails(sync_run_id);

CREATE VIRTUAL TABLE IF NOT EXISTS emails_fts USING fts5(
    subject,
    sender_name,
    sender_email,
    tldr,
    body_text,
    content='emails',
    content_rowid='id'
);

CREATE TRIGGER IF NOT EXISTS emails_ai AFTER INSERT ON emails BEGIN
    INSERT INTO emails_fts(rowid, subject, sender_name, sender_email, tldr, body_text)
    VALUES (new.id, new.subject, new.sender_name, new.sender_email, new.tldr, new.body_text);
END;

CREATE TRIGGER IF NOT EXISTS emails_ad AFTER DELETE ON emails BEGIN
    INSERT INTO emails_fts(emails_fts, rowid, subject, sender_name, sender_email, tldr, body_text)
    VALUES ('delete', old.id, old.subject, old.sender_name, old.sender_email, old.tldr, old.body_text);
END;

CREATE TRIGGER IF NOT EXISTS emails_au AFTER UPDATE ON emails BEGIN
    INSERT INTO emails_fts(emails_fts, rowid, subject, sender_name, sender_email, tldr, body_text)
    VALUES ('delete', old.id, old.subject, old.sender_name, old.sender_email, old.tldr, old.body_text);
    INSERT INTO emails_fts(rowid, subject, sender_name, sender_email, tldr, body_text)
    VALUES (new.id, new.subject, new.sender_name, new.sender_email, new.tldr, new.body_text);
END;

CREATE TABLE IF NOT EXISTS filter_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_type TEXT NOT NULL,
    pattern TEXT NOT NULL,
    score_delta INTEGER NOT NULL,
    category_hint TEXT,
    description TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    UNIQUE(rule_type, pattern)
);

CREATE TABLE IF NOT EXISTS feedback_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id INTEGER NOT NULL REFERENCES emails(id) ON DELETE CASCADE,
    sender_email TEXT NOT NULL,
    subject TEXT NOT NULL,
    previous_tier TEXT NOT NULL,
    corrected_tier TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

DEFAULT_FILTER_RULES: list[tuple[str, str, int, str | None, str]] = [
    ("keyword_boost", "incident", 25, "eng_ops_alert", "Production or infra incident alert"),
    ("keyword_boost", "rate limit", 25, "eng_ops_alert", "API rate limit warning"),
    ("keyword_boost", "quota", 25, "eng_ops_alert", "Cloud/API quota alert"),
    ("keyword_boost", "billing", 20, "eng_ops_alert", "Cloud or GPU billing notice"),
    ("keyword_boost", "api key", 25, "eng_ops_alert", "API key security or rotation notice"),
    ("keyword_boost", "deployment failed", 25, "eng_ops_alert", "Deployment failure alert"),
    ("keyword_boost", "security alert", 30, "eng_ops_alert", "Security alert"),
    ("keyword_boost", "pull request", 20, "github_pr_ci", "GitHub/GitLab pull request activity"),
    ("keyword_boost", "review requested", 25, "github_pr_ci", "Code review requested"),
    ("keyword_boost", "ci failed", 25, "github_pr_ci", "CI build failure"),
    ("vip_domain", "github.com", 15, "github_pr_ci", "GitHub notifications"),
    ("keyword_boost", "interview", 25, "career_recruiting", "Interview scheduling or update"),
    ("keyword_boost", "offer letter", 30, "career_recruiting", "Job offer communication"),
    ("keyword_boost", "calendar invitation", 20, "direct_human", "Meeting/calendar invite"),
    ("keyword_boost", "arxiv", 12, "ai_research_signal", "arXiv AI/ML paper digest"),
    ("keyword_boost", "huggingface", 12, "ai_research_signal", "Hugging Face model/community update"),
    ("keyword_boost", "tldr ai", 10, "ai_research_signal", "TLDR AI newsletter"),
    ("keyword_boost", "the batch", 10, "ai_research_signal", "DeepLearning.AI The Batch"),
    ("keyword_boost", "import ai", 10, "ai_research_signal", "Import AI newsletter"),
    ("keyword_boost", "latent space", 10, "ai_research_signal", "Latent Space AI engineering digest"),
    ("keyword_boost", "limited time offer", -30, "promo_cold_outreach", "Promotional offer"),
    ("keyword_boost", "webinar invite", -20, "promo_cold_outreach", "Marketing webinar blast"),
    ("keyword_boost", "quick question about your pipeline", -25, "promo_cold_outreach", "Cold sales outreach"),
]

V2_EXTRA_FILTER_RULES: list[tuple[str, str, int, str | None, str]] = [
    # Orders & Deliveries (Amazon, Flipkart, Swiggy, Shopify, couriers)
    ("keyword_boost", "out for delivery", 25, "orders_deliveries", "Package out for delivery today"),
    ("keyword_boost", "delivery otp", 25, "orders_deliveries", "Delivery verification OTP"),
    ("keyword_boost", "arriving today", 22, "orders_deliveries", "Package arriving today"),
    ("keyword_boost", "was delivered", 22, "orders_deliveries", "Order or food delivery confirmation"),
    ("keyword_boost", "has been shipped", 20, "orders_deliveries", "Order shipment confirmation"),
    ("keyword_boost", "order confirmed", 22, "orders_deliveries", "Order placement confirmation"),
    ("keyword_boost", "order #", 22, "orders_deliveries", "Numbered order confirmation/tracking"),
    ("keyword_boost", "dispatched", 20, "orders_deliveries", "Order dispatch notice"),
    ("keyword_boost", "ordered:", 18, "orders_deliveries", "Amazon/e-commerce order summary"),
    ("keyword_boost", "delivered:", 18, "orders_deliveries", "Package delivery confirmation"),
    ("keyword_boost", "your order", 18, "orders_deliveries", "Order status or tracking update"),
    ("keyword_boost", "tracking number", 18, "orders_deliveries", "Courier shipment tracking"),
    ("keyword_boost", "refund processed", 18, "orders_deliveries", "Order refund or return update"),
    # Bills & Renewals
    ("keyword_boost", "payment due", 22, "bills_subscriptions", "Bill or payment due reminder"),
    ("keyword_boost", "payment reminder", 20, "bills_subscriptions", "Loan, card, or pay-later reminder"),
    ("keyword_boost", "new bill from", 22, "bills_subscriptions", "Utility or biller invoice notice"),
    ("keyword_boost", "expiring soon", 22, "bills_subscriptions", "Domain or subscription expiry warning"),
    ("keyword_boost", "trial ends soon", 22, "bills_subscriptions", "Paid plan / trial expiry warning"),
    ("keyword_boost", "instalment due", 20, "bills_subscriptions", "SIP or recurring instalment due"),
    ("keyword_boost", "renewal", 18, "bills_subscriptions", "Subscription or domain renewal notice"),
    ("keyword_boost", "electricity bill", 22, "bills_subscriptions", "Utility bill notice"),
    ("keyword_boost", "broadband bill", 22, "bills_subscriptions", "Internet or broadband bill"),
    # Finance Alerts
    ("keyword_boost", "was declined", 22, "finance_account", "Declined payment alert"),
    # Travel & Bookings
    ("keyword_boost", "boarding pass", 25, "travel_bookings", "Flight boarding pass or check-in"),
    ("keyword_boost", "e-ticket", 22, "travel_bookings", "Flight, train, or bus e-ticket"),
    ("keyword_boost", "pnr", 22, "travel_bookings", "Train or flight PNR booking"),
    ("keyword_boost", "booking confirmed", 20, "travel_bookings", "Travel or hotel reservation"),
    ("keyword_boost", "flight ticket", 22, "travel_bookings", "Flight ticket confirmation"),
    ("keyword_boost", "flight itinerary", 22, "travel_bookings", "Flight itinerary update"),
    # Docs & Compliance
    ("keyword_boost", "income tax", 24, "govt_legal", "Income tax / ITR filing notice"),
    ("keyword_boost", "gst return", 22, "govt_legal", "GST return or tax filing notice"),
    ("keyword_boost", "passport", 24, "govt_legal", "Passport or government ID update"),
    # E-commerce & Marketing promotional guardrails
    ("keyword_boost", "deal of the day", -25, "promo_cold_outreach", "E-commerce daily deal promotion"),
    ("keyword_boost", "flash sale", -25, "promo_cold_outreach", "E-commerce flash sale blast"),
    ("keyword_boost", "cyber week", -25, "promo_cold_outreach", "Promotional Cyber Week campaign"),
    ("keyword_boost", "cyber monday", -25, "promo_cold_outreach", "Promotional Cyber Monday campaign"),
    ("keyword_boost", "shop now", -20, "promo_cold_outreach", "Promotional shopping blast"),
    ("keyword_boost", "last chance", -25, "promo_cold_outreach", "Urgency marketing promo blast"),
]

DEFAULT_FILTER_RULES.extend(V2_EXTRA_FILTER_RULES)

SEED_RULES_VERSION = "3"
RECLASSIFY_NEW_CATEGORIES = frozenset(
    {"orders_deliveries", "bills_subscriptions", "travel_bookings", "govt_legal", "finance_account"}
)


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def get_connection(db_path: Path) -> sqlite3.Connection:
    """Open a configured SQLite connection."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _migrate_emails_table(conn: sqlite3.Connection) -> None:
    """Safely add new columns to existing SQLite databases."""
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(emails)").fetchall()}
    if "body_html" not in cols:
        conn.execute("ALTER TABLE emails ADD COLUMN body_html TEXT NOT NULL DEFAULT ''")
    if "attachments_json" not in cols:
        conn.execute("ALTER TABLE emails ADD COLUMN attachments_json TEXT NOT NULL DEFAULT '[]'")


def _reclassify_existing_transactional_emails(conn: sqlite3.Connection, rules: list[dict]) -> None:
    """Apply updated transactional category rules to existing non-overridden emails."""
    from app.ingestor.base import RawEmail
    from app.pipeline.rules_filter import evaluate_stage1

    noisy_v2_tags = ("keyword_boost:flight", "keyword_boost:gst", "keyword_boost:invoice")
    rows = conn.execute(
        """
        SELECT id, gmail_id, thread_id, sender_name, sender_email, subject, received_at,
               snippet, body_text, gmail_url, is_direct_to_me, has_unsubscribe,
               importance_tier, importance_score, category, stage1_tags_json
        FROM emails
        WHERE user_override_tier IS NULL
        """
    ).fetchall()
    for row in rows:
        raw = RawEmail(
            gmail_id=row["gmail_id"],
            thread_id=row["thread_id"],
            sender_name=row["sender_name"],
            sender_email=row["sender_email"],
            subject=row["subject"],
            received_at=row["received_at"],
            snippet=row["snippet"],
            body_text=row["body_text"],
            gmail_url=row["gmail_url"],
            is_direct_to_me=bool(row["is_direct_to_me"]),
            has_unsubscribe=bool(row["has_unsubscribe"]),
        )
        s1 = evaluate_stage1(raw, rules)
        old_tags = row["stage1_tags_json"] or ""

        # Revert any email previously mis-promoted by removed broad v2 keywords
        if (
            row["importance_tier"] in ("IMPORTANT", "CRITICAL")
            and any(t in old_tags for t in noisy_v2_tags)
            and (s1.score < 60 or s1.category_hint == "promo_cold_outreach")
        ):
            conn.execute(
                """
                UPDATE emails
                SET importance_tier = 'NOT_IMPORTANT',
                    importance_score = ?,
                    category = ?,
                    is_saved = 0,
                    stage1_score = ?,
                    stage1_tags_json = ?
                WHERE id = ?
                """,
                (
                    min(25, s1.score),
                    s1.category_hint or "promo_cold_outreach",
                    s1.score,
                    json.dumps(s1.tags),
                    row["id"],
                ),
            )
            continue

        if (
            not s1.hard_blocked
            and s1.category_hint in RECLASSIFY_NEW_CATEGORIES
            and s1.score >= 60
        ):
            if row["importance_tier"] == "NOT_IMPORTANT":
                new_tier = "CRITICAL" if s1.score >= 85 else "IMPORTANT"
                new_score = max(int(row["importance_score"]), s1.score)
                conn.execute(
                    """
                    UPDATE emails
                    SET importance_tier = ?,
                        importance_score = ?,
                        category = ?,
                        is_saved = 1,
                        stage1_score = ?,
                        stage1_tags_json = ?
                    WHERE id = ?
                    """,
                    (new_tier, new_score, s1.category_hint, s1.score, json.dumps(s1.tags), row["id"]),
                )
            elif (
                row["category"] in ("promo_cold_outreach", "other", "bills_subscriptions")
                and s1.category_hint in ("orders_deliveries", "bills_subscriptions", "travel_bookings", "govt_legal")
                and row["category"] != s1.category_hint
            ):
                conn.execute(
                    """
                    UPDATE emails
                    SET category = ?,
                        stage1_score = ?,
                        stage1_tags_json = ?
                    WHERE id = ?
                    """,
                    (s1.category_hint, s1.score, json.dumps(s1.tags), row["id"]),
                )


def _migrate_seed_rules(conn: sqlite3.Connection, now: str) -> None:
    """Seed initial rules on new DBs and incrementally add v2/v3 category rules once on upgrades."""
    existing_count = conn.execute("SELECT COUNT(*) FROM filter_rules").fetchone()[0]
    if existing_count == 0:
        conn.executemany(
            """
            INSERT OR IGNORE INTO filter_rules
            (rule_type, pattern, score_delta, category_hint, description, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            [(rt, pat, delta, cat, desc, now) for rt, pat, delta, cat, desc in DEFAULT_FILTER_RULES],
        )
        conn.execute(
            """
            INSERT INTO app_settings (key, value, updated_at)
            VALUES ('seed_rules_version', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (SEED_RULES_VERSION, now),
        )
        return

    ver_row = conn.execute(
        "SELECT value FROM app_settings WHERE key = 'seed_rules_version'"
    ).fetchone()
    current_ver = int(ver_row["value"]) if ver_row and str(ver_row["value"]).isdigit() else 1
    if current_ver < int(SEED_RULES_VERSION):
        # Clean up overly generic v2 rules before applying refined v3 set
        conn.execute(
            "DELETE FROM filter_rules WHERE rule_type = 'keyword_boost' AND pattern IN ('flight', 'gst', 'invoice')"
        )
        conn.execute(
            "UPDATE filter_rules SET score_delta = 22 WHERE rule_type = 'keyword_boost' AND pattern IN ('order confirmed', 'order #')"
        )
        conn.executemany(
            """
            INSERT OR IGNORE INTO filter_rules
            (rule_type, pattern, score_delta, category_hint, description, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            [(rt, pat, delta, cat, desc, now) for rt, pat, delta, cat, desc in V2_EXTRA_FILTER_RULES],
        )
        rule_rows = conn.execute("SELECT * FROM filter_rules WHERE is_active = 1").fetchall()
        rules = [dict(r, is_active=bool(r["is_active"])) for r in rule_rows]
        _reclassify_existing_transactional_emails(conn, rules)
        conn.execute(
            """
            INSERT INTO app_settings (key, value, updated_at)
            VALUES ('seed_rules_version', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (SEED_RULES_VERSION, now),
        )


def init_db(db_path: Path) -> None:
    """Initialize schema, FTS5 triggers, and seed default AI-engineer filter rules."""
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        _migrate_emails_table(conn)
        now = utc_now_iso()
        _migrate_seed_rules(conn, now)
        conn.commit()
    finally:
        conn.close()
