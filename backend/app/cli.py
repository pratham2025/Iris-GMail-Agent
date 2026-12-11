"""CLI entrypoint for Gmail login, one-off syncs, server, and desktop tray host."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

import uvicorn

from app.config import Settings, ensure_data_dirs
from app.db.database import init_db
from app.db.repository import EmailAgentRepository
from app.ingestor.gmail_playwright import PlaywrightGmailIngestor
from app.pipeline.sync_orchestrator import SyncOrchestrator


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Iris Email Agent CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("login-gmail", help="Open browser window to sign into Gmail once.")
    sync_parser = sub.add_parser("sync-now", help="Run a single email sync + Ollama triage cycle.")
    sync_parser.add_argument("--mock", action="store_true", help="Use mock AI-engineer email fixtures.")

    serve_parser = sub.add_parser("serve", help="Start the Iris dashboard and 6h scheduler.")
    serve_parser.add_argument("--host", default=None)
    serve_parser.add_argument("--port", type=int, default=None)

    tray_parser = sub.add_parser("tray", help="Run Iris silently in the Windows system tray.")
    tray_parser.add_argument("--host", default=None)
    tray_parser.add_argument("--port", type=int, default=None)

    sub.add_parser("open", help="Ensure Iris background tray is running and open the Iris window.")

    ico_parser = sub.add_parser("export-icon", help="Export the Iris .ico file for shortcuts.")
    ico_parser.add_argument("--out", default="data/iris.ico")

    sub.add_parser("setup-voice", help="Download local offline Kokoro-ONNX female voice models.")

    args = parser.parse_args(argv)
    settings = Settings()
    ensure_data_dirs(settings)
    init_db(settings.db_path)

    if args.command == "login-gmail":
        ingestor = PlaywrightGmailIngestor(
            profile_dir=settings.browser_profile_dir,
            headless=False,
            browser_channel=settings.browser_channel,
        )
        ok = asyncio.run(ingestor.open_login_window())
        print("Gmail session saved successfully." if ok else "Gmail login window closed before completion.")
        return 0 if ok else 1

    if args.command == "sync-now":
        if args.mock:
            settings.ingestor_mode = "mock"
        repo = EmailAgentRepository(settings.db_path)
        orchestrator = SyncOrchestrator(settings=settings, repo=repo)
        result = asyncio.run(orchestrator.run_sync())
        print(json.dumps(result, indent=2))
        return 0 if result.get("status") == "completed" else 1

    if args.command == "serve":
        host = args.host or settings.host
        port = args.port or settings.port
        uvicorn.run("app.main:app", host=host, port=port, reload=False)
        return 0

    if args.command == "tray":
        from app.tray import run_tray_app

        if args.host:
            settings.host = args.host
        if args.port:
            settings.port = args.port
        return run_tray_app(settings)

    if args.command == "open":
        from app.tray import ensure_background_server_and_open

        ensure_background_server_and_open(settings)
        return 0

    if args.command == "export-icon":
        from app.tray import export_iris_ico

        out_path = export_iris_ico(Path(args.out))
        print(f"Exported Iris icon to {out_path}")
        return 0

    if args.command == "setup-voice":
        from app.tts.kokoro_service import download_kokoro_assets

        model_path, voices_path = download_kokoro_assets(settings.tts_dir)
        print(f"Kokoro offline female voice ready:\n  model:  {model_path}\n  voices: {voices_path}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
