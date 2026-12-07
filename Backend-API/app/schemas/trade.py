from pydantic import BaseModel, field_validator
from typing import Optional, Literal
from datetime import datetime


class OrderRequest(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: int
    order_type: str = "MARKET"

    @field_validator("quantity")
    @classmethod
    def qty_positive(cls, v):
        if v <= 0:
            raise ValueError("Quantity must be a positive integer")
        return v

    @field_validator("symbol")
    @classmethod
    def sym_nonempty(cls, v):
        return v.strip().upper()


class HoldingOut(BaseModel):
    symbol: str
    qty: int
    avgPrice: float
    price: float
    value: float
    pnl: float
    pnlPct: float
    sector: Optional[str] = None


class TransactionOut(BaseModel):
    id: int
    symbol: str
    side: str
    qty: int
    price: float
    value: float
    slippage: float = 0.0
    realized_pnl: Optional[float] = None
    timestamp: datetime

    model_config = {"from_attributes": True}


class OrderResponse(BaseModel):
    success: bool
    message: str
    transaction: Optional[TransactionOut] = None
    cash: Optional[float] = None
    holding: Optional[HoldingOut] = None
    market_status: str = "UNKNOWN"
    market_warning: Optional[str] = None


class PortfolioOut(BaseModel):
    cash: float
    invested: float
    current_value: float
    total_value: float
    pnl: float
    pnlPct: float
    holdings: list
    day_change: float = 0.0
    day_change_pct: float = 0.0


class EstimateRequest(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: int


class EstimateResponse(BaseModel):
    symbol: str
    side: str
    quantity: int
    price: float
    slippage_amount: float
    estimated_total: float
    available_cash: Optional[float] = None
    available_quantity: Optional[int] = None
    can_execute: bool
    reason: Optional[str] = None
