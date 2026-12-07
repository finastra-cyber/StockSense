from pydantic import BaseModel
from typing import Optional, List


class IndexQuote(BaseModel):
    symbol: str
    name: str
    price: float
    change: float
    changePct: float
    sparkline: Optional[List[float]] = None


class StockItem(BaseModel):
    symbol: str
    name: str
    sector: Optional[str] = None
    exchange: str
    price: float
    prevClose: float
    change: float
    changePct: float
    volume: Optional[int] = None
    week52High: Optional[float] = None
    week52Low: Optional[float] = None
    sparkData: Optional[List[dict]] = None
    marketCap: Optional[float] = None


class StockDetail(StockItem):
    open: float
    high: float
    low: float
    market_status: str = "CLOSED"
    delayed: bool = True


class OHLCVBar(BaseModel):
    time: int           # Unix timestamp seconds
    open: float
    high: float
    low: float
    close: float
    volume: int


class IndicatorsResponse(BaseModel):
    symbol: str
    sma20: List[Optional[float]]
    sma50: List[Optional[float]]
    ema12: List[Optional[float]]
    ema26: List[Optional[float]]
    rsi: List[Optional[float]]
    macd_line: List[Optional[float]]
    macd_signal: List[Optional[float]]
    macd_histogram: List[Optional[float]]
    timestamps: List[int]
