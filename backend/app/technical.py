"""Pure calculation functions, separate from the HTTP/API layer."""

from math import isclose
from statistics import mean


def calculate_snapshot(symbol: str, closes: list[float]) -> dict:
    """Inputs are validated by the API, in chronological order."""
    last = closes[-1]
    sma = mean(closes[-5:])
    if isclose(last, sma, rel_tol=1e-9):
        position = "at"
    elif last > sma:
        position = "above"
    else:
        position = "below"

    return {
        "symbol": symbol,
        "observations": len(closes),
        "last_close": last,
        "sma_5": round(sma, 4),
        "period_change_pct": round((last / closes[0] - 1) * 100, 4),
        "price_vs_sma_5": position,
        "data_source": "user_supplied_closes",
    }
