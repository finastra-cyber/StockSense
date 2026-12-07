"""
News & sentiment router
GET  /api/news?symbol=&label=&page=&limit=
GET  /api/news/{symbol}
GET  /api/news/sentiment/summary?symbol=
POST /api/news/refresh/{symbol}
"""
import logging
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.db.session import get_db
from app.db.models.user import User
from app.db.models.news import NewsArticle, SentimentResult
from app.routers.deps import get_current_user
from app.services.news_fetcher import fetch_and_store
from app.services.sentiment import score_and_store, get_aggregate, is_available

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/news", tags=["news"])


def _article_out(art: NewsArticle) -> dict:
    sent = art.sentiment or {}
    return {
        "id":          art.id,
        "symbol":      art.symbol,
        "headline":    art.title,
        "sentiment_available": bool(sent.get("available")),
        "source":      art.source,
        "url":         art.url,
        "summary":     art.description,
        "publishedAt": art.published_at,
        "label":       sent.get("label", "neutral"),
        "score":       sent.get("score", 0.0),
        "company":     art.symbol,
    }


def _enrich_from_db(articles: list, db: Session) -> list:
    """Attach existing sentiment rows to article objects."""
    for art in articles:
        if not hasattr(art, "sentiment") or art.sentiment is None:
            sr = db.query(SentimentResult).filter_by(article_id=art.id).first()
            art.sentiment = {
                "available": bool(sr and sr.model_version == "ProsusAI/finbert"),
                "label": sr.label.value if sr else "neutral",
                "score": float(sr.score) if sr else 0.0,
                "p_pos": float(sr.p_pos) if sr else 0.0,
                "p_neg": float(sr.p_neg) if sr else 0.0,
                "p_neu": float(sr.p_neu) if sr else 1.0,
            }
    return articles


@router.get("")
async def list_news(
    symbol: str = Query(None),
    label: str = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    q = db.query(NewsArticle)
    if symbol:
        q = q.filter(NewsArticle.symbol == symbol.upper().replace(".NS", ""))
    articles = q.order_by(NewsArticle.published_at.desc()).offset((page - 1) * limit).limit(limit).all()
    articles = _enrich_from_db(articles, db)
    if label:
        articles = [a for a in articles if (a.sentiment or {}).get("label") == label.lower()]
    return [_article_out(a) for a in articles]


@router.get("/sentiment/summary")
async def sentiment_summary(symbol: str = Query(None), db: Session = Depends(get_db)):
    q = db.query(NewsArticle)
    if symbol:
        q = q.filter(NewsArticle.symbol == symbol.upper().replace(".NS", ""))
    articles = q.order_by(NewsArticle.published_at.desc()).limit(50).all()
    articles = _enrich_from_db(articles, db)
    return get_aggregate(articles)


@router.get("/{symbol}")
async def news_for_symbol(
    symbol: str,
    page: int = Query(1, ge=1),
    limit: int = Query(15, ge=1, le=50),
    db: Session = Depends(get_db),
):
    disp = symbol.upper().replace(".NS", "")
    # Try DB first, then fetch if empty
    existing = (
        db.query(NewsArticle)
        .filter(NewsArticle.symbol == disp)
        .order_by(NewsArticle.published_at.desc())
        .limit(limit)
        .all()
    )
    if not existing:
        existing = await run_in_threadpool(fetch_and_store, disp, db)
        existing = await run_in_threadpool(score_and_store, existing, db)
    else:
        existing = await run_in_threadpool(score_and_store, existing, db)
    return [_article_out(a) for a in existing[: limit]]


@router.post("/refresh/{symbol}", status_code=202)
async def refresh_news(
    symbol: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    disp = symbol.upper().replace(".NS", "")
    articles = await run_in_threadpool(fetch_and_store, disp, db)
    articles = await run_in_threadpool(score_and_store, articles, db)
    return {"message": f"Refreshed {len(articles)} articles for {disp}", "count": len(articles)}
