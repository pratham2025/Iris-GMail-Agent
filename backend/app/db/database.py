"""SQLite schema initialization, FTS5 indexing, and default AI-Engineer seed rules."""

from __future__ import annotations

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


def init_db(db_path: Path) -> None:
    """Initialize schema, FTS5 triggers, and seed default AI-engineer filter rules."""
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        _migrate_emails_table(conn)
        now = utc_now_iso()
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
        conn.commit()
    finally:
        conn.close()
