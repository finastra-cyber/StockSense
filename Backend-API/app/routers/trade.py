"""
Paper trading router
POST /api/trade/order
GET  /api/trade/quote/{symbol}
POST /api/trade/estimate
"""
import logging
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.db.session import get_db
from app.db.models.user import User
from app.routers.deps import get_current_user
from app.schemas.trade import OrderRequest, EstimateRequest
from app.services.trading_engine import execute_order, TradingError
from app.services.market_data import fetch_quote, get_market_status
from app.core.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/trade", tags=["trade"])
settings = get_settings()


@router.post("/order")
async def place_order(
    body: OrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        result = await run_in_threadpool(
            execute_order, current_user.id, body.symbol, body.side, body.quantity, db
        )
        return result
    except TradingError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/quote/{symbol}")
async def trade_quote(symbol: str, current_user: User = Depends(get_current_user)):
    quote = await run_in_threadpool(fetch_quote, symbol)
    if not quote:
        raise HTTPException(status_code=503, detail="Price unavailable")
    return {**quote, "market_status": get_market_status()}


@router.post("/estimate")
async def estimate_order(
    body: EstimateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.trading_engine import ensure_portfolio
    from app.db.models.portfolio import Holding

    quote = await run_in_threadpool(fetch_quote, body.symbol)
    if not quote or not quote.get("price"):
        raise HTTPException(status_code=503, detail="Price unavailable")

    price = float(quote["price"])
    slip = settings.slippage_pct
    exec_price = price * (1 + slip) if body.side == "BUY" else price * (1 - slip)
    total = round(exec_price * body.quantity, 2)
    slip_amt = round(abs(exec_price - price) * body.quantity, 4)

    portfolio = ensure_portfolio(current_user.id, db)
    cash = float(portfolio.virtual_cash)
    holding = db.query(Holding).filter_by(portfolio_id=portfolio.id,
                                           symbol=body.symbol.upper()).first()
    avail_qty = holding.quantity if holding else 0

    can = cash >= total if body.side == "BUY" else avail_qty >= body.quantity
    reason = None
    if not can:
        reason = "Insufficient funds" if body.side == "BUY" else f"Only {avail_qty} shares available"

    return {
        "symbol": body.symbol.upper(), "side": body.side,
        "quantity": body.quantity, "price": round(exec_price, 2),
        "slippage_amount": slip_amt, "estimated_total": total,
        "available_cash": round(cash, 2), "available_quantity": avail_qty,
        "can_execute": can, "reason": reason,
    }
