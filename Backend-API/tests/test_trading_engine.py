"""
Integration tests for the paper trading engine.
Uses in-memory SQLite DB. Each stateful test clears RELIANCE holdings first.
"""
import pytest
from decimal import Decimal
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.db.base import Base
import app.db.models  # noqa


@pytest.fixture(scope="module")
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    sess = Session()
    yield sess
    sess.close()
    engine.dispose()


@pytest.fixture(autouse=True)
def seed_stock(db_session):
    from app.db.models.stock import Stock
    from app.db.models.user import User
    if not db_session.query(Stock).filter_by(symbol="RELIANCE").first():
        db_session.add(Stock(symbol="RELIANCE", display_symbol="RELIANCE",
            company_name="Reliance Industries", sector="Energy",
            exchange="NSE", is_index=False, active=True))
    if not db_session.query(User).filter_by(email="test@test.com").first():
        db_session.add(User(username="Tester", email="test@test.com",
                            password="hashed", is_active=True))
    db_session.commit()


def _uid(db):
    from app.db.models.user import User
    return db.query(User).filter_by(email="test@test.com").first().id


def _mock(sym): return {"price": 2946.0}


import app.services.trading_engine as _te
_te.fetch_quote = _mock


def _clear(db):
    from app.services.trading_engine import ensure_portfolio
    from app.db.models.portfolio import Holding
    p = ensure_portfolio(_uid(db), db)
    db.query(Holding).filter_by(portfolio_id=p.id, symbol="RELIANCE").delete()
    db.commit()


def test_buy_creates_holding(db_session):
    from app.services.trading_engine import execute_order, ensure_portfolio
    from app.db.models.portfolio import Holding
    _clear(db_session)
    uid = _uid(db_session)
    _te.fetch_quote = _mock
    result = execute_order(uid, "RELIANCE", "BUY", 10, db_session)
    assert result["success"] is True
    assert result["transaction"]["qty"] == 10
    p = ensure_portfolio(uid, db_session)
    h = db_session.query(Holding).filter_by(portfolio_id=p.id, symbol="RELIANCE").first()
    assert h is not None and h.quantity == 10


def test_buy_deducts_cash(db_session):
    from app.services.trading_engine import execute_order, ensure_portfolio
    uid = _uid(db_session)
    p = ensure_portfolio(uid, db_session)
    cash_before = float(p.virtual_cash)
    _te.fetch_quote = _mock
    execute_order(uid, "RELIANCE", "BUY", 5, db_session)
    db_session.refresh(p)
    assert float(p.virtual_cash) < cash_before


def test_avg_price_weighted(db_session):
    from app.services.trading_engine import execute_order, ensure_portfolio
    from app.db.models.portfolio import Holding
    _clear(db_session)
    uid = _uid(db_session)
    p = ensure_portfolio(uid, db_session)
    _te.fetch_quote = lambda s: {"price": 100.0}
    execute_order(uid, "RELIANCE", "BUY", 10, db_session)
    _te.fetch_quote = lambda s: {"price": 200.0}
    execute_order(uid, "RELIANCE", "BUY", 10, db_session)
    _te.fetch_quote = _mock
    h = db_session.query(Holding).filter_by(portfolio_id=p.id, symbol="RELIANCE").first()
    avg = float(h.avg_buy_price)
    assert 148.0 < avg < 153.0, f"Expected weighted avg ~150*(1+slip), got {avg}"


def test_sell_reduces_holding(db_session):
    from app.services.trading_engine import execute_order, ensure_portfolio
    from app.db.models.portfolio import Holding
    _clear(db_session)
    uid = _uid(db_session)
    p = ensure_portfolio(uid, db_session)
    _te.fetch_quote = _mock
    execute_order(uid, "RELIANCE", "BUY", 20, db_session)
    h = db_session.query(Holding).filter_by(portfolio_id=p.id, symbol="RELIANCE").first()
    qty_before = h.quantity
    execute_order(uid, "RELIANCE", "SELL", 5, db_session)
    db_session.refresh(h)
    assert h.quantity == qty_before - 5


def test_sell_realized_pnl(db_session):
    from app.services.trading_engine import execute_order, ensure_portfolio
    from app.db.models.portfolio import Holding
    _clear(db_session)
    uid = _uid(db_session)
    ensure_portfolio(uid, db_session)
    _te.fetch_quote = lambda s: {"price": 500.0}
    execute_order(uid, "RELIANCE", "BUY", 5, db_session)
    _te.fetch_quote = lambda s: {"price": 1000.0}
    result = execute_order(uid, "RELIANCE", "SELL", 5, db_session)
    _te.fetch_quote = _mock
    assert result["success"] is True
    pnl = result["transaction"]["realized_pnl"]
    assert pnl is not None and pnl > 0, f"Expected positive PnL, got {pnl}"


def test_insufficient_cash(db_session):
    from app.services.trading_engine import execute_order, ensure_portfolio, TradingError
    uid = _uid(db_session)
    p = ensure_portfolio(uid, db_session)
    p.virtual_cash = Decimal("1.00")
    db_session.commit()
    _te.fetch_quote = lambda s: {"price": 50000.0}
    with pytest.raises(TradingError, match="Insufficient funds"):
        execute_order(uid, "RELIANCE", "BUY", 1000, db_session)
    p.virtual_cash = Decimal("1000000.00")
    db_session.commit()
    _te.fetch_quote = _mock


def test_insufficient_shares(db_session):
    from app.services.trading_engine import execute_order, TradingError
    _clear(db_session)
    uid = _uid(db_session)
    _te.fetch_quote = _mock
    with pytest.raises(TradingError, match="Insufficient shares"):
        execute_order(uid, "RELIANCE", "SELL", 9999, db_session)


def test_invalid_symbol(db_session):
    from app.services.trading_engine import execute_order, TradingError
    uid = _uid(db_session)
    with pytest.raises(TradingError, match="not found"):
        execute_order(uid, "FAKESYM_DOESNOTEXIST", "BUY", 1, db_session)


def test_zero_quantity(db_session):
    from app.services.trading_engine import execute_order, TradingError
    uid = _uid(db_session)
    with pytest.raises(TradingError, match="positive"):
        execute_order(uid, "RELIANCE", "BUY", 0, db_session)


def test_negative_quantity(db_session):
    from app.services.trading_engine import execute_order, TradingError
    uid = _uid(db_session)
    with pytest.raises(TradingError, match="positive"):
        execute_order(uid, "RELIANCE", "BUY", -5, db_session)