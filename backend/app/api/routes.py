"""FastAPI REST API routes."""

from __future__ import annotations

import asyncio
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.ingestor.gmail_playwright import PlaywrightGmailIngestor
from app.notifications.toast import ToastNotifier
from app.pipeline.ollama_client import OllamaPipelineClient
from app.pipeline.sync_orchestrator import get_effective_settings

router = APIRouter(prefix="/api", tags=["email-agent"])


class SaveToggleRequest(BaseModel):
    is_saved: bool


class FeedbackRequest(BaseModel):
    corrected_tier: Literal["CRITICAL", "IMPORTANT", "AI_SIGNAL", "NOT_IMPORTANT"]
    note: str = ""
    auto_create_sender_rule: bool = True


class CreateRuleRequest(BaseModel):
    rule_type: Literal["vip_sender", "block_sender", "vip_domain", "block_domain", "keyword_boost"]
    pattern: str = Field(..., min_length=1, max_length=200)
    score_delta: int = Field(..., ge=-100, le=100)
    category_hint: str | None = None
    description: str = ""


class UpdateSettingsRequest(BaseModel):
    ollama_model: str | None = Field(default=None, min_length=1)
    ollama_num_ctx: int | None = Field(default=None, ge=1024, le=32768)
    ollama_temperature: float | None = Field(default=None, ge=0.0, le=1.0)
    sync_interval_hours: float | None = Field(default=None, ge=0.25, le=168.0)
    gmail_search_window_hours: int | None = Field(default=None, ge=1, le=168)
    max_emails_per_sync: int | None = Field(default=None, ge=5, le=200)
    headless_scrape: bool | None = None
    browser_channel: Literal["chrome", "msedge", "chromium"] | None = None
    enable_toast_notifications: bool | None = None
    toast_only_on_critical: bool | None = None
    auto_save_ai_signal: bool | None = None
    critical_threshold: int | None = Field(default=None, ge=50, le=99)
    important_threshold: int | None = Field(default=None, ge=30, le=95)


@router.get("/health")
async def get_health(request: Request) -> dict:
    """Return Ollama status, scheduler next run, effective settings, stats, and latest sync."""
    state = request.app.state
    settings = state.settings
    repo = state.repo
    eff = get_effective_settings(settings, repo)

    ollama_client = OllamaPipelineClient(
        base_url=settings.ollama_base_url,
        model=eff["ollama_model"],
        num_ctx=eff["ollama_num_ctx"],
        temperature=eff["ollama_temperature"],
    )
    ollama_status = await ollama_client.check_health()
    runs = repo.list_sync_runs(limit=1)
    latest_sync = runs[0] if runs else None

    return {
        "status": "ok",
        "ollama": ollama_status,
        "sync_interval_hours": eff["sync_interval_hours"],
        "enable_toast_notifications": eff["enable_toast_notifications"],
        "settings": eff,
        "ingestor_mode": settings.ingestor_mode,
        "next_run_at": state.scheduler.get_next_run_iso() if state.scheduler else None,
        "sync_progress": state.orchestrator.progress,
        "stats": repo.get_dashboard_stats(),
        "latest_sync": latest_sync,
    }


@router.post("/sync/trigger")
async def trigger_sync(request: Request) -> dict:
    """Trigger an immediate email sync + Ollama triage + digest cycle."""
    return await request.app.state.orchestrator.run_sync()


@router.post("/notifications/test")
async def send_test_notification(request: Request) -> dict:
    """Send a test Windows Desktop Toast notification."""
    settings = request.app.state.settings
    notifier = ToastNotifier(
        enabled=True,
        dashboard_url=f"http://{settings.host}:{settings.port}",
        icon_path=settings.data_dir / "iris.ico",
    )
    sent = notifier.send(
        "Iris Notification Check",
        "Desktop alerts and notification sound are working.",
        wait=True,
    )
    return {"sent": sent}


@router.post("/gmail/login")
async def open_gmail_login(request: Request) -> dict:
    """Open a visible Playwright browser window for one-time Gmail authentication."""
    settings = request.app.state.settings
    ingestor = PlaywrightGmailIngestor(
        profile_dir=settings.browser_profile_dir,
        headless=False,
        browser_channel=settings.browser_channel,
    )
    asyncio.create_task(ingestor.open_login_window())
    return {
        "status": "opened",
        "message": (
            "Opened a Chrome window for Gmail login. Sign in until your inbox loads, "
            "then close that Chrome window before clicking 'Sync Now'."
        ),
    }


