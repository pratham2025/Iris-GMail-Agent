"""Ollama structured-output client for email triage and 6-hour executive digests."""

from __future__ import annotations

import logging
import re
from typing import Any, Literal

import httpx
import ollama
from pydantic import BaseModel, Field

from app.ingestor.base import RawEmail
from app.pipeline.rules_filter import Stage1Result

logger = logging.getLogger(__name__)

ImportanceTier = Literal["CRITICAL", "IMPORTANT", "AI_SIGNAL", "NOT_IMPORTANT"]
EmailCategory = Literal[
    "direct_human",
    "eng_ops_alert",
    "github_pr_ci",
    "ai_research_signal",
    "career_recruiting",
    "finance_account",
    "orders_deliveries",
    "bills_subscriptions",
    "travel_bookings",
    "govt_legal",
    "promo_cold_outreach",
    "other",
]


class ActionItem(BaseModel):
    """Concrete action extracted from an email."""

    task: str = Field(..., description="Short actionable task for the recipient.")
    deadline: str | None = Field(default=None, description="Deadline text if mentioned, else null.")


class TriageResult(BaseModel):
    """Structured triage output enforced via Ollama JSON schema."""

    importance_tier: ImportanceTier
    importance_score: int = Field(..., ge=0, le=100)
    category: EmailCategory
    tldr: str = Field(..., description="1-2 crisp sentences summarizing the email.")
    action_items: list[ActionItem] = Field(default_factory=list)
    reason: str = Field(..., description="1-sentence justification for the assigned tier.")
    should_save: bool = Field(
        ...,
        description="True if important, actionable, or worth keeping in the Saved Vault.",
    )


class DigestSummary(BaseModel):
    """Structured 6-hour executive briefing."""

    executive_summary: str = Field(
        ...,
        description="Concise 3-5 sentence briefing of what matters in this 6-hour window.",
    )
    highlights: list[str] = Field(
        default_factory=list,
        description="Up to 5 short bullet highlights ordered by urgency.",
    )


class CompanionBriefing(BaseModel):
    """Warm spoken greeting and summary generated for the flying companion."""

    spoken_greeting: str = Field(
        ...,
        description="Warm 1-sentence greeting tailored to time of day and user name.",
    )
    spoken_summary: str = Field(
        ...,
        description="Conversational 2-3 sentence spoken catch-up covering the latest 2 emails.",
    )


class CompanionAnswer(BaseModel):
    """Conversational answer to a user's inbox question."""

    answer: str = Field(
        ...,
        description="Friendly 1-3 sentence spoken answer grounded strictly in the provided emails.",
    )
    referenced_email_ids: list[int] = Field(
        default_factory=list,
        description="IDs of emails referenced in the answer.",
    )


COMPANION_SYSTEM_PROMPT = """You are Iris, a warm, friendly, helpful personal assistant speaking aloud to the user.
Write natural spoken English only: no markdown asterisks, no bullet characters, no URLs, no brackets, and no raw email addresses.
Keep sentences smooth, upbeat, and concise so a female text-to-speech voice reads them naturally."""


TRIAGE_SYSTEM_PROMPT = """You are an AI Email Triage Assistant built specifically for an AI Engineer.
Your job is to classify each email accurately into one of four tiers and summarize it crisply:
- CRITICAL (85-100): Urgent action required soon (prod incidents, GPU/API quota or billing failures, security alerts, interview scheduling, strict deadlines, urgent direct human requests, same-day delivery OTPs / failed deliveries, imminent travel check-ins).
- IMPORTANT (60-84): Worth reading and saving (GitHub PR reviews/CI failures, engineering discussions, direct colleague emails, invoices/receipts, bank/account notices, transactional order confirmations & shipping/delivery updates under `orders_deliveries`, utility/SaaS bills & renewals under `bills_subscriptions`, flight/train/hotel itineraries under `travel_bookings`, tax/ID/official documents under `govt_legal`).
- AI_SIGNAL (40-59): High-signal AI engineering reading (arXiv digests, Hugging Face releases, TLDR AI, The Batch, Latent Space, model/benchmark updates). Keep in AI_SIGNAL so it is curated cleanly.
- NOT_IMPORTANT (0-39): Marketing promos, e-commerce flash sales/deals/wishlist blasts, cold sales outreach, generic newsletters, social media notifications. Always separate real transactional orders/shipments (`orders_deliveries`, IMPORTANT) from shopping promos (`promo_cold_outreach`, NOT_IMPORTANT).

Always return valid JSON matching the schema. Keep `tldr` factual and concise (max 2 sentences).
Set `should_save=true` for CRITICAL, IMPORTANT, or any email with concrete action items/deadlines."""


DIGEST_SYSTEM_PROMPT = """You are an executive assistant for an AI Engineer.
Synthesize the provided 6-hour batch of triaged emails into a crisp, scannable briefing.
Lead with urgent action items and production/engineering risks, followed by key human/career updates, and briefly note AI research signals."""


def _strip_think_tags(content: str) -> str:
    """Remove optional <think>...</think> reasoning blocks if a model emits them."""
    cleaned = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
    return cleaned


