"""Market data service — yfinance primary, DB cache fallback."""
import json
import logging
from datetime import datetime, timezone
from typing import Optional
import math

import pandas as pd
import yfinance as yf

from app.core.cache import (
    cache_get, cache_set, quotes_cache, daily_cache,
    intraday_cache, info_cache, indices_cache,
)
from app.services.alpha_daily import daily_bars
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# Map frontend timeframe → (yfinance period, interval)
TF_MAP = {
    "1D":  ("1d",  "5m"),
    "1W":  ("5d",  "30m"),
    "1M":  ("1mo", "1d"),
    "3M":  ("3mo", "1d"),
    "1Y":  ("1y",  "1d"),
    "ALL": ("2y",  "1wk"),
}

INDEX_SYMBOLS = {
    "NIFTY50":   "^NSEI",
    "SENSEX":    "^BSESN",
    "BANKNIFTY": "^NSEBANK",
}


def _normalize_symbol(sym: str) -> str:
    """Add .NS suffix for Indian NSE symbols if missing."""
    s = sym.upper().strip()
    if s.startswith("^"):
        return s
    # Global tickers
    if s in {"AAPL", "MSFT", "GOOGL", "AMZN", "TSLA", "NVDA", "META"}:
        return s
    if "." in s:
        return s
    return s + ".NS"


def _safe_float(v) -> Optional[float]:
    if v is None:
        return None
    try:
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else round(f, 2)
    except (TypeError, ValueError):
        return None


def _safe_int(v) -> Optional[int]:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def get_market_status() -> str:
    """IST market status: OPEN / CLOSED / PRE."""
    from app.utils.time_utils import ist_now
    now = ist_now()
    if now.weekday() >= 5:
        return "CLOSED"
    h, m = now.hour, now.minute
    mins = h * 60 + m
    if 555 <= mins < 930:   # 9:15–15:15
        return "OPEN"
    if 540 <= mins < 555:    # 9:00–9:15
        return "PRE"
    return "CLOSED"


def _alternate_quote(symbol):
    rows = daily_bars(_normalize_symbol(symbol))
    if len(rows) < 2:
        return _serve_stale(symbol)
    last, prior = rows[-1], rows[-2]
    price, prev = last["close"], prior["close"]
    stamp = datetime.fromtimestamp(last["time"], timezone.utc)
    quote = {**last, "symbol": symbol.upper(), "price": price, "prevClose": prev,
             "change": round(price-prev, 2), "changePct": round((price/prev-1)*100, 2),
             "asOf": stamp.isoformat(), "provider": "Alpha Vantage", "delayed": True,
             "stale": (datetime.now(timezone.utc)-stamp).days > 7, "market_status": get_market_status()}
    cache_set(quotes_cache, _normalize_symbol(symbol), quote)
    _save_price_cache(symbol, "quote", quote)
    return quote


def fetch_quote(symbol: str) -> Optional[dict]:
    """Fetch a single quote, using cache first."""
    ns = _normalize_symbol(symbol)
    cached = cache_get(quotes_cache, ns)
    if cached:
        return cached
    try:
        ticker = yf.Ticker(ns)
        hist = ticker.history(period="5d", interval="1d", auto_adjust=True)
        if hist.empty:
            hist = ticker.history(period="5d", interval="1d", auto_adjust=True)
        if hist.empty:
            return _alternate_quote(symbol)

        latest = hist.iloc[-1]
        prev = hist.iloc[-2] if len(hist) >= 2 else latest
        price = _safe_float(latest["Close"])
        prev_close = _safe_float(prev["Close"])
        change = round(price - prev_close, 2) if price and prev_close else 0.0
        change_pct = round((change / prev_close) * 100, 2) if prev_close else 0.0

        info = {}
        try:
            raw = ticker.info or {}
            info = {
                "week52High": _safe_float(raw.get("fiftyTwoWeekHigh")),
                "week52Low":  _safe_float(raw.get("fiftyTwoWeekLow")),
                "marketCap":  _safe_float(raw.get("marketCap")),
            }
        except Exception:
            pass

        result = {
            "symbol":     symbol.upper(),
            "asOf": hist.index[-1].isoformat(),
            "provider": "Yahoo Finance",
            "stale": (datetime.now(timezone.utc).date()-hist.index[-1].date()).days > 7,
            "price":      price,
            "open":       _safe_float(latest.get("Open")),
            "high":       _safe_float(latest.get("High")),
            "low":        _safe_float(latest.get("Low")),
            "prevClose":  prev_close,
            "volume":     _safe_int(latest.get("Volume")),
            "change":     change,
            "changePct":  change_pct,
            "market_status": get_market_status(),
            "delayed":    True,
            **info,
        }
        cache_set(quotes_cache, ns, result)
        _save_price_cache(symbol, "quote", result)
        return result
    except Exception as exc:
        logger.warning("fetch_quote(%s) failed: %s", ns, exc)
        return _alternate_quote(symbol)


def _history_fallback(ns, timeframe):
    limits = {"1M": 22, "3M": 66, "1Y": 252}
    if timeframe not in limits:
        return []
    rows = daily_bars(ns)[-limits[timeframe]:]
    if rows:
        _save_price_cache(ns, timeframe, rows)
        return rows
    return _read_price_cache(ns, timeframe) or []


