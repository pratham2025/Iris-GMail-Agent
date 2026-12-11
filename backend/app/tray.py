"""Windows system tray host, standalone app-window launcher, and Iris icon generator."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

import httpx
import uvicorn

from app.config import Settings, ensure_data_dirs
from app.ingestor.gmail_playwright import find_system_chrome_executable

logger = logging.getLogger(__name__)


def configure_background_logging(log_path: Path) -> None:
    """Attach a rotating file logger (essential when running under pythonw.exe)."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    if any(isinstance(h, RotatingFileHandler) for h in root.handlers):
        return
    root.setLevel(logging.INFO)
    handler = RotatingFileHandler(
        str(log_path),
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    root.addHandler(handler)


def create_iris_pil_image(size: int = 128):
    """Load the cropped Iris emblem PNG (fallback to vector emblem if missing)."""
    from PIL import Image, ImageDraw

    logo_png = Path(__file__).resolve().parents[2] / "frontend" / "public" / "iris-logo.png"
    if logo_png.exists():
        with Image.open(logo_png) as src:
            img = src.convert("RGBA")
            if img.size != (size, size):
                img = img.resize((size, size), Image.Resampling.LANCZOS)
            return img

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = max(1, round(size * 0.04))
    radius = round(size * 0.28)
    # Rounded indigo-blue badge
    draw.rounded_rectangle(
        [pad, pad, size - pad - 1, size - pad - 1],
        radius=radius,
        fill=(37, 70, 212, 255),
    )

    # Subtle lower-right violet accent arc inside badge
    cx, cy = size / 2.0, size / 2.0

    # White eye silhouette (approximated cleanly with intersecting/almond polygon + smooth ellipse)
    eye_w = size * 0.72
    eye_h = size * 0.44
    draw.ellipse(
        [cx - eye_w / 2, cy - eye_h / 2, cx + eye_w / 2, cy + eye_h / 2],
        fill=(255, 255, 255, 248),
    )

    # Colored Iris ring
    iris_r = size * 0.19
    draw.ellipse(
        [cx - iris_r, cy - iris_r, cx + iris_r, cy + iris_r],
        fill=(99, 102, 241, 255),
    )

    # Pupil
    pupil_r = size * 0.095
    draw.ellipse(
        [cx - pupil_r, cy - pupil_r, cx + pupil_r, cy + pupil_r],
        fill=(15, 23, 42, 255),
    )

    # Specular glint
    glint_r = max(1.5, size * 0.036)
    gx = cx + size * 0.06
    gy = cy - size * 0.06
    draw.ellipse(
        [gx - glint_r, gy - glint_r, gx + glint_r, gy + glint_r],
        fill=(255, 255, 255, 255),
    )
    return img


def export_iris_ico(dest: Path) -> Path:
    """Export a multi-resolution Windows .ico file for shortcuts."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    img = create_iris_pil_image(256)
    img.save(
        str(dest),
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128)],
    )
    return dest


def is_server_running(host: str, port: int) -> bool:
    """Return True if the local Iris FastAPI server is responding."""
    try:
        resp = httpx.get(f"http://{host}:{port}/api/health", timeout=1.5)
        return resp.status_code == 200
    except Exception:
        return False


def open_iris_app_window(url: str) -> None:
    """Open Iris in a standalone Chrome/Edge `--app` window (fallback to default browser)."""
    exe = find_system_chrome_executable()
    if exe:
        try:
            subprocess.Popen([exe, f"--app={url}"])
            return
        except Exception as exc:
            logger.warning("Failed launching standalone app window via %s: %s", exe, exc)
    webbrowser.open(url)


def _build_app_open_url(host: str, port: int) -> str:
    """Append frontend dist build mtime so Chrome --app bypasses any cached index.html."""
    base_url = f"http://{host}:{port}"
    dist_index = Path(__file__).resolve().parents[2] / "frontend" / "dist" / "index.html"
    if dist_index.exists():
        version = int(dist_index.stat().st_mtime)
        return f"{base_url}/?v={version}"
    return base_url


def ensure_background_server_and_open(settings: Settings) -> None:
    """Ensure Iris tray/server is running in the background, then open the Iris window."""
    ensure_data_dirs(settings)
    if not is_server_running(settings.host, settings.port):
        python_exe = Path(sys.executable)
        pythonw = python_exe.with_name("pythonw.exe")
        launcher = str(pythonw if pythonw.exists() else python_exe)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
            subprocess, "DETACHED_PROCESS", 0
        )
        subprocess.Popen(
            [launcher, "-m", "app.cli", "tray"],
            cwd=str(Path(__file__).resolve().parents[2]),
            creationflags=creationflags,
            close_fds=True,
        )
        for _ in range(30):
            if is_server_running(settings.host, settings.port):
                break
            time.sleep(0.3)
    open_iris_app_window(_build_app_open_url(settings.host, settings.port))


def run_tray_app(settings: Settings) -> int:
    """Start Uvicorn/FastAPI in a background thread and host the Iris system tray icon."""
    import pystray

    ensure_data_dirs(settings)
    configure_background_logging(settings.data_dir / "iris.log")
    url = f"http://{settings.host}:{settings.port}"

    if is_server_running(settings.host, settings.port):
        logger.info("Iris server already running on %s; opening app window.", url)
        open_iris_app_window(_build_app_open_url(settings.host, settings.port))
        return 0

    config = uvicorn.Config(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        log_config=None,
    )
    server = uvicorn.Server(config)

    server_thread = threading.Thread(target=server.run, name="iris-uvicorn", daemon=True)
    server_thread.start()

    # Wait briefly for FastAPI startup
    for _ in range(30):
        if is_server_running(settings.host, settings.port) or not server_thread.is_alive():
            break
        time.sleep(0.25)

    def on_open(icon, item) -> None:  # noqa: ARG001
        open_iris_app_window(_build_app_open_url(settings.host, settings.port))

    def on_open_browser(icon, item) -> None:  # noqa: ARG001
        webbrowser.open(_build_app_open_url(settings.host, settings.port))

    def on_sync_now(icon, item) -> None:  # noqa: ARG001
        def _run() -> None:
            try:
                httpx.post(f"{url}/api/sync/trigger", timeout=300.0)
            except Exception as exc:
                logger.warning("Tray sync trigger failed: %s", exc)

        threading.Thread(target=_run, daemon=True).start()

    def on_quit(icon, item) -> None:  # noqa: ARG001
        server.should_exit = True
        icon.stop()

    tray_icon = pystray.Icon(
        "Iris",
        create_iris_pil_image(64),
        "Iris — Mail Agent",
        menu=pystray.Menu(
            pystray.MenuItem("Open Iris", on_open, default=True),
            pystray.MenuItem("Open in Browser", on_open_browser),
            pystray.MenuItem("Sync Mail Now", on_sync_now),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit Iris", on_quit),
        ),
    )
    logger.info("Iris system tray started on %s", url)
    tray_icon.run()
    server.should_exit = True
    server_thread.join(timeout=5.0)
    return 0
