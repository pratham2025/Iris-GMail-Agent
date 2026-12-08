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


def test_toast_notifier_wait_uses_windows_dispatcher(monkeypatch) -> None:
    calls: list[dict[str, object]] = []

    def fake_dispatch(*, title: str, message: str, target_url: str, icon_path=None) -> bool:
        calls.append(
            {
                "title": title,
                "message": message,
                "target_url": target_url,
                "icon_path": icon_path,
            }
        )
        return True

    monkeypatch.setattr("app.notifications.toast.sys.platform", "win32")
    monkeypatch.setattr("app.notifications.toast._dispatch_windows_toast", fake_dispatch)
    notifier = ToastNotifier(enabled=True, dashboard_url="http://127.0.0.1:8000")
    assert notifier.send("Test Title", "Test Message", wait=True) is True
    assert len(calls) == 1
    assert calls[0]["title"] == "Test Title"
    assert calls[0]["message"] == "Test Message"
    assert calls[0]["target_url"] == "http://127.0.0.1:8000"

    monkeypatch.setattr("app.notifications.toast._dispatch_windows_toast", lambda **kwargs: False)
    assert notifier.send("Fail Title", "Fail Message", wait=True) is False

    monkeypatch.setattr("app.notifications.toast.sys.platform", "linux")
    assert notifier.send("Linux Skip", "Should skip safely", wait=True) is False
