# StockLens AI

An evidence-based stock research platform, developed milestone by milestone.
This is **milestone 2**: a FastAPI service with calculated indicators and a historical market data endpoint.
It does not provide real-time quotes, investment recommendations, or AI-generated research yet.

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

## Next milestone

Calculate technical indicators from historical prices and add a research endpoint.