def fetch_history(symbol: str, timeframe: str = "1M") -> list[dict]:
    """Fetch OHLCV history; returns list of {time, open, high, low, close, volume}."""
    ns = _normalize_symbol(symbol)
    cache_key = f"{ns}:{timeframe}"
    cache_store = intraday_cache if timeframe == "1D" else daily_cache
    cached = cache_get(cache_store, cache_key)
    if cached:
        return cached

    period, interval = TF_MAP.get(timeframe, ("1mo", "1d"))
    try:
        df = yf.download(ns, period=period, interval=interval, auto_adjust=True, progress=False)
        if df.empty:
            return _history_fallback(ns, timeframe)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df.dropna(subset=["Close"])
        records = []
        for ts, row in df.iterrows():
            if hasattr(ts, "timestamp"):
                t = int(ts.timestamp())
            else:
                t = int(pd.Timestamp(ts).timestamp())
            records.append({
                "time":   t,
                "open":   _safe_float(row["Open"]),
                "high":   _safe_float(row["High"]),
                "low":    _safe_float(row["Low"]),
                "close":  _safe_float(row["Close"]),
                "volume": _safe_int(row.get("Volume")),
            })
        if records and timeframe in {"1M", "3M", "1Y"}:
            _save_price_cache(ns, timeframe, records)
        cache_set(cache_store, cache_key, records)
        return records
    except Exception as exc:
        logger.warning("fetch_history(%s, %s) failed: %s", ns, timeframe, exc)
        return _history_fallback(ns, timeframe)


def fetch_index_quotes() -> list[dict]:
    """Fetch NIFTY 50, SENSEX, BANK NIFTY with sparkline."""
    cached = cache_get(indices_cache, "indices")
    if cached:
        return cached
    results = []
    for display, yf_sym in INDEX_SYMBOLS.items():
        try:
            df = yf.download(yf_sym, period="5d", interval="1d", auto_adjust=True, progress=False)
            if df.empty:
                continue
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            df = df.dropna(subset=["Close"])
            closes = [_safe_float(v) for v in df["Close"].values]
            price = closes[-1] if closes else None
            prev = closes[-2] if len(closes) >= 2 else price
            change = round(price - prev, 2) if price and prev else 0.0
            change_pct = round((change / prev) * 100, 2) if prev else 0.0
            results.append({
                "symbol":    display,
                "name":      {"NIFTY50": "Nifty 50", "SENSEX": "BSE Sensex", "BANKNIFTY": "Nifty Bank"}[display],
                "price":     price,
                "change":    change,
                "changePct": change_pct,
                "sparkline": closes[-14:] if len(closes) >= 14 else closes,
            })
        except Exception as exc:
            logger.warning("Index %s failed: %s", yf_sym, exc)
    if results:
        cache_set(indices_cache, "indices", results)
    return results


def fetch_stocks_list(symbols: list[str]) -> list[dict]:
    """Batch fetch quotes for a list of symbols."""
    ns_list = [_normalize_symbol(s) for s in symbols]
    try:
        raw = yf.download(
            " ".join(ns_list), period="5d", interval="1d",
            auto_adjust=True, progress=False, group_by="ticker",
        )
        results = []
        for sym, ns in zip(symbols, ns_list):
            try:
                if len(ns_list) == 1:
                    df = raw
                else:
                    df = raw[ns] if ns in raw.columns.get_level_values(0) else pd.DataFrame()
                if df is None or (hasattr(df, "empty") and df.empty):
                    continue
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                df = df.dropna(subset=["Close"])
                closes = [_safe_float(v) for v in df["Close"].values[-14:]]
                price = closes[-1] if closes else None
                prev = closes[-2] if len(closes) >= 2 else price
                change = round(price - prev, 2) if price and prev else 0.0
                change_pct = round((change / prev) * 100, 2) if prev else 0.0
                results.append({
                    "symbol":    sym.upper().replace(".NS", ""),
                    "price":     price,
                    "prevClose": prev,
                    "change":    change,
                    "changePct": change_pct,
                    "volume":    _safe_int(df["Volume"].iloc[-1]) if "Volume" in df else None,
                    "sparkData": [{"close": c} for c in closes],
                })
            except Exception as e:
                logger.debug("Skip %s: %s", sym, e)
        return results
    except Exception as exc:
        logger.warning("fetch_stocks_list failed: %s", exc)
        return []


def _save_price_cache(symbol: str, interval: str, data: dict | list):
    """Persist to DB price_cache asynchronously (best-effort)."""
    try:
        from app.db.session import SessionLocal
        from app.db.models.stock import PriceCache
        db = SessionLocal()
        try:
            existing = db.query(PriceCache).filter_by(symbol=symbol, interval=interval).first()
            payload = json.dumps(data, default=str)
            if existing:
                existing.payload = payload
                existing.fetched_at = datetime.now(timezone.utc)
            else:
                db.add(PriceCache(symbol=symbol, interval=interval, payload=payload))
            db.commit()
        finally:
            db.close()
    except Exception:
        pass


def _read_price_cache(symbol: str, interval: str):
    """Serve last-known data from price_cache with stale=True flag."""
    try:
        from app.db.session import SessionLocal
        from app.db.models.stock import PriceCache
        db = SessionLocal()
        try:
            row = db.query(PriceCache).filter_by(symbol=symbol, interval=interval).first()
            if row:
                return json.loads(row.payload)
        finally:
            db.close()
    except Exception:
        pass
    return None


def _serve_stale(symbol: str) -> Optional[dict]:
    data = _read_price_cache(symbol, "quote")
    return {**data, "stale": True} if data else None
