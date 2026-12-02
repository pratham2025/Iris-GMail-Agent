"""Persistent-profile Playwright Gmail web ingestor."""

from __future__ import annotations

import asyncio
import logging
import math
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.ingestor.base import (
    BaseEmailIngestor,
    NeedsLoginError,
    RawEmail,
    clean_email_body,
    make_fallback_gmail_id,
)

logger = logging.getLogger(__name__)


def _is_login_or_challenge_url(url: str) -> bool:
    lower = url.lower()
    return any(
        marker in lower
        for marker in (
            "accounts.google.com",
            "/signin",
            "/challenge",
            "servicelogin",
        )
    )


def build_gmail_search_url(window_hours: int) -> str:
    """Build a Gmail web search URL using `d` (days), since Gmail web ignores `h` (hours)."""
    days = max(1, math.ceil(max(1, int(window_hours)) / 24))
    return f"https://mail.google.com/mail/u/0/#search/newer_than%3A{days}d"


def find_system_chrome_executable() -> str | None:
    """Locate an installed Google Chrome or Microsoft Edge binary for native sign-in."""
    candidates: list[str] = []
    for name in ("chrome", "google-chrome", "msedge"):
        found = shutil.which(name)
        if found:
            candidates.append(found)

    if sys.platform == "win32":
        candidates.extend(
            [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            ]
        )

    for path in candidates:
        if Path(path).exists():
            return path
    return None


def parse_gmail_timestamp(raw_time: str) -> datetime | None:
    """Parse Gmail row tooltip timestamp in local timezone and return UTC datetime, or None."""
    text = re.sub(r"[\u202f\xa0\s]+", " ", (raw_time or "")).strip()
    if not text:
        return None

    # Strip optional " at " that some Gmail locales insert between date and time
    normalized = re.sub(r"\s+at\s+", ", ", text, flags=re.IGNORECASE)
    local_tz = datetime.now().astimezone().tzinfo or timezone.utc

    formats = (
        "%a, %b %d, %Y, %I:%M %p",
        "%b %d, %Y, %I:%M %p",
        "%a, %d %b %Y, %I:%M %p",
        "%d %b %Y, %I:%M %p",
        "%a, %b %d, %Y, %H:%M",
        "%b %d, %Y, %H:%M",
        "%a, %d %b %Y, %H:%M",
        "%d %b %Y, %H:%M",
        "%d/%m/%Y, %H:%M",
        "%m/%d/%Y, %I:%M %p",
    )
    for fmt in formats:
        try:
            dt = datetime.strptime(normalized, fmt).replace(tzinfo=local_tz)
            return dt.astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def _normalize_received_at(raw_time: str) -> str:
    parsed = parse_gmail_timestamp(raw_time)
    if parsed is not None:
        return parsed.isoformat()
    if raw_time and raw_time.strip():
        logger.warning("Could not parse Gmail timestamp %r; defaulting to now", raw_time)
    return datetime.now(timezone.utc).isoformat()


async def _return_to_search_list(page: Any, search_url: str) -> None:
    """Return from an opened thread URL (e.g. `#search/.../<thread>`) back to the search list."""
    if page.url.rstrip("/") != search_url.rstrip("/"):
        await page.go_back(wait_until="domcontentloaded")
    try:
        await page.wait_for_selector('div[role="main"] tr.zA:visible', timeout=8000)
    except Exception:
        await page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_selector('div[role="main"] tr.zA:visible', timeout=12000)


