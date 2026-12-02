"""Unit tests for Windows Desktop Toast notification logic."""

from app.notifications.toast import ToastNotifier


def test_toast_notifier_dispatch_and_disable() -> None:
    sent: list[tuple[str, str, str]] = []
    notifier = ToastNotifier(
        enabled=True,
        dashboard_url="http://127.0.0.1:8000",
        sender_fn=lambda t, m, u: sent.append((t, m, u)),
    )

    ok = notifier.notify_digest_ready(
        critical_count=1,
        important_count=2,
        ai_signal_count=1,
        filtered_count=3,
        top_critical_subject="GPU cluster quota at 98%",
    )
    assert ok is True
    assert len(sent) == 1
    assert "CRITICAL" in sent[0][0]
    assert "GPU cluster quota" in sent[0][1]

    disabled = ToastNotifier(enabled=False, sender_fn=lambda t, m, u: sent.append((t, m, u)))
    assert disabled.notify_needs_login() is False
    assert len(sent) == 1
