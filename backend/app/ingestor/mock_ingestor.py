"""Mock email ingestor with realistic AI-engineer email fixtures for tests and offline demos."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.ingestor.base import BaseEmailIngestor, RawEmail


class MockEmailIngestor(BaseEmailIngestor):
    """Returns deterministic AI-engineer sample emails for testing and offline development."""

    async def fetch_recent_emails(
        self,
        *,
        window_hours: int,
        max_emails: int,
    ) -> list[RawEmail]:
        now = datetime.now(timezone.utc)
        samples = [
            RawEmail(
                gmail_id="mock_001_billing_alert",
                thread_id="thread_001",
                sender_name="OpenAI Platform Billing",
                sender_email="billing@openai.com",
                subject="[Urgent] API Usage Quota Reached 95% on Production Org",
                received_at=(now - timedelta(minutes=35)).isoformat(),
                snippet="Your organization has consumed 95% of its monthly hard limit...",
                body_text=(
                    "Hi Team,\n\n"
                    "Your production OpenAI organization has reached 95% of its monthly spend limit ($475 / $500). "
                    "Requests will begin failing with 429 insufficient_quota once 100% is hit. "
                    "Please review usage or increase your limit before 6:00 PM UTC today."
                ),
                gmail_url="https://mail.google.com/mail/u/0/#inbox/thread_001",
                is_direct_to_me=True,
                has_unsubscribe=False,
            ),
            RawEmail(
                gmail_id="mock_002_github_pr",
                thread_id="thread_002",
                sender_name="GitHub",
                sender_email="notifications@github.com",
                subject="[ai-infra/rag-engine] Review requested: Fix Qwen3.5 streaming parser (#412)",
                received_at=(now - timedelta(hours=1, minutes=20)).isoformat(),
                snippet="@prathmesh requested your review on #412...",
                body_text=(
                    "A teammate requested your review on PR #412 in ai-infra/rag-engine.\n"
                    "Changes: fixes structured JSON chunk reassembly during Ollama streaming and adds unit tests.\n"
                    "CI status: 1 check failed (ruff lint)."
                ),
                gmail_url="https://mail.google.com/mail/u/0/#inbox/thread_002",
                is_direct_to_me=True,
                has_unsubscribe=True,
            ),
            RawEmail(
                gmail_id="mock_003_recruiter_interview",
                thread_id="thread_003",
                sender_name="Maya Lin (Anthropic Recruiting)",
                sender_email="maya.lin@recruiting-example.com",
                subject="Interview availability this week — Senior Applied AI Engineer",
                received_at=(now - timedelta(hours=2, minutes=15)).isoformat(),
                snippet="Hi Prathmesh, we'd love to schedule your 45-min technical architecture screen...",
                body_text=(
                    "Hi Prathmesh,\n\n"
                    "Thank you for applying for the Senior Applied AI Engineer role. "
                    "Could you share two 45-minute slots on Thursday or Friday afternoon IST for the architecture screen? "
                    "Please reply by tomorrow 5 PM."
                ),
                gmail_url="https://mail.google.com/mail/u/0/#inbox/thread_003",
                is_direct_to_me=True,
                has_unsubscribe=False,
            ),
            RawEmail(
                gmail_id="mock_004_tldr_ai",
                thread_id="thread_004",
                sender_name="TLDR AI",
                sender_email="dan@tldrnewsletter.com",
                subject="TLDR AI: Qwen3.5 small model benchmarks, vLLM KV cache compression, arXiv digest",
                received_at=(now - timedelta(hours=3, minutes=40)).isoformat(),
                snippet="New 4B models match 14B JSON accuracy; new arXiv paper on speculative decoding...",
                body_text=(
                    "Today's AI Engineering highlights:\n"
                    "1. Qwen3.5 4B shows strong structured JSON schema adherence on 4GB edge GPUs.\n"
                    "2. Hugging Face releases updated inference benchmarks for quantized KV caches.\n"
                    "3. arXiv 2601.11204: Adaptive routing between local 4B models and frontier APIs."
                ),
                gmail_url="https://mail.google.com/mail/u/0/#inbox/thread_004",
                is_direct_to_me=False,
                has_unsubscribe=True,
            ),
            RawEmail(
                gmail_id="mock_005_cold_outreach",
                thread_id="thread_005",
                sender_name="Alex from SaaSBoost",
                sender_email="alex@saasboost-outreach.io",
                subject="Quick question about your pipeline + 50% off limited time offer",
                received_at=(now - timedelta(hours=4, minutes=10)).isoformat(),
                snippet="Hey there, noticed you work in AI! Want 10x outbound leads? Unsubscribe anytime.",
                body_text=(
                    "Hey there!\n\n"
                    "I wanted to reach out with a limited time offer on our B2B lead generation suite. "
                    "Book a 15-min demo this week and save 50%.\n\nClick here to unsubscribe."
                ),
                gmail_url="https://mail.google.com/mail/u/0/#inbox/thread_005",
                is_direct_to_me=False,
                has_unsubscribe=True,
            ),
        ]
        return samples[:max_emails]
