# PaperBull

**AI-powered stock analysis and paper trading simulator**

[![PaperBull CI](https://github.com/vidurvaid22/paperbull/actions/workflows/ci.yml/badge.svg)](https://github.com/vidurvaid22/paperbull/actions/workflows/ci.yml)

PaperBull brings market research and a virtual brokerage account into one workspace. Explore historical prices, inspect evidence-backed research scores, maintain a watchlist, and practice stock and ETF trading with **$100,000 in virtual funds**.

![PaperBull portfolio dashboard with sample holdings and market benchmarks](docs/images/dashboard.png)

*All screenshots use synthetic demo data. Prices, research scores and portfolio performance shown are illustrative, not actual market results.*

[Watch the interface walkthrough (GIF)](docs/images/walkthrough.gif)

## Features

| Workspace | Capabilities |
| --- | --- |
| Markets | SPY, RSP, QQQ, IWM and VIX benchmarks; interactive price, return and drawdown charts |
| Research | SMA, RSI, MACD, volatility, fundamentals, analyst consensus and source-linked sentiment |
| Paper trading | Simulated buy/sell orders, cash and holdings accounting, realized and unrealized P&L, portfolio performance history |
| Watchlist | Persistent tickers, latest reported prices and percentage changes with stale-data indicators |
| Research history | PostgreSQL-backed analysis snapshots, saved evidence and historical price windows |

### Stock research

![Research dashboard with technical indicators, weighted research score, and analyst distribution](docs/images/research.png)

### Paper trading

![Virtual trading account with performance history, holdings, simulated order ticket and fills](docs/images/paper-trading.png)

## Architecture

```mermaid
flowchart LR
    UI["React + TypeScript<br/>Markets · Research · Trading"] --> API["FastAPI<br/>REST endpoints"]
    API --> Q["Market-data adapters<br/>yfinance"]
    Q --> A["Python analytics<br/>Indicators · Scoring · Risk"]
    Q --> L["Ollama · Qwen3<br/>News tone classification"]
    L --> A
    A --> API
    API --> P["Paper ledger<br/>Orders · Cash · Positions · P&L"]
    API --> PG[("PostgreSQL<br/>Watchlist · Research snapshots")]
    P --> PG
    API --> R["Background price refresh"]
    R --> Q
    R --> P
```

**Stack:** Python · FastAPI · Pandas · PostgreSQL / psycopg · React · TypeScript · Vite · Recharts · Ollama / Qwen3 · Docker Compose · GitHub Actions

### Engineering details

- **Grounded research:** Python calculates technical, fundamental and analyst scores; local Qwen3 classifies issuer-specific headline sentiment against a structured schema. Invalid or inadequate inputs produce partial results or a withheld rating, not fabricated facts.
- **Transactional trading:** the ledger stores integer USD cents and proportional average cost. Quote expiration, atomic order recording and idempotent quote IDs prevent duplicate fills, overspending and short selling.
- **Durable account:** PostgreSQL stores the account, holdings, order history and performance snapshots. The background task polls available prices approximately once per minute during US market-hour windows. Historical snapshots are recorded only while the backend runs.
- **Resilient data:** pricing requests are cached and bounded; failures preserve last observations and mark them stale instead of inventing a price.

## Quick start

### Option A — Docker Compose (isolated local setup)

Install Docker with Compose support, then run:

```bash
git clone https://github.com/vidurvaid22/paperbull.git
cd paperbull
docker compose up -d --build
docker compose exec ollama ollama pull qwen3:4b
```

Open **http://localhost:8080**. API documentation: **http://localhost:8080/docs**.

The first model download is several gigabytes and local CPU inference may take additional time. The charts and paper account do not require the model; sentiment research does. No paid API keys are needed.

Compose runs four services (web, API, PostgreSQL and Ollama). Only the web interface is bound to localhost. Named volumes keep database and model data across restarts. Stop the stack with `docker compose down` and restart with `docker compose up -d`. Do not use `down -v` unless you intentionally want to delete the Docker environment's saved data.

**Existing native installations:** this is a separate database and paper account. It does not import your native PostgreSQL account. Continue using Option B if you want your existing watchlist, cash balance and trade history.

### Option B — Native development

Prerequisites: Python 3.10+, Node.js 20.19+ or 22.12+, npm, Ollama and PostgreSQL.

1. Open Ollama and download the model:

   ```bash
   ollama pull qwen3:4b
   ```

2. Start PostgreSQL. For a fresh database, create `stocklens` once (the legacy name is intentional). For example, with Postgres.app on macOS:

   ```bash
   /Applications/Postgres.app/Contents/Versions/latest/bin/createdb -h 127.0.0.1 stocklens
   ```

   If you already have a working database, skip this step.

3. From the project root, start the API:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r backend/requirements.txt
   bash scripts/start-backend.sh
   ```

4. In a second terminal:

   ```bash
   cd frontend
   npm ci
   npm run dev
   ```

The browser opens automatically at **http://127.0.0.1:5173**. Swagger API documentation: **http://127.0.0.1:8001/docs**. Stop either server with Ctrl+C.

See [configuration and persistence](docs/development.md) for connection strings, legacy data compatibility, and background refresh details.

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | API health |
| GET | `/api/v1/market/pulse` | Market benchmarks |
| GET | `/api/v1/stocks/{symbol}/history` | Historical closes |
| GET | `/api/v1/stocks/{symbol}/technical-analysis` | Computed technical indicators |
| POST | `/api/v1/stocks/{symbol}/research` | Evidence-linked stock research |
| GET | `/api/v1/watchlist/quotes` | Watchlist quotes |
| GET | `/api/v1/research-history` | Saved analysis |
| GET | `/api/v1/paper/portfolio` | Account and P&L |
| POST | `/api/v1/paper/quotes/{symbol}` | Request a simulated fill quote |
| POST | `/api/v1/paper/orders` | Submit a simulated order |

## Tests

```bash
python -m unittest discover -s backend/tests -v
cd frontend
npm ci
npm run build
```

The CI workflow runs unit tests, PostgreSQL round-trip integration tests against a disposable database, the frontend production build, and Docker image build checks. Market-data and model responses are mocked in tests; no paid services or real trade execution are involved.

## Repository structure

```text
paperbull/
├── backend/
│   ├── app/             # API, analytics, persistence, simulated ledger
│   ├── tests/           # Unit and database integration tests
│   └── Dockerfile
├── frontend/
│   ├── src/             # React workspace and charts
│   └── Dockerfile
├── docs/                # Screenshots and development notes
├── scripts/             # Native startup
├── .github/workflows/   # CI
└── compose.yaml
```

## Scope and limitations

PaperBull is a single-user, local research and simulation project. Research scores and buy/no-buy labels are experimental heuristics, not calibrated probabilities or investment advice. Market observations can be delayed, incomplete or stale; no real orders are placed. Simulation does not model fees, slippage, corporate actions or taxes. The project uses the unofficial yfinance client for personal research. Before public market-data deployment, obtain an appropriate licensed data source; this repository is not a public quote redistribution service.
