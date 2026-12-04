# Phase 2 — ML Recommender Extension Point

## What goes here (Phase 2 only — DO NOT BUILD in Phase 1)

A trained Buy/Hold/Sell classifier (e.g. RandomForest, XGBoost, LSTM) that replaces
the rule-based heuristic in `app/services/recommender.py`.

## Integration contract

1. Create `app/ml/model.py` with a class `MLRecommender` implementing the same interface:

```python
class MLRecommender:
    MODEL_VERSION = "ml-v1"

    def recommend(self, symbol: str, closes: list[float],
                  sentiment: dict | None = None) -> dict:
        # Load saved model artefact (pickle / joblib / ONNX / torch state dict)
        # Build feature vector: [rsi, macd, macd_hist, price_vs_sma20, ema_cross, sentiment_score]
        # Return same dict shape as RuleBasedRecommender.recommend()
        ...
```

2. Set `RECOMMENDER_BACKEND=ml` in `.env`.

3. In `app/services/recommender.py`, the `get_recommendation()` function reads
   `settings.recommender_backend` and routes to either `RuleBasedRecommender` (default)
   or `MLRecommender`.

## Feature vector (matches Phase 1 indicator output)

| # | Feature          | Range    | Notes                        |
|---|-----------------|----------|------------------------------|
| 0 | RSI              | 0–100    | 14-period Wilder             |
| 1 | MACD             | float    | EMA12 – EMA26                |
| 2 | MACD histogram   | float    | MACD – signal                |
| 3 | Price / SMA20    | ratio    | >1 bullish, <1 bearish       |
| 4 | Price / SMA50    | ratio    | medium-term trend            |
| 5 | EMA12 / EMA26    | ratio    | momentum cross               |
| 6 | Sentiment score  | −1..+1   | FinBERT mean over last 7d    |

## Training data (Phase 2)

- Source: yfinance OHLCV for Nifty 50 + manual labels or forward-return labels
- Label: return over next N days — positive → BUY, negative → SELL, near-zero → HOLD
- Store datasets outside this repo (large files)

## Disclaimer

Any ML model trained on historical data has no guarantee of future performance.
FinAstra is an educational tool and does not provide investment advice.
