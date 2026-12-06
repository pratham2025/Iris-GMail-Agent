"""Data access repository for sync runs, emails, rules, feedback, and runtime settings."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from app.db.database import get_connection, utc_now_iso


def _build_fts_query(raw_query: str) -> str:
    """Quote user tokens safely for SQLite FTS5 prefix matching."""
    tokens = re.findall(r"[A-Za-z0-9_@.\-]+", raw_query.strip())
    if not tokens:
        return ""
    escaped = [f'"{tok.replace(chr(34), "")}"*' for tok in tokens]
    return " AND ".join(escaped)


def _row_to_email(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["is_direct_to_me"] = bool(item.get("is_direct_to_me", 1))
    item["has_unsubscribe"] = bool(item.get("has_unsubscribe", 0))
    item["is_saved"] = bool(item.get("is_saved", 0))
    item["is_read_in_dashboard"] = bool(item.get("is_read_in_dashboard", 0))
    item["stage1_tags"] = json.loads(item.pop("stage1_tags_json", "[]") or "[]")
    item["action_items"] = json.loads(item.pop("action_items_json", "[]") or "[]")
    item["attachments"] = json.loads(item.pop("attachments_json", "[]") or "[]")
    item["body_html"] = item.get("body_html", "") or ""
    return item


def _row_to_sync_run(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["highlights"] = json.loads(item.pop("highlights_json", "[]") or "[]")
    return item


class EmailAgentRepository:
    """Repository wrapping all SQLite persistence operations."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def _conn(self) -> sqlite3.Connection:
        return get_connection(self.db_path)

    # ---- Sync Runs ----

    def create_sync_run(self, window_start: str, window_end: str) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO sync_runs (started_at, status, window_start, window_end)
                VALUES (?, 'running', ?, ?)
                """,
                (utc_now_iso(), window_start, window_end),
            )
            conn.commit()
            return int(cur.lastrowid)

    def complete_sync_run(
        self,
        sync_run_id: int,
        *,
        status: str,
        total_fetched: int = 0,
        new_processed: int = 0,
        critical_count: int = 0,
        important_count: int = 0,
        ai_signal_count: int = 0,
        filtered_count: int = 0,
        executive_summary: str = "",
        highlights: list[str] | None = None,
        error_message: str | None = None,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE sync_runs
                SET finished_at = ?,
                    status = ?,
                    total_fetched = ?,
                    new_processed = ?,
                    critical_count = ?,
                    important_count = ?,
                    ai_signal_count = ?,
                    filtered_count = ?,
                    executive_summary = ?,
                    highlights_json = ?,
                    error_message = ?
                WHERE id = ?
                """,
                (
                    utc_now_iso(),
                    status,
                    total_fetched,
                    new_processed,
                    critical_count,
                    important_count,
                    ai_signal_count,
                    filtered_count,
                    executive_summary,
                    json.dumps(highlights or []),
                    error_message,
                    sync_run_id,
                ),
            )
            conn.commit()

    def get_latest_completed_sync(self) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT * FROM sync_runs
                WHERE status = 'completed'
                ORDER BY id DESC LIMIT 1
                """
            ).fetchone()
            return _row_to_sync_run(row) if row else None

    def list_sync_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM sync_runs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            runs = [_row_to_sync_run(r) for r in rows]
            for run in runs:
                email_rows = conn.execute(
                    """
                    SELECT * FROM emails
                    WHERE sync_run_id = ?
                    ORDER BY importance_score DESC, received_at DESC
                    """,
                    (run["id"],),
                ).fetchall()
                run["emails"] = [_row_to_email(er) for er in email_rows]
            return runs

    # ---- Emails ----

    def email_exists(self, gmail_id: str) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM emails WHERE gmail_id = ?",
                (gmail_id,),
            ).fetchone()
            return row is not None

    def backfill_email_html(
        self,
        gmail_id: str,
        *,
        body_html: str,
        attachments: list[dict[str, Any]] | None = None,
    ) -> None:
        """Backfill rich HTML body/attachments on existing rows that lacked them."""
        if not body_html and not attachments:
            return
        with self._conn() as conn:
            row = conn.execute(
                "SELECT body_html, attachments_json FROM emails WHERE gmail_id = ?",
                (gmail_id,),
            ).fetchone()
            if not row:
                return
            existing_atts = json.loads(row["attachments_json"] or "[]")
            has_local_atts = any(isinstance(a, dict) and a.get("local_path") for a in existing_atts)
            should_update_atts = bool(attachments) and (not existing_atts or not has_local_atts)

            new_html = row["body_html"] or body_html
            new_atts = json.dumps(attachments) if should_update_atts else row["attachments_json"]
            conn.execute(
                """
                UPDATE emails
                SET body_html = ?,
                    attachments_json = ?
                WHERE gmail_id = ?
                """,
                (new_html, new_atts, gmail_id),
            )
            conn.commit()

    def save_triaged_email(self, data: dict[str, Any]) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO emails (
                    gmail_id, thread_id, sync_run_id, sender_name, sender_email,
                    subject, received_at, snippet, body_text, body_html, attachments_json, gmail_url,
                    is_direct_to_me, has_unsubscribe, stage1_score, stage1_tags_json,
                    importance_tier, importance_score, category, tldr,
                    action_items_json, triage_reason, is_saved, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["gmail_id"],
                    data.get("thread_id", ""),
                    data.get("sync_run_id"),
                    data.get("sender_name", ""),
                    data["sender_email"],
                    data["subject"],
                    data["received_at"],
                    data.get("snippet", ""),
                    data.get("body_text", ""),
                    data.get("body_html", ""),
                    json.dumps(data.get("attachments", [])),
                    data.get("gmail_url", ""),
                    1 if data.get("is_direct_to_me", True) else 0,
                    1 if data.get("has_unsubscribe", False) else 0,
                    data.get("stage1_score", 0),
                    json.dumps(data.get("stage1_tags", [])),
                    data["importance_tier"],
                    data["importance_score"],
                    data["category"],
                    data.get("tldr", ""),
                    json.dumps(data.get("action_items", [])),
                    data.get("triage_reason", ""),
                    1 if data.get("is_saved", False) else 0,
                    utc_now_iso(),
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def list_emails(
        self,
        *,
        tier: str | None = None,
        category: str | None = None,
        saved_only: bool = False,
        search: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []

        if tier:
            tiers = [t.strip() for t in tier.split(",") if t.strip()]
            placeholders = ",".join("?" for _ in tiers)
            clauses.append(f"e.importance_tier IN ({placeholders})")
            params.extend(tiers)

        if category:
            clauses.append("e.category = ?")
            params.append(category)

        if saved_only:
            clauses.append("(e.is_saved = 1 OR e.importance_tier IN ('CRITICAL', 'IMPORTANT'))")

        with self._conn() as conn:
            if search and search.strip():
                fts_query = _build_fts_query(search)
                if fts_query:
                    where_extra = f"AND {' AND '.join(clauses)}" if clauses else ""
                    sql = f"""
                        SELECT e.* FROM emails e
                        JOIN emails_fts fts ON fts.rowid = e.id
                        WHERE emails_fts MATCH ?
                        {where_extra}
                        ORDER BY e.received_at DESC, e.importance_score DESC
                        LIMIT ?
                    """
                    try:
                        rows = conn.execute(sql, [fts_query, *params, limit]).fetchall()
                        return [_row_to_email(r) for r in rows]
                    except sqlite3.OperationalError:
                        # Fallback to LIKE if FTS query fails on unusual punctuation
                        pass

                like_pat = f"%{search.strip()}%"
                clauses.append(
                    "(e.subject LIKE ? OR e.sender_email LIKE ? OR e.tldr LIKE ? OR e.body_text LIKE ?)"
                )
                params.extend([like_pat, like_pat, like_pat, like_pat])

            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            rows = conn.execute(
                f"""
                SELECT e.* FROM emails e
                {where_sql}
                ORDER BY e.received_at DESC, e.importance_score DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
            return [_row_to_email(r) for r in rows]

    def get_email(self, email_id: int) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM emails WHERE id = ?", (email_id,)).fetchone()
            return _row_to_email(row) if row else None

    def toggle_saved(self, email_id: int, is_saved: bool) -> dict[str, Any] | None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE emails SET is_saved = ? WHERE id = ?",
                (1 if is_saved else 0, email_id),
            )
            conn.commit()
        return self.get_email(email_id)

    def apply_feedback(
        self,
        email_id: int,
        *,
        corrected_tier: str,
        note: str = "",
        auto_create_sender_rule: bool = True,
    ) -> dict[str, Any] | None:
        email = self.get_email(email_id)
        if not email:
            return None

        previous_tier = email["importance_tier"]
        should_save = corrected_tier in {"CRITICAL", "IMPORTANT"} or email["is_saved"]
        score_map = {"CRITICAL": 92, "IMPORTANT": 75, "AI_SIGNAL": 55, "NOT_IMPORTANT": 15}
        new_score = score_map.get(corrected_tier, email["importance_score"])

        with self._conn() as conn:
            conn.execute(
                """
                UPDATE emails
                SET importance_tier = ?,
                    importance_score = ?,
                    user_override_tier = ?,
                    is_saved = ?
                WHERE id = ?
                """,
                (corrected_tier, new_score, corrected_tier, 1 if should_save else 0, email_id),
            )
            conn.execute(
                """
                INSERT INTO feedback_events
                (email_id, sender_email, subject, previous_tier, corrected_tier, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    email_id,
                    email["sender_email"],
                    email["subject"],
                    previous_tier,
                    corrected_tier,
                    note,
                    utc_now_iso(),
                ),
            )
            if auto_create_sender_rule and email["sender_email"]:
                sender = email["sender_email"].lower().strip()
                if corrected_tier in {"CRITICAL", "IMPORTANT"}:
                    conn.execute(
                        """
                        INSERT INTO filter_rules
                        (rule_type, pattern, score_delta, category_hint, description, is_active, created_at)
                        VALUES ('vip_sender', ?, 35, NULL, 'Learned from dashboard feedback', 1, ?)
                        ON CONFLICT(rule_type, pattern) DO UPDATE SET score_delta = 35, is_active = 1
                        """,
                        (sender, utc_now_iso()),
                    )
                elif corrected_tier == "NOT_IMPORTANT":
                    conn.execute(
                        """
                        INSERT INTO filter_rules
                        (rule_type, pattern, score_delta, category_hint, description, is_active, created_at)
                        VALUES ('block_sender', ?, -40, 'promo_cold_outreach', 'Learned from dashboard feedback', 1, ?)
                        ON CONFLICT(rule_type, pattern) DO UPDATE SET score_delta = -40, is_active = 1
                        """,
                        (sender, utc_now_iso()),
                    )
            conn.commit()
        return self.get_email(email_id)

    def get_recent_feedback_examples(self, limit: int = 8) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT id, sender_email, subject, previous_tier, corrected_tier, note, created_at
                FROM feedback_events
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def clear_feedback_events(self) -> int:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM feedback_events")
            conn.commit()
            return int(cur.rowcount)

    # ---- Filter Rules ----

    def list_filter_rules(self, active_only: bool = False) -> list[dict[str, Any]]:
        with self._conn() as conn:
            sql = "SELECT * FROM filter_rules"
            if active_only:
                sql += " WHERE is_active = 1"
            sql += " ORDER BY id DESC"
            rows = conn.execute(sql).fetchall()
            result = []
            for r in rows:
                item = dict(r)
                item["is_active"] = bool(item["is_active"])
                result.append(item)
            return result

    def create_filter_rule(
        self,
        *,
        rule_type: str,
        pattern: str,
        score_delta: int,
        category_hint: str | None = None,
        description: str = "",
    ) -> dict[str, Any]:
        clean_pattern = pattern.strip().lower()
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO filter_rules
                (rule_type, pattern, score_delta, category_hint, description, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?)
                ON CONFLICT(rule_type, pattern) DO UPDATE SET
                    score_delta = excluded.score_delta,
                    category_hint = excluded.category_hint,
                    description = excluded.description,
                    is_active = 1
                """,
                (rule_type, clean_pattern, score_delta, category_hint, description, utc_now_iso()),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM filter_rules WHERE rule_type = ? AND pattern = ?",
                (rule_type, clean_pattern),
            ).fetchone()
            item = dict(row)
            item["is_active"] = bool(item["is_active"])
            return item

    def delete_filter_rule(self, rule_id: int) -> bool:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM filter_rules WHERE id = ?", (rule_id,))
            conn.commit()
            return cur.rowcount > 0

    # ---- Runtime Settings & Stats ----

    def get_runtime_settings(self) -> dict[str, str]:
        with self._conn() as conn:
            rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
            return {r["key"]: r["value"] for r in rows}

    def set_runtime_setting(self, key: str, value: str) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, value, utc_now_iso()),
            )
            conn.commit()

    def get_dashboard_stats(self) -> dict[str, int]:
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_emails,
                    SUM(CASE WHEN importance_tier = 'CRITICAL' THEN 1 ELSE 0 END) AS critical_count,
                    SUM(CASE WHEN importance_tier = 'IMPORTANT' THEN 1 ELSE 0 END) AS important_count,
                    SUM(CASE WHEN importance_tier = 'AI_SIGNAL' THEN 1 ELSE 0 END) AS ai_signal_count,
                    SUM(CASE WHEN importance_tier = 'NOT_IMPORTANT' THEN 1 ELSE 0 END) AS filtered_count,
                    SUM(CASE WHEN is_saved = 1 OR importance_tier IN ('CRITICAL', 'IMPORTANT') THEN 1 ELSE 0 END) AS saved_count
                FROM emails
                """
            ).fetchone()
            return {k: int(row[k] or 0) for k in row.keys()}
