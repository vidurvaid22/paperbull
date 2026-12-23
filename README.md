# PaperBull

**AI-Powered Stock Analysis & Paper Trading Simulator**

PaperBull combines market research with a persistent virtual brokerage account.
Search markets, inspect technical indicators and news, maintain a watchlist,
and test stock/ETF positions with $100,000 in virtual funds.

## Features

- Equity research with technical indicators, fundamentals and analyst consensus.
- Local Qwen sentiment classification with traceable evidence and experimental ratings.
- Paper trading with simulated fills, position accounting and recorded portfolio P&L.
- Intraday price refresh and saved watchlists in PostgreSQL.
- Responsive React dashboard and FastAPI endpoints.

Market data is reported by a third-party provider and may be delayed or incomplete.
PaperBull never places real trades. Ratings are experimental and are not investment advice.

## Architecture

React + TypeScript → FastAPI → market-data adapters, analytics and local Ollama inference.
PostgreSQL persists research snapshots, watchlists and the virtual account.
SQLite remains a legacy/local paper ledger option before PostgreSQL is configured.

## Run locally

Clone or open the repository (the local folder name does not matter). Prerequisites:
Python 3.10+, Node.js 20.19+ or 22.12+, npm, Ollama with `qwen3:4b`, and a
running local PostgreSQL database named `stocklens`. See the PostgreSQL setup
section below for first-time macOS installation.

From the project root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
ollama pull qwen3:4b
bash scripts/start-backend.sh
```

In a second terminal:

```sh
cd frontend
npm ci
npm run dev
```

The frontend opens automatically in your browser on port 5173. FastAPI
documentation is available at http://127.0.0.1:8001/docs.
Stop each server using Ctrl+C.

> Compatibility: the project was previously named StockLens. Database
> names, table/schema identifiers, environment variables beginning
> `STOCKLENS_`, and the `.stocklens/` data directory are intentionally
> unchanged, so upgrading does not move or reset existing accounts.

## Try a synthetic example

```sh
curl -X POST http://127.0.0.1:8001/api/v1/technical-analysis \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"DEMO","closes":[100,102,101,105,110]}'
```

The input is a fictional example, not actual historical prices. Provide closing
prices oldest to newest. The service reports the five-observation simple moving
average, percent change across the provided period, and the latest close relative
to the moving average. These indicators alone are not sufficient to decide to buy
or sell an investment.

## Automated tests

Run from the project root with the virtual environment activated:

```sh
python -m unittest discover -s backend/tests -v
```

## Start version control

```sh
git init -b main
git add .
git commit -m "Initialize stock research API and tests"
```

If Git asks for your identity, configure your own name and email before committing.
For new projects, use a repository named `paperbull`. Existing clones can
keep their history and change the origin URL after renaming the GitHub repository.
Do not commit API keys or employer-owned code.

## Historical market data

Try `GET /api/v1/stocks/AAPL/history?period=1mo` via Swagger UI or curl.
The result contains dated daily closes ordered oldest to newest.
Today's daily observation may still be incomplete; these are not guaranteed real-time quotes.
The endpoint returns HTTP 502 when no usable data is available or the provider request fails.

This prototype uses yfinance for local, personal research only. It is an unofficial
client; Yahoo Finance's data terms apply. Before deploying publicly, replace it with
a data source whose licensing permits the intended use.
The automated tests use a mocked provider (no network requests).

## Technical indicators

Try `GET /api/v1/stocks/AAPL/technical-analysis?period=1y`.
Computes SMA 20/50/200, Wilder RSI 14, MACD (12,26,9), period return, and
annualized sample standard deviation of daily simple returns (252-day assumption).
EMAs begin with an SMA seed; a flat RSI is set to neutral 50.
Insufficient data returns null, never fabricated values. Results depend on the
lookback window and today's daily bar may be incomplete. The research endpoint provides an experimental rating.

## Free local AI research

Install Ollama on your Mac and open it, then run `ollama pull qwen3:4b`.
No API key or paid AI service is required. The application uses only
`http://127.0.0.1:11434/api/chat` with no cloud fallback or proxy.
Optional: select another downloaded local model by setting `STOCKLENS_LOCAL_MODEL=qwen3:8b`
or `qwen3:14b`, subject to your available memory. Use the default 4B model on constrained hardware.

Try `POST /api/v1/stocks/AAPL/research` in Swagger UI. The result combines
historical indicators, Yahoo financial metrics, analyst recommendations, recent news
headlines/summaries and the SPY benchmark trend. News must explicitly name the company or ticker in the headline; a targeted search is used if coverage is insufficient. A lexical relevance check may miss relevant indirect reporting. Python computes the technical, fundamental and analyst category scores using explicit rules.
The local model classifies each relevant news item; it never sees price or market figures.
Validated news labels (80%) and the deterministic market direction/score (20%) form the sentiment score.
Python creates traceable bull/bear cases and an explicit experimental risk rubric.
The output includes a quantitative fact sheet and per-article sentiment labels.
Python calculates the weighted score and
applies the 7.5 threshold and high-risk veto. Missing evidence yields
INSUFFICIENT_DATA. Sources are not comprehensive and dates of individual provider
snapshot metrics may be unavailable. Headline analysis is not full-text web research.
Weights, scoring bands and scores have not yet been validated through backtesting.
The fundamental bands do not account for sector or historical valuation comparisons.

