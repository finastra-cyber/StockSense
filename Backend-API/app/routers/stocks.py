"""
Stocks router
GET /api/stocks?search=&sector=&page=&limit=&sort=
GET /api/stocks/search?q=
GET /api/stocks/{symbol}/quote
GET /api/stocks/{symbol}/history?tf=
GET /api/stocks/{symbol}/indicators?range=
GET /api/stocks/{symbol}   (alias for quote — frontend calls this)
"""
import logging
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.db.session import get_db
from app.db.models.stock import Stock
from app.services.market_data import fetch_quote, fetch_history, _normalize_symbol
from app.services.indicators import compute_all

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/stocks", tags=["stocks"])


def _resolve_stock(symbol: str, db: Session) -> Stock:
    disp = symbol.upper().replace(".NS", "")
    stock = db.query(Stock).filter(
        (Stock.symbol == symbol.upper()) | (Stock.display_symbol == disp)
    ).first()
    if not stock:
        raise HTTPException(status_code=404, detail=f'Symbol "{disp}" not found')
    return stock


@router.get("/search")
async def search(q: str = Query("", min_length=1), db: Session = Depends(get_db)):
    term = f"%{q.strip()}%"
    rows = (
        db.query(Stock)
        .filter(
            Stock.active == True,
            (Stock.display_symbol.ilike(term) | Stock.company_name.ilike(term))
        )
        .limit(8)
        .all()
    )
    result = []
    for s in rows:
        quote = await run_in_threadpool(fetch_quote, s.display_symbol)
        result.append({
            "symbol": s.display_symbol,
            "name":   s.company_name,
            "sector": s.sector,
            "price":  quote.get("price") if quote else None,
        })
    return result


@router.get("/{symbol}/quote")
async def get_quote(symbol: str, db: Session = Depends(get_db)):
    stock = _resolve_stock(symbol, db)
    quote = await run_in_threadpool(fetch_quote, stock.symbol)
    if not quote:
        raise HTTPException(status_code=503, detail="Price data unavailable")
    return {**quote, "symbol": stock.display_symbol, "name": stock.company_name,
            "sector": stock.sector, "exchange": stock.exchange,
            "tradable": stock.active and not stock.is_index and stock.exchange == "NSE"}


@router.get("/{symbol}/history")
async def get_history(symbol: str, tf: str = Query("1M"), db: Session = Depends(get_db)):
    stock = _resolve_stock(symbol, db)
    candles = await run_in_threadpool(fetch_history, stock.symbol, tf)
    return candles


@router.get("/{symbol}/indicators")
async def get_indicators(symbol: str, tf: str = Query("3M"), db: Session = Depends(get_db)):
    stock = _resolve_stock(symbol, db)
    candles = await run_in_threadpool(fetch_history, stock.symbol, tf)
    if not candles:
        raise HTTPException(status_code=503, detail="No data to compute indicators")
    closes = [c["close"] for c in candles if c.get("close")]
    ind = compute_all(closes)
    ml, sl, hl = ind["macd"]
    timestamps = [c["time"] for c in candles]
    return {
        "symbol":         stock.display_symbol,
        "sma20":          ind["sma20"],
        "sma50":          ind["sma50"],
        "ema12":          ind["ema12"],
        "ema26":          ind["ema26"],
        "rsi":            ind["rsi"],
        "macd_line":      ml,
        "macd_signal":    sl,
        "macd_histogram": hl,
        "timestamps":     timestamps,
    }


# Alias — frontend calls GET /api/stocks/{symbol}
@router.get("/{symbol}")
async def get_stock_detail(symbol: str, db: Session = Depends(get_db)):
    return await get_quote(symbol, db)
