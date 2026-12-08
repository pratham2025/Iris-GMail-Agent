"""FastAPI application factory, lifecycle scheduler, and static frontend serving."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.config import Settings, ensure_data_dirs
from app.db.database import init_db
from app.db.repository import EmailAgentRepository
from app.pipeline.sync_orchestrator import SyncOrchestrator
from app.scheduler.jobs import EmailScheduler


def create_app(
    settings: Settings | None = None,
    *,
    enable_scheduler: bool = True,
) -> FastAPI:
    """Create and wire the FastAPI app with SQLite, Orchestrator, and Scheduler."""
    cfg = settings or Settings()
    ensure_data_dirs(cfg)
    init_db(cfg.db_path)

    repo = EmailAgentRepository(cfg.db_path)
    orchestrator = SyncOrchestrator(settings=cfg, repo=repo)

    runtime = repo.get_runtime_settings()
    interval_hours = float(runtime.get("sync_interval_hours", str(cfg.sync_interval_hours)))
    scheduler = (
        EmailScheduler(orchestrator, interval_hours=interval_hours, repo=repo)
        if enable_scheduler
        else None
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if scheduler is not None:
            scheduler.start()
        try:
            yield
        finally:
            if scheduler is not None:
                scheduler.shutdown()

    app = FastAPI(title=cfg.app_name, version="0.1.0", lifespan=lifespan)
    app.state.settings = cfg
    app.state.repo = repo
    app.state.orchestrator = orchestrator
    app.state.scheduler = scheduler

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def no_cache_spa_html(request: Request, call_next):
        response = await call_next(request)
        if request.url.path in ("/", "/index.html") or request.url.path.endswith(".html"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
            response.headers["Pragma"] = "no-cache"
        return response

    app.include_router(api_router)

    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if frontend_dist.exists():
        app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
    else:
        @app.get("/", response_class=HTMLResponse)
        async def frontend_not_built() -> HTMLResponse:
            return HTMLResponse(
                "<h2>Iris frontend bundle not built yet.</h2>"
                "<p>Run <code>npm --prefix frontend install && npm --prefix frontend run build</code> "
                "from the repository root, then refresh this page.</p>"
                "<p>REST API docs are available at <a href='/docs'>/docs</a>.</p>",
                status_code=200,
            )

    return app


app = create_app()
