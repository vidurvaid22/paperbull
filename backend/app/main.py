"""PaperBull — stock research and paper trading API."""

from fastapi import FastAPI, HTTPException, Path, Query
from contextlib import asynccontextmanager, suppress
import asyncio
import logging
from pydantic import BaseModel, Field
from typing import Annotated

from backend.app import database, market_pulse, paper, watchlist_quotes
from backend.app.technical import calculate_snapshot
from backend.app.indicators import IndicatorSnapshot, calculate_indicators
from backend.app.research import ResearchResult, ResearchConfigError, ResearchProviderError, evaluate_stock
from backend.app.market_data import (
    HistoricalPrices,
    HistoryPeriod,
    MarketDataUnavailable,
    fetch_history,
)

async def refresh_paper_account():
    while True:
        try:
            await asyncio.to_thread(paper.refresh)
        except Exception:
            logging.getLogger("paperbull.paper").warning("Automatic portfolio refresh unavailable; will retry.")
        await asyncio.sleep(60 if paper._market_session() else 900)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(refresh_paper_account())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    lifespan=lifespan,
    title="PaperBull",
    version="0.8.2",
    description="Local stock research prototype; historical prices may be delayed or incomplete. Not investment advice.",
)

PositivePrice = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class TechnicalRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=15, pattern=r"^[A-Za-z0-9][A-Za-z0-9.-]*$")
    closes: list[PositivePrice] = Field(min_length=5, max_length=10_000)


class TechnicalSnapshot(BaseModel):
    symbol: str
    observations: int
    last_close: float
    sma_5: float
    period_change_pct: float
    price_vs_sma_5: str
    data_source: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/technical-analysis", response_model=TechnicalSnapshot)
def technical_analysis(request: TechnicalRequest) -> dict:
    """Calculate basic indicators from supplied closes (oldest to newest)."""
    return calculate_snapshot(request.symbol.upper(), request.closes)


@app.get("/api/v1/stocks/{symbol}/history", response_model=HistoricalPrices)
def historical_prices(
    symbol: Annotated[str, Path(min_length=1, max_length=15, pattern=r"^[A-Za-z0-9][A-Za-z0-9.-]*$")],
    period: Annotated[HistoryPeriod, Query(description="Historical lookback period")] = "1mo",
) -> HistoricalPrices:
    """Fetch historical daily closes. Today's daily bar may be incomplete."""
    try:
        return fetch_history(symbol.upper(), period)
    except MarketDataUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/v1/stocks/{symbol}/technical-analysis", response_model=IndicatorSnapshot)
def stock_technical_analysis(
    symbol: Annotated[str, Path(min_length=1, max_length=15, pattern=r"^[A-Za-z0-9][A-Za-z0-9.-]*$")],
    period: Annotated[HistoryPeriod, Query(description="Historical lookback period")] = "1y",
) -> IndicatorSnapshot:
    """Fetch daily prices and calculate indicators. Unavailable indicators are null."""
    try:
        history = fetch_history(symbol.upper(), period)
    except MarketDataUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return calculate_indicators(history)


@app.post("/api/v1/stocks/{symbol}/research", response_model=ResearchResult)
def stock_research(
    symbol: Annotated[str, Path(min_length=1, max_length=15, pattern=r"^[A-Za-z0-9][A-Za-z0-9.-]*$")],
) -> ResearchResult:
    """Fetch evidence and calculate an experimental rating using free local inference."""
    try:
        history = fetch_history(symbol.upper(), "1y")
        result = evaluate_stock(calculate_indicators(history))
        result.storage = database.save_research(result, history)
        return result
    except MarketDataUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ResearchConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ResearchProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


Ticker = Annotated[str, Path(min_length=1, max_length=15, pattern=r"^[A-Za-z0-9][A-Za-z0-9.-]*$")]


@app.get("/api/v1/storage/status", response_model=database.StorageStatus)
def storage_status():
    return database.status()


@app.get("/api/v1/research-history", response_model=list[database.RunSummary])
def research_history(
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    symbol: Annotated[str | None, Query(min_length=1, max_length=15, pattern=r"^[A-Za-z0-9][A-Za-z0-9.-]*$")] = None,
):
    try:
        return database.list_runs(limit, symbol.upper() if symbol else None)
    except database.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/v1/research-history/{run_id}", response_model=database.SavedRun)
def saved_research(run_id: Annotated[int, Path(gt=0)]):
    try:
        result = database.get_run(run_id)
    except database.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Research snapshot not found.")
    return result


@app.get("/api/v1/watchlist", response_model=list[database.WatchItem])
def watchlist():
    try:
        return database.list_watchlist()
    except database.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/v1/watchlist/quotes", response_model=list[watchlist_quotes.WatchQuote])
def watchlist_prices():
    """Price marks for saved symbols; no inference or writes to saved data."""
    try:
        items = database.list_watchlist()
    except database.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return watchlist_quotes.quotes([item.symbol for item in items])


@app.put("/api/v1/watchlist/{symbol}", response_model=list[database.WatchItem])
def add_to_watchlist(symbol: Ticker):
    try:
        database.add_watch(symbol.upper())
        return database.list_watchlist()
    except database.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.delete("/api/v1/watchlist/{symbol}", response_model=list[database.WatchItem])
def remove_from_watchlist(symbol: Ticker):
    try:
        database.remove_watch(symbol.upper())
        return database.list_watchlist()
    except database.DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/v1/market/pulse", response_model=market_pulse.MarketPulse)
def market_context():
    """Latest daily observations for the five market benchmarks."""
    return market_pulse.get_market_pulse()


@app.get("/api/v1/market/{symbol}/history", response_model=HistoricalPrices)
def market_history(
    symbol: Annotated[str, Path(min_length=1, max_length=5, pattern=r"^[A-Za-z]+$")],
    period: Annotated[HistoryPeriod, Query()] = "1y",
):
    symbol = symbol.upper()
    if symbol not in market_pulse.MARKET_INSTRUMENTS:
        raise HTTPException(status_code=404, detail="Unknown market benchmark.")
    try:
        return market_pulse.instrument_history(symbol, period)
    except MarketDataUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/v1/paper/portfolio")
def paper_portfolio():
    try:
        return paper.portfolio()
    except paper.PaperError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@app.post("/api/v1/paper/quotes/{symbol}")
def paper_quote(symbol: Ticker):
    try:
        return paper.quote(symbol)
    except paper.PaperError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@app.post("/api/v1/paper/orders")
def paper_order(request: paper.OrderRequest):
    try:
        return paper.place_order(request)
    except paper.PaperError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@app.post("/api/v1/paper/refresh")
def paper_refresh():
    try:
        return paper.refresh()
    except paper.PaperError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
