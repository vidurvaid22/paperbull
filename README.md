# StockLens AI

An evidence-based stock research platform, developed milestone by milestone.
This is **milestone 1**: a FastAPI service with one calculation endpoint and automated tests.
It does not retrieve live data, make investment recommendations, or use an AI model yet.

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

## Next milestone

Connect to a market-data provider through an adapter, validate and normalize historical
price records, and add a historical-price endpoint. Choose data sources and licenses
before adding analyst estimates, company fundamentals or news.
