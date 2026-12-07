from datetime import date, timedelta
from types import SimpleNamespace
from app.services import alpha_daily


def test_alpha_fallback_respects_exchange_identity(monkeypatch):
    symbol = "RELIANCE.NSE"
    prices = {(date(2024,1,1)+timedelta(days=i)).isoformat(): {
        "1. open":"100", "2. high":"105", "3. low":"99", "4. close":"101", "5. volume":"10000"
    } for i in range(100)}
    payload = {"Meta Data":{"2. Symbol":symbol}, "Time Series (Daily)":prices}
    def get(url, params, timeout):
        assert params["symbol"] == symbol
        return SimpleNamespace(raise_for_status=lambda:None, json=lambda:payload)
    monkeypatch.setattr(alpha_daily, "get_settings", lambda: SimpleNamespace(alpha_vantage_key="fixture"))
    monkeypatch.setattr(alpha_daily.requests, "get", get)
    alpha_daily._daily_batch.cache_clear()
    try:
        rows = alpha_daily._daily_batch("RELIANCE.NS", 0)
        assert len(rows) == 100 and rows[0]["time"] < rows[-1]["time"]
        payload["Meta Data"]["2. Symbol"] = "RELIANCE.BSE"
        assert alpha_daily._daily_batch("RELIANCE.NS", 1) == []
    finally:
        alpha_daily._daily_batch.cache_clear()