@router.get("/digests")
async def list_digests(request: Request, limit: int = 20) -> dict:
    """List 6-hour sync runs and their grouped emails."""
    return {"digests": request.app.state.repo.list_sync_runs(limit=limit)}


@router.get("/emails")
async def list_emails(
    request: Request,
    tier: str | None = None,
    category: str | None = None,
    saved_only: bool = False,
    search: str | None = None,
    limit: int = 100,
) -> dict:
    """List triaged emails with optional tier, category, saved, and FTS5 search filters."""
    emails = request.app.state.repo.list_emails(
        tier=tier,
        category=category,
        saved_only=saved_only,
        search=search,
        limit=limit,
    )
    return {"emails": emails}


@router.get("/emails/{email_id}/attachments/{att_index}")
async def get_email_attachment(
    email_id: int,
    att_index: int,
    request: Request,
    download: bool = False,
) -> FileResponse:
    """Serve a locally saved email attachment with strict path-traversal protection."""
    email = request.app.state.repo.get_email(email_id)
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")
    attachments = email.get("attachments") or []
    if att_index < 0 or att_index >= len(attachments):
        raise HTTPException(status_code=404, detail="Attachment not found")

    att = attachments[att_index]
    local_rel = att.get("local_path") or ""
    if not local_rel:
        raise HTTPException(status_code=404, detail="Attachment file not cached locally")

    base_dir = request.app.state.settings.attachments_dir.resolve()
    target = (base_dir / local_rel).resolve()
    if not target.is_relative_to(base_dir) or not target.is_file():
        raise HTTPException(status_code=404, detail="Attachment file missing on disk")

    disposition = "attachment" if download else "inline"
    return FileResponse(
        path=target,
        media_type=att.get("mime_type") or "application/octet-stream",
        filename=att.get("name") or target.name,
        content_disposition_type=disposition,
    )


@router.post("/emails/{email_id}/save")
async def toggle_save_email(email_id: int, body: SaveToggleRequest, request: Request) -> dict:
    """Pin or unpin an email in the Saved Vault."""
    updated = request.app.state.repo.toggle_saved(email_id, body.is_saved)
    if not updated:
        raise HTTPException(status_code=404, detail="Email not found")
    return {"email": updated}


@router.post("/emails/{email_id}/feedback")
async def submit_feedback(email_id: int, body: FeedbackRequest, request: Request) -> dict:
    """Correct an email's importance tier and teach the adaptive filter."""
    updated = request.app.state.repo.apply_feedback(
        email_id,
        corrected_tier=body.corrected_tier,
        note=body.note,
        auto_create_sender_rule=body.auto_create_sender_rule,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Email not found")
    return {"email": updated}


@router.get("/rules")
async def get_rules(request: Request) -> dict:
    """List all active and inactive filter rules."""
    return {"rules": request.app.state.repo.list_filter_rules()}


@router.post("/rules")
async def add_rule(body: CreateRuleRequest, request: Request) -> dict:
    """Create or update a deterministic filter rule."""
    rule = request.app.state.repo.create_filter_rule(
        rule_type=body.rule_type,
        pattern=body.pattern,
        score_delta=body.score_delta,
        category_hint=body.category_hint,
        description=body.description,
    )
    return {"rule": rule}


@router.delete("/rules/{rule_id}")
async def remove_rule(rule_id: int, request: Request) -> dict:
    """Delete a filter rule."""
    deleted = request.app.state.repo.delete_filter_rule(rule_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Rule not found")
    return {"deleted": True}


@router.get("/feedback")
async def list_feedback(request: Request, limit: int = 12) -> dict:
    """List recent learned feedback events used to calibrate triage."""
    return {"feedback": request.app.state.repo.get_recent_feedback_examples(limit=limit)}


@router.delete("/feedback")
async def clear_feedback(request: Request) -> dict:
    """Clear stored feedback calibration examples."""
    cleared = request.app.state.repo.clear_feedback_events()
    return {"cleared": cleared}


@router.patch("/settings")
async def update_settings(body: UpdateSettingsRequest, request: Request) -> dict:
    """Persist runtime settings and apply scheduler updates immediately."""
    repo = request.app.state.repo
    updates = body.model_dump(exclude_none=True)
    for key, val in updates.items():
        if isinstance(val, bool):
            repo.set_runtime_setting(key, "true" if val else "false")
        elif isinstance(val, str):
            repo.set_runtime_setting(key, val.strip())
        else:
            repo.set_runtime_setting(key, str(val))

    if body.sync_interval_hours is not None and request.app.state.scheduler:
        request.app.state.scheduler.reschedule(body.sync_interval_hours)
    return await get_health(request)
