# PaperBull

**AI-powered stock analysis and paper trading simulator**

[![PaperBull CI](https://github.com/vidurvaid22/paperbull/actions/workflows/ci.yml/badge.svg)](https://github.com/vidurvaid22/paperbull/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/vidurvaid22/paperbull)](https://github.com/vidurvaid22/paperbull/releases/latest)
![Python](https://img.shields.io/badge/Python-FastAPI-3776AB)
![React](https://img.shields.io/badge/React-TypeScript-3178C6)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED)

[Features](#features) · [Architecture](#architecture) · [Quick start](#quick-start) · [API](#api) · [Tests](#tests)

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

PaperBull runs as a local, single-user application. Docker Compose separates the web interface, API, PostgreSQL database and local inference runtime into four services. The API owns all research and trading logic; the browser never connects directly to the database or model.

```mermaid
flowchart TB
    Browser["Browser · localhost:8080"]

    subgraph Compose["Local Docker Compose environment"]
        direction TB
        subgraph Web["frontend · Nginx"]
            UI["React + TypeScript<br/>Market charts · Research · Portfolio"]
            Proxy["HTTP reverse proxy"]
            UI --> Proxy
        end

        subgraph Backend["backend · FastAPI"]
            direction TB
            API["REST API · request validation"]
            Market["Market data adapters<br/>Historical prices · Quotes · News"]
            Research["Research pipeline<br/>Indicators · Fundamentals · Analysts<br/>Evidence validation · Weighted score"]
            Ledger["Paper trading ledger<br/>Quote validation · Simulated fills · P&L"]
            Refresh["Background portfolio refresh<br/>60s during session windows"]
            Storage["Persistence layer<br/>Watchlist · Research snapshots"]

            API --> Market
            API --> Research
            API --> Ledger
            API --> Storage
            Research --> Market
            Ledger --> Market
            Refresh --> Ledger
            Research --> Storage
        end

        Model["ollama · Qwen3 4B<br/>Issuer-specific news classification"]
        DB[("db · PostgreSQL 16<br/>Account · Holdings · Fills<br/>Portfolio history · Research · Watchlist")]

        Proxy -->|"REST / JSON"| API
        Research <-->|"Headlines / structured labels"| Model
        Storage <-->|"SQL / psycopg"| DB
        Ledger <-->|"Atomic SQL transactions"| DB
    end

    Provider["Yahoo Finance<br/>via yfinance"]
    Browser <-->|"HTTP"| UI
    Market <-->|"Provider requests"| Provider

    classDef interface fill:#e3f2fd,stroke:#3978a7,color:#14344b
    classDef compute fill:#e8f4ed,stroke:#43835b,color:#214a33
    classDef persistence fill:#eee9fa,stroke:#7966ad,color:#352557
    classDef external fill:#fff3dc,stroke:#ae8236,color:#60470f
    class UI,Proxy,Browser interface
    class API,Market,Research,Ledger,Refresh,Storage compute
    class DB,Model persistence
    class Provider external
```

### Key request flows

| Flow | Execution path |
| --- | --- |
| Stock research | Fetch historical prices and dated evidence → calculate indicators and quantitative scores in Python → classify relevant headlines locally → validate evidence and compute the rating → save the snapshot |
| Simulated trade | Request a quote → submit side and quantity with the quote ID → validate expiration and available cash or shares → atomically update cash, holdings and fills |
| Portfolio tracking | Background refresh fetches available price marks → updates stored valuations and performance snapshots → browser polls the portfolio endpoint |
| Watchlist | Read saved symbols from PostgreSQL → fetch cached or newly available marks → return prices, daily changes and stale-data status |

The local model only classifies news; it does not calculate financial ratios, generate orders, or control the ledger. The final rating uses explicit Python scoring rules and may be withheld when evidence is insufficient.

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