class OllamaPipelineClient:
    """Wrapper around Ollama AsyncClient with JSON schema enforcement and health checks."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        num_ctx: int = 4096,
        temperature: float = 0.1,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.num_ctx = num_ctx
        self.temperature = temperature
        self._client = ollama.AsyncClient(host=self.base_url)

    async def check_health(self) -> dict[str, Any]:
        """Check whether Ollama is reachable and if the configured model is available."""
        try:
            async with httpx.AsyncClient(timeout=3.0) as http:
                resp = await http.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                payload = resp.json()
            models = [m.get("name", "") for m in payload.get("models", [])]
            target_base = self.model.split(":")[0]
            model_available = any(
                m == self.model or m.startswith(f"{self.model}-") or m.split(":")[0] == target_base
                for m in models
            )
            return {
                "reachable": True,
                "active_model": self.model,
                "model_available": model_available,
                "installed_models": models,
            }
        except Exception as exc:
            return {
                "reachable": False,
                "active_model": self.model,
                "model_available": False,
                "installed_models": [],
                "error": str(exc),
            }

    async def _chat_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
    ) -> str:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        options = {"num_ctx": self.num_ctx, "temperature": self.temperature}
        try:
            response = await self._client.chat(
                model=self.model,
                messages=messages,
                format=schema,
                options=options,
                think=False,
            )
        except TypeError:
            # Older ollama python packages may not accept `think=`
            response = await self._client.chat(
                model=self.model,
                messages=messages,
                format=schema,
                options=options,
            )
        except ollama.ResponseError as exc:
            # Some models reject `think=False`; retry once without it
            if "think" in str(exc).lower():
                response = await self._client.chat(
                    model=self.model,
                    messages=messages,
                    format=schema,
                    options=options,
                )
            else:
                raise
        return _strip_think_tags(response["message"]["content"])

    async def triage_email(
        self,
        email: RawEmail,
        stage1: Stage1Result,
        feedback_examples: list[dict[str, Any]] | None = None,
    ) -> TriageResult:
        """Classify and summarize a single email using strict JSON schema output."""
        feedback_block = ""
        if feedback_examples:
            lines = [
                f"- Sender `{ex['sender_email']}`, Subject `{ex['subject'][:80]}` -> User corrected {ex['previous_tier']} to {ex['corrected_tier']}"
                for ex in feedback_examples[:6]
            ]
            feedback_block = "\nRecent user preference corrections:\n" + "\n".join(lines) + "\n"

        user_prompt = (
            f"{feedback_block}"
            f"Stage 1 heuristic score: {stage1.score}/100\n"
            f"Stage 1 category hint: {stage1.category_hint or 'none'}\n"
            f"Stage 1 signals: {', '.join(stage1.reasons) or 'none'}\n"
            f"Direct to user: {email.is_direct_to_me} | Has unsubscribe: {email.has_unsubscribe}\n\n"
            f"From: {email.sender_name} <{email.sender_email}>\n"
            f"Subject: {email.subject}\n"
            f"Received: {email.received_at}\n"
            f"Body:\n{email.body_text[:2500] or email.snippet}\n"
        )
        raw_json = await self._chat_structured(
            system_prompt=TRIAGE_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=TriageResult.model_json_schema(),
        )
        return TriageResult.model_validate_json(raw_json)

    async def build_digest_summary(
        self,
        triaged_emails: list[dict[str, Any]],
        *,
        window_hours: int,
    ) -> DigestSummary:
        """Synthesize a 6-hour executive summary from triaged emails."""
        if not triaged_emails:
            return DigestSummary(
                executive_summary=f"No new emails were received in the last {window_hours} hours.",
                highlights=[],
            )

        important_items = [
            e for e in triaged_emails if e["importance_tier"] in ("CRITICAL", "IMPORTANT", "AI_SIGNAL")
        ]
        filtered_count = sum(1 for e in triaged_emails if e["importance_tier"] == "NOT_IMPORTANT")

        if not important_items:
            return DigestSummary(
                executive_summary=(
                    f"Scanned {len(triaged_emails)} new emails over the last {window_hours} hours. "
                    f"All {filtered_count} were classified as low-priority promotional or noise."
                ),
                highlights=[f"{filtered_count} promotional/noise emails filtered automatically."],
            )

        digest_lines: list[str] = []
        for item in important_items[:25]:
            actions = ", ".join(a.get("task", "") for a in item.get("action_items", []) if a.get("task"))
            action_str = f" | Actions: {actions}" if actions else ""
            digest_lines.append(
                f"[{item['importance_tier']} | {item['category']}] "
                f"{item['sender_email']} — {item['subject']}: {item['tldr']}{action_str}"
            )

        user_prompt = (
            f"Time window: Last {window_hours} hours.\n"
            f"Total scanned: {len(triaged_emails)} | Filtered noise: {filtered_count}\n\n"
            f"Key emails:\n" + "\n".join(digest_lines)
        )
        raw_json = await self._chat_structured(
            system_prompt=DIGEST_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=DigestSummary.model_json_schema(),
        )
        return DigestSummary.model_validate_json(raw_json)

    async def generate_companion_briefing(
        self,
        *,
        user_name: str,
        time_of_day: str,
        latest_emails: list[dict[str, Any]],
        counts: dict[str, int],
    ) -> CompanionBriefing:
        """Have Qwen write a warm, natural spoken greeting + 2-mail catch-up."""
        if not latest_emails:
            return build_deterministic_companion_briefing(
                user_name=user_name,
                time_of_day=time_of_day,
                latest_emails=[],
                counts=counts,
            )

        email_lines: list[str] = []
        for idx, em in enumerate(latest_emails[:2], start=1):
            sender = (em.get("sender_name") or em.get("sender_email") or "Someone").strip()
            actions = ", ".join(
                a.get("task", "") for a in (em.get("action_items") or []) if a.get("task")
            )
            action_note = f" | Action: {actions}" if actions else ""
            email_lines.append(
                f"Mail {idx}: From {sender} | Subject: {em.get('subject', '')} | "
                f"Tier: {em.get('importance_tier', '')} | Summary: {em.get('tldr') or em.get('snippet', '')}{action_note}"
            )

        user_prompt = (
            f"User name: {user_name}\n"
            f"Time of day: {time_of_day}\n"
            f"Inbox counts: {counts.get('primary', 0)} important, {counts.get('ai_signal', 0)} AI radar, "
            f"{counts.get('filtered', 0)} filtered noise.\n\n"
            "Latest 2 emails to summarize warmly:\n" + "\n".join(email_lines) + "\n\n"
            "Write `spoken_greeting` (ask how they are and wish them well for the time of day) and "
            "`spoken_summary` (summarize both emails warmly as if speaking to a friend)."
        )
        raw_json = await self._chat_structured(
            system_prompt=COMPANION_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=CompanionBriefing.model_json_schema(),
        )
        return CompanionBriefing.model_validate_json(raw_json)

    async def answer_companion_question(
        self,
        *,
        user_name: str,
        question: str,
        matching_emails: list[dict[str, Any]],
    ) -> CompanionAnswer:
        """Use Qwen to answer an inbox question grounded in retrieved emails."""
        if not matching_emails:
            return CompanionAnswer(
                answer=f"I couldn't find any emails matching that right now, {user_name}.",
                referenced_email_ids=[],
            )

        valid_ids = {int(em["id"]) for em in matching_emails if em.get("id") is not None}
        context_lines = [
            f"[ID {em['id']}] From: {em.get('sender_name') or em.get('sender_email')} | "
            f"Subject: {em.get('subject')} | Received: {em.get('received_at')} | "
            f"Summary: {em.get('tldr') or em.get('snippet') or ''}"
            for em in matching_emails[:8]
        ]
        user_prompt = (
            f"User ({user_name}) asked: {question}\n\n"
            "Relevant emails:\n" + "\n".join(context_lines) + "\n\n"
            "Answer warmly in 1-3 spoken sentences using only facts from those emails, "
            "and list their numeric IDs in `referenced_email_ids`."
        )
        raw_json = await self._chat_structured(
            system_prompt=COMPANION_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=CompanionAnswer.model_json_schema(),
        )
        parsed = CompanionAnswer.model_validate_json(raw_json)
        parsed.referenced_email_ids = [eid for eid in parsed.referenced_email_ids if eid in valid_ids]
        return parsed


def build_deterministic_companion_briefing(
    *,
    user_name: str,
    time_of_day: str,
    latest_emails: list[dict[str, Any]],
    counts: dict[str, int],
) -> CompanionBriefing:
    """Fallback spoken greeting + summary when Ollama is offline."""
    greetings = {
        "morning": f"Good morning, {user_name}! How are you? I hope your day is off to a great start!",
        "afternoon": f"Good afternoon, {user_name}! How are you doing? Hope your day is going well!",
        "evening": f"Good evening, {user_name}! How are you? I hope your day has gone well!",
        "night": f"Hey {user_name}! Hope your day went well. Here's a quick catch-up for you!",
    }
    spoken_greeting = greetings.get(time_of_day, greetings["evening"])
    if not latest_emails:
        return CompanionBriefing(
            spoken_greeting=spoken_greeting,
            spoken_summary="Everything looks quiet in your inbox right now. Hit Sync Mail whenever you'd like me to check for new messages.",
        )

    parts = []
    for idx, em in enumerate(latest_emails[:2]):
        sender = (em.get("sender_name") or em.get("sender_email") or "Someone").strip()
        summary = (em.get("tldr") or em.get("snippet") or em.get("subject") or "").strip()
        lead = "First" if idx == 0 else "And next"
        parts.append(f"{lead}, {sender} sent a note about {em.get('subject', 'an update')}. {summary}")

    spoken_summary = (
        f"You have {counts.get('primary', 0)} important updates. " + " ".join(parts)
    )
    return CompanionBriefing(spoken_greeting=spoken_greeting, spoken_summary=spoken_summary)
