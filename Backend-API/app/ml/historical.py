"""Expanding-window, next-open to following-open classifier for paper trading."""
import numpy as np
from app.services.indicators import compute_all

CLASSES = ("SELL", "HOLD", "BUY")


def evaluate(candles, articles=(), cost=0.0005):
    rows = sorted({c["time"]: c for c in candles if all(
        np.isfinite(c.get(k) or 0) and (c.get(k) or 0) > 0 for k in ("close", "open")
    )}.values(), key=lambda c: c["time"])
    if len(rows) < 100:
        raise ValueError("At least 100 daily market observations are required")
    close = np.array([r["close"] for r in rows])
    opening = np.array([r["open"] for r in rows])
    volume = np.array([r.get("volume") or 0 for r in rows])
    indicators = compute_all(close.tolist())
    features = []
    for i in range(49, len(rows)):
        recent = close[i-19:i+1]
        timestamp = rows[i]["time"]
        scores = [score for stamp, score in articles if timestamp-604800 < stamp <= timestamp]
        features.append([close[i]/recent.mean()-1, close[i]/close[i-5]-1,
                         close[i]/indicators["sma50"][i]-1, indicators["rsi"][i]/100,
                         close[i]/indicators["ema12"][i]-1, indicators["macd"][2][i]/close[i],
                         volume[i]/max(volume[i-19:i+1].mean(), 1),
                         np.mean(scores) if scores else 0, bool(scores)])
    x = np.asarray(features)
    returns = opening[51:] / opening[50:-1] - 1
    labels = np.where(returns > .005, 2, np.where(returns < -.005, 0, 1))
    confusion = np.zeros((3, 3), dtype=int)
    equity = benchmark = peak = 1.
    drawdown = 0.
    position = 0
    daily = []
    for t in range(32, len(x)):
        train = x[:t-1]  # last known outcome ends at today's open
        scale = np.maximum(train.std(axis=0), 1e-6)
        distance = np.square((train-x[t])/scale).sum(axis=1)
        neighbors = np.argsort(distance)[:11]
        votes = np.bincount(labels[neighbors], minlength=3)
        pred = int(np.flatnonzero(votes == votes.max())[0])
        if t < len(labels):
            confusion[labels[t], pred] += 1
            exposure = 1 if pred==2 else 0 if pred==0 else position
            net = (1-cost*abs(exposure-position))*(1+exposure*returns[t])-1
            daily.append(net)
            equity *= 1+net
            benchmark *= 1+returns[t]
            peak = max(peak, equity)
            drawdown = max(drawdown, 1-equity/peak)
            position = exposure
    diag = confusion.diagonal()
    precision = diag / np.maximum(confusion.sum(axis=0),1)
    recall = diag / np.maximum(confusion.sum(axis=1),1)
    return dict(signal=CLASSES[pred], model="11-neighbour chronological classifier",
                probabilities=dict(zip(CLASSES,(votes/11).tolist())),
                through=rows[-1]["time"], observations=len(rows), evaluated=int(confusion.sum()), class_order=CLASSES,
                confusion_matrix=confusion.tolist(), accuracy=float(diag.sum()/confusion.sum()),
                macro_f1=float(np.mean(2*precision*recall/np.maximum(precision+recall,1e-12))),
                precision=precision.tolist(), recall=recall.tolist(), strategy_return=equity-1,
                benchmark_return=benchmark-1, max_drawdown=drawdown,
                sharpe=float(np.mean(daily)/np.std(daily)*np.sqrt(252)) if np.std(daily)>0 else None)
