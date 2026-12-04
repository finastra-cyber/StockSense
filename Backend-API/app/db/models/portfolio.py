from sqlalchemy import (
    Column, Integer, String, Numeric, DateTime, Enum, ForeignKey,
    func, UniqueConstraint, Index,
)
from sqlalchemy.orm import relationship
from app.db.base import Base
import enum


class SideEnum(str, enum.Enum):
    BUY = "BUY"
    SELL = "SELL"


class Portfolio(Base):
    __tablename__ = "portfolios"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    virtual_cash = Column(Numeric(18, 4), default=1_000_000.00, nullable=False)
    initial_capital = Column(Numeric(18, 4), default=1_000_000.00, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    holdings = relationship("Holding", back_populates="portfolio", cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="portfolio", cascade="all, delete-orphan")
    snapshots = relationship("EquitySnapshot", back_populates="portfolio", cascade="all, delete-orphan")


class Holding(Base):
    __tablename__ = "holdings"
    __table_args__ = (UniqueConstraint("portfolio_id", "symbol", name="uq_holding"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    portfolio_id = Column(Integer, ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(32), nullable=False, index=True)
    quantity = Column(Integer, nullable=False, default=0)
    avg_buy_price = Column(Numeric(18, 4), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    portfolio = relationship("Portfolio", back_populates="holdings")


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    portfolio_id = Column(Integer, ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(32), nullable=False, index=True)
    side = Column(Enum(SideEnum), nullable=False)
    price = Column(Numeric(18, 4), nullable=False)
    quantity = Column(Integer, nullable=False)
    total_value = Column(Numeric(18, 4), nullable=False)
    slippage = Column(Numeric(18, 4), default=0)
    realized_pnl = Column(Numeric(18, 4), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), index=True)

    portfolio = relationship("Portfolio", back_populates="transactions")


class EquitySnapshot(Base):
    __tablename__ = "equity_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    portfolio_id = Column(Integer, ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True)
    snapshot_date = Column(DateTime, nullable=False, index=True)
    cash = Column(Numeric(18, 4), nullable=False)
    holdings_value = Column(Numeric(18, 4), nullable=False)
    total_value = Column(Numeric(18, 4), nullable=False)

    portfolio = relationship("Portfolio", back_populates="snapshots")
