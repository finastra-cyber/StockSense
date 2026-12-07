"""pytest configuration — silence noisy startup logs during tests."""
import logging
logging.getLogger("app.services.sentiment").setLevel(logging.CRITICAL)
logging.getLogger("apscheduler").setLevel(logging.CRITICAL)
logging.getLogger("yfinance").setLevel(logging.CRITICAL)
