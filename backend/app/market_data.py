"""Market data adapter for the local research prototype."""

import math
from typing import Literal

import pandas as pd
from pydantic import BaseModel

HistoryPeriod = Literal["1mo", "3mo", "6mo", "1y"]


class PriceObservation(BaseModel):
    date: str
    close: float


class HistoricalPrices(BaseModel):
    symbol: str
    period: HistoryPeriod
    interval: Literal["1d"] = "1d"
    data_source: Literal["yahoo_finance_via_yfinance"] = "yahoo_finance_via_yfinance"
    price_adjustment: Literal["provider_close_without_auto_adjust"] = "provider_close_without_auto_adjust"
    observations: int
    prices: list[PriceObservation]


class MarketDataUnavailable(Exception):
    """The provider returned no usable observations or the request failed."""


def _download_history(symbol: str, period: HistoryPeriod) -> pd.DataFrame:
    # Import here so unit tests can replace the external provider call.
    import yfinance as yf

    return yf.Ticker(symbol).history(
        period=period,
        interval="1d",
        auto_adjust=False,
        actions=False,
        timeout=10,
        raise_errors=True,
    )


def fetch_history(symbol: str, period: HistoryPeriod) -> HistoricalPrices:
    """Return chronological daily closes, with missing/nonfinite prices removed."""
    try:
        frame = _download_history(symbol, period)
    except Exception as exc:
        raise MarketDataUnavailable("Market data provider request failed.") from exc

    if frame.empty or "Close" not in frame.columns:
        raise MarketDataUnavailable("No price history available for this symbol and period.")

    closes = pd.to_numeric(frame["Close"], errors="coerce").dropna().sort_index()
    closes = closes[~closes.index.duplicated(keep="last")]
    prices = [
        PriceObservation(date=index.date().isoformat(), close=float(value))
        for index, value in closes.items()
        if math.isfinite(value) and value > 0
    ]
    if not prices:
        raise MarketDataUnavailable("No usable closing prices returned.")

    return HistoricalPrices(
        symbol=symbol,
        period=period,
        observations=len(prices),
        prices=prices,
    )
