"""Daily OHLCV fallback. Keep exchange identity and provider trading dates."""
from datetime import datetime, timezone
from functools import lru_cache
from time import monotonic
import math
import requests

from app.core.config import get_settings


@lru_cache(maxsize=128)
def _daily_batch(symbol, bucket):
    key = get_settings().alpha_vantage_key
    if not key or symbol.startswith("^"):
        return []
    provider_symbol = symbol[:-3] + ".NSE" if symbol.endswith(".NS") else symbol
    try:
        response = requests.get("https://www.alphavantage.co/query", params={
            "function": "TIME_SERIES_DAILY", "symbol": provider_symbol,
            "outputsize": "compact", "apikey": key,
        }, timeout=6)
        response.raise_for_status()
        data = response.json()
        if data.get("Meta Data", {}).get("2. Symbol", "").upper() != provider_symbol:
            return []
        rows = []
        for day, values in sorted(data.get("Time Series (Daily)", {}).items()):
            prices = [float(values[k]) for k in ("1. open","2. high","3. low","4. close")]
            if not all(math.isfinite(p) and p > 0 for p in prices):
                continue
            rows.append(dict(time=int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()),
                             open=prices[0], high=prices[1], low=prices[2], close=prices[3],
                             volume=int(values["5. volume"])))
        return rows
    except (requests.RequestException, KeyError, ValueError, TypeError):
        return []


def daily_bars(symbol):
    return _daily_batch(symbol, int(monotonic() // 900))
