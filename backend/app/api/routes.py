"""FastAPI REST API routes."""

from __future__ import annotations

import asyncio
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.ingestor.gmail_playwright import PlaywrightGmailIngestor
from app.pipeline.ollama_client import OllamaPipelineClient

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
    sync_interval_hours: float | None = Field(default=None, ge=0.25, le=168.0)
    enable_toast_notifications: bool | None = None


@router.get("/health")
async def get_health(request: Request) -> dict:
    """Return Ollama status, scheduler next run, dashboard stats, and latest sync."""
    state = request.app.state
    settings = state.settings
    repo = state.repo
    runtime = repo.get_runtime_settings()

    active_model = runtime.get("ollama_model", settings.ollama_model)
    interval_hours = float(runtime.get("sync_interval_hours", str(settings.sync_interval_hours)))
    toast_enabled = (
        runtime.get(
            "enable_toast_notifications",
            "true" if settings.enable_toast_notifications else "false",
        ).lower()
        == "true"
    )

    ollama_client = OllamaPipelineClient(
        base_url=settings.ollama_base_url,
        model=active_model,
        num_ctx=settings.ollama_num_ctx,
        temperature=settings.ollama_temperature,
    )
    ollama_status = await ollama_client.check_health()
    runs = repo.list_sync_runs(limit=1)
    latest_sync = runs[0] if runs else None

    return {
        "status": "ok",
        "ollama": ollama_status,
        "sync_interval_hours": interval_hours,
        "enable_toast_notifications": toast_enabled,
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


@router.post("/sync/backfill")
async def trigger_backfill(request: Request, limit: int = 200) -> dict:
    """Start a background scan of the top N inbox emails (default 200) with live progress."""
    clamped = max(1, min(500, limit))
    orchestrator = request.app.state.orchestrator
    if orchestrator._lock.locked():
        return {"status": "already_running", "message": "A sync is already in progress."}

    asyncio.create_task(
        orchestrator.run_sync(
            max_emails=clamped,
            search_query="in:inbox",
            ignore_time_cutoff=True,
        )
    )
    return {
        "status": "started",
        "limit": clamped,
        "message": f"Started background scan of your top {clamped} Inbox emails.",
    }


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


@router.patch("/settings")
async def update_settings(body: UpdateSettingsRequest, request: Request) -> dict:
    """Persist runtime settings (model, interval, toast notifications) and apply immediately."""
    repo = request.app.state.repo
    if body.ollama_model is not None:
        repo.set_runtime_setting("ollama_model", body.ollama_model.strip())
    if body.sync_interval_hours is not None:
        repo.set_runtime_setting("sync_interval_hours", str(body.sync_interval_hours))
        if request.app.state.scheduler:
            request.app.state.scheduler.reschedule(body.sync_interval_hours)
    if body.enable_toast_notifications is not None:
        repo.set_runtime_setting(
            "enable_toast_notifications",
            "true" if body.enable_toast_notifications else "false",
        )
    return await get_health(request)
