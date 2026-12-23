# Development and configuration

## Database and account compatibility

The application was originally named StockLens. Environment variables, the native database name `stocklens`, existing table/schema names and the local `.stocklens/` directory retain that name for backward compatibility. Do not rename or delete existing database files just to match the brand.

Native startup runs `python -m backend.app.database` before FastAPI. It creates the research/watchlist tables and paper schema idempotently and migrates a pre-existing local SQLite paper ledger once if present. The original SQLite ledger remains intact. Existing PostgreSQL records are not overwritten by a repeat setup. If PostgreSQL is configured but unavailable, paper trading returns an explicit error instead of silently switching to a different account.

| Environment variable | Meaning |
| --- | --- |
| `STOCKLENS_DATABASE_URL` | PostgreSQL connection string; native script defaults to `dbname=stocklens host=127.0.0.1 port=5432` |
| `STOCKLENS_LOCAL_MODEL` | Local model (default `qwen3:4b`; supported alternatives `qwen3:8b`, `qwen3:14b`) |
| `STOCKLENS_OLLAMA_HOST` | Defaults to `127.0.0.1`. Compose sets this to its private `ollama` service. No arbitrary remote host or cloud fallback. |
| `STOCKLENS_PAPER_DB` | Legacy SQLite file and migration marker location |
| `PAPERBULL_DB_PASSWORD` | Compose-only password override, before first database setup; use a local uncommitted `.env` and a simple URL/DSN-safe password (letters, digits, dashes, underscores). |

Compose starts with a separate local-only database, a disposable default password and private service ports. It is deliberately not a public production deployment. The native installation is unchanged. If you use Compose, its model is downloaded into a named volume and may run more slowly than native Ollama on a Mac as it uses the container CPU; keep native Ollama for hardware-accelerated local inference.

Never commit credentials, database files, tokens, or employer-owned code. Do not delete PostgreSQL volumes unless you are intentionally discarding that environment.

## Research methodology

- SMA (20/50/200), Wilder RSI14, MACD (12/26/9), price-window return and annualized sample daily-return volatility use the downloaded observation window.
- Fundamental scoring supports alternative valuation and profitability metrics when appropriate. The model profile can differ for banks and lenders. Unavailable values are not zero.
- Analyst consensus and target data are provider snapshots; individual target dates may be unavailable.
- News relevance and deduplication are conservative; fresh, distinct issuer headlines and benchmark data are required for a complete sentiment score. Only news headlines and summary text are sent to the local classifier, not financial figures. Labels and evidence IDs are validated.
- Default weights: technical 30%, fundamentals 30%, analyst consensus 20%, sentiment 20%. Within sentiment, headline tone contributes 80% and market trend 20%. Required missing inputs withhold the overall score, and a high-risk rule overrides a passing score. The threshold is 7.5/10.
- The bands, weights and risk veto have not been validated via backtesting. They do not measure expected return or probability of profit.

## Paper trading and quotes

The paper account starts at $100,000 in virtual cash. Supported orders are whole shares of USD stocks and ETFs. Fills use reported observations; a server-verified quote expires after two minutes. Orders are idempotent by quote ID, balances use integer cents, and the ledger rejects overspending and unsupported short sales. There is a 25-position limit.

The backend attempts marks about once per minute on weekdays 9:30 AM–4:30 PM Eastern and about every 15 minutes otherwise. This is a time-of-day approximation, not an exchange calendar. The frontend polls saved portfolio values every 10 seconds. Provider delays or limits can extend the interval. When no fresh price is available the last stored mark is retained and labeled accordingly. No snapshots are fabricated for downtime.

The watchlist quote endpoint uses a 60-second cache and a four-worker cap for the most recent 30 tickers. Minute bars are preferred; daily fallback and unavailable or stale observations are labeled.

## Integration tests

To run the PostgreSQL tests locally, set `STOCKLENS_TEST_DATABASE_URL` to a fresh disposable PostgreSQL database and run the backend test command. Never point this variable at your own PaperBull account or any production database. GitHub Actions supplies a temporary database.

The screenshot fixtures used to capture the README use mock financial data against the real React UI; no investment performance is implied. To reproduce, start Vite, install the optional screenshot tools with `python -m pip install playwright Pillow`, run `python -m playwright install chromium`, then run `python scripts/capture_demo.py` from the project root. This intercepts all API calls only in the capture browser and never changes your saved account.
