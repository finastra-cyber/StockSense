# StockSense / FinAstra

FinAstra is an educational paper-trading application. The signed-in account dashboard uses FastAPI, a persistent database and daily market observations. Orders use virtual cash and server-side prices. The practice link opens a separate simulator with illustrative prices and browser-local trades.

## Show the project on a Windows laptop

1. Install Python 3.12 or 3.13 (including the Windows Python launcher) and Node.js with npm. From the project folder, run `Setup-StockSense.cmd` once. This installs frontend packages and the Python dependencies, including CPU-capable PyTorch and Transformers, into a dedicated environment. Keep internet access available for setup and the first FinBERT model download.
2. Keep secrets in `Backend/.env` or `Backend-API/.env`. Nonempty values in the latter take precedence. For a fresh installation generate a unique JWT_SECRET of at least 32 random bytes. Changing an existing secret signs out existing users.
3. Close any earlier StockSense launcher, then double-click `Run-StockSense.cmd`. Keep its terminal open. Open http://127.0.0.1:5180. The launcher uses SQLite at `Backend-API/.cache/local-demo.sqlite3`. Reopening it preserves accounts, holdings and trades. Run `Run-StockSense.cmd mysql` to use the database configured in your env files instead. SQLite and MySQL keep separate accounts and trades. The MySQL setup is documented in `Backend-API/README.md`.
4. Register or log in. Select an NSE equity such as RELIANCE from the symbol field. Check the price source and date. Place a paper buy, refresh, inspect cash, holdings and the ledger, then sell a share. Export the ledger via Download CSV. The practice link works with illustrative prices when market providers are unavailable.
5. Use Refresh news to request headlines and sentiment, then refresh the dashboard to include newly scored headlines in the historical model. Visit http://127.0.0.1:5180/api/health for database and FinBERT status. The model download requires access to Hugging Face. No model subscription is required for the public ProsusAI/finbert checkpoint.

## Inputs and model results

| Input | Configuration |
| --- | --- |
| Daily prices and history | Yahoo Finance via yfinance. No API key. Prices can be delayed. |
| Daily fallback | ALPHA_VANTAGE_KEY. Depends on provider symbol coverage, plan and quota. Only a matching exchange symbol is accepted. Compact history can be shorter than one year. |
| News | NEWS_API_KEY for NewsAPI, with Google News RSS fallback. |
| Sentiment | Local FinBERT inference. The dashboard labels unscored headlines. |
| Optional reset emails | SMTP_HOST, SMTP_PORT (465), SMTP_FROM, SMTP_USER, SMTP_PASSWORD, FRONTEND_ORIGIN. Use a TLS-enabled SMTP mailbox and set the origin to the address opened by recipients. |
| Finnhub | Optional existing credential. The market dashboard has no dependency on it. |

The classifier fits each stock on demand using its available daily bars. Features include moving averages, RSI, MACD histogram, price momentum, relative volume, and available FinBERT sentiment from headlines published within the preceding seven days. Missing historical news is represented explicitly. When FinBERT-scored headlines and the VADER dependency are available, the endpoint also runs the same evaluation with VADER scores for those headlines. A minimum of 100 usable daily observations is required. The model reports the vote fractions among eleven historical neighbours. These are empirical votes, not calibrated probabilities.

Training labels use next-open to following-open returns with thresholds of plus/minus 0.5%. Each walk-forward prediction standardizes features and selects neighbours using only observations whose labels are already known. BUY moves the simulation into the stock, SELL moves it to cash and HOLD retains its position. The simulation applies configured slippage when exposure changes. Returns are marked to market at the final observation. The buy-and-hold benchmark is gross of costs. Metrics include walk-forward accuracy, per-class precision and recall, macro F1, confusion matrix, return, Sharpe ratio and maximum drawdown. This evaluation uses the provider's current historical series and available news archive. Results depend on data coverage and do not establish prospective returns.

## Verification and presentation

Run `npm.cmd run build` inside Frontend. Run `.runtime\Scripts\python.exe -m pytest -q` inside Backend-API after setup. The automated order and model checks use controlled observations. A successful test run does not verify provider credentials, SMTP delivery or a fresh market download.

The launcher binds to the laptop's loopback interface. It supports an in-person or screen-shared demonstration. A public Internet deployment requires a separate HTTPS origin, an API reverse proxy, a durable database and production cookie configuration.

For a read-only pre-presentation check, start the launcher, then run `.runtime\Scripts\python.exe scripts\check_demo.py` from Backend-API. It checks the quote date and source, news coverage, FinBERT status and available backtest observations.
