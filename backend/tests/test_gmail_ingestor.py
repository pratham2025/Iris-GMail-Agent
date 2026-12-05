"""Unit tests for Gmail web search URL formatting, timestamp parsing, and thread return nav."""

import pytest

from app.ingestor.gmail_playwright import (
    _return_to_search_list,
    build_gmail_search_url,
    parse_gmail_download_url,
    parse_gmail_timestamp,
)


def test_build_gmail_search_url_uses_days() -> None:
    assert build_gmail_search_url(6) == "https://mail.google.com/mail/u/0/#search/newer_than%3A1d"
    assert build_gmail_search_url(7) == "https://mail.google.com/mail/u/0/#search/newer_than%3A1d"
    assert build_gmail_search_url(30) == "https://mail.google.com/mail/u/0/#search/newer_than%3A2d"
    assert (
        build_gmail_search_url(24, search_query="in:inbox")
        == "https://mail.google.com/mail/u/0/#search/in%3Ainbox"
    )


def test_parse_gmail_timestamp_handles_nbsp_and_locales() -> None:
    dt_us = parse_gmail_timestamp("Tue, Dec 1, 2026, 4:15\u202fPM")
    assert dt_us is not None
    assert dt_us.year == 2026 and dt_us.month == 12 and dt_us.day == 1

    dt_24h = parse_gmail_timestamp("1 Dec 2026, 16:15")
    assert dt_24h is not None
    assert dt_24h.year == 2026 and dt_24h.month == 12 and dt_24h.day == 1

    assert parse_gmail_timestamp("") is None


def test_parse_gmail_download_url_extracts_mime_name_and_url() -> None:
    mime, name, url = parse_gmail_download_url(
        "application/pdf:Statement%20Nov%202026.pdf:https://mail.google.com/mail/u/0?ui=2&view=att&th=123"
    )
    assert mime == "application/pdf"
    assert name == "Statement Nov 2026.pdf"
    assert url == "https://mail.google.com/mail/u/0?ui=2&view=att&th=123"
    assert parse_gmail_download_url("invalid") == ("", "", "")


@pytest.mark.asyncio
async def test_return_to_search_list_navigates_back_from_search_thread() -> None:
    search_url = "https://mail.google.com/mail/u/0/#search/newer_than%3A1d"

    class FakePage:
        def __init__(self) -> None:
            # Gmail thread URLs opened from search still contain `#search/`!
            self.url = f"{search_url}/FMfcgzQdzmThreadToken"
            self.back_calls = 0
            self.goto_calls = 0

        async def go_back(self, wait_until: str = "domcontentloaded") -> None:
            self.back_calls += 1
            self.url = search_url

        async def wait_for_selector(self, selector: str, timeout: int = 8000) -> None:
            return None

        async def goto(self, url: str, wait_until: str = "domcontentloaded", timeout: int = 30000) -> None:
            self.goto_calls += 1
            self.url = url

    page = FakePage()
    await _return_to_search_list(page, search_url)
    assert page.back_calls == 1
    assert page.url == search_url
