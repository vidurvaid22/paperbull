"""Deterministic indicators computed from chronological daily closing prices."""

from math import sqrt
from statistics import mean, stdev

from pydantic import BaseModel

from backend.app.market_data import HistoricalPrices


class IndicatorSnapshot(BaseModel):
    symbol: str
    period: str
    observations: int
    history_start: str
    as_of: str
    last_close: float
    period_return_pct: float | None
    sma_20: float | None
    sma_50: float | None
    sma_200: float | None
    rsi_14: float | None
    macd: float | None
    macd_signal_9: float | None
    macd_histogram: float | None
    annualized_volatility_pct: float | None
    data_source: str
    price_adjustment: str
    note: str


def _sma(values: list[float], window: int) -> float | None:
    return mean(values[-window:]) if len(values) >= window else None


def _ema(values: list[float], window: int) -> list[float]:
    """Seed with a simple average, then smooth using alpha = 2/(window+1)."""
    if len(values) < window:
        return []
    alpha = 2 / (window + 1)
    result = [mean(values[:window])]
    for value in values[window:]:
        result.append(alpha * value + (1 - alpha) * result[-1])
    return result


def _rsi(closes: list[float], window: int = 14) -> float | None:
    """Wilder RSI with an initial mean and subsequent recursive smoothing.

    A completely flat window is defined as neutral (50).
    """
    if len(closes) < window + 1:
        return None

    changes = [b - a for a, b in zip(closes, closes[1:])]
    gains = [max(change, 0) for change in changes]
    losses = [max(-change, 0) for change in changes]
    avg_gain = mean(gains[:window])
    avg_loss = mean(losses[:window])

    for gain, loss in zip(gains[window:], losses[window:]):
        avg_gain = (avg_gain * (window - 1) + gain) / window
        avg_loss = (avg_loss * (window - 1) + loss) / window

    if avg_loss == 0:
        return 50.0 if avg_gain == 0 else 100.0
    return 100 - 100 / (1 + avg_gain / avg_loss)


def calculate_indicators(history: HistoricalPrices) -> IndicatorSnapshot:
    closes = [price.close for price in history.prices]
    if not closes:
        raise ValueError("At least one closing price is required.")

    fast, slow = _ema(closes, 12), _ema(closes, 26)
    # Both arrays now align at the 26th close.
    macd_series = [a - b for a, b in zip(fast[14:], slow)]
    signal_series = _ema(macd_series, 9)
    macd = macd_series[-1] if macd_series else None
    signal = signal_series[-1] if signal_series else None
    histogram = macd - signal if macd is not None and signal is not None else None

    returns = [b / a - 1 for a, b in zip(closes, closes[1:])]
    volatility = stdev(returns) * sqrt(252) * 100 if len(returns) >= 2 else None

    def rounded(value: float | None) -> float | None:
        return round(value, 4) if value is not None else None

    return IndicatorSnapshot(
        symbol=history.symbol,
        period=history.period,
        observations=len(closes),
        history_start=history.prices[0].date,
        as_of=history.prices[-1].date,
        last_close=closes[-1],
        period_return_pct=rounded(100 * (closes[-1] / closes[0] - 1)) if len(closes) >= 2 else None,
        sma_20=rounded(_sma(closes, 20)),
        sma_50=rounded(_sma(closes, 50)),
        sma_200=rounded(_sma(closes, 200)),
        rsi_14=rounded(_rsi(closes)),
        macd=rounded(macd),
        macd_signal_9=rounded(signal),
        macd_histogram=rounded(histogram),
        annualized_volatility_pct=rounded(volatility),
        data_source=history.data_source,
        price_adjustment=history.price_adjustment,
        note="Null means insufficient observations. Latest daily bar may be incomplete. "
             "Indicators use the supplied window; volatility assumes 252 trading days/year.",
    )
