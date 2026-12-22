"""StockLens AI — milestone 2: historical market data."""

from fastapi import FastAPI, HTTPException, Path, Query
from pydantic import BaseModel, Field
from typing import Annotated

from backend.app.technical import calculate_snapshot
from backend.app.market_data import (
    HistoricalPrices,
    HistoryPeriod,
    MarketDataUnavailable,
    fetch_history,
)

app = FastAPI(
    title="StockLens AI",
    version="0.2.0",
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
