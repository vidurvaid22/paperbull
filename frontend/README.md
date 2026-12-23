# StockLens AI dashboard

Milestone 5 adds a React and TypeScript dashboard to the existing StockLens AI
research API. It does not require a paid cloud service or an API key.

## Run locally

Use Node.js 20.19+ (20.x) or 22.12+ with npm. Start Ollama with the local
`qwen3:4b` model installed, as in the backend setup.

In one terminal, from the repository root (after the existing Python setup):

```sh
source .venv/bin/activate
python -m uvicorn backend.app.main:app --port 8001
```

Leave this terminal running. In another terminal, from the repository root:

```sh
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173/ and select or enter a ticker. Click **Analyze**.
Price history loads first; local AI research can take several minutes.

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
