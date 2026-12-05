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
from urllib.parse import quote, unquote

from app.ingestor.base import (
    BaseEmailIngestor,
    NeedsLoginError,
    RawEmail,
    clean_email_body,
    make_fallback_gmail_id,
)
from app.ingestor.html_sanitizer import sanitize_email_html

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


def build_gmail_search_url(window_hours: int, search_query: str | None = None) -> str:
    """Build a Gmail web search URL using `d` (days) or a custom query like `in:inbox`."""
    if search_query and search_query.strip():
        return f"https://mail.google.com/mail/u/0/#search/{quote(search_query.strip(), safe='')}"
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


def parse_gmail_download_url(raw: str) -> tuple[str, str, str]:
    """Parse Gmail's `download_url` attr (`mime:filename:https://...`) into (mime, name, url)."""
    text = (raw or "").strip()
    match = re.search(r":(https?://.+)$", text, flags=re.IGNORECASE)
    if not match:
        return "", "", ""
    url = match.group(1).strip()
    prefix = text[: match.start()]
    if ":" in prefix:
        mime, raw_name = prefix.split(":", 1)
    else:
        mime, raw_name = "", prefix
    clean_name = unquote(raw_name).strip()
    return mime.strip(), clean_name, url


def _safe_filename(name: str, fallback: str = "attachment") -> str:
    base = Path((name or "").replace("\\", "/")).name
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", base).strip(" .")
    return cleaned[:160] or fallback


def _format_byte_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{max(1, round(num_bytes / 1024))} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


