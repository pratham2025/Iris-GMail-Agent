"""Safe HTML sanitizer for rendering rich email replicas inside Shadow DOM."""

from __future__ import annotations

import re
from bs4 import BeautifulSoup, Comment

DANGEROUS_TAGS = frozenset(
    {"script", "iframe", "object", "embed", "applet", "form", "base", "meta", "link", "noscript"}
)

URL_ATTRS = frozenset({"href", "src", "background", "poster"})
SAFE_SCHEMES = ("http://", "https://", "mailto:", "#")
SAFE_IMAGE_DATA_RE = re.compile(r"^data:image/(png|jpeg|jpg|gif|webp);base64,", re.IGNORECASE)


def _is_safe_url(value: str, attr: str) -> bool:
    cleaned = re.sub(r"[\x00-\x20\s]+", "", value or "").lower()
    if not cleaned:
        return False
    if cleaned.startswith(("javascript:", "vbscript:", "file:")):
        return False
    if cleaned.startswith("data:"):
        return attr == "src" and bool(SAFE_IMAGE_DATA_RE.match(cleaned))
    if cleaned.startswith(SAFE_SCHEMES) or cleaned.startswith("//"):
        return True
    # Allow relative fragment/path only if no colon scheme is present
    return ":" not in cleaned.split("/", 1)[0]


def _rewrite_email_css(css_text: str) -> str:
    """Scope `html`/`body` selectors to `.iris-email-canvas` and strip @import rules."""
    cleaned = re.sub(r"@import\s+[^;]+;", "", css_text or "", flags=re.IGNORECASE)
    cleaned = re.sub(r"expression\s*\(", "disabled(", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"(^|[},\s])(html|body)(?=[\s,{:.])",
        r"\1.iris-email-canvas",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned


def sanitize_email_html(raw_html: str) -> str:
    """Sanitize Gmail email HTML while preserving layout, tables, styles, and images."""
    if not raw_html or not raw_html.strip():
        return ""

    soup = BeautifulSoup(raw_html, "html.parser")

    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        comment.extract()

    for tag_name in DANGEROUS_TAGS:
        for el in soup.find_all(tag_name):
            el.decompose()

    for style_tag in soup.find_all("style"):
        if style_tag.string:
            style_tag.string.replace_with(_rewrite_email_css(style_tag.string))

    for tag in soup.find_all(True):
        attrs_to_delete: list[str] = []
        for attr_name, attr_val in list(tag.attrs.items()):
            lower_attr = attr_name.lower()
            if lower_attr.startswith("on") or lower_attr == "srcdoc":
                attrs_to_delete.append(attr_name)
                continue

            if lower_attr in URL_ATTRS:
                val_str = attr_val if isinstance(attr_val, str) else " ".join(attr_val)
                if not _is_safe_url(val_str, lower_attr):
                    attrs_to_delete.append(attr_name)

            if lower_attr == "style" and isinstance(attr_val, str):
                tag.attrs[attr_name] = re.sub(
                    r"expression\s*\(|javascript:", "disabled:", attr_val, flags=re.IGNORECASE
                )

        for attr_name in attrs_to_delete:
            del tag.attrs[attr_name]

        if tag.name == "a" and tag.get("href"):
            tag["target"] = "_blank"
            tag["rel"] = "noopener noreferrer"

    return str(soup).strip()
