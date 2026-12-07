"""
Paper Trading Engine — implements Algorithm 2 from the project spec.
All DB mutations wrapped in a single atomic transaction with row-level lock.
"""
import json
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db.models.portfolio import Portfolio, Holding, Transaction, EquitySnapshot, SideEnum
from app.db.models.notification import Notification
from app.db.models.stock import Stock, PriceCache
from app.services.market_data import fetch_quote, get_market_status
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

MAX_QTY = 10_000   # configurable guard


class TradingError(Exception):
    pass


def _normalize_sym(sym: str) -> str:
    return sym.upper().strip()


def _display_sym(sym: str) -> str:
    return sym.upper().replace(".NS", "").strip()


def ensure_portfolio(user_id: int, db: Session) -> Portfolio:
    """Get or lazily create portfolio for a user."""
    p = db.query(Portfolio).filter_by(user_id=user_id).first()
    if not p:
        p = Portfolio(
            user_id=user_id,
            virtual_cash=Decimal(str(settings.initial_capital)),
            initial_capital=Decimal(str(settings.initial_capital)),
        )
        db.add(p)
        db.commit()
        db.refresh(p)
    return p


def execute_order(user_id: int, symbol: str, side: str, quantity: int, db: Session) -> dict:
    """
    Execute a paper trade order atomically.
    Returns dict with transaction, updated cash, updated holding.
    Raises TradingError on any validation failure.
    """
    side = side.upper()
    display = _display_sym(symbol)

    # --- Validate inputs ---
    if side not in ("BUY", "SELL"):
        raise TradingError("side must be BUY or SELL")
    if quantity <= 0:
        raise TradingError("Quantity must be a positive integer")
    if quantity > MAX_QTY:
        raise TradingError(f"Quantity exceeds maximum allowed ({MAX_QTY})")

    # --- Validate symbol exists in universe ---
    stock = db.query(Stock).filter(
        (Stock.symbol == symbol.upper()) |
        (Stock.display_symbol == display)
    ).first()
    if not stock:
        raise TradingError(f'Symbol "{display}" not found in the trading universe')

    if not stock.active or stock.is_index or stock.exchange != "NSE":
        raise TradingError("This INR account supports NSE equities only")

    # --- Fetch server-side price ---
    yf_sym = stock.symbol
    quote = fetch_quote(yf_sym)
    if not quote or quote.get("stale") or not quote.get("price"):
        raise TradingError(f"Cannot fetch live price for {display}. Please try again.")

    raw_price = float(quote["price"])
    slippage_mult = settings.slippage_pct
    if side == "BUY":
        exec_price = raw_price * (1 + slippage_mult)
    else:
        exec_price = raw_price * (1 - slippage_mult)
    exec_price = round(exec_price, 2)
    slippage_amt = round(abs(exec_price - raw_price) * quantity, 4)
    order_value = round(exec_price * quantity, 4)

    market_status = get_market_status()
    market_warning = None
    if market_status != "OPEN":
        market_warning = "Market is currently closed. Order placed at last available price."

    # --- Atomic DB transaction with portfolio row lock ---
    try:
        try:
            _dialect = db.get_bind().dialect.name
        except Exception:
            _dialect = "sqlite"
        if _dialect == "sqlite":
            db.execute(text("BEGIN IMMEDIATE"))
        if _dialect == "mysql":
            db.execute(text("SELECT id FROM portfolios WHERE user_id = :uid FOR UPDATE"), {"uid": user_id})
        portfolio = db.query(Portfolio).filter_by(user_id=user_id).first()
        if not portfolio:
            portfolio = Portfolio(
                user_id=user_id,
                virtual_cash=Decimal(str(settings.initial_capital)),
                initial_capital=Decimal(str(settings.initial_capital)),
            )
            db.add(portfolio)
            db.flush()

        cash = float(portfolio.virtual_cash)

        if side == "BUY":
            if cash < order_value:
                raise TradingError(
                    f"Insufficient funds. Need {order_value:,.2f} but have {cash:,.2f}"
                )
            new_cash = cash - order_value

            # Upsert holding
            holding = db.query(Holding).filter_by(
                portfolio_id=portfolio.id, symbol=display
            ).first()
            if holding:
                old_qty   = holding.quantity
                old_avg   = float(holding.avg_buy_price)
                new_qty   = old_qty + quantity
                new_avg   = (old_qty * old_avg + quantity * exec_price) / new_qty
                holding.quantity      = new_qty
                holding.avg_buy_price = Decimal(str(round(new_avg, 4)))
            else:
                holding = Holding(
                    portfolio_id=portfolio.id,
                    symbol=display,
                    quantity=quantity,
                    avg_buy_price=Decimal(str(exec_price)),
                )
                db.add(holding)
                db.flush()

            realized_pnl = None

        else:  # SELL
            holding = db.query(Holding).filter_by(
                portfolio_id=portfolio.id, symbol=display
            ).first()
            if not holding or holding.quantity < quantity:
                have = holding.quantity if holding else 0
                raise TradingError(
                    f"Insufficient shares. You hold {have} share(s) of {display}"
                )

            realized_pnl = round((exec_price - float(holding.avg_buy_price)) * quantity, 4)
            new_cash = cash + order_value
            new_qty  = holding.quantity - quantity
            if new_qty == 0:
                db.delete(holding)
                holding = None
            else:
                holding.quantity = new_qty
            db.flush()

        # Update cash
        portfolio.virtual_cash = Decimal(str(round(new_cash, 4)))
        portfolio.updated_at = datetime.now(timezone.utc)

        # Record transaction
        tx = Transaction(
            portfolio_id=portfolio.id,
            symbol=display,
            side=SideEnum(side),
            price=Decimal(str(exec_price)),
            quantity=quantity,
            total_value=Decimal(str(order_value)),
            slippage=Decimal(str(slippage_amt)),
            realized_pnl=Decimal(str(realized_pnl)) if realized_pnl is not None else None,
            created_at=datetime.now(timezone.utc),
        )
        db.add(tx)

        # Equity snapshot
        holdings_rows = db.query(Holding).filter_by(portfolio_id=portfolio.id).all()
        symbols = {h.symbol for h in holdings_rows}
        cached = db.query(PriceCache).filter(PriceCache.interval == "quote",
            PriceCache.symbol.in_(symbols | {s + ".NS" for s in symbols})).order_by(PriceCache.fetched_at)
        prices = {}
        for row in cached:
            price = json.loads(row.payload).get("price")
            if price:
                prices[_display_sym(row.symbol)] = float(price)
        prices[display] = raw_price
        holdings_value = sum(h.quantity * prices.get(h.symbol, float(h.avg_buy_price)) for h in holdings_rows)
        snap = EquitySnapshot(
            portfolio_id=portfolio.id,
            snapshot_date=datetime.now(timezone.utc),
            cash=Decimal(str(new_cash)),
            holdings_value=Decimal(str(holdings_value)),
            total_value=Decimal(str(new_cash + holdings_value)),
        )
        db.add(snap)

        # Notification
        notif = Notification(
            user_id=user_id,
            type="trade_executed",
            message=f"{side} {quantity} {display} @ {exec_price:.2f} executed.",
        )
        db.add(notif)

        db.commit()
        db.refresh(tx)

        holding_out = None
        if holding:
            db.refresh(holding)
            holding_out = {
                "symbol":   display,
                "qty":      holding.quantity,
                "avgPrice": float(holding.avg_buy_price),
                "price":    raw_price,
                "value":    float(holding.quantity) * raw_price,
                "pnl":      (raw_price - float(holding.avg_buy_price)) * holding.quantity,
                "pnlPct":   ((raw_price / float(holding.avg_buy_price)) - 1) * 100,
            }

        return {
            "success": True,
            "message": f"{side} order executed: {quantity} {display} @ {exec_price:.2f}",
            "transaction": {
                "id":           tx.id,
                "symbol":       tx.symbol,
                "side":         tx.side.value,
                "qty":          tx.quantity,
                "price":        float(tx.price),
                "value":        float(tx.total_value),
                "slippage":     float(tx.slippage),
                "realized_pnl": float(tx.realized_pnl) if tx.realized_pnl else None,
                "timestamp":    tx.created_at,
            },
            "cash":           round(new_cash, 2),
            "holding":        holding_out,
            "market_status":  market_status,
            "market_warning": market_warning,
        }

    except TradingError:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.error("execute_order failed: %s", exc, exc_info=True)
        raise TradingError(f"Order failed: {exc}")


