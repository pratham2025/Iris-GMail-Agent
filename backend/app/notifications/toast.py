"""Windows Desktop Toast notifications with AUMID registration and sound fallback."""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)

APP_ID = "Iris"


def ensure_windows_aumid(app_id: str = APP_ID, icon_path: Path | None = None) -> None:
    """Register HKCU AppUserModelId so Windows 10/11 permits WinRT toast banners & audio."""
    if sys.platform != "win32":
        return
    try:
        import winreg

        key_path = rf"SOFTWARE\Classes\AppUserModelId\{app_id}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, app_id)
            winreg.SetValueEx(key, "ShowInSettings", 0, winreg.REG_DWORD, 1)
            if icon_path and icon_path.exists():
                winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, str(icon_path.resolve()))
    except Exception as exc:
        logger.debug("Could not register Windows AUMID %s: %s", app_id, exc)


def _play_windows_chime() -> None:
    """Play a crisp Windows notification sound via winmm/winsound."""
    if sys.platform != "win32":
        return
    try:
        import winsound

        try:
            winsound.PlaySound("MailBeep", winsound.SND_ALIAS | winsound.SND_ASYNC)
        except Exception:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
    except Exception:
        pass


def _show_balloon_fallback(title: str, message: str, icon_path: Path | None = None) -> bool:
    """Fallback tray balloon notification + chime when WinRT Toast lacks package identity."""
    safe_title = title.replace("'", "''")[:60]
    safe_msg = message.replace("'", "''").replace("\n", " ")[:200]
    if icon_path and icon_path.exists():
        icon_expr = f"New-Object System.Drawing.Icon('{str(icon_path.resolve()).replace(chr(39), chr(39)*2)}')"
    else:
        icon_expr = "[System.Drawing.SystemIcons]::Information"

    ps = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "Add-Type -AssemblyName System.Drawing; "
        "$n = New-Object System.Windows.Forms.NotifyIcon; "
        f"$n.Icon = {icon_expr}; "
        "$n.Visible = $true; "
        f"$n.ShowBalloonTip(6000, '{safe_title}', '{safe_msg}', [System.Windows.Forms.ToolTipIcon]::Info); "
        "Start-Sleep -Seconds 6; "
        "$n.Dispose()"
    )
    _play_windows_chime()
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        startupinfo=si,
    )
    return True


def _dispatch_windows_toast(
    *,
    title: str,
    message: str,
    target_url: str,
    icon_path: Path | None = None,
) -> bool:
    """Send a WinRT Toast with Mail chime; fall back to NotifyIcon + chime if WinRT fails."""
    from winotify import Notification, audio

    ensure_windows_aumid(APP_ID, icon_path=icon_path)
    icon_str = str(icon_path.resolve()) if icon_path and icon_path.exists() else ""

    toast = Notification(
        app_id=APP_ID,
        title=title[:120],
        msg=message[:240],
        icon=icon_str,
        duration="short",
    )
    toast.set_audio(audio.Mail, loop=False)
    toast.add_actions(label="Open Iris", launch=target_url)

    actions_xml = "\n".join(toast.actions) if toast.actions else ""
    launch_xml = f'activationType="protocol" launch="{target_url}"' if toast.launch else ""
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null\n"
        "[Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null\n"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null\n"
        '$Template = @"\n'
        f'<toast {launch_xml} duration="short">\n'
        "    <visual>\n"
        '        <binding template="ToastImageAndText02">\n'
        f'            <image id="1" src="{icon_str}" />\n'
        f"            <text id=\"1\"><![CDATA[{toast.title}]]></text>\n"
        f"            <text id=\"2\"><![CDATA[{toast.msg}]]></text>\n"
        "        </binding>\n"
        "    </visual>\n"
        f"    <actions>{actions_xml}</actions>\n"
        f"    {toast.audio}\n"
        "</toast>\n"
        '"@\n'
        "$SerializedXml = New-Object Windows.Data.Xml.Dom.XmlDocument\n"
        "$SerializedXml.LoadXml($Template)\n"
        "$Toast = [Windows.UI.Notifications.ToastNotification]::new($SerializedXml)\n"
        f'$Toast.Tag = "{toast.tag[:60]}"\n'
        f'$Toast.Group = "{APP_ID}"\n'
        f'$Notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("{APP_ID}")\n'
        "$Notifier.Show($Toast);\n"
    )

    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    res = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True,
        text=True,
        timeout=10,
        startupinfo=si,
    )
    if res.returncode == 0:
        # Ensure audible Mail chime plays reliably alongside toast banner
        _play_windows_chime()
        return True

    logger.warning(
        "WinRT Toast failed (rc=%s): %s — falling back to tray balloon + chime",
        res.returncode,
        res.stderr.strip(),
    )
    return _show_balloon_fallback(title, message, icon_path=icon_path)


class ToastNotifier:
    """Sends Windows 10/11 desktop toast alerts with audible chime."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        dashboard_url: str = "http://127.0.0.1:8000",
        icon_path: Path | None = None,
        sender_fn: Callable[[str, str, str], None] | None = None,
    ) -> None:
        self.enabled = enabled
        self.dashboard_url = dashboard_url
        self.icon_path = icon_path
        self._sender_fn = sender_fn

    def send(
        self,
        title: str,
        message: str,
        *,
        launch_url: str | None = None,
        wait: bool = False,
    ) -> bool:
        """Dispatch a Windows Toast notification. Returns True if dispatched."""
        if not self.enabled:
            logger.debug("Toast suppressed (disabled): %s - %s", title, message)
            return False

        target_url = launch_url or self.dashboard_url
        if self._sender_fn is not None:
            self._sender_fn(title, message, target_url)
            return True

        if sys.platform != "win32":
            logger.info("[Toast skipped on %s] %s: %s", sys.platform, title, message)
            return False

        if wait:
            try:
                return _dispatch_windows_toast(
                    title=title,
                    message=message,
                    target_url=target_url,
                    icon_path=self.icon_path,
                )
            except Exception as exc:
                logger.warning("Failed to display Windows Toast notification: %s", exc)
                return False

        def _bg() -> None:
            try:
                _dispatch_windows_toast(
                    title=title,
                    message=message,
                    target_url=target_url,
                    icon_path=self.icon_path,
                )
            except Exception as exc:
                logger.warning("Failed to display Windows Toast notification: %s", exc)

        threading.Thread(target=_bg, name="iris-toast", daemon=True).start()
        return True

    def notify_digest_ready(
        self,
        *,
        critical_count: int,
        important_count: int,
        ai_signal_count: int,
        filtered_count: int,
        top_critical_subject: str | None = None,
    ) -> bool:
        """Notify user after a 6-hour sync finishes."""
        if critical_count > 0:
            title = f"CRITICAL Email Alert ({critical_count} urgent)"
            detail = top_critical_subject or "Action required in your inbox."
            msg = (
                f"{detail}\n"
                f"6h Summary: {critical_count} Critical, {important_count} Important, "
                f"{ai_signal_count} AI Signal ({filtered_count} filtered)."
            )
            return self.send(title, msg)

        if important_count > 0 or ai_signal_count > 0:
            title = "6h Email Digest Ready"
            msg = (
                f"{important_count} Important, {ai_signal_count} AI Signal, "
                f"{filtered_count} filtered out."
            )
            return self.send(title, msg)

        return False

    def notify_needs_login(self) -> bool:
        """Alert user when the persistent Gmail browser session expires."""
        return self.send(
            "Gmail Session Expired",
            "Please open Iris and click the Key icon to sign back in.",
        )
