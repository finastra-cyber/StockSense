"""Read-only checks through the same origin used by the browser."""
import argparse
import requests


def main():
    parser = argparse.ArgumentParser(description="Check a running StockSense demonstration")
    parser.add_argument("--origin", default="http://127.0.0.1:5180")
    parser.add_argument("--symbol", default="RELIANCE")
    args = parser.parse_args()
    base = args.origin.rstrip("/") + "/api"
    def fetch(path):
        response = requests.get(base + path, timeout=90)
        response.raise_for_status()
        return response.json()

    stock = args.symbol.upper()
    health = fetch("/health")
    print(f"Database: {health['db']}; FinBERT loaded: {health['finbert_loaded']}")
    quote = fetch(f"/stocks/{stock}")
    print(f"{stock}: {quote['price']} on {quote.get('asOf')} from {quote.get('provider')} (cached fallback: {bool(quote.get('stale'))})")
    news = fetch(f"/news/{stock}")
    print(f"Articles: {len(news)}; FinBERT-scored: {sum(bool(n.get('sentiment_available')) for n in news)}")
    model = fetch(f"/ai/historical/{stock}")
    print(f"Market observations: {model['observations']}; evaluated: {model['evaluated']}; macro F1: {model['macro_f1']:.3f}")
    print("VADER comparison:", "available" if "vader_baseline" in model else "unavailable")


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as error:
        raise SystemExit(f"Demo check failed: {error}")
