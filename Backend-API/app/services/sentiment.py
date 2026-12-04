"""
FinBERT sentiment analysis.
Loads lazily; API still starts if torch/transformers unavailable.
score = P_positive - P_negative  (range -1..+1)
"""
import logging
import threading
from typing import Optional

logger = logging.getLogger(__name__)

_pipeline = None
_load_lock = threading.Lock()
_load_attempted = False
_available = False
MODEL_VERSION = "ProsusAI/finbert"


def _try_load():
    global _pipeline, _load_attempted, _available
    with _load_lock:
        if _load_attempted:
            return
        _load_attempted = True
        try:
            from transformers import pipeline as hf_pipeline
            _pipeline = hf_pipeline(
                "text-classification",
                model=MODEL_VERSION,
                return_all_scores=True,
                device=-1,   # CPU
                truncation=True,
                max_length=512,
            )
            _available = True
            logger.info("FinBERT loaded successfully.")
        except Exception as exc:
            logger.warning("FinBERT NOT available (%s). Sentiment will be rule-based.", exc)
            _available = False


def is_available() -> bool:
    if not _load_attempted:
        _try_load()
    return _available


def score_texts(texts: list[str]) -> list[dict]:
    """
    Returns list of {label, p_pos, p_neg, p_neu, score}.
    Falls back to neutral zeros if FinBERT unavailable.
    """
    if not is_available():
        return [_neutral() for _ in texts]
    try:
        results = _pipeline(texts, batch_size=8, truncation=True, max_length=512)
        out = []
        for item in results:
            # item is a list of {label, score}
            scores = {d["label"].lower(): d["score"] for d in item}
            p_pos = scores.get("positive", 0.0)
            p_neg = scores.get("negative", 0.0)
            p_neu = scores.get("neutral",  1 - p_pos - p_neg)
            signed = round(p_pos - p_neg, 4)
            label = "positive" if signed > 0.15 else "negative" if signed < -0.15 else "neutral"
            out.append({"label": label, "p_pos": p_pos, "p_neg": p_neg, "p_neu": p_neu, "score": signed})
        return out
    except Exception as exc:
        logger.error("FinBERT inference error: %s", exc)
        return [_neutral() for _ in texts]


def _neutral() -> dict:
    return {"label": "neutral", "p_pos": 0.0, "p_neg": 0.0, "p_neu": 1.0, "score": 0.0}


def score_and_store(articles: list, db) -> list:
    """Score unscored articles, persist to DB, return enriched list."""
    from app.db.models.news import SentimentResult

    unscored = [a for a in articles if not db.query(SentimentResult).filter_by(article_id=a.id).first()]
    if unscored:
        texts = [a.title for a in unscored]
        scored = score_texts(texts)
        for art, s in zip(unscored, scored):
            db.add(SentimentResult(
                article_id=art.id,
                label=s["label"],
                p_pos=s["p_pos"],
                p_neg=s["p_neg"],
                p_neu=s["p_neu"],
                score=s["score"],
                model_version=MODEL_VERSION if is_available() else "rule-based-v0",
            ))
        try:
            db.commit()
        except Exception:
            db.rollback()

    # Attach sentiment to each article
    enriched = []
    for art in articles:
        sr = db.query(SentimentResult).filter_by(article_id=art.id).first()
        art.sentiment = {
            "label": sr.label if sr else "neutral",
            "score": float(sr.score) if sr else 0.0,
            "p_pos": float(sr.p_pos) if sr else 0.0,
            "p_neg": float(sr.p_neg) if sr else 0.0,
            "p_neu": float(sr.p_neu) if sr else 1.0,
        }
        enriched.append(art)
    return enriched


def get_aggregate(articles: list, window_days: int = 7) -> dict:
    """Aggregate sentiment over articles list."""
    from app.core.config import get_settings
    s = get_settings()
    scores = [a.sentiment["score"] for a in articles if hasattr(a, "sentiment") and a.sentiment]
    if not scores:
        return {"mean": 0.0, "positive": 0, "neutral": 0, "negative": 0,
                "total": 0, "overall_label": "neutral", "sentiment_available": is_available()}
    mean = round(sum(scores) / len(scores), 3)
    pos = sum(1 for sc in scores if sc > s.sentiment_pos_threshold)
    neg = sum(1 for sc in scores if sc < s.sentiment_neg_threshold)
    neu = len(scores) - pos - neg
    label = "positive" if mean > s.sentiment_pos_threshold else \
            "negative" if mean < s.sentiment_neg_threshold else "neutral"
    return {
        "mean": mean, "positive": pos, "neutral": neu, "negative": neg,
        "total": len(scores), "overall_label": label,
        "sentiment_available": is_available(), "window_days": window_days,
    }