def get_portfolio_summary(user_id: int, db: Session) -> dict:
    portfolio = ensure_portfolio(user_id, db)
    holdings_rows = db.query(Holding).filter_by(portfolio_id=portfolio.id).all()
    cash = float(portfolio.virtual_cash)
    invested = 0.0
    current = 0.0
    holdings_out = []

    for h in holdings_rows:
        quote = fetch_quote(h.symbol)
        live_price = float(quote["price"]) if quote and quote.get("price") else float(h.avg_buy_price)
        avg = float(h.avg_buy_price)
        val = live_price * h.quantity
        pnl = (live_price - avg) * h.quantity
        pnl_pct = ((live_price / avg) - 1) * 100 if avg else 0
        invested += avg * h.quantity
        current += val
        holdings_out.append({
            "symbol":   h.symbol,
            "qty":      h.quantity,
            "avgPrice": avg,
            "price":    live_price,
            "valuation_source": ("cost basis" if not quote or not quote.get("price") else
                                 "cached price" if quote.get("stale") else "market price"),
            "value":    round(val, 2),
            "pnl":      round(pnl, 2),
            "pnlPct":   round(pnl_pct, 2),
        })

    total = cash + current
    pnl = current - invested
    pnl_pct = (pnl / invested * 100) if invested else 0

    return {
        "cash":          round(cash, 2),
        "invested":      round(invested, 2),
        "current_value": round(current, 2),
        "total_value":   round(total, 2),
        "pnl":           round(pnl, 2),
        "pnlPct":        round(pnl_pct, 2),
        "holdings":      holdings_out,
        "day_change":    0.0,
        "day_change_pct": 0.0,
    }


def compute_metrics(snapshots: list) -> dict:
    """Sharpe ratio, max drawdown, total return from equity snapshots."""
    if len(snapshots) < 2:
        return {"total_return": 0.0, "sharpe": None, "max_drawdown": 0.0}

    values = [float(s.total_value) for s in snapshots]
    initial = values[0]
    final   = values[-1]
    total_return = round((final - initial) / initial * 100, 2) if initial else 0.0

    # Daily returns
    returns = [(values[i] - values[i-1]) / values[i-1] for i in range(1, len(values)) if values[i-1]]

    sharpe = None
    if len(returns) >= 5:
        import statistics
        mean_r = statistics.mean(returns)
        std_r  = statistics.stdev(returns) if len(returns) >= 2 else 0
        if std_r > 0:
            sharpe = round((mean_r * 252) / (std_r * (252 ** 0.5)), 2)

    # Max drawdown
    peak = values[0]
    max_dd = 0.0
    for v in values:
        peak = max(peak, v)
        dd = (peak - v) / peak * 100 if peak else 0
        max_dd = max(max_dd, dd)

    return {
        "total_return": total_return,
        "sharpe":       sharpe,
        "max_drawdown": round(max_dd, 2),
    }
