from math import sin
import pytest
from app.ml.historical import evaluate


def bars(count):
    return [dict(time=86400*i, open=100+i/10+sin(i), close=101+i/10+sin(i),
                 volume=1000+i) for i in range(count)]


def test_model_uses_only_available_news_and_reports_holdout():
    prices = bars(150)
    baseline = evaluate(prices)
    assert baseline == evaluate(prices, [(prices[-1]["time"]+1, 1)])
    assert baseline["evaluated"] == 150-49-32-2
    assert sum(map(sum, baseline["confusion_matrix"])) == baseline["evaluated"]
    assert sum(baseline["probabilities"].values()) == pytest.approx(1)
    assert 0 <= baseline["max_drawdown"] <= 1


def test_model_declines_short_history():
    with pytest.raises(ValueError, match="100"):
        evaluate(bars(40))