Local inference has no per-call API fee, but requires your own memory, disk and computing time.
The prototype data source is for personal research only; do not deploy public
market-data redistribution without an appropriate license.

## Next milestone

Persist historical observations and research results in PostgreSQL.

### Market pulse and quick chart browsing (v0.6.2)

Start the local backend on port 8001 and the React frontend on port 5173 as
described in the frontend README. SPY, RSP, QQQ, IWM and VIX appear as clickable
daily-data benchmarks above the research workspace. The dedicated
`/api/v1/market/pulse` and `/api/v1/market/{symbol}/history` endpoints do not
use the local language model or PostgreSQL. Data may be delayed, incomplete
or unavailable; prior-observation changes are not live prices.

## Paper trading (v0.7.0)

Open the **Paper trading** tab or the **Paper trade** button on a stock/ETF
research page. A separate local SQLite ledger starts at $100,000 virtual
cash and is created automatically in `.stocklens/paper.sqlite3`. No
PostgreSQL, brokerage account, paid API, or Ollama request is needed.

1. Enter a USD stock/ETF ticker and request a daily price.
2. Choose buy or sell and a whole-share quantity.
3. Review and confirm the simulated order before the quote expires.
4. Check holdings, realized/unrealized profit and loss, and order history.
   Use **Refresh prices** to update stored marks and record a snapshot.

The quote is verified on the server and expires after two minutes. Orders are
atomic SQLite transactions with idempotent replay by quote ID. The ledger
uses integer USD cents and a proportional average cost basis. Overspending
and short sales are rejected. Up to 25 open positions are allowed. The chart
uses actual account snapshots (latest 200), not hypothetical history.
If pricing fails, holdings use their last stored marks with an explicit
notice. The simulator does not model fees, slippage, dividends, splits,
interest or taxes; observed daily bars may be delayed or incomplete. It
cannot execute real trades. The SQLite data directory is excluded from Git.

## Workspace polish (v0.7.1)

The homepage opens with market benchmarks and the actual saved paper account,
with no preselected stock or automatic research request. It provides quick
stock chart navigation, and the PaperBull wordmark or Markets tab returns
to the unselected homepage. Enter in the search field views a price chart;
Research runs the existing deeper analysis. Vite's `server.open` setting
makes `npm run dev` open the frontend in the default browser. Restart the
dev server after this configuration change.

## Intraday paper trading and PostgreSQL (v0.8.0)

For the full local workspace on a Mac, download Postgres.app, move it into
Applications, open it and initialize the server. With the backend stopped:

```sh
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
/Applications/Postgres.app/Contents/Versions/latest/bin/createdb -h 127.0.0.1 stocklens
bash scripts/start-backend.sh
```

Only create the database once. Keep Postgres.app running and use
`bash scripts/start-backend.sh` from the project root on subsequent starts.
The script exports the default local DSN, initializes both schemas and starts
FastAPI. For an existing PostgreSQL installation set STOCKLENS_DATABASE_URL
to the appropriate local connection string instead; never commit credentials.

Paper trading, research snapshots and watchlists use PostgreSQL when the
connection string is configured. The first setup copies the legacy SQLite
paper account into the separate `stocklens_paper` schema (account, positions,
orders, and all stored performance snapshots). The original SQLite file is
retained; pending quotes expire and are not copied. Repeat setup never
overwrites a PostgreSQL ledger. Stop the old server before migrating and
always use the PostgreSQL startup script thereafter, not an unconfigured
SQLite backend. When PostgreSQL is configured but unavailable, paper trading
reports an error instead of creating a different balance.

The backend attempts to mark open positions about once per minute on weekdays
from 9:30 AM to 4:30 PM US Eastern, and at startup; outside that window it
checks less often (15 minutes). This is a time-of-day approximation, not an
exchange holiday calendar. The free provider is polled for recent 1-minute
regular-session observations, not streaming quotes. A larger portfolio or
provider delays/rate limits can extend the interval. Provider errors retain
previous prices; repeated or older observations do not create fake history.
The homepage and trading tab retrieve updated stored balances every 10 seconds.
Snapshots are durable; the chart displays recent intraday detail and one
recorded value per older day. No history is fabricated while the server is
stopped, and the daily P&L is relative to the last recorded prior-day account
value, not a recalculated official prior close.

Only use this personal, local research simulator with the provider's allowed
data usage. Daily stock research and benchmark charts remain unchanged.
No paid subscription, brokerage account or real orders are involved.

### Watchlist prices (v0.8.1)

Saved watchlist tickers remain in PostgreSQL. The watchlist tab requests
`GET /api/v1/watchlist/quotes` immediately and approximately once per minute
while open. A shared sixty-second cache and four-worker limit bound provider
traffic. Quotes cover the 30 most recently added tickers; other saved tickers
remain listed. The percent change compares the latest reported observation
with the last observation of the previous available exchange-local session.
Regular-session minute bars are preferred; daily bars are a labeled fallback.
Unavailable prices or comparison data are shown as unavailable, never invented.
A cached mark is retained and labeled stale after a provider failure. No AI
inference, database migration or new subscription is involved.
