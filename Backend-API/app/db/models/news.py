from sqlalchemy import Column, Integer, String, DateTime, Enum, Numeric, ForeignKey, Text, func
from app.db.base import Base
import enum


class SentimentLabel(str, enum.Enum):
    positive = "positive"
    negative = "negative"
    neutral = "neutral"


class NewsArticle(Base):
    __tablename__ = "news_articles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(32), nullable=True, index=True)
    title = Column(String(512), nullable=False)
    source = Column(String(128), nullable=True)
    url = Column(String(1024), nullable=False, unique=True)
    url_hash = Column(String(64), nullable=False, unique=True, index=True)
    description = Column(Text, nullable=True)
    published_at = Column(DateTime, nullable=True, index=True)
    fetched_at = Column(DateTime, server_default=func.now())
    provider = Column(String(32), default="newsapi")

    sentiment = None   # populated lazily via join


class SentimentResult(Base):
    __tablename__ = "sentiment_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    article_id = Column(Integer, ForeignKey("news_articles.id", ondelete="CASCADE"), unique=True, nullable=False)
    label = Column(Enum(SentimentLabel), nullable=False)
    p_pos = Column(Numeric(6, 4), nullable=False)
    p_neg = Column(Numeric(6, 4), nullable=False)
    p_neu = Column(Numeric(6, 4), nullable=False)
    score = Column(Numeric(6, 4), nullable=False)   # p_pos - p_neg
    model_version = Column(String(64), default="rule-based-v0")
    scored_at = Column(DateTime, server_default=func.now())
