"""Stage 1 deterministic metadata and AI-engineer heuristic filter."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.ingestor.base import RawEmail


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

    has_positive_signal_hint = False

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
        elif rtype == "keyword_boost" and pattern and pattern in searchable:
            matched = True

        if matched:
            score += delta
            tags.append(f"{rtype}:{pattern}")
            reasons.append(f"Matched {rtype} '{pattern}' ({delta:+d})")
            if delta > 0 and hint == "ai_research_signal":
                has_positive_signal_hint = True
            if hint and not category_hint:
                category_hint = hint

    if email.has_unsubscribe and not has_positive_signal_hint and category_hint != "github_pr_ci":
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
