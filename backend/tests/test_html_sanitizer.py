"""Unit tests for safe HTML email sanitization."""

from app.ingestor.html_sanitizer import sanitize_email_html


def test_sanitizer_preserves_rich_layout_and_rewrites_body_styles() -> None:
    raw = """
    <style>
      body { background-color: #f4f4f4; font-family: Arial, sans-serif; }
      .banner { background: #e65100; color: #fff; }
    </style>
    <table width="600" cellpadding="0">
      <tr>
        <td class="banner"><img src="https://ci3.googleusercontent.com/proxy/logo.png" alt="Logo" /></td>
      </tr>
      <tr>
        <td style="padding: 16px; background: #fff4ef;">
          <p>Read <a href="https://example.com/statement">statement</a></p>
        </td>
      </tr>
    </table>
    """
    cleaned = sanitize_email_html(raw)
    assert ".iris-email-canvas" in cleaned
    assert '<table cellpadding="0" width="600">' in cleaned or "<table" in cleaned
    assert "https://ci3.googleusercontent.com/proxy/logo.png" in cleaned
    assert 'target="_blank"' in cleaned
    assert 'rel="noopener noreferrer"' in cleaned


def test_sanitizer_strips_scripts_event_handlers_and_javascript_urls() -> None:
    raw = """
    <script>alert('xss')</script>
    <iframe src="https://evil.example.com"></iframe>
    <div onclick="steal()" onload="bad()">
      <a href="javascript:alert(1)">Click</a>
      <img src="data:text/html,<script>alert(1)</script>" onerror="alert(2)" />
      <img src="data:image/png;base64,iVBORw0KGgo=" />
    </div>
    """
    cleaned = sanitize_email_html(raw)
    assert "<script" not in cleaned.lower()
    assert "<iframe" not in cleaned.lower()
    assert "onclick" not in cleaned.lower()
    assert "onload" not in cleaned.lower()
    assert "onerror" not in cleaned.lower()
    assert "javascript:" not in cleaned.lower()
    assert "data:text/html" not in cleaned.lower()
    assert "data:image/png;base64,iVBORw0KGgo=" in cleaned
