"""Bounded local market context using the existing daily-history provider."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from threading import Lock
from time import monotonic
from typing import Literal

from pydantic import BaseModel

from backend.app.market_data import HistoricalPrices, HistoryPeriod, PriceObservation, MarketDataUnavailable, fetch_history

# The VIX provider symbol is internal and not accepted as an arbitrary stock path.
MARKET_INSTRUMENTS = {
    "SPY": ("SPY", "S&P 500", "Large-cap US equities", "USD"),
    "RSP": ("RSP", "Equal-weight S&P 500", "Equal-weight large-cap US equities", "USD"),
    "QQQ": ("QQQ", "Nasdaq-100", "Nasdaq-100 non-financial companies", "USD"),
    "IWM": ("IWM", "Russell 2000", "Small-cap US equities", "USD"),
    "VIX": ("^VIX", "Cboe Volatility Index", "Options-implied S&P 500 volatility index", "points"),
}


class MarketItem(BaseModel):
    symbol: str
    name: str
    description: str
    unit: Literal["USD", "points"]
    status: Literal["available", "unavailable"]
    last_close: float | None = None
    as_of: str | None = None
    previous_close: float | None = None
    change: float | None = None
    change_pct: float | None = None
    sparkline: list[PriceObservation]
    stale: bool = False


class MarketPulse(BaseModel):
    retrieved_at: datetime
    data_source: Literal["yahoo_finance_via_yfinance"] = "yahoo_finance_via_yfinance"
    interval: Literal["1d"] = "1d"
    items: list[MarketItem]
    note: str = "Latest provider daily observations; today's bar can be incomplete. Not streaming quotes."


def instrument_history(symbol: str, period: HistoryPeriod) -> HistoricalPrices:
    provider = MARKET_INSTRUMENTS[symbol][0]
    return fetch_history(provider, period).model_copy(update={"symbol": symbol})


def _market_item(symbol: str) -> MarketItem:
    _, name, description, unit = MARKET_INSTRUMENTS[symbol]
    base = dict(symbol=symbol, name=name, description=description, unit=unit)
    try:
        history = instrument_history(symbol, "1mo")
        if not history.prices:
            raise MarketDataUnavailable("No observations")
        rows = history.prices
        last = rows[-1]
        previous = rows[-2] if len(rows) > 1 else None
        change = last.close - previous.close if previous else None
        pct = (last.close / previous.close - 1) * 100 if previous else None
        age = (datetime.now(timezone.utc).date() - date.fromisoformat(last.date)).days
        return MarketItem(**base, status="available", last_close=last.close, as_of=last.date,
                          previous_close=previous.close if previous else None,
                          change=round(change, 6) if change is not None else None,
                          change_pct=round(pct, 6) if pct is not None else None,
                          sparkline=rows[-20:], stale=not 0 <= age <= 7)
    except (MarketDataUnavailable, ValueError):
        return MarketItem(**base, status="unavailable", sparkline=[])


_lock = Lock()
_cached: MarketPulse | None = None
_expires = 0.0


def get_market_pulse() -> MarketPulse:
    """One shared process cache; per-instrument failures remain visible."""
    global _cached, _expires
    with _lock:
        if _cached is not None and monotonic() < _expires:
            return _cached.model_copy(deep=True)
        # Max three provider requests at once; avoid repeated bursts.
        with ThreadPoolExecutor(max_workers=3) as pool:
            items = list(pool.map(_market_item, MARKET_INSTRUMENTS))
        _cached = MarketPulse(retrieved_at=datetime.now(timezone.utc), items=items)
        _expires = monotonic() + (120 if all(i.status == "available" for i in items) else 30)
        return _cached.model_copy(deep=True)
