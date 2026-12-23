# PaperBull dashboard

React and TypeScript dashboard for PaperBull’s research and paper trading API.
It does not require a paid cloud service or an API key.

## Run locally

Use Node.js 20.19+ (20.x) or 22.12+ with npm. Start Ollama with the local
`qwen3:4b` model installed, as in the backend setup.

In one terminal, from the repository root (after the existing Python setup):

```sh
bash scripts/start-backend.sh
```

Leave this terminal running. In another terminal, from the repository root:

```sh
cd frontend
npm ci
npm run dev
```

The dev server opens your browser automatically. Search for a ticker to view
its chart; select **Research** to run a full analysis. Local inference can
take several minutes. See the main README for first-time database setup.

The development server proxies /api and /health to the backend on port 8001.
The API documentation remains at http://127.0.0.1:8001/docs.
Both services run locally. Stop either terminal's server with Ctrl+C.

## Verify the production build

```sh
npm run build
```

The score and BUY/NO BUY labels are experimental outputs of the existing
unvalidated research methodology, not investment advice. Missing data is
shown explicitly. Historical data may be incomplete or delayed.
The application is a local personal-research prototype, not a public
market-data redistribution service.

### Adaptive fundamentals and partial results (0.5.1)

The research engine uses positive earnings multiples where suitable; a reported
price-to-sales ratio (or a same-currency market-cap/revenue calculation) is an
alternative for companies with losses. Operating margin can substitute for
unavailable free cash flow. Provider-identified banks and lenders use return
on equity and prefer price-to-book. The four fundamental component weights
are unchanged, but fallback bands differ and are experimental, not comparable
sector-relative valuations. A missing required component still withholds the
fundamental score; negative reported metrics are scored, not treated as missing.

News search tries multiple issuer-name/ticker queries, accepts conservative
name aliases, and suppresses duplicate URLs and highly similar headlines.
Distinct, dated issuer headlines and benchmark data are still required.
If an overall rating cannot be calculated, valid category scores and exact
missing-input explanations remain visible. No missing category is silently
imputed or reweighted.

## Local PostgreSQL persistence (0.6.0)

Optional: without this database, normal research continues and the UI explicitly
reports that new analyses are not saved. With storage enabled, all completed
research results, including withheld ratings, are saved with the exact price
history used by the backend, evidence, creation timestamp and scoring-method
version. Reopening a saved run does not make a new network or Ollama request.

On macOS, install and initialize [Postgres.app](https://postgresapp.com/) (or use an
existing local PostgreSQL 14+ server). Keep the database local. From the project
root with the Python environment activated:

```sh
python -m pip install -r backend/requirements.txt
/Applications/Postgres.app/Contents/Versions/latest/bin/createdb -h 127.0.0.1 stocklens
export STOCKLENS_DATABASE_URL='dbname=stocklens host=127.0.0.1 port=5432'
python -m backend.app.database
python -m uvicorn backend.app.main:app --reload --port 8001
```

Run the createdb step only the first time. Adapt the connection string to your
own database, port and authenticated role if you already configured PostgreSQL.
Do not commit credentials. Re-export the variable in new backend terminals.
The schema initialization is non-destructive and repeatable.

Open /api/v1/storage/status to inspect the connection without exposing secrets.
In the dashboard, use **Watchlist & history**, add a ticker, and click a saved
run to open its historical snapshot. Each run is retained independently, not
overwritten by new analyses. Watchlist changes persist in the database.

Tests:

```sh
python -m unittest discover -s backend/tests -v
```

For the integration round-trip test, set STOCKLENS_TEST_DATABASE_URL to an
explicitly disposable, newly created test database. It creates tables and writes
synthetic test records. Never point it at your real research database.

This is a single-user local prototype, not a multi-user or public service.

## Research workspace (0.6.1)

The redesigned UI keeps the same backend endpoints. Its overview separates
the displayed price window from the research snapshot and explains any
discrepancy. Chart tools: select a period, toggle 20/50/200-observation moving
averages, switch between price, percentage return, and within-range drawdown.
The Compare control fetches daily closes for another ticker only (no second
LLM request). Return comparisons use the first shared trading date as a
baseline and only common trading dates; they are local-currency price changes,
not currency-adjusted total returns.

Choose a score category to inspect its weighted contribution and rationale.
The coverage indicator measures the fraction of categories/score weight with
available assessments; it is not a prediction confidence or success probability.
Financials exposes reported metrics and the rubric's calculation components.
News & evidence supports sentiment filters, text search, source inspection and
direct links from research findings. Export JSON saves the research response and
the displayed price series. The PostgreSQL saved-run workflow remains optional
and retains the original backend research price window when configured.

Press / outside an input to focus ticker search. Quick ticker and watchlist
buttons select a symbol; Analyze explicitly runs research. No new paid API.

### Market pulse (v0.6.2)

The workspace opens a SPY price chart when the local backend is connected.
Five clickable benchmark tiles show the latest daily observation, change versus
the prior observation, and a sparkline from up to 20 reported closes. VIX uses
the provider's `^VIX` index and displays points, not a dollar price. Benchmark
charts are separate from stock-specific AI ratings. The **View chart** action
also loads equity daily history without contacting Ollama or storing research.
The chart supports 1W, 1M, 3M, 6M and 1Y windows, moving averages, drawdown and
(date-aligned) stock/ETF percentage comparisons.

The new `GET /api/v1/market/pulse` endpoint caches provider results locally
for 120 seconds (30 seconds after partial failures); the browser refreshes
every three minutes while visible. Each tile reports its own observation date,
and failed data is not replaced with invented prices. An incomplete current
daily bar is possible; this is **not a real-time quote service**. No new paid
API, database, or Ollama model is needed for the market strip. No orders are
executed.

### Paper trading

The paper tab opens a persistent, separate $100,000 virtual-cash account.
Use the order ticket to request a verified USD stock or ETF quote, specify
whole shares, and confirm a simulated buy/sell. A fill is recorded at the
provider's quoted daily observation, not an executable market quote.
Refresh prices to mark held positions and record account history. Quotes
expire after 120 seconds; replaying the same order cannot duplicate a fill.
There is no PostgreSQL or Ollama dependency for paper trading. SQLite stores
the local account under `.stocklens/` in the project root.

### Workspace v0.7.1

The Markets homepage starts with an empty ticker field, the market overview,
and the existing local paper account balance and holdings. Search or select
an instrument to open a chart. Research is a separate action. The homepage
does not fetch individual stock history until an instrument is selected.
The dev server opens the default browser automatically when started.

### v0.8.0 — Automatic portfolio marks
Use `bash scripts/start-backend.sh` from the repository root after installing
Postgres.app and creating the local stocklens database. This sets the database
connection and preserves the old local paper account in PostgreSQL. See the
main README for setup and migration instructions. The browser polls saved
portfolio values every 10 seconds; the backend independently refreshes
intraday observations approximately once a minute during the weekday market
window. Provider prices may be delayed or unavailable.