class PlaywrightGmailIngestor(BaseEmailIngestor):
    """Scrapes recent emails from Gmail using a persistent browser profile."""

    def __init__(
        self,
        *,
        profile_dir: Path,
        headless: bool = True,
        browser_channel: str | None = "chrome",
    ) -> None:
        self.profile_dir = profile_dir.resolve()
        self.headless = headless
        self.browser_channel = browser_channel

    async def open_login_window(self, timeout_seconds: int = 300) -> bool:
        """Open a genuine unmodified Chrome/Edge window so Google Sign-In succeeds cleanly."""
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        chrome_exe = find_system_chrome_executable()

        if chrome_exe:
            logger.info("Launching native browser for Gmail sign-in: %s", chrome_exe)
            proc = subprocess.Popen(
                [
                    chrome_exe,
                    f"--user-data-dir={self.profile_dir}",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "https://mail.google.com/mail/u/0/#inbox",
                ]
            )
            print(
                "\n[Gmail Login] Chrome opened with the agent's isolated profile.\n"
                "1. Sign into your Gmail account until your inbox loads.\n"
                "2. Close that Chrome window so the session saves and unlocks for sync.\n"
            )
            try:
                await asyncio.wait_for(asyncio.to_thread(proc.wait), timeout=timeout_seconds)
                return True
            except asyncio.TimeoutError:
                logger.warning("Gmail login window timed out after %ss", timeout_seconds)
                return False

        from playwright.async_api import async_playwright

        async with async_playwright() as p:
            context = await p.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir),
                headless=False,
                ignore_default_args=["--enable-automation"],
                viewport={"width": 1280, "height": 860},
            )
            try:
                page = context.pages[0] if context.pages else await context.new_page()
                await page.goto("https://mail.google.com/mail/u/0/#inbox", wait_until="domcontentloaded")
                await page.wait_for_selector('div[role="main"]', timeout=timeout_seconds * 1000)
                return True
            except Exception as exc:
                logger.warning("Gmail login window closed or timed out: %s", exc)
                return False
            finally:
                await context.close()

    async def fetch_recent_emails(
        self,
        *,
        window_hours: int,
        max_emails: int,
    ) -> list[RawEmail]:
        """Navigate to Gmail search `newer_than:<N>d` and filter rows within `window_hours`."""
        from playwright.async_api import async_playwright

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        search_url = build_gmail_search_url(window_hours)
        cutoff_utc = datetime.now(timezone.utc) - timedelta(hours=max(1, int(window_hours)))

        async with async_playwright() as p:
            launch_kwargs: dict[str, Any] = {
                "user_data_dir": str(self.profile_dir),
                "headless": self.headless,
                "ignore_default_args": ["--enable-automation"],
                "args": ["--disable-blink-features=AutomationControlled"],
                "viewport": {"width": 1366, "height": 900},
            }
            if self.browser_channel:
                launch_kwargs["channel"] = self.browser_channel

            try:
                context = await p.chromium.launch_persistent_context(**launch_kwargs)
            except Exception as exc:
                msg = str(exc).lower()
                if (
                    "already in use" in msg
                    or "processsingleton" in msg
                    or "target page, context or browser has been closed" in msg
                ):
                    raise RuntimeError(
                        "The agent's Gmail browser profile is currently open (likely the login Chrome window). "
                        "Close that Chrome window and run Sync Now again."
                    ) from exc
                raise

            try:
                page = context.pages[0] if context.pages else await context.new_page()
                await page.goto(search_url, wait_until="domcontentloaded", timeout=45000)

                try:
                    await page.wait_for_selector(
                        'div[role="main"], input[type="email"], #identifierId',
                        timeout=25000,
                    )
                except Exception as exc:
                    if _is_login_or_challenge_url(page.url):
                        raise NeedsLoginError(
                            "Gmail session requires sign-in or verification."
                        ) from exc
                    raise

                if _is_login_or_challenge_url(page.url) or await page.locator("#identifierId").count() > 0:
                    raise NeedsLoginError(
                        "Gmail session is not signed in. Click 'Open Gmail Login' or run `login-gmail`."
                    )

                # Wait for either visible email rows or Gmail's "No messages matched" cell
                try:
                    await page.wait_for_selector(
                        'div[role="main"] tr.zA:visible, div[role="main"] td.TC:visible',
                        timeout=12000,
                    )
                except Exception:
                    await page.wait_for_timeout(1500)

                row_locator = page.locator('div[role="main"] tr.zA:visible')
                row_count = min(await row_locator.count(), max_emails)
                logger.info("Gmail search %s returned %s visible rows", search_url, row_count)
                if row_count == 0:
                    return []

                row_metas: list[dict[str, Any]] = []
                for idx in range(row_count):
                    row = row_locator.nth(idx)
                    meta = await row.evaluate(
                        """(el) => {
                            const senderEl = el.querySelector('span[email]');
                            const senderEmail = senderEl ? (senderEl.getAttribute('email') || '') : '';
                            const senderName = senderEl ? (senderEl.getAttribute('name') || senderEl.textContent || '') : '';
                            const subjEl = el.querySelector('span.bog, span.bqe');
                            const subject = subjEl ? subjEl.textContent.trim() : '(No Subject)';
                            const snippetEl = el.querySelector('span.y2');
                            const snippet = snippetEl ? snippetEl.textContent.replace(/^\\s*-\\s*/, '').trim() : '';
                            const timeEl = el.querySelector('td.xW span[title], td.xW span');
                            const receivedText = timeEl ? (timeEl.getAttribute('title') || timeEl.textContent || '') : '';
                            const threadNode = el.querySelector('[data-legacy-thread-id], [data-thread-id]') || el;
                            const legacyThread = threadNode.getAttribute('data-legacy-thread-id') || '';
                            const threadId = legacyThread || threadNode.getAttribute('data-thread-id') || '';
                            return { senderEmail, senderName, subject, snippet, receivedText, threadId };
                        }"""
                    )
                    meta["row_index"] = idx
                    parsed_dt = parse_gmail_timestamp(meta["receivedText"])
                    if parsed_dt is not None and parsed_dt < cutoff_utc:
                        logger.debug(
                            "Skipping '%s' (%s < cutoff %s)",
                            meta["subject"],
                            parsed_dt.isoformat(),
                            cutoff_utc.isoformat(),
                        )
                        continue
                    row_metas.append(meta)

                emails: list[RawEmail] = []
                for meta in row_metas:
                    idx = int(meta["row_index"])
                    try:
                        current_rows = page.locator('div[role="main"] tr.zA:visible')
                        if idx >= await current_rows.count():
                            break
                        await current_rows.nth(idx).click()
                        await page.wait_for_selector('div[role="main"] div.a3s:visible, h2.hP:visible', timeout=12000)
                        await page.wait_for_timeout(400)

                        detail = await page.evaluate(
                            """() => {
                                const bodyEls = Array.from(document.querySelectorAll('div[role="main"] div.a3s'));
                                const lastBody = bodyEls.length ? bodyEls[bodyEls.length - 1] : null;
                                const bodyText = lastBody ? (lastBody.innerText || '') : '';
                                const hasUnsub = bodyText.toLowerCase().includes('unsubscribe') ||
                                    Boolean(document.querySelector('div[role="main"] a[href*="unsubscribe" i]'));
                                const msgNodes = Array.from(document.querySelectorAll('[data-legacy-message-id], [data-message-id]'));
                                const lastMsgNode = msgNodes.length ? msgNodes[msgNodes.length - 1] : null;
                                const gmailId = lastMsgNode
                                    ? (lastMsgNode.getAttribute('data-legacy-message-id') || lastMsgNode.getAttribute('data-message-id') || '')
                                    : '';
                                const toText = (document.querySelector('span.g2')?.getAttribute('email') ||
                                    document.querySelector('span.hb')?.innerText || '').toLowerCase();
                                return { bodyText, hasUnsub, gmailId, url: window.location.href, toText };
                            }"""
                        )

                        sender_email = meta["senderEmail"].strip() or "unknown@unknown"
                        subject = meta["subject"].strip() or "(No Subject)"
                        received_at = _normalize_received_at(meta["receivedText"])
                        gmail_id = detail["gmailId"].strip() or make_fallback_gmail_id(
                            sender_email, subject, received_at
                        )
                        thread_id = meta["threadId"].strip() or gmail_id
                        cleaned_body = clean_email_body(detail["bodyText"] or meta["snippet"])

                        emails.append(
                            RawEmail(
                                gmail_id=gmail_id,
                                thread_id=thread_id,
                                sender_name=meta["senderName"].strip(),
                                sender_email=sender_email,
                                subject=subject,
                                received_at=received_at,
                                snippet=meta["snippet"].strip(),
                                body_text=cleaned_body,
                                gmail_url=detail["url"] or search_url,
                                is_direct_to_me=("to me" in detail["toText"] or not detail["hasUnsub"]),
                                has_unsubscribe=bool(detail["hasUnsub"]),
                            )
                        )
                    except Exception as row_exc:
                        logger.warning("Failed extracting row %s: %s", idx, row_exc)
                    finally:
                        await _return_to_search_list(page, search_url)

                return emails
            finally:
                await context.close()
