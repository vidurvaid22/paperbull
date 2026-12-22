# StockLens AI

An evidence-based stock research platform, developed milestone by milestone.
This is **milestone 4 (free-only)**: technical analysis, financial evidence collection and local AI research.
It does not provide real-time quotes, personalized investment advice or trade execution.

## Architecture (planned)

React dashboard → FastAPI → market-data adapters → analysis modules → evidence-based AI synthesis.
PostgreSQL will store observations and research history. Docker, CI, and deployment follow once the core is tested.

## Run on macOS or Linux

From the extracted `stocklens-ai` directory, with Python 3.10+ installed:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.app.main:app --reload
```

Visit http://127.0.0.1:8000/docs for interactive API documentation.
Visit http://127.0.0.1:8000/health to check that the server is running.
Stop it with Ctrl+C.

## Try a synthetic example

```sh
curl -X POST http://127.0.0.1:8000/api/v1/technical-analysis \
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
Create an empty GitHub repository named `stocklens-ai` and copy its actual remote
URL when ready. Do not commit API keys or employer-owned code.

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
