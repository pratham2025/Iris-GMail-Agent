"""End-to-end 6-hour email sync orchestrator."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import Settings
from app.db.repository import EmailAgentRepository
from app.ingestor.base import BaseEmailIngestor, NeedsLoginError, RawEmail
from app.ingestor.gmail_playwright import PlaywrightGmailIngestor
from app.ingestor.mock_ingestor import MockEmailIngestor
from app.notifications.toast import ToastNotifier
from app.pipeline.ollama_client import DigestSummary, OllamaPipelineClient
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
        self.progress: dict[str, Any] = {
            "running": False,
            "phase": "idle",
            "fetched": 0,
            "processed": 0,
            "total": 0,
        }

    def _effective_config(self) -> dict[str, Any]:
        runtime = self.repo.get_runtime_settings()
        return {
            "ollama_model": runtime.get("ollama_model", self.settings.ollama_model),
            "sync_interval_hours": float(
                runtime.get("sync_interval_hours", str(self.settings.sync_interval_hours))
            ),
            "enable_toast_notifications": (
                runtime.get(
                    "enable_toast_notifications",
                    "true" if self.settings.enable_toast_notifications else "false",
                ).lower()
                == "true"
            ),
        }

    def _get_ingestor(self) -> BaseEmailIngestor:
        if self._custom_ingestor is not None:
            return self._custom_ingestor
        if self.settings.ingestor_mode == "mock":
            return MockEmailIngestor()
        return PlaywrightGmailIngestor(
            profile_dir=self.settings.browser_profile_dir,
            headless=self.settings.headless_scrape,
            browser_channel=self.settings.browser_channel,
            attachments_dir=self.settings.attachments_dir,
        )

    def _get_ollama_client(self, model_name: str) -> OllamaPipelineClient:
        if self._custom_ollama is not None:
            return self._custom_ollama
        return OllamaPipelineClient(
            base_url=self.settings.ollama_base_url,
            model=model_name,
            num_ctx=self.settings.ollama_num_ctx,
            temperature=self.settings.ollama_temperature,
        )

    def _get_notifier(self, enabled: bool) -> ToastNotifier:
        if self._custom_notifier is not None:
            return self._custom_notifier
        return ToastNotifier(
            enabled=enabled,
            dashboard_url=f"http://{self.settings.host}:{self.settings.port}",
        )

    def _compute_window_hours(self) -> int:
        latest = self.repo.get_latest_completed_sync()
        if not latest or not latest.get("finished_at"):
            return self.settings.gmail_search_window_hours
        try:
            finished = datetime.fromisoformat(latest["finished_at"])
            elapsed_hours = (datetime.now(timezone.utc) - finished).total_seconds() / 3600.0
            # Add 1h overlap for safety, capped at 72h after long laptop sleep
            return max(self.settings.gmail_search_window_hours, min(72, int(elapsed_hours) + 1))
        except Exception:
            return self.settings.gmail_search_window_hours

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

        target_max = max_emails or self.settings.max_emails_per_sync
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
                window_hours = self._compute_window_hours()
                now = datetime.now(timezone.utc)
                window_start = (now - timedelta(hours=window_hours)).isoformat()
                window_end = now.isoformat()
                sync_run_id = self.repo.create_sync_run(window_start, window_end)

                notifier = self._get_notifier(eff["enable_toast_notifications"])
                ingestor = self._get_ingestor()
                ollama_client = self._get_ollama_client(eff["ollama_model"])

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

                    should_save = bool(triage.get("should_save")) or triage["importance_tier"] in (
                        "CRITICAL",
                        "IMPORTANT",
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

                if triaged_records:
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
