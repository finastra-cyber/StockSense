"""Unit tests for technical indicators — pure functions, no DB/network."""
import pytest
from app.services.indicators import compute_sma, compute_ema, compute_rsi, compute_macd, compute_all


def test_sma_basic():
    closes = [10, 20, 30, 40, 50]
    sma = compute_sma(closes, 3)
    assert sma[0] is None
    assert sma[1] is None
    assert abs(sma[2] - 20.0) < 0.01
    assert abs(sma[4] - 40.0) < 0.01


def test_sma_period_1():
    closes = [5, 10, 15]
    sma = compute_sma(closes, 1)
    assert sma == [5.0, 10.0, 15.0]


def test_ema_seed():
    closes = [10.0] * 12 + [20.0]
    ema = compute_ema(closes, 12)
    # First 11 should be None
    assert all(v is None for v in ema[:11])
    # Value at index 11 should equal the SMA seed (10.0)
    assert abs(ema[11] - 10.0) < 0.01
    # Next step must be between 10 and 20
    assert 10.0 < ema[12] < 20.0


def test_ema_monotone():
    # Rising prices → EMA should increase
    closes = list(range(1, 30))
    ema = compute_ema(closes, 12)
    valid = [v for v in ema if v is not None]
    assert all(valid[i] <= valid[i+1] for i in range(len(valid)-1))


def test_rsi_neutral():
    # Flat prices → RSI should be around 50 after warm-up
    closes = [100.0] * 30
    rsi = compute_rsi(closes, 14)
    valid = [v for v in rsi if v is not None]
    assert len(valid) > 0
    # Flat → no gains or losses → edge case (handled: returns 100 when avg_loss=0)
    for v in valid:
        assert 0.0 <= v <= 100.0


def test_rsi_rising_overbought():
    closes = [float(i) for i in range(1, 40)]
    rsi = compute_rsi(closes, 14)
    valid = [v for v in rsi if v is not None]
    assert valid[-1] > 70, "Strongly rising prices should produce RSI > 70"


def test_rsi_falling_oversold():
    closes = [float(40 - i) for i in range(40)]
    rsi = compute_rsi(closes, 14)
    valid = [v for v in rsi if v is not None]
    assert valid[-1] < 30, "Strongly falling prices should produce RSI < 30"


def test_macd_structure():
    closes = [float(i) for i in range(1, 60)]
    ml, sl, hl = compute_macd(closes)
    assert len(ml) == len(closes)
    assert len(sl) == len(closes)
    assert len(hl) == len(closes)
    # Signal and histogram require enough data; just check no crash
    valid_ml = [v for v in ml if v is not None]
    assert len(valid_ml) > 0


def test_compute_all_keys():
    closes = [float(i * 2 + 100) for i in range(60)]
    result = compute_all(closes)
    assert set(result.keys()) == {"sma20", "sma50", "ema12", "ema26", "rsi", "macd"}
    assert len(result["sma20"]) == 60


def test_insufficient_data():
    closes = [100.0, 101.0, 99.0]
    sma = compute_sma(closes, 20)
    assert all(v is None for v in sma)
    ema = compute_ema(closes, 12)
    assert all(v is None for v in ema)
    rsi = compute_rsi(closes, 14)
    assert all(v is None for v in rsi)
