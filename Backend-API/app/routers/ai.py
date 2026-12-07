"""
AI recommendation router (rule-based Phase 1)
GET /api/ai/recommendation/{symbol}
GET /api/ai/recommendations
GET /api/ai/insights
"""
import logging
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.db.session import get_db
from app.db.models.stock import Stock
from app.db.models.news import NewsArticle, SentimentResult
from app.services.market_data import fetch_history
from app.services.recommender import get_recommendation
from app.services.sentiment import get_aggregate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ai", tags=["ai"])


def _get_sentiment(symbol: str, db: Session) -> dict:
    disp = symbol.upper().replace(".NS", "")
    arts = (
        db.query(NewsArticle)
        .filter(NewsArticle.symbol == disp)
        .order_by(NewsArticle.published_at.desc())
        .limit(20)
        .all()
    )
    for a in arts:
        sr = db.query(SentimentResult).filter_by(article_id=a.id).first()
        a.sentiment = {
            "label": sr.label.value if sr else "neutral",
            "score": float(sr.score) if sr else 0.0,
        } if sr else {"label": "neutral", "score": 0.0}
    return get_aggregate(arts)


def _recommend_symbol(symbol: str, db: Session) -> dict:
    stock = db.query(Stock).filter(
        (Stock.symbol == symbol.upper()) |
        (Stock.display_symbol == symbol.upper().replace(".NS", ""))
    ).first()
    if not stock:
        raise HTTPException(status_code=404, detail=f'Symbol "{symbol}" not found')
    candles = fetch_history(stock.symbol, "3M")
    if not candles:
        raise HTTPException(status_code=503, detail="No historical data available")
    closes = [c["close"] for c in candles if c.get("close")]
    sentiment = _get_sentiment(stock.display_symbol, db)
    return get_recommendation(stock.display_symbol, closes, sentiment)


@router.get("/recommendation/{symbol}")
async def get_rec(symbol: str, db: Session = Depends(get_db)):
    return await run_in_threadpool(_recommend_symbol, symbol, db)


# Alias used by frontend fetchAllRecommendations()
@router.get("/recommendations")
async def all_recs(
    signal: str = Query(None),
    limit: int = Query(25, ge=1, le=50),
    db: Session = Depends(get_db),
):
    stocks = db.query(Stock).filter_by(active=True, is_index=False).limit(limit).all()
    results = []
    for s in stocks:
        try:
            rec = await run_in_threadpool(_recommend_symbol, s.display_symbol, db)
            if signal and rec["signal"] != signal.upper():
                continue
            results.append(rec)
        except Exception as exc:
            logger.debug("Skip %s: %s", s.display_symbol, exc)
    return results


@router.get("/insights")
async def insights(
    signal: str = Query(None),
    limit: int = Query(10, ge=1, le=25),
    db: Session = Depends(get_db),
):
    return await all_recs(signal=signal, limit=limit, db=db)
