"""StockLens AI — milestone 1: a small, testable research API."""

from fastapi import FastAPI
from pydantic import BaseModel, Field
from typing import Annotated

from backend.app.technical import calculate_snapshot

app = FastAPI(
    title="StockLens AI",
    version="0.1.0",
    description="Stock research infrastructure; not a source of live prices or investment advice.",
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
