"""
Technical indicator computations — pure functions, pandas/numpy.
All return lists aligned to the input closes list; None for warm-up periods.
"""
from typing import Optional
import math


def _safe(v) -> Optional[float]:
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return None
    return round(float(v), 4)


def compute_sma(closes: list[float], period: int) -> list[Optional[float]]:
    result: list[Optional[float]] = []
    for i, _ in enumerate(closes):
        if i < period - 1:
            result.append(None)
        else:
            window = closes[i - period + 1: i + 1]
            result.append(_safe(sum(window) / period))
    return result


def compute_ema(closes: list[float], period: int) -> list[Optional[float]]:
    k = 2.0 / (period + 1)
    result: list[Optional[float]] = [None] * len(closes)
    # Seed: SMA of first `period` values
    if len(closes) < period:
        return result
    seed = sum(closes[:period]) / period
    result[period - 1] = _safe(seed)
    ema = seed
    for i in range(period, len(closes)):
        ema = closes[i] * k + ema * (1 - k)
        result[i] = _safe(ema)
    return result


def compute_rsi(closes: list[float], period: int = 14) -> list[Optional[float]]:
    result: list[Optional[float]] = [None] * len(closes)
    if len(closes) < period + 1:
        return result
    gains = losses = 0.0
    for i in range(1, period + 1):
        diff = closes[i] - closes[i - 1]
        if diff >= 0:
            gains += diff
        else:
            losses += abs(diff)
    avg_gain = gains / period
    avg_loss = losses / period
    if avg_loss == 0:
        result[period] = 100.0
    else:
        rs = avg_gain / avg_loss
        result[period] = _safe(100 - 100 / (1 + rs))
    for i in range(period + 1, len(closes)):
        diff = closes[i] - closes[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(diff, 0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-diff, 0)) / period
        if avg_loss == 0:
            result[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            result[i] = _safe(100 - 100 / (1 + rs))
    return result


def compute_macd(
    closes: list[float], fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[list, list, list]:
    ema_fast = compute_ema(closes, fast)
    ema_slow = compute_ema(closes, slow)
    macd_line: list[Optional[float]] = []
    for f, s in zip(ema_fast, ema_slow):
        if f is None or s is None:
            macd_line.append(None)
        else:
            macd_line.append(round(f - s, 4))

    # EMA of MACD line — only over non-None values
    valid_indices = [i for i, v in enumerate(macd_line) if v is not None]
    signal_line: list[Optional[float]] = [None] * len(closes)
    histogram:   list[Optional[float]] = [None] * len(closes)
    if len(valid_indices) >= signal:
        valid_values = [macd_line[i] for i in valid_indices]
        ema_signal = compute_ema(valid_values, signal)
        for j, vi in enumerate(valid_indices):
            if ema_signal[j] is not None:
                signal_line[vi] = ema_signal[j]
                if macd_line[vi] is not None:
                    histogram[vi] = _safe(macd_line[vi] - ema_signal[j])
    return macd_line, signal_line, histogram


def compute_all(closes: list[float]) -> dict:
    return {
        "sma20":         compute_sma(closes, 20),
        "sma50":         compute_sma(closes, 50),
        "ema12":         compute_ema(closes, 12),
        "ema26":         compute_ema(closes, 26),
        "rsi":           compute_rsi(closes, 14),
        "macd":          compute_macd(closes),
    }


def get_latest(closes: list[float]) -> dict:
    ind = compute_all(closes)
    macd_line, signal_line, histogram = ind["macd"]
    last = len(closes) - 1
    return {
        "sma20":       ind["sma20"][last],
        "sma50":       ind["sma50"][last],
        "ema12":       ind["ema12"][last],
        "ema26":       ind["ema26"][last],
        "rsi":         ind["rsi"][last],
        "macd":        macd_line[last],
        "macdSignal":  signal_line[last],
        "macdHist":    histogram[last],
        "price":       closes[last],
    }
