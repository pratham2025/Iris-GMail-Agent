"""CLI entrypoint for Gmail login, one-off syncs, and running the dashboard server."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

import uvicorn

from app.config import Settings, ensure_data_dirs
from app.db.database import init_db
from app.db.repository import EmailAgentRepository
from app.ingestor.gmail_playwright import PlaywrightGmailIngestor
from app.pipeline.sync_orchestrator import SyncOrchestrator


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Iris — AI Engineer Email Agent CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("login-gmail", help="Open browser window to sign into Gmail once.")
    sync_parser = sub.add_parser("sync-now", help="Run a single email sync + Ollama triage cycle.")
    sync_parser.add_argument("--mock", action="store_true", help="Use mock AI-engineer email fixtures.")

    top_parser = sub.add_parser("sync-top", help="Scan and label the top N Inbox emails (default 200).")
    top_parser.add_argument("--limit", type=int, default=200, help="Number of top emails to scan.")
    top_parser.add_argument("--mock", action="store_true", help="Use mock AI-engineer email fixtures.")

    serve_parser = sub.add_parser("serve", help="Start the FastAPI dashboard and 6h scheduler.")
    serve_parser.add_argument("--host", default=None)
    serve_parser.add_argument("--port", type=int, default=None)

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

    if args.command == "sync-top":
        if args.mock:
            settings.ingestor_mode = "mock"
        repo = EmailAgentRepository(settings.db_path)
        orchestrator = SyncOrchestrator(settings=settings, repo=repo)
        result = asyncio.run(
            orchestrator.run_sync(
                max_emails=max(1, min(500, args.limit)),
                search_query="in:inbox",
                ignore_time_cutoff=True,
            )
        )
        print(json.dumps(result, indent=2))
        return 0 if result.get("status") == "completed" else 1

    if args.command == "serve":
        host = args.host or settings.host
        port = args.port or settings.port
        uvicorn.run("app.main:app", host=host, port=port, reload=False)
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
