"""Stage 1 deterministic metadata and AI-engineer heuristic filter."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.ingestor.base import RawEmail


EXEMPT_UNSUBSCRIBE_CATEGORIES = frozenset(
    {
        "ai_research_signal",
        "github_pr_ci",
        "orders_deliveries",
        "bills_subscriptions",
        "travel_bookings",
        "finance_account",
        "govt_legal",
        "eng_ops_alert",
    }
)


@dataclass(slots=True)
class Stage1Result:
    """Output of Stage 1 deterministic scoring."""

    score: int
    tags: list[str] = field(default_factory=list)
    category_hint: str | None = None
    hard_blocked: bool = False
    reasons: list[str] = field(default_factory=list)


def _extract_domain(email_addr: str) -> str:
    if "@" not in email_addr:
        return ""
    return email_addr.split("@", 1)[1].strip().lower()


def _keyword_matches(pattern: str, searchable: str) -> bool:
    """Match keyword with word boundaries on alphanumeric edges to prevent substring false hits."""
    if not pattern:
        return False
    prefix = r"(?<!\w)" if pattern[0].isalnum() else ""
    suffix = r"(?!\w)" if pattern[-1].isalnum() else ""
    return re.search(f"{prefix}{re.escape(pattern)}{suffix}", searchable) is not None


def evaluate_stage1(email: RawEmail, rules: list[dict[str, Any]]) -> Stage1Result:
    """Score an incoming email deterministically before LLM triage."""
    score = 45
    tags: list[str] = []
    reasons: list[str] = []
    category_hint: str | None = None
    hard_blocked = False

    sender_email = email.sender_email.strip().lower()
    sender_domain = _extract_domain(sender_email)
    searchable = f"{email.subject}\n{email.snippet}\n{email.body_text[:1200]}".lower()

    if email.is_direct_to_me:
        score += 12
        tags.append("direct_to_me")
        reasons.append("Direct recipient (+12)")

    has_exempt_positive_signal = False
    has_promo_penalty = False
    best_positive_hint: tuple[int, str] | None = None
    first_hint: str | None = None

    for rule in rules:
        if not rule.get("is_active", True):
            continue
        rtype = rule["rule_type"]
        pattern = str(rule["pattern"]).strip().lower()
        delta = int(rule["score_delta"])
        hint = rule.get("category_hint")

        matched = False
        if rtype == "vip_sender" and sender_email == pattern:
            matched = True
        elif rtype == "block_sender" and sender_email == pattern:
            matched = True
            if delta <= -80:
                hard_blocked = True
        elif rtype in ("vip_domain", "block_domain") and sender_domain:
            if sender_domain == pattern or sender_domain.endswith(f".{pattern}"):
                matched = True
                if rtype == "block_domain" and delta <= -80:
                    hard_blocked = True
        elif rtype == "keyword_boost" and _keyword_matches(pattern, searchable):
            matched = True

        if matched:
            score += delta
            tags.append(f"{rtype}:{pattern}")
            reasons.append(f"Matched {rtype} '{pattern}' ({delta:+d})")
            if delta > 0 and hint in EXEMPT_UNSUBSCRIBE_CATEGORIES:
                has_exempt_positive_signal = True
            if delta < 0 and hint == "promo_cold_outreach":
                has_promo_penalty = True
            if hint:
                if first_hint is None:
                    first_hint = hint
                if delta > 0 and (best_positive_hint is None or delta > best_positive_hint[0]):
                    best_positive_hint = (delta, hint)

    category_hint = best_positive_hint[1] if best_positive_hint else first_hint

    if (
        email.has_unsubscribe
        and not (has_exempt_positive_signal and not has_promo_penalty)
        and category_hint != "github_pr_ci"
    ):
        score -= 18
        tags.append("bulk_unsubscribe")
        reasons.append("Has unsubscribe/bulk marker (-18)")

    clamped = max(0, min(100, score))
    return Stage1Result(
        score=clamped,
        tags=tags,
        category_hint=category_hint,
        hard_blocked=hard_blocked,
        reasons=reasons,
    )


def fallback_triage_from_stage1(email: RawEmail, s1: Stage1Result) -> dict[str, Any]:
    """Deterministic fallback triage used when an email is hard-blocked or Ollama is offline."""
    if s1.hard_blocked:
        return {
            "importance_tier": "NOT_IMPORTANT",
            "importance_score": 5,
            "category": s1.category_hint or "promo_cold_outreach",
            "tldr": email.snippet or email.subject,
            "action_items": [],
            "reason": "Blocked by user filter rule.",
            "should_save": False,
        }

    score = s1.score
    category = s1.category_hint or ("direct_human" if email.is_direct_to_me else "other")

    if score >= 80:
        tier = "CRITICAL"
    elif score >= 60:
        tier = "IMPORTANT"
    elif category == "ai_research_signal" or score >= 48:
        tier = "AI_SIGNAL"
    else:
        tier = "NOT_IMPORTANT"

    reason = "; ".join(s1.reasons[:3]) if s1.reasons else "Scored by Stage 1 heuristic rules."
    return {
        "importance_tier": tier,
        "importance_score": score,
        "category": category,
        "tldr": (email.snippet or email.body_text[:180] or email.subject).strip(),
        "action_items": [],
        "reason": f"{reason} (heuristic fallback)",
        "should_save": tier in {"CRITICAL", "IMPORTANT"},
    }
