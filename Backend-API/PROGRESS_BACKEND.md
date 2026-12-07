# FinAstra Backend — Progress Log

## Session 1 — COMPLETE
- [DONE] Audit Node.js backend (auth contract, JWT, bcrypt, users table)
- [DONE] Audit frontend services (all endpoint paths and response shapes)
- [DONE] Project scaffold: Backend-API/ folder structure (59 Python files)
- [DONE] Config (pydantic-settings), security (JWT + bcrypt), logging, cache, rate limiter
- [DONE] SQLAlchemy models: users, portfolios, holdings, transactions, equity_snapshots, watchlist, stocks, price_cache, news_articles, sentiment_results, notifications, learn_progress
- [DONE] init_db.py (idempotent, adds missing columns to legacy users table)
- [DONE] data/nifty50.csv (58 symbols: Nifty50 + indices + 5 globals)
- [DONE] scripts/seed_stocks.py
- [DONE] Pydantic schemas: auth, market, news, ai, trade
- [DONE] Services: market_data (yfinance + TTL cache + DB fallback), indicators (SMA/EMA/RSI/MACD), news_fetcher (NewsAPI + GNews RSS), sentiment (FinBERT lazy load), recommender (rule-based v0), trading_engine (Algorithm 2, atomic tx, SQLite-safe row lock), scheduler_jobs (APScheduler)
- [DONE] Routers: auth, markets, stocks, news, ai, trade, portfolio, transactions, watchlist, notifications, learn, health
- [DONE] app/main.py (FastAPI factory, CORS, lifespan, error handlers)
- [DONE] app/ml/ (Phase 2 extension point: README + empty __init__)
- [DONE] Tests: 20 passing — test_indicators.py (10), test_trading_engine.py (10)
- [DONE] docs/api-examples.http (all endpoints)
- [DONE] README.md (setup, .env reference, troubleshooting, endpoint table)
- [DONE] .gitignore
- [DONE] Frontend service adapters updated (stockService, newsService, aiService, tradeService)
- [DONE] Frontend .env/.env.example with VITE_USE_MOCKS toggle documented

## Test Results
```
tests/test_trading_engine.py  10 passed
tests/test_indicators.py      10 passed
Total: 20 passed, 0 failed
```

## To run the full backend from scratch:
```bash
cd Backend-API
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
# copy .env.example to .env, fill DB_PASSWORD and JWT_SECRET
python scripts/init_db.py
python scripts/seed_stocks.py
uvicorn app.main:app --reload --port 8080
```

## To switch frontend to real backend:
```
# Frontend/.env
VITE_USE_MOCKS=false
VITE_API_URL=http://localhost:8080
```

## NEXT (Phase 2)
- [ ] Train ML classifier (RandomForest/XGBoost on indicator features + sentiment)
- [ ] Integrate via app/ml/model.py implementing the MLRecommender interface
- [ ] Set RECOMMENDER_BACKEND=ml in .env
- [ ] End-to-end test with VITE_USE_MOCKS=false
