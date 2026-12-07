"""
Watchlist router
GET    /api/watchlist
POST   /api/watchlist
DELETE /api/watchlist/{symbol}
PUT    /api/watchlist/reorder
"""
import logging
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.db.session import get_db
from app.db.models.user import User
from app.db.models.watchlist import WatchlistItem
from app.db.models.stock import Stock
from app.routers.deps import get_current_user
from app.services.market_data import fetch_quote
from app.services.recommender import get_recommendation

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/watchlist", tags=["watchlist"])


async def _enrich(item: WatchlistItem, db: Session) -> dict:
    sym = item.symbol
    quote = await run_in_threadpool(fetch_quote, sym)
    stock = db.query(Stock).filter_by(display_symbol=sym).first()
    price = float(quote["price"]) if quote and quote.get("price") else None
    change_pct = float(quote.get("changePct", 0)) if quote else 0

    signal_data = None
    if quote:
        try:
            from app.services.market_data import fetch_history
            candles = await run_in_threadpool(fetch_history, sym, "1M")
            closes = [c["close"] for c in candles if c.get("close")]
            if closes:
                sig = get_recommendation(sym, closes)
                signal_data = {"signal": sig["signal"], "confidence": sig["confidence"]}
        except Exception:
            pass

    return {
        "id":        item.id,
        "symbol":    sym,
        "name":      stock.company_name if stock else sym,
        "sector":    stock.sector if stock else None,
        "addedAt":   item.added_at,
        "price":     price,
        "changePct": change_pct,
        "signal":    signal_data,
    }


@router.get("")
async def get_watchlist(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = db.query(WatchlistItem).filter_by(user_id=current_user.id).order_by(WatchlistItem.position).all()
    result = []
    for item in items:
        result.append(await _enrich(item, db))
    return result


@router.post("")
async def add_to_watchlist(
    body: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    symbol = (body.get("symbol") or "").upper().replace(".NS", "")
    if not symbol:
        raise HTTPException(status_code=400, detail="symbol is required")
    stock = db.query(Stock).filter_by(display_symbol=symbol).first()
    if not stock:
        raise HTTPException(status_code=404, detail=f'Symbol "{symbol}" not found')
    existing = db.query(WatchlistItem).filter_by(user_id=current_user.id, symbol=symbol).first()
    if existing:
        raise HTTPException(status_code=409, detail="Already in watchlist")
    max_pos = db.query(WatchlistItem).filter_by(user_id=current_user.id).count()
    item = WatchlistItem(user_id=current_user.id, symbol=symbol, position=max_pos)
    db.add(item)
    db.commit()
    db.refresh(item)
    return await _enrich(item, db)


@router.delete("/{symbol}", status_code=204)
async def remove_from_watchlist(
    symbol: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    disp = symbol.upper().replace(".NS", "")
    item = db.query(WatchlistItem).filter_by(user_id=current_user.id, symbol=disp).first()
    if not item:
        raise HTTPException(status_code=404, detail="Symbol not in watchlist")
    db.delete(item)
    db.commit()


@router.put("/reorder")
async def reorder_watchlist(
    body: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """body: { order: ["SYM1", "SYM2", ...] }"""
    order = body.get("order", [])
    for pos, sym in enumerate(order):
        db.query(WatchlistItem).filter_by(
            user_id=current_user.id, symbol=sym.upper()
        ).update({"position": pos})
    db.commit()
    return {"message": "Reordered"}
