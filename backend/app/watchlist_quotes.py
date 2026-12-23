"""Recent watchlist marks, isolated from PostgreSQL watchlist CRUD.

Regular-session reported minute closes; percentage change from the latest
observation in the previous available session, not from the first bar today.
Daily observations are a labeled fallback. Unavailable data is not fabricated.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from math import isfinite
from threading import Lock
from time import monotonic
from typing import Literal

from pydantic import BaseModel

MAX_QUOTES = 30
CACHE_SECONDS = 60
ERROR_SECONDS = 30


class WatchQuote(BaseModel):
    symbol: str
    status: Literal["available", "stale", "unavailable", "deferred"] = "unavailable"
    price: float | None = None
    change_pct: float | None = None
    currency: str | None = None
    as_of: str | None = None
    interval: Literal["1m", "1d"] | None = None
    retrieved_at: datetime | None = None


def _now():
    return datetime.now(timezone.utc)


def _quote_from_frame(symbol, frame, meta, interval):
    if frame.empty or "Close" not in frame.columns:
        raise ValueError("No price observations")
    closes = frame["Close"].dropna().sort_index()
    closes = closes[closes.map(lambda v: isfinite(float(v)) and float(v) > 0)]
    if closes.empty:
        raise ValueError("No usable prices")
    timestamp = closes.index[-1]
    as_of = timestamp.date().isoformat()
    if interval == "1m":
        # yfinance returns exchange-local time-zone-aware bars.
        if timestamp.tzinfo is None:
            raise ValueError("Intraday timestamp missing time zone")
        observation = timestamp.to_pydatetime().astimezone(timezone.utc)
        age = _now() - observation
        if age < timedelta(minutes=-2):
            raise ValueError("Future observation")
        as_of = observation.isoformat()
    else:
        age = _now().date() - timestamp.date()
        if age < timedelta(days=-1):
            raise ValueError("Future observation")
    # Exchange-local calendar dates, not UTC dates; pre/post are disabled.
    previous = closes[closes.index.date < timestamp.date()]
    price = float(closes.iloc[-1])
    pct = (price / float(previous.iloc[-1]) - 1)*100 if not previous.empty else None
    return WatchQuote(symbol=symbol, status="stale" if age > timedelta(days=7) else "available",
                      currency="pts" if symbol=="VIX" else meta.get("currency"),
                      price=price, change_pct=round(pct,6) if pct is not None and isfinite(pct) else None,
                      as_of=as_of, interval=interval, retrieved_at=_now())


def _fetch_quote(symbol: str) -> WatchQuote:
    import yfinance as yf
    ticker = yf.Ticker("^VIX" if symbol=="VIX" else symbol)
    # Daily fallback is explicit, never described as live or intraday.
    for period, interval in (("5d", "1m"), ("1mo", "1d")):
        try:
            frame = ticker.history(period=period, interval=interval, auto_adjust=False,
                                   prepost=False, actions=False, timeout=8, raise_errors=True)
            return _quote_from_frame(symbol, frame, ticker.get_history_metadata(), interval)
        except Exception:
            continue
    return WatchQuote(symbol=symbol)


_lock = Lock()
_cache: dict[str, tuple[float, WatchQuote]] = {}


def _safe_fetch(symbol):
    try:
        return _fetch_quote(symbol)
    except Exception:
        return WatchQuote(symbol=symbol)


def quotes(symbols: list[str]) -> list[WatchQuote]:
    # Serialized cache fills prevent overlapping browser sessions spamming Yahoo.
    # A single bounded pool allows partial results when one instrument fails.
    with _lock:
        requested = list(dict.fromkeys(symbols))
        active = requested[:MAX_QUOTES]
        missing = [s for s in active if s not in _cache or _cache[s][0] <= monotonic()]
        if missing:
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(_safe_fetch, missing))
            for symbol, item in zip(missing, results):
                prior = _cache.get(symbol)
                if prior and prior[1].price is not None:
                    old = prior[1]
                    # Do not discard a known price due to a transient outage
                    # or let a fallback daily bar replace a newer intraday bar.
                    older = item.as_of is not None and old.as_of is not None and item.as_of < old.as_of
                    if item.price is None or older:
                        item = old.model_copy(update={"status":"stale"})
                _cache[symbol] = (monotonic() + (CACHE_SECONDS if item.status=="available" else ERROR_SECONDS), item)
        # Drop removed/old entries; never let the local cache grow unbounded.
        for key in set(_cache)-set(active):
            del _cache[key]
        return [_cache[s][1].model_copy(deep=True) if s in _cache else WatchQuote(symbol=s,status="deferred")
                for s in requested]
