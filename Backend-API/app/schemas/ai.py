from pydantic import BaseModel
from typing import Optional, List


class Factor(BaseModel):
    name: str
    value: Optional[float] = None
    vote: str           # BUY / HOLD / SELL
    explanation: str


class Probabilities(BaseModel):
    BUY: float
    HOLD: float
    SELL: float


class AIRecommendation(BaseModel):
    symbol: str
    signal: str         # BUY | HOLD | SELL
    confidence: float
    probabilities: Probabilities
    buy: float          # alias for probabilities.BUY — frontend uses these directly
    hold: float
    sell: float
    factors: List[Factor]
    sentiment: Optional[dict] = None
    reasoning: str
    model_version: str = "rule-based-v0"
    disclaimer: str = (
        "Educational signal only. Not investment advice. "
        "No accuracy or profit claims are made."
    )
