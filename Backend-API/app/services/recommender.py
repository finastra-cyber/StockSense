"""
Rule-based recommender (Phase 1).
Phase 2 extension point: swap in MLRecommender via RECOMMENDER_BACKEND setting.
"""
import math
import logging
from typing import Optional
from app.services.indicators import get_latest
from app.core.cache import cache_get, cache_set, reco_cache

logger = logging.getLogger(__name__)
DISCLAIMER = (
    "Educational signal only. Not investment advice. "
    "No accuracy or profit claims are made. "
    "This is a rule-based heuristic, not a trained ML model."
)


def _softmax(scores: list[float]) -> list[float]:
    m = max(scores)
    exps = [math.exp(s - m) for s in scores]
    total = sum(exps)
    return [round(e / total, 4) for e in exps]


class RuleBasedRecommender:
    """
    Votes from: RSI, MACD cross, MACD hist, SMA20 trend,
    SMA50 trend, EMA cross, news sentiment.
    """
    MODEL_VERSION = "rule-based-v0"

    def recommend(self, symbol: str, closes: list[float], sentiment: Optional[dict] = None) -> dict:
        ind = get_latest(closes)
        factors = []
        buy_score = hold_score = sell_score = 0.0

        # 1. RSI
        rsi = ind.get("rsi")
        if rsi is not None:
            if rsi < 30:
                buy_score += 2.0
                factors.append({"name": "RSI", "value": round(rsi, 1), "vote": "BUY",
                                 "explanation": f"RSI {rsi:.1f} is in the oversold zone (<30), suggesting potential upside."})
            elif rsi > 70:
                sell_score += 2.0
                factors.append({"name": "RSI", "value": round(rsi, 1), "vote": "SELL",
                                 "explanation": f"RSI {rsi:.1f} is in the overbought zone (>70), suggesting potential pullback."})
            else:
                hold_score += 1.0
                factors.append({"name": "RSI", "value": round(rsi, 1), "vote": "HOLD",
                                 "explanation": f"RSI {rsi:.1f} is in the neutral zone (30–70), no strong directional signal."})

        # 2. MACD crossover
        macd = ind.get("macd")
        macd_sig = ind.get("macdSignal")
        macd_hist = ind.get("macdHist")
        if macd is not None and macd_sig is not None:
            if macd > macd_sig:
                buy_score += 1.5
                factors.append({"name": "MACD Cross", "value": round(macd - macd_sig, 3), "vote": "BUY",
                                 "explanation": "MACD line is above the signal line — bullish crossover."})
            else:
                sell_score += 1.5
                factors.append({"name": "MACD Cross", "value": round(macd - macd_sig, 3), "vote": "SELL",
                                 "explanation": "MACD line is below the signal line — bearish crossover."})

        # 3. MACD histogram direction
        if macd_hist is not None:
            if macd_hist > 0:
                buy_score += 0.5
                factors.append({"name": "MACD Histogram", "value": round(macd_hist, 3), "vote": "BUY",
                                 "explanation": "Positive histogram means momentum is strengthening upward."})
            else:
                sell_score += 0.5
                factors.append({"name": "MACD Histogram", "value": round(macd_hist, 3), "vote": "SELL",
                                 "explanation": "Negative histogram means momentum is weakening."})

        # 4. Price vs SMA20
        price = ind.get("price")
        sma20 = ind.get("sma20")
        if price and sma20:
            if price > sma20:
                buy_score += 1.0
                factors.append({"name": "SMA 20", "value": round(sma20, 2), "vote": "BUY",
                                 "explanation": f"Price ({price:.2f}) is above SMA20 ({sma20:.2f}) — short-term bullish trend."})
            else:
                sell_score += 1.0
                factors.append({"name": "SMA 20", "value": round(sma20, 2), "vote": "SELL",
                                 "explanation": f"Price ({price:.2f}) is below SMA20 ({sma20:.2f}) — short-term bearish."})

        # 5. Price vs SMA50
        sma50 = ind.get("sma50")
        if price and sma50:
            if price > sma50:
                buy_score += 1.0
                factors.append({"name": "SMA 50", "value": round(sma50, 2), "vote": "BUY",
                                 "explanation": f"Price is above SMA50 — medium-term uptrend intact."})
            else:
                sell_score += 1.0
                factors.append({"name": "SMA 50", "value": round(sma50, 2), "vote": "SELL",
                                 "explanation": f"Price is below SMA50 — medium-term downtrend."})

        # 6. EMA12 vs EMA26
        ema12 = ind.get("ema12")
        ema26 = ind.get("ema26")
        if ema12 and ema26:
            if ema12 > ema26:
                buy_score += 1.0
                factors.append({"name": "EMA Cross", "value": round(ema12 - ema26, 2), "vote": "BUY",
                                 "explanation": "EMA12 above EMA26 — bullish short-term momentum."})
            else:
                sell_score += 1.0
                factors.append({"name": "EMA Cross", "value": round(ema12 - ema26, 2), "vote": "SELL",
                                 "explanation": "EMA12 below EMA26 — bearish short-term momentum."})

        # 7. News sentiment
        if sentiment:
            mean_score = sentiment.get("mean", 0.0)
            if mean_score > 0.15:
                buy_score += 1.5
                factors.append({"name": "News Sentiment", "value": round(mean_score, 3), "vote": "BUY",
                                 "explanation": f"Mean FinBERT sentiment score {mean_score:.2f} is positive, indicating favourable news."})
            elif mean_score < -0.15:
                sell_score += 1.5
                factors.append({"name": "News Sentiment", "value": round(mean_score, 3), "vote": "SELL",
                                 "explanation": f"Mean FinBERT sentiment score {mean_score:.2f} is negative, indicating unfavourable news."})
            else:
                hold_score += 0.5
                factors.append({"name": "News Sentiment", "value": round(mean_score, 3), "vote": "HOLD",
                                 "explanation": "News sentiment is neutral — no strong signal from headlines."})

        total = buy_score + hold_score + sell_score or 1
        probs = _softmax([buy_score, hold_score, sell_score])
        buy_p, hold_p, sell_p = probs
        confidence = max(probs)
        if buy_p >= hold_p and buy_p >= sell_p:
            signal = "BUY"
        elif sell_p >= buy_p and sell_p >= hold_p:
            signal = "SELL"
        else:
            signal = "HOLD"

        reasoning_parts = [f["explanation"] for f in factors]
        reasoning = " ".join(reasoning_parts[:3]) + "..." if len(reasoning_parts) > 3 else " ".join(reasoning_parts)

        return {
            "symbol":       symbol.upper(),
            "signal":       signal,
            "confidence":   round(confidence, 4),
            "probabilities": {"BUY": buy_p, "HOLD": hold_p, "SELL": sell_p},
            "buy":          buy_p,
            "hold":         hold_p,
            "sell":         sell_p,
            "factors":      factors,
            "sentiment":    sentiment,
            "reasoning":    reasoning,
            "model_version": self.MODEL_VERSION,
            "disclaimer":   DISCLAIMER,
        }


_recommender = RuleBasedRecommender()


def get_recommendation(symbol: str, closes: list[float], sentiment: Optional[dict] = None) -> dict:
    key = symbol.upper()
    cached = cache_get(reco_cache, key)
    if cached:
        return cached
    result = _recommender.recommend(symbol, closes, sentiment)
    cache_set(reco_cache, key, result)
    return result
