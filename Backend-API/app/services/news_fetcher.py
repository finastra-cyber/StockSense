"""
News fetcher — NewsAPI + Google News RSS fallback.
De-duplicates by URL hash, stores in DB, respects rate limits.
"""
import hashlib
import logging
import re
from datetime import datetime, timezone
from typing import Optional
import feedparser
import requests
from app.core.config import get_settings
from app.core.cache import cache_get, cache_set, news_cache

logger = logging.getLogger(__name__)
settings = get_settings()

NEWSAPI_URL = "https://newsapi.org/v2/everything"
GNEWS_RSS   = "https://news.google.com/rss/search?q={query}+stock&hl=en-IN&gl=IN&ceid=IN:en"


def _url_hash(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:64]


def _parse_date(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z", "%a, %d %b %Y %H:%M:%S %z"):
        try:
            dt = datetime.strptime(s, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def _relevance_filter(title: str, company: str, ticker: str) -> bool:
    """Keep article only if it mentions the company or ticker."""
    low = title.lower()
    return (
        ticker.lower().replace(".ns", "") in low
        or any(w.lower() in low for w in company.split()[:2] if len(w) > 2)
    )


def fetch_newsapi(company: str, ticker: str, page_size: int = 10) -> list[dict]:
    if not settings.news_api_key:
        return []
    display = ticker.upper().replace(".NS", "")
    company_name = re.sub(r"\s+(Ltd\.?|Limited)$", "", company, flags=re.IGNORECASE)
    query = company_name or display
    try:
        r = requests.get(
            NEWSAPI_URL,
            params={"q": query, "searchIn": "title", "language": "en", "sortBy": "publishedAt",
                    "pageSize": page_size},
            headers={"X-Api-Key": settings.news_api_key},
            timeout=8,
        )
        if r.status_code != 200:
            logger.warning("NewsAPI %s: HTTP %s", display, r.status_code)
            return []
        arts = r.json().get("articles", [])
        results = []
        for a in arts:
            title = (a.get("title") or "").strip()
            if not title or title == "[Removed]":
                continue
            if not _relevance_filter(title, company, display):
                continue
            results.append({
                "title":        title,
                "source":       a.get("source", {}).get("name") or "",
                "url":          a.get("url") or "",
                "description":  (a.get("description") or "")[:400],
                "published_at": _parse_date(a.get("publishedAt")),
                "provider":     "newsapi",
            })
        return results
    except Exception as exc:
        logger.warning("NewsAPI fetch failed for %s (%s)", display, type(exc).__name__)
        return []


def fetch_gnews_rss(company: str, ticker: str, limit: int = 10) -> list[dict]:
    display = ticker.upper().replace(".NS", "")
    query = re.sub(r"[^\w\s&]", "", f"{display} {company.split()[0]}").replace(" ", "+")
    url = GNEWS_RSS.format(query=query)
    try:
        response = requests.get(url, timeout=8)
        response.raise_for_status()
        feed = feedparser.parse(response.content)
        results = []
        for entry in feed.entries[:limit]:
            title = (entry.get("title") or "").strip()
            if not title:
                continue
            if not _relevance_filter(title, company, display):
                continue
            pub = None
            if entry.get("published"):
                pub = _parse_date(entry["published"])
            results.append({
                "title":        title,
                "source":       entry.get("source", {}).get("title") or "Google News",
                "url":          entry.get("link") or "",
                "description":  (entry.get("summary") or "")[:400],
                "published_at": pub,
                "provider":     "gnews",
            })
        return results
    except Exception as exc:
        logger.warning("GNews RSS failed for %s: %s", display, exc)
        return []


def fetch_and_store(symbol: str, db) -> list:
    """Fetch news for a symbol, de-duplicate, store in DB."""
    from app.db.models.news import NewsArticle

    cached = cache_get(news_cache, symbol)
    if cached is not None:
        return db.query(NewsArticle).filter(NewsArticle.id.in_(cached)).order_by(NewsArticle.published_at.desc()).all()

    # Look up company name
    from app.db.models.stock import Stock
    stock = db.query(Stock).filter(
        (Stock.symbol == symbol) | (Stock.display_symbol == symbol.upper().replace(".NS", ""))
    ).first()
    company = stock.company_name if stock else symbol
    ticker_ns = stock.symbol if stock else symbol

    raw: list[dict] = []
    raw.extend(fetch_newsapi(company, ticker_ns))
    if len(raw) < 5:
        raw.extend(fetch_gnews_rss(company, ticker_ns))

    # De-duplicate by url_hash
    seen: set[str] = set()
    stored = []
    for art in raw:
        if not art.get("url"):
            continue
        h = _url_hash(art["url"])
        if h in seen:
            continue
        seen.add(h)
        existing = db.query(NewsArticle).filter_by(url_hash=h).first()
        if not existing:
            row = NewsArticle(
                symbol=symbol.upper().replace(".NS", ""),
                title=art["title"],
                source=art.get("source"),
                url=art["url"],
                url_hash=h,
                description=art.get("description"),
                published_at=art.get("published_at"),
                provider=art.get("provider", "newsapi"),
            )
            db.add(row)
            try:
                db.flush()
                stored.append(row)
            except Exception:
                db.rollback()
        else:
            stored.append(existing)

    try:
        db.commit()
    except Exception:
        db.rollback()

    cache_set(news_cache, symbol, [article.id for article in stored])
    return stored
