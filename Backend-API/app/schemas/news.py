from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class ArticleOut(BaseModel):
    id: int
    symbol: Optional[str] = None
    headline: str
    source: Optional[str] = None
    url: str
    summary: Optional[str] = None
    publishedAt: Optional[datetime] = None
    label: str = "neutral"
    score: float = 0.0
    company: Optional[str] = None


class SentimentSummary(BaseModel):
    mean: float
    positive: int
    neutral: int
    negative: int
    total: int
    overall_label: str
    sentiment_available: bool = True
    window_days: int = 7
