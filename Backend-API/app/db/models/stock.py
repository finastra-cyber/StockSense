from sqlalchemy import Column, String, Boolean, DateTime, Text, func
from app.db.base import Base


class Stock(Base):
    __tablename__ = "stocks"

    symbol = Column(String(32), primary_key=True)          # e.g. RELIANCE.NS
    display_symbol = Column(String(32), nullable=False, index=True)   # e.g. RELIANCE
    company_name = Column(String(255), nullable=False)
    exchange = Column(String(32), default="NSE")
    sector = Column(String(64), nullable=True)
    is_index = Column(Boolean, default=False)
    active = Column(Boolean, default=True)


class PriceCache(Base):
    """DB-level fallback cache — serves stale data when yfinance fails."""
    __tablename__ = "price_cache"

    symbol = Column(String(32), primary_key=True)
    interval = Column(String(16), primary_key=True)
    payload = Column(Text, nullable=False)          # JSON blob
    fetched_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
