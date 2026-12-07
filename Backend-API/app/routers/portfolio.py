"""
Portfolio / Transactions / Account router
GET  /api/portfolio
GET  /api/portfolio/performance?range=
GET  /api/portfolio/allocation
GET  /api/transactions?side=&symbol=&from=&to=&page=&limit=
GET  /api/transactions/export  (CSV download)
POST /api/account/reset
"""
import csv
import io
import logging
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, Query, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.db.session import get_db
from app.db.models.user import User
from app.db.models.portfolio import Portfolio, Holding, Transaction, EquitySnapshot, SideEnum
from app.routers.deps import get_current_user
from app.services.trading_engine import ensure_portfolio, get_portfolio_summary, compute_metrics
from app.core.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["portfolio"])
settings = get_settings()


# ── Portfolio ──────────────────────────────────────────────────────────────
@router.get("/portfolio")
async def get_portfolio(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    summary = await run_in_threadpool(get_portfolio_summary, current_user.id, db)
    return summary


@router.get("/portfolio/performance")
async def portfolio_performance(
    range: str = Query("3M"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    portfolio = ensure_portfolio(current_user.id, db)
    snaps = (
        db.query(EquitySnapshot)
        .filter_by(portfolio_id=portfolio.id)
        .order_by(EquitySnapshot.snapshot_date.asc())
        .all()
    )
    # Multiple fills on a day contribute a single closing observation.
    last_by_day = {snap.snapshot_date.date(): snap for snap in snaps}
    snaps = list(last_by_day.values())
    metrics = compute_metrics(snaps)
    equity_curve = [
        {
            "date": s.snapshot_date.strftime("%b %d"),
            "value": round(float(s.total_value), 2),
        }
        for s in snaps
    ]
    # Add live point
    from app.services.trading_engine import get_portfolio_summary
    live = await run_in_threadpool(get_portfolio_summary, current_user.id, db)
    equity_curve.append({"date": "Now", "value": live["total_value"]})

    return {
        "equity_curve": equity_curve,
        "total_return": round((live["total_value"]/float(portfolio.initial_capital)-1)*100, 2),
        "sharpe":       metrics["sharpe"],
        "max_drawdown": metrics["max_drawdown"],
    }


@router.get("/portfolio/allocation")
async def portfolio_allocation(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    portfolio = ensure_portfolio(current_user.id, db)
    holdings = db.query(Holding).filter_by(portfolio_id=portfolio.id).all()
    from app.services.market_data import fetch_quote
    from app.db.models.stock import Stock

    by_stock = []
    by_sector: dict = {}
    total_val = 0.0

    for h in holdings:
        quote = await run_in_threadpool(fetch_quote, h.symbol)
        price = float(quote["price"]) if quote and quote.get("price") else float(h.avg_buy_price)
        val = price * h.quantity
        total_val += val
        stock = db.query(Stock).filter_by(display_symbol=h.symbol).first()
        sector = stock.sector if stock else "Other"
        by_stock.append({"symbol": h.symbol, "value": round(val, 2), "sector": sector})
        by_sector[sector] = by_sector.get(sector, 0) + val

    for item in by_stock:
        item["weight"] = round(item["value"] / total_val * 100, 2) if total_val else 0

    sector_list = [
        {"sector": k, "value": round(v, 2), "weight": round(v / total_val * 100, 2) if total_val else 0}
        for k, v in by_sector.items()
    ]
    return {"by_stock": by_stock, "by_sector": sector_list, "total_value": round(total_val, 2)}


# ── Transactions ──────────────────────────────────────────────────────────
@router.get("/transactions")
async def list_transactions(
    side: str = Query(None),
    symbol: str = Query(None),
    from_date: str = Query(None, alias="from"),
    to_date: str = Query(None, alias="to"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    sort: str = Query("desc"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    portfolio = ensure_portfolio(current_user.id, db)
    q = db.query(Transaction).filter_by(portfolio_id=portfolio.id)
    if side:
        try:
            q = q.filter(Transaction.side == SideEnum(side.upper()))
        except ValueError:
            pass
    if symbol:
        q = q.filter(Transaction.symbol == symbol.upper().replace(".NS", ""))
    if from_date:
        try:
            q = q.filter(Transaction.created_at >= datetime.fromisoformat(from_date))
        except ValueError:
            pass
    if to_date:
        try:
            q = q.filter(Transaction.created_at <= datetime.fromisoformat(to_date))
        except ValueError:
            pass
    order = Transaction.created_at.desc() if sort == "desc" else Transaction.created_at.asc()
    txs = q.order_by(order).offset((page - 1) * limit).limit(limit).all()
    return [
        {
            "id":           t.id,
            "symbol":       t.symbol,
            "side":         t.side.value,
            "qty":          t.quantity,
            "price":        float(t.price),
            "value":        float(t.total_value),
            "slippage":     float(t.slippage),
            "realized_pnl": float(t.realized_pnl) if t.realized_pnl else None,
            "timestamp":    t.created_at,
        }
        for t in txs
    ]


@router.get("/transactions/export")
async def export_transactions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    portfolio = ensure_portfolio(current_user.id, db)
    txs = (
        db.query(Transaction)
        .filter_by(portfolio_id=portfolio.id)
        .order_by(Transaction.created_at.desc())
        .all()
    )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Symbol", "Side", "Qty", "Price", "Total", "Slippage", "Realized P&L", "Date"])
    for t in txs:
        writer.writerow([
            t.id, t.symbol, t.side.value, t.quantity,
            float(t.price), float(t.total_value),
            float(t.slippage),
            float(t.realized_pnl) if t.realized_pnl else "",
            t.created_at.isoformat() if t.created_at else "",
        ])
    output.seek(0)
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=transactions.csv"},
    )


# ── Account Reset ──────────────────────────────────────────────────────────
@router.post("/account/reset")
async def reset_account(
    body: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not body.get("confirm"):
        raise HTTPException(status_code=400, detail="Pass { confirm: true } to reset your account")
    portfolio = ensure_portfolio(current_user.id, db)
    db.query(Holding).filter_by(portfolio_id=portfolio.id).delete()
    db.query(Transaction).filter_by(portfolio_id=portfolio.id).delete()
    db.query(EquitySnapshot).filter_by(portfolio_id=portfolio.id).delete()
    portfolio.virtual_cash = Decimal(str(settings.initial_capital))
    portfolio.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Account reset to initial capital", "success": True,
            "cash": settings.initial_capital}
