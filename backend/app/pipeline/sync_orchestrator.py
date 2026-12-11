"""End-to-end 6-hour email sync orchestrator."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from app.config import Settings
from app.db.repository import EmailAgentRepository
from app.ingestor.base import BaseEmailIngestor, NeedsLoginError, RawEmail
from app.ingestor.gmail_playwright import PlaywrightGmailIngestor
from app.ingestor.mock_ingestor import MockEmailIngestor
from app.notifications.toast import ToastNotifier
from app.pipeline.ollama_client import (
    DigestSummary,
    OllamaPipelineClient,
    build_deterministic_companion_briefing,
)
from app.pipeline.rules_filter import evaluate_stage1, fallback_triage_from_stage1

logger = logging.getLogger(__name__)


def build_deterministic_digest(triaged_emails: list[dict[str, Any]], window_hours: int) -> DigestSummary:
    """Fallback digest summary when Ollama is unreachable."""
    if not triaged_emails:
        return DigestSummary(
            executive_summary=f"No new emails received in the last {window_hours} hours.",
            highlights=[],
        )
    crit = [e for e in triaged_emails if e["importance_tier"] == "CRITICAL"]
    imp = [e for e in triaged_emails if e["importance_tier"] == "IMPORTANT"]
    sig = [e for e in triaged_emails if e["importance_tier"] == "AI_SIGNAL"]
    noise = [e for e in triaged_emails if e["importance_tier"] == "NOT_IMPORTANT"]

    highlights = [f"[{e['importance_tier']}] {e['subject']} ({e['sender_email']})" for e in (crit + imp)[:5]]
    summary = (
        f"Processed {len(triaged_emails)} new emails ({len(crit)} Critical, {len(imp)} Important, "
        f"{len(sig)} AI Signal, {len(noise)} Filtered)."
    )
    return DigestSummary(executive_summary=summary, highlights=highlights)


def current_time_bucket() -> str:
    """Return local morning/afternoon/evening/night bucket for companion greetings."""
    hour = datetime.now().astimezone().hour
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 22:
        return "evening"
    return "night"


async def build_and_cache_companion_briefing(
    *,
    repo: EmailAgentRepository,
    ollama_client: OllamaPipelineClient,
    user_name: str = "Bosco",
    latest_sync_run_id: int | None = None,
) -> dict[str, Any]:
    """Ask Qwen to compose a warm spoken greeting + 2-mail catch-up (with fallback) and cache it."""
    recent = repo.list_emails(limit=25)
    meaningful = [e for e in recent if e.get("importance_tier") != "NOT_IMPORTANT"]
    latest_two = (meaningful or recent)[:2]
    raw_stats = repo.get_dashboard_stats()
    counts = {
        "primary": raw_stats.get("critical_count", 0) + raw_stats.get("important_count", 0),
        "ai_signal": raw_stats.get("ai_signal_count", 0),
        "filtered": raw_stats.get("filtered_count", 0),
    }
    bucket = current_time_bucket()
    used_qwen = False
    try:
        res = await ollama_client.generate_companion_briefing(
            user_name=user_name,
            time_of_day=bucket,
            latest_emails=latest_two,
            counts=counts,
        )
        used_qwen = True
    except Exception as exc:
        logger.debug("Companion briefing Qwen fallback triggered: %s", exc)
        res = build_deterministic_companion_briefing(
            user_name=user_name,
            time_of_day=bucket,
            latest_emails=latest_two,
            counts=counts,
        )

    payload = {
        "spoken_greeting": res.spoken_greeting,
        "spoken_summary": res.spoken_summary,
        "time_of_day": bucket,
        "user_name": user_name,
        "sync_run_id": latest_sync_run_id,
        "used_qwen": used_qwen,
    }
    repo.set_runtime_setting("companion_briefing_json", json.dumps(payload))
    return payload


def get_effective_settings(settings: Settings, repo: EmailAgentRepository) -> dict[str, Any]:
    """Merge static config defaults with persisted runtime overrides from SQLite."""
    runtime = repo.get_runtime_settings()

    def _as_bool(key: str, default: bool) -> bool:
        val = runtime.get(key)
        if val is None:
            return default
        return val.lower() == "true"

    def _as_int(key: str, default: int) -> int:
        val = runtime.get(key)
        try:
            return int(val) if val is not None else default
        except ValueError:
            return default

    def _as_float(key: str, default: float) -> float:
        val = runtime.get(key)
        try:
            return float(val) if val is not None else default
        except ValueError:
            return default

    return {
        "ollama_model": runtime.get("ollama_model", settings.ollama_model),
        "ollama_num_ctx": _as_int("ollama_num_ctx", settings.ollama_num_ctx),
        "ollama_temperature": _as_float("ollama_temperature", settings.ollama_temperature),
        "sync_interval_hours": _as_float("sync_interval_hours", settings.sync_interval_hours),
        "gmail_search_window_hours": _as_int(
            "gmail_search_window_hours", settings.gmail_search_window_hours
        ),
        "max_emails_per_sync": _as_int("max_emails_per_sync", settings.max_emails_per_sync),
        "headless_scrape": _as_bool("headless_scrape", settings.headless_scrape),
        "browser_channel": runtime.get("browser_channel", settings.browser_channel or "chrome"),
        "enable_toast_notifications": _as_bool(
            "enable_toast_notifications", settings.enable_toast_notifications
        ),
        "toast_only_on_critical": _as_bool("toast_only_on_critical", False),
        "auto_save_ai_signal": _as_bool("auto_save_ai_signal", False),
        "critical_threshold": _as_int("critical_threshold", 85),
        "important_threshold": _as_int("important_threshold", 60),
    }


class SyncOrchestrator:
    """Coordinates fetching, deduplicating, triaging, summarizing, persisting, and alerting."""

    def __init__(
        self,
        *,
        settings: Settings,
        repo: EmailAgentRepository,
        ingestor: BaseEmailIngestor | None = None,
        ollama_client: OllamaPipelineClient | None = None,
        notifier: ToastNotifier | None = None,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self._custom_ingestor = ingestor
        self._custom_ollama = ollama_client
        self._custom_notifier = notifier
        self._lock = asyncio.Lock()
        self._on_sync_completed: list[Callable[[], None]] = []
        self.progress: dict[str, Any] = {
            "running": False,
            "phase": "idle",
            "fetched": 0,
            "processed": 0,
            "total": 0,
        }

    def add_on_sync_completed(self, callback: Callable[[], None]) -> None:
        """Register a callback invoked after any completed sync run."""
        if callback not in self._on_sync_completed:
            self._on_sync_completed.append(callback)

    def _effective_config(self) -> dict[str, Any]:
        return get_effective_settings(self.settings, self.repo)

    def _get_ingestor(self, eff: dict[str, Any]) -> BaseEmailIngestor:
        if self._custom_ingestor is not None:
            return self._custom_ingestor
        if self.settings.ingestor_mode == "mock":
            return MockEmailIngestor()
        channel = eff["browser_channel"]
        return PlaywrightGmailIngestor(
            profile_dir=self.settings.browser_profile_dir,
            headless=eff["headless_scrape"],
            browser_channel=None if channel == "chromium" else channel,
            attachments_dir=self.settings.attachments_dir,
        )

    def _get_ollama_client(self, eff: dict[str, Any]) -> OllamaPipelineClient:
        if self._custom_ollama is not None:
            return self._custom_ollama
        return OllamaPipelineClient(
            base_url=self.settings.ollama_base_url,
            model=eff["ollama_model"],
            num_ctx=eff["ollama_num_ctx"],
            temperature=eff["ollama_temperature"],
        )

    def _get_notifier(self, enabled: bool) -> ToastNotifier:
        if self._custom_notifier is not None:
            return self._custom_notifier
        return ToastNotifier(
            enabled=enabled,
            dashboard_url=f"http://{self.settings.host}:{self.settings.port}",
            icon_path=self.settings.data_dir / "iris.ico",
        )

    def _compute_window_hours(self, base_window_hours: int) -> int:
        latest = self.repo.get_latest_completed_sync()
        if not latest or not latest.get("finished_at"):
            return base_window_hours
        try:
            finished = datetime.fromisoformat(latest["finished_at"])
            elapsed_hours = (datetime.now(timezone.utc) - finished).total_seconds() / 3600.0
            # Add 1h overlap for safety, capped at 72h after long laptop sleep
            return max(base_window_hours, min(72, int(elapsed_hours) + 1))
        except Exception:
            return base_window_hours

    async def run_sync(
        self,
        *,
        max_emails: int | None = None,
        search_query: str | None = None,
        ignore_time_cutoff: bool = False,
    ) -> dict[str, Any]:
        """Run a full sync cycle. Guarded by an asyncio lock against concurrent runs."""
        if self._lock.locked():
            return {"status": "already_running", "message": "A sync is already in progress."}

        eff = self._effective_config()
        target_max = max_emails or eff["max_emails_per_sync"]
        async with self._lock:
            self.progress = {
                "running": True,
                "phase": "fetching",
                "fetched": 0,
                "processed": 0,
                "total": target_max,
            }
            try:
                eff = self._effective_config()
                window_hours = self._compute_window_hours(eff["gmail_search_window_hours"])
                now = datetime.now(timezone.utc)
                window_start = (now - timedelta(hours=window_hours)).isoformat()
                window_end = now.isoformat()
                sync_run_id = self.repo.create_sync_run(window_start, window_end)

                notifier = self._get_notifier(eff["enable_toast_notifications"])
                ingestor = self._get_ingestor(eff)
                ollama_client = self._get_ollama_client(eff)

                def _on_fetch_progress(fetched: int, total: int) -> None:
                    self.progress["fetched"] = fetched
                    self.progress["total"] = total

                try:
                    fetch_kwargs: dict[str, Any] = {
                        "window_hours": window_hours,
                        "max_emails": target_max,
                    }
                    if search_query is not None or ignore_time_cutoff:
                        fetch_kwargs["search_query"] = search_query
                        fetch_kwargs["ignore_time_cutoff"] = ignore_time_cutoff
                    if isinstance(ingestor, PlaywrightGmailIngestor):
                        fetch_kwargs["on_fetch_progress"] = _on_fetch_progress

                    raw_emails: list[RawEmail] = await ingestor.fetch_recent_emails(**fetch_kwargs)
                except NeedsLoginError as exc:
                    self.repo.complete_sync_run(
                        sync_run_id,
                        status="needs_login",
                        error_message=str(exc),
                        executive_summary="Gmail browser session requires sign-in.",
                    )
                    notifier.notify_needs_login()
                    return {"sync_run_id": sync_run_id, "status": "needs_login", "error": str(exc)}
                except Exception as exc:
                    logger.exception("Ingestion failed during sync run %s", sync_run_id)
                    self.repo.complete_sync_run(
                        sync_run_id,
                        status="error",
                        error_message=str(exc),
                        executive_summary=f"Sync failed during email fetch: {exc}",
                    )
                    return {"sync_run_id": sync_run_id, "status": "error", "error": str(exc)}

                self.progress["phase"] = "triaging"
                self.progress["fetched"] = len(raw_emails)
                self.progress["total"] = len(raw_emails)

                rules = self.repo.list_filter_rules(active_only=True)
                feedback_examples = self.repo.get_recent_feedback_examples(limit=8)

                triaged_records: list[dict[str, Any]] = []
                for idx, raw in enumerate(raw_emails):
                    self.progress["processed"] = idx + 1
                    if self.repo.email_exists(raw.gmail_id):
                        self.repo.backfill_email_html(
                            raw.gmail_id,
                            body_html=raw.body_html,
                            attachments=raw.attachments,
                        )
                        continue

                    stage1 = evaluate_stage1(raw, rules)
                    if stage1.hard_blocked:
                        triage = fallback_triage_from_stage1(raw, stage1)
                    else:
                        try:
                            llm_res = await ollama_client.triage_email(
                                raw,
                                stage1,
                                feedback_examples=feedback_examples,
                            )
                            triage = llm_res.model_dump()
                        except Exception as llm_exc:
                            logger.warning(
                                "Ollama triage failed for '%s'; using Stage 1 fallback: %s",
                                raw.subject,
                                llm_exc,
                            )
                            triage = fallback_triage_from_stage1(raw, stage1)

                    score_val = int(triage["importance_score"])
                    if not stage1.hard_blocked:
                        if score_val >= eff["critical_threshold"]:
                            triage["importance_tier"] = "CRITICAL"
                        elif (
                            score_val >= eff["important_threshold"]
                            and triage["importance_tier"] == "NOT_IMPORTANT"
                        ):
                            triage["importance_tier"] = "IMPORTANT"

                    should_save = (
                        bool(triage.get("should_save"))
                        or triage["importance_tier"] in ("CRITICAL", "IMPORTANT")
                        or (eff["auto_save_ai_signal"] and triage["importance_tier"] == "AI_SIGNAL")
                    )
                    record_payload = {
                        "gmail_id": raw.gmail_id,
                        "thread_id": raw.thread_id,
                        "sync_run_id": sync_run_id,
                        "sender_name": raw.sender_name,
                        "sender_email": raw.sender_email,
                        "subject": raw.subject,
                        "received_at": raw.received_at,
                        "snippet": raw.snippet,
                        "body_text": raw.body_text,
                        "body_html": raw.body_html,
                        "attachments": raw.attachments,
                        "gmail_url": raw.gmail_url,
                        "is_direct_to_me": raw.is_direct_to_me,
                        "has_unsubscribe": raw.has_unsubscribe,
                        "stage1_score": stage1.score,
                        "stage1_tags": stage1.tags,
                        "importance_tier": triage["importance_tier"],
                        "importance_score": int(triage["importance_score"]),
                        "category": triage["category"],
                        "tldr": triage["tldr"],
                        "action_items": triage.get("action_items", []),
                        "triage_reason": triage["reason"],
                        "is_saved": should_save,
                    }
                    email_id = self.repo.save_triaged_email(record_payload)
                    record_payload["id"] = email_id
                    triaged_records.append(record_payload)

                self.progress["phase"] = "digest"
                try:
                    digest = await ollama_client.build_digest_summary(
                        triaged_records,
                        window_hours=window_hours,
                    )
                except Exception as digest_exc:
                    logger.warning("Digest synthesis fallback triggered: %s", digest_exc)
                    digest = build_deterministic_digest(triaged_records, window_hours)

                critical_items = [r for r in triaged_records if r["importance_tier"] == "CRITICAL"]
                important_count = sum(1 for r in triaged_records if r["importance_tier"] == "IMPORTANT")
                ai_signal_count = sum(1 for r in triaged_records if r["importance_tier"] == "AI_SIGNAL")
                filtered_count = sum(1 for r in triaged_records if r["importance_tier"] == "NOT_IMPORTANT")

                self.repo.complete_sync_run(
                    sync_run_id,
                    status="completed",
                    total_fetched=len(raw_emails),
                    new_processed=len(triaged_records),
                    critical_count=len(critical_items),
                    important_count=important_count,
                    ai_signal_count=ai_signal_count,
                    filtered_count=filtered_count,
                    executive_summary=digest.executive_summary,
                    highlights=digest.highlights,
                )

                for cb in self._on_sync_completed:
                    try:
                        cb()
                    except Exception:
                        logger.exception("Post-sync completion hook failed")

                try:
                    await build_and_cache_companion_briefing(
                        repo=self.repo,
                        ollama_client=ollama_client,
                        latest_sync_run_id=sync_run_id,
                    )
                except Exception:
                    logger.debug("Non-fatal error updating companion briefing cache", exc_info=True)

                if triaged_records and (
                    not eff["toast_only_on_critical"] or len(critical_items) > 0
                ):
                    notifier.notify_digest_ready(
                        critical_count=len(critical_items),
                        important_count=important_count,
                        ai_signal_count=ai_signal_count,
                        filtered_count=filtered_count,
                        top_critical_subject=critical_items[0]["subject"] if critical_items else None,
                    )

                return {
                    "sync_run_id": sync_run_id,
                    "status": "completed",
                    "total_fetched": len(raw_emails),
                    "new_processed": len(triaged_records),
                    "critical_count": len(critical_items),
                    "important_count": important_count,
                    "ai_signal_count": ai_signal_count,
                    "filtered_count": filtered_count,
                    "executive_summary": digest.executive_summary,
                }
            finally:
                self.progress = {
                    "running": False,
                    "phase": "idle",
                    "fetched": 0,
                    "processed": 0,
                    "total": 0,
                }
