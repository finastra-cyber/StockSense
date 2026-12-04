"""
FinAstra FastAPI application factory.
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.errors import (
    http_exception_handler,
    validation_exception_handler,
    generic_exception_handler,
)
from app.core.rate_limit import limiter
from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError

setup_logging()
logger = logging.getLogger(__name__)
settings = get_settings()

_scheduler = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _scheduler
    # ── Startup ──────────────────────────────────────────
    logger.info("FinAstra API starting up…")
    # Init DB tables
    try:
        from app.db.init_db import init_db
        init_db()
    except Exception as exc:
        logger.error("DB init failed: %s", exc)

    # Start background scheduler
    from app.services.scheduler_jobs import setup_scheduler, warmup_cache_job
    _scheduler = setup_scheduler(app)
    if _scheduler:
        _scheduler.start()
        logger.info("Scheduler started.")

    # Warm up caches in background thread
    import threading
    threading.Thread(target=warmup_cache_job, daemon=True).start()

    # Load FinBERT in background (non-blocking)
    def _load_finbert():
        from app.services.sentiment import _try_load
        _try_load()
    threading.Thread(target=_load_finbert, daemon=True).start()

    yield

    # ── Shutdown ─────────────────────────────────────────
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped.")
    logger.info("FinAstra API shut down.")


def create_app() -> FastAPI:
    app = FastAPI(
        title="FinAstra API",
        description=(
            "AI-Powered Stock Market Analysis & Paper Trading Platform. "
            "Educational use only. Not investment advice."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # ── Rate limiter ──────────────────────────────────────
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    # ── CORS ─────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Exception handlers ────────────────────────────────
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, generic_exception_handler)

    # ── Routers (all under /api prefix) ───────────────────
    from app.routers.auth          import router as auth_router
    from app.routers.markets       import router as markets_router
    from app.routers.stocks        import router as stocks_router
    from app.routers.news          import router as news_router
    from app.routers.ai            import router as ai_router
    from app.routers.trade         import router as trade_router
    from app.routers.portfolio     import router as portfolio_router
    from app.routers.watchlist     import router as watchlist_router
    from app.routers.notifications import router as notif_router
    from app.routers.learn         import router as learn_router
    from app.routers.health        import router as health_router

    PREFIX = "/api"
    app.include_router(auth_router,      prefix=PREFIX)
    app.include_router(markets_router,   prefix=PREFIX)
    app.include_router(stocks_router,    prefix=PREFIX)
    app.include_router(news_router,      prefix=PREFIX)
    app.include_router(ai_router,        prefix=PREFIX)
    app.include_router(trade_router,     prefix=PREFIX)
    app.include_router(portfolio_router, prefix=PREFIX)
    app.include_router(watchlist_router, prefix=PREFIX)
    app.include_router(notif_router,     prefix=PREFIX)
    app.include_router(learn_router,     prefix=PREFIX)
    app.include_router(health_router,    prefix=PREFIX)

    # Root → /docs
    @app.get("/", include_in_schema=False)
    async def root():
        return RedirectResponse(url="/docs")

    return app


app = create_app()
