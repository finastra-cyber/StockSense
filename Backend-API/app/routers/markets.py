"""
Markets router
GET /api/markets/indices
GET /api/markets/stocks
GET /api/markets/search?q=
GET /api/markets/overview
"""
import logging
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.db.session import get_db
from app.db.models.stock import Stock
from app.services.market_data import fetch_index_quotes, fetch_stocks_list, fetch_quote

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/markets", tags=["markets"])


def _enrich(stock: Stock, price_map: dict) -> dict:
    sym = stock.display_symbol
    p = price_map.get(sym, {})
    return {
        "symbol":      sym,
        "name":        stock.company_name,
        "sector":      stock.sector,
        "exchange":    stock.exchange,
        "price":       p.get("price"),
        "prevClose":   p.get("prevClose"),
        "change":      p.get("change", 0),
        "changePct":   p.get("changePct", 0),
        "volume":      p.get("volume"),
        "week52High":  p.get("week52High"),
        "week52Low":   p.get("week52Low"),
        "sparkData":   p.get("sparkData", []),
    }


@router.get("/indices")
async def get_indices():
    data = await run_in_threadpool(fetch_index_quotes)
    return data


@router.get("/stocks")
async def get_stocks(db: Session = Depends(get_db)):
    stocks = db.query(Stock).filter_by(active=True, is_index=False).all()
    symbols = [s.display_symbol for s in stocks]
    if not symbols:
        return []
    price_list = await run_in_threadpool(fetch_stocks_list, symbols)
    price_map = {p["symbol"]: p for p in price_list}
    return [_enrich(s, price_map) for s in stocks]


@router.get("/search")
async def search_stocks(q: str = Query("", min_length=1), db: Session = Depends(get_db)):
    if not q.strip():
        return []
    term = f"%{q.strip().upper()}%"
    stocks = (
        db.query(Stock)
        .filter(
            Stock.active == True,
            Stock.is_index == False,
            (Stock.display_symbol.like(term) | Stock.company_name.ilike(f"%{q.strip()}%"))
        )
        .limit(8)
        .all()
    )
    symbols = [s.display_symbol for s in stocks]
    price_list = await run_in_threadpool(fetch_stocks_list, symbols) if symbols else []
    price_map = {p["symbol"]: p for p in price_list}
    return [_enrich(s, price_map) for s in stocks]


@router.get("/overview")
async def get_overview(db: Session = Depends(get_db)):
    indices = await run_in_threadpool(fetch_index_quotes)
    stocks = db.query(Stock).filter_by(active=True, is_index=False).limit(30).all()
    symbols = [s.display_symbol for s in stocks]
    price_list = await run_in_threadpool(fetch_stocks_list, symbols) if symbols else []
    enriched = [_enrich(s, {p["symbol"]: p for p in price_list}) for s in stocks]
    sorted_by_chg = sorted(enriched, key=lambda x: x.get("changePct") or 0, reverse=True)
    return {
        "indices": indices,
        "gainers": sorted_by_chg[:5],
        "losers":  sorted_by_chg[-5:][::-1],
        "most_active": sorted(enriched, key=lambda x: x.get("volume") or 0, reverse=True)[:5],
    }


@router.get("/catalog")
def catalog(db: Session = Depends(get_db)):
    rows = db.query(Stock).filter_by(exchange="NSE", active=True, is_index=False).order_by(Stock.display_symbol)
    return [{"symbol": row.display_symbol, "name": row.company_name} for row in rows]
