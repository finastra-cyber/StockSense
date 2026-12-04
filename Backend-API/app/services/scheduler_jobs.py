"""
APScheduler background jobs.
- Every 30 min: refresh news + sentiment for popular/watchlisted symbols
- Daily after market close: equity snapshot for all portfolios
- Startup: warm cache for indices
"""
import logging
from datetime import datetime, timezone
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

POPULAR_SYMBOLS = [
    "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK",
    "SBIN", "LT", "BHARTIARTL", "TATAMOTORS", "WIPRO",
]


def refresh_news_job():
    """Refresh news + sentiment for popular + watchlisted symbols."""
    try:
        from app.db.session import SessionLocal
        from app.db.models.watchlist import WatchlistItem
        from app.services.news_fetcher import fetch_and_store
        from app.services.sentiment import score_and_store

        db = SessionLocal()
        try:
            watchlisted = [row.symbol for row in db.query(WatchlistItem.symbol).distinct().all()]
            symbols = list(set(POPULAR_SYMBOLS + watchlisted))[:20]
            for sym in symbols:
                try:
                    articles = fetch_and_store(sym, db)
                    score_and_store(articles, db)
                except Exception as e:
                    logger.debug("News refresh skipped for %s: %s", sym, e)
        finally:
            db.close()
    except Exception as exc:
        logger.error("refresh_news_job error: %s", exc)


def daily_snapshot_job():
    """Take equity snapshot for all portfolios after market close."""
    try:
        from app.db.session import SessionLocal
        from app.db.models.portfolio import Portfolio, Holding, EquitySnapshot
        from app.services.market_data import fetch_quote
        from decimal import Decimal

        db = SessionLocal()
        try:
            portfolios = db.query(Portfolio).all()
            now = datetime.now(timezone.utc)
            for p in portfolios:
                try:
                    holdings = db.query(Holding).filter_by(portfolio_id=p.id).all()
                    hval = sum(
                        float(h.quantity) * (float(fetch_quote(h.symbol).get("price", h.avg_buy_price)) if fetch_quote(h.symbol) else float(h.avg_buy_price))
                        for h in holdings
                    )
                    cash = float(p.virtual_cash)
                    snap = EquitySnapshot(
                        portfolio_id=p.id,
                        snapshot_date=now,
                        cash=Decimal(str(cash)),
                        holdings_value=Decimal(str(round(hval, 4))),
                        total_value=Decimal(str(round(cash + hval, 4))),
                    )
                    db.add(snap)
                except Exception as e:
                    logger.debug("Snapshot skipped for portfolio %s: %s", p.id, e)
            db.commit()
            logger.info("Daily snapshots done for %d portfolios.", len(portfolios))
        finally:
            db.close()
    except Exception as exc:
        logger.error("daily_snapshot_job error: %s", exc)


def warmup_cache_job():
    """Warm up index quotes cache at startup."""
    try:
        from app.services.market_data import fetch_index_quotes
        fetch_index_quotes()
        logger.info("Cache warmup: indices loaded.")
    except Exception as exc:
        logger.warning("Cache warmup failed: %s", exc)


def setup_scheduler(app):
    """Attach APScheduler to FastAPI lifespan."""
    if not settings.scheduler_enabled:
        logger.info("Scheduler disabled via SCHEDULER_ENABLED=false")
        return None

    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.interval import IntervalTrigger

    scheduler = BackgroundScheduler()
    scheduler.add_job(refresh_news_job,   IntervalTrigger(minutes=30), id="news_refresh",   replace_existing=True)
    scheduler.add_job(daily_snapshot_job, CronTrigger(hour=16, minute=5), id="daily_snap",  replace_existing=True)
    scheduler.add_job(warmup_cache_job,   "date", run_date=None, id="warmup",               replace_existing=True)
    return scheduler
