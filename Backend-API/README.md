# FinAstra Backend API

FastAPI + MySQL backend for the FinAstra AI-Powered Stock Market Analysis &
Paper Trading Platform. Educational use only.

---

## Prerequisites

- Python 3.11+
- MySQL 8.0 running locally (default port 3306)
- `pip` or `pipx`

---

## Quick Start

```bash
# 1. Navigate to backend folder
cd Backend-API

# 2. Create and activate virtual environment
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Copy env file and fill in your values
copy .env.example .env          # Windows
# cp .env.example .env          # macOS/Linux

# 5. Initialise database (creates tables)
python scripts/init_db.py

# 6. Seed stocks (Nifty 50 + indices + globals)
python scripts/seed_stocks.py

# 7. Start the server
uvicorn app.main:app --reload --port 8080
```

API docs auto-open at: **http://localhost:8080/docs**

---

## Local demo on Windows

When MySQL is unavailable, you can explicitly choose a separate SQLite demo database.
From `Backend-API` with the backend dependencies installed, run in PowerShell:

```powershell
New-Item -ItemType Directory -Force .cache | Out-Null
$env:LOCAL_SQLITE_PATH = Join-Path (Resolve-Path .cache) 'local-demo.sqlite3'
$env:PYTHONIOENCODING = 'utf-8'
$env:SCHEDULER_ENABLED = 'false'
python -m app.db.init_db
python scripts/seed_stocks.py
python -m uvicorn app.main:app --host 127.0.0.1 --port 8080
```

In a second terminal, from `Frontend`, run `npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort`.
Open http://127.0.0.1:5173. Check http://127.0.0.1:5173/api/health for database connectivity.
The demo database persists under `.cache`. A fresh terminal uses MySQL by default.
The API reads shared credentials from `Backend/.env` and applies nonempty overrides from `Backend-API/.env`.
The demo UI stores paper trades and watchlists in the browser. Several pages import mock data directly even when the service mock switch is off.

## .env variables

| Variable             | Required | Description                                      |
|----------------------|----------|--------------------------------------------------|
| `DB_HOST`            | Yes      | MySQL host (default: localhost)                  |
| `DB_USER`            | Yes      | MySQL username                                   |
| `DB_PASSWORD`        | Yes      | MySQL password                                   |
| `DB_NAME`            | Yes      | Database name (default: finastra)                |
| `DB_PORT`            | No       | MySQL port (default: 3306)                       |
| `JWT_SECRET`         | Yes      | Min 32 chars — keep secret                       |
| `PORT`               | No       | Server port (default: 8080)                      |
| `NEWS_API_KEY`       | No       | NewsAPI.org key for real news                    |
| `FINNHUB_API_KEY`    | No       | Finnhub optional fallback                        |
| `ALPHA_VANTAGE_KEY`  | No       | Alpha Vantage optional fallback                  |
| `CORS_ORIGINS`       | No       | Comma-separated allowed origins                  |
| `SCHEDULER_ENABLED`  | No       | true/false (default: true)                       |
| `ENVIRONMENT`        | No       | development / production                         |

---

## Pointing the Frontend to this backend

In `Frontend/.env`:

```env
VITE_API_URL=http://localhost:8080
VITE_USE_MOCKS=false
```

Then restart the frontend dev server (`npm run dev` in Frontend/).

---

## Running tests

```bash
cd Backend-API
pytest tests/ -v
```

Tests use an in-memory SQLite DB — no MySQL required.

---

## FinBERT first run note

On first use, `transformers` will download the ProsusAI/finbert model (~400 MB)
from Hugging Face. This happens once and is cached at `~/.cache/huggingface/`.

The API starts immediately; FinBERT loads in a background thread. Sentiment
endpoints return `sentiment_available: false` until loading completes.

If you are offline or want to skip FinBERT, the API still works — sentiment
scores will all be 0.0 with label "neutral".

---

## Troubleshooting

**MySQL auth plugin error (caching_sha2_password)**
```sql
ALTER USER 'root'@'localhost' IDENTIFIED WITH mysql_native_password BY 'your_password';
FLUSH PRIVILEGES;
```

**yfinance rate limits**
Yahoo Finance has undocumented rate limits. If you see 429 errors:
- The in-memory TTL cache reduces calls (quotes: 60 s, history: 10 min)
- DB price_cache serves last-known data on failure
- Wait ~1–2 minutes and retry

**Port already in use**
The Node.js backend runs on 8080 too. Stop it first:
```bash
# Windows
netstat -ano | findstr :8080
taskkill /PID <pid> /F
```

**Tables already exist warning**
Safe to ignore — `create_all` is idempotent.

---

## Architecture notes

- Auth: cookie-based JWT (same contract as Node.js backend — existing user passwords work)
- Paper trading: atomic DB transaction + SELECT FOR UPDATE prevents double-spend
- Market data: yfinance → TTL cache → DB price_cache fallback
- Sentiment: FinBERT (ProsusAI/finbert) on CPU, lazy-loaded
- AI signals: rule-based heuristic (Phase 1); ML slot ready in `app/ml/`
- Scheduler: APScheduler background jobs (news refresh every 30 min, daily snapshots)

---

## Endpoint summary

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | /api/auth/signUp | No | Register |
| POST | /api/auth/login | No | Login |
| POST | /api/auth/logout | No | Logout |
| GET  | /api/auth/verify | No | Verify session cookie |
| POST | /api/auth/forgot-password | No | Reset link (dev: logs token) |
| POST | /api/auth/change-password | Yes | Change password |
| GET  | /api/markets/indices | No | NIFTY50/SENSEX/BANKNIFTY |
| GET  | /api/markets/stocks | No | All stocks with prices |
| GET  | /api/markets/search?q= | No | Autocomplete search |
| GET  | /api/stocks/{symbol} | No | Stock detail/quote |
| GET  | /api/stocks/{symbol}/history?tf= | No | OHLCV candles |
| GET  | /api/stocks/{symbol}/indicators?tf= | No | SMA/EMA/RSI/MACD |
| GET  | /api/news/{symbol} | No | News + sentiment |
| GET  | /api/news/sentiment/summary | No | Aggregate sentiment |
| POST | /api/news/refresh/{symbol} | Yes | Force fetch now |
| GET  | /api/ai/recommendation/{symbol} | No | BUY/HOLD/SELL signal |
| GET  | /api/ai/recommendations | No | All signals |
| POST | /api/trade/order | Yes | Place paper order |
| GET  | /api/trade/quote/{symbol} | Yes | Pre-trade price |
| POST | /api/trade/estimate | Yes | Order value estimate |
| GET  | /api/portfolio | Yes | Holdings + P&L |
| GET  | /api/portfolio/performance | Yes | Equity curve + metrics |
| GET  | /api/portfolio/allocation | Yes | Sector breakdown |
| GET  | /api/transactions | Yes | Transaction history |
| GET  | /api/transactions/export | Yes | CSV download |
| POST | /api/account/reset | Yes | Reset virtual account |
| GET  | /api/watchlist | Yes | Get watchlist |
| POST | /api/watchlist | Yes | Add symbol |
| DELETE | /api/watchlist/{symbol} | Yes | Remove symbol |
| GET  | /api/notifications | Yes | Get notifications |
| GET  | /api/learn/progress | Yes | Lesson progress |
| POST | /api/learn/progress | Yes | Mark lesson done |
| GET  | /api/health | No | Health check |

---

*FinAstra is an educational tool. Not investment advice. No real orders are placed.*  
*D. Y. Patil College of Engineering, Akurdi, Pune — B.E. IT Project 2026–27*