class PlaywrightGmailIngestor(BaseEmailIngestor):
    """Scrapes recent emails from Gmail using a persistent browser profile."""

    def __init__(
        self,
        *,
        profile_dir: Path,
        headless: bool = True,
        browser_channel: str | None = "chrome",
        attachments_dir: Path | None = None,
    ) -> None:
        self.profile_dir = profile_dir.resolve()
        self.headless = headless
        self.browser_channel = browser_channel
        self.attachments_dir = attachments_dir.resolve() if attachments_dir else None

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

    async def _download_attachments(
        self,
        *,
        context: Any,
        gmail_id: str,
        raw_attachments: list[dict[str, Any]],
    ) -> list[dict[str, str]]:
        """Download Gmail attachments using the authenticated browser context."""
        max_bytes = 15 * 1024 * 1024
        results: list[dict[str, str]] = []
        safe_msg_dir = _safe_filename(gmail_id, fallback="msg")

        for idx, item in enumerate(raw_attachments):
            mime, parsed_name, dl_url = parse_gmail_download_url(item.get("download_url") or "")
            url = dl_url or (item.get("href") or "").strip()
            name = (item.get("name") or "").strip() or parsed_name or f"attachment_{idx + 1}"
            size_label = (item.get("size") or "").strip()

            att_entry: dict[str, str] = {"name": name}
            if size_label:
                att_entry["size"] = size_label
            if mime:
                att_entry["mime_type"] = mime

            if url and self.attachments_dir is not None:
                try:
                    resp = await context.request.get(url, timeout=30000)
                    if resp.ok:
                        data = await resp.body()
                        resp_ct = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
                        is_html_file = name.lower().endswith((".html", ".htm"))
                        if 0 < len(data) <= max_bytes and (resp_ct != "text/html" or is_html_file):
                            target_dir = self.attachments_dir / safe_msg_dir
                            target_dir.mkdir(parents=True, exist_ok=True)
                            safe_name = _safe_filename(name, fallback=f"attachment_{idx + 1}")
                            target_path = target_dir / safe_name
                            if target_path.exists():
                                stem = target_path.stem
                                suffix = target_path.suffix
                                target_path = target_dir / f"{stem}_{idx + 1}{suffix}"
                            target_path.write_bytes(data)
                            att_entry["local_path"] = f"{safe_msg_dir}/{target_path.name}"
                            if not att_entry.get("size"):
                                att_entry["size"] = _format_byte_size(len(data))
                            if not att_entry.get("mime_type") and resp_ct:
                                att_entry["mime_type"] = resp_ct
                except Exception as att_exc:
                    logger.warning("Failed downloading attachment '%s': %s", name, att_exc)

            results.append(att_entry)
        return results

    async def fetch_recent_emails(
        self,
        *,
        window_hours: int,
        max_emails: int,
        search_query: str | None = None,
        ignore_time_cutoff: bool = False,
        on_fetch_progress: Any = None,
    ) -> list[RawEmail]:
        """Navigate to Gmail search and extract up to `max_emails` across pages."""
        from playwright.async_api import async_playwright

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        search_url = build_gmail_search_url(window_hours, search_query=search_query)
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

                emails: list[RawEmail] = []
                max_pages = max(1, math.ceil(max_emails / 50) + 2)

                for page_num in range(max_pages):
                    if len(emails) >= max_emails:
                        break

                    try:
                        await page.wait_for_selector(
                            'div[role="main"] tr.zA:visible, div[role="main"] td.TC:visible',
                            timeout=12000,
                        )
                    except Exception:
                        await page.wait_for_timeout(1500)

                    current_page_url = page.url
                    row_locator = page.locator('div[role="main"] tr.zA:visible')
                    total_on_page = await row_locator.count()
                    logger.info(
                        "Gmail page %s (%s) returned %s visible rows",
                        page_num + 1,
                        current_page_url,
                        total_on_page,
                    )
                    if total_on_page == 0:
                        break

                    remaining = max_emails - len(emails)
                    row_metas: list[dict[str, Any]] = []
                    reached_cutoff = False

                    for idx in range(total_on_page):
                        if len(row_metas) >= remaining:
                            break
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
                        if not ignore_time_cutoff:
                            parsed_dt = parse_gmail_timestamp(meta["receivedText"])
                            if parsed_dt is not None and parsed_dt < cutoff_utc:
                                reached_cutoff = True
                                continue
                        row_metas.append(meta)

                    first_row_sig = row_metas[0]["threadId"] if row_metas else ""

                    for meta in row_metas:
                        if len(emails) >= max_emails:
                            break
                        idx = int(meta["row_index"])
                        try:
                            current_rows = page.locator('div[role="main"] tr.zA:visible')
                            if idx >= await current_rows.count():
                                break
                            await current_rows.nth(idx).click()
                            await page.wait_for_selector(
                                'div[role="main"] div.a3s:visible, h2.hP:visible',
                                timeout=12000,
                            )
                            await page.wait_for_timeout(350)

                            detail = await page.evaluate(
                                """async () => {
                                    const bodyEls = Array.from(document.querySelectorAll('div[role="main"] div.a3s'));
                                    const lastBody = bodyEls.length ? bodyEls[bodyEls.length - 1] : null;
                                    const bodyText = lastBody ? (lastBody.innerText || '') : '';
                                    let bodyHtml = '';

                                    if (lastBody) {
                                        const clone = lastBody.cloneNode(true);
                                        const imgs = Array.from(clone.querySelectorAll('img'));
                                        await Promise.all(imgs.map(async (img) => {
                                            const src = img.getAttribute('src') || '';
                                            if (src.startsWith('blob:') || src.includes('mail.google.com/mail/')) {
                                                try {
                                                    const resp = await fetch(src, { credentials: 'include' });
                                                    const blob = await resp.blob();
                                                    if (blob.size <= 400 * 1024 && blob.type.startsWith('image/')) {
                                                        const dataUrl = await new Promise((resolve) => {
                                                            const reader = new FileReader();
                                                            reader.onloadend = () => resolve(reader.result || '');
                                                            reader.onerror = () => resolve('');
                                                            reader.readAsDataURL(blob);
                                                        });
                                                        if (dataUrl) img.setAttribute('src', String(dataUrl));
                                                    }
                                                } catch (_) {}
                                            }
                                        }));
                                        bodyHtml = clone.innerHTML || '';
                                    }

                                    const attNodes = Array.from(
                                        document.querySelectorAll(
                                            'div[role="main"] [download_url], div[role="main"] div.aZo, div[role="main"] span.aZo, div[role="main"] a[href*="view=att"]'
                                        )
                                    );
                                    const seenAtts = new Set();
                                    const attachments = [];
                                    for (const node of attNodes) {
                                        const dlUrl =
                                            node.getAttribute('download_url') ||
                                            node.querySelector('[download_url]')?.getAttribute('download_url') ||
                                            node.closest('[download_url]')?.getAttribute('download_url') ||
                                            '';
                                        const hrefEl = node.matches('a[href]')
                                            ? node
                                            : node.querySelector('a[href*="view=att"], a[href*="attid="]');
                                        const href = hrefEl ? (hrefEl.getAttribute('href') || '') : '';
                                        const nameEl = node.querySelector('span.aV3, .aV3');
                                        const aria = (node.getAttribute('aria-label') || '')
                                            .replace(/^Download attachment\\s+/i, '')
                                            .trim();
                                        const sizeEl = node.querySelector('div.aYp, span.SaH2Ve');
                                        const name = nameEl ? nameEl.textContent.trim() : aria;
                                        const size = sizeEl ? sizeEl.textContent.trim() : '';
                                        const dedupKey = dlUrl || href || name;
                                        if (!dedupKey || seenAtts.has(dedupKey)) continue;
                                        seenAtts.add(dedupKey);
                                        if (name || dlUrl || href) {
                                            attachments.push({ name, size, download_url: dlUrl, href });
                                        }
                                    }

                                    const hasUnsub = bodyText.toLowerCase().includes('unsubscribe') ||
                                        Boolean(document.querySelector('div[role="main"] a[href*="unsubscribe" i]'));
                                    const msgNodes = Array.from(document.querySelectorAll('[data-legacy-message-id], [data-message-id]'));
                                    const lastMsgNode = msgNodes.length ? msgNodes[msgNodes.length - 1] : null;
                                    const gmailId = lastMsgNode
                                        ? (lastMsgNode.getAttribute('data-legacy-message-id') || lastMsgNode.getAttribute('data-message-id') || '')
                                        : '';
                                    const toText = (document.querySelector('span.g2')?.getAttribute('email') ||
                                        document.querySelector('span.hb')?.innerText || '').toLowerCase();
                                    return { bodyText, bodyHtml, attachments, hasUnsub, gmailId, url: window.location.href, toText };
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
                            sanitized_html = sanitize_email_html(detail.get("bodyHtml") or "")
                            saved_attachments = await self._download_attachments(
                                context=context,
                                gmail_id=gmail_id,
                                raw_attachments=detail.get("attachments") or [],
                            )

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
                                    body_html=sanitized_html,
                                    attachments=saved_attachments,
                                    gmail_url=detail["url"] or current_page_url,
                                    is_direct_to_me=("to me" in detail["toText"] or not detail["hasUnsub"]),
                                    has_unsubscribe=bool(detail["hasUnsub"]),
                                )
                            )
                            if on_fetch_progress is not None:
                                on_fetch_progress(len(emails), max_emails)
                        except Exception as row_exc:
                            logger.warning("Failed extracting row %s: %s", idx, row_exc)
                        finally:
                            await _return_to_search_list(page, current_page_url)

                    if len(emails) >= max_emails or reached_cutoff:
                        break

                    # Advance to next page via Gmail's "Older" pagination button
                    older_btn = page.locator(
                        'div[role="button"][aria-label*="Older" i]:visible, div[data-tooltip*="Older" i]:visible'
                    ).first
                    if await older_btn.count() == 0:
                        break
                    disabled_attr = await older_btn.get_attribute("aria-disabled")
                    if disabled_attr == "true":
                        break

                    await older_btn.click()
                    # Wait until either URL or first row changes
                    changed = False
                    for _ in range(15):
                        await page.wait_for_timeout(400)
                        if page.url != current_page_url:
                            changed = True
                            break
                        new_first = await page.locator('div[role="main"] tr.zA:visible').first.get_attribute(
                            "data-legacy-thread-id"
                        )
                        if new_first and new_first != first_row_sig:
                            changed = True
                            break
                    if not changed:
                        break

                return emails
            finally:
                await context.close()
