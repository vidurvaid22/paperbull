"""Transparent quantitative research rubric; experimental and not backtested."""

from math import isfinite
from pydantic import BaseModel, Field
from backend.app.indicators import IndicatorSnapshot
from backend.app.research_evidence import Evidence


class CategoryAssessment(BaseModel):
    score: float | None = Field(ge=0, le=10)
    rationale: str
    evidence_ids: list[str]


def _score_range(value: float, low: float, high: float) -> float:
    return min(10.0, max(0.0, 10 * (value - low) / (high - low)))


def _comparison(a: float, b: float) -> str:
    return "above" if a > b else "below" if a < b else "equal to"


def _number(value) -> float | None:
    try:
        n = float(value)
        return n if isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None


def technical_assessment(t: IndicatorSnapshot) -> tuple[CategoryAssessment, dict]:
    facts = {"last_close": t.last_close, "sma_20": t.sma_20, "sma_50": t.sma_50,
             "sma_200": t.sma_200, "rsi_14": t.rsi_14, "macd_histogram": t.macd_histogram,
             "period_return_pct": t.period_return_pct, "annualized_volatility_pct": t.annualized_volatility_pct}
    if any(facts[key] is None for key in facts):
        return CategoryAssessment(score=None, rationale="Incomplete technical history.", evidence_ids=["TECH"]), facts
    checks = [
        ("Price vs SMA20", t.last_close, t.sma_20, 1.0),
        ("Price vs SMA50", t.last_close, t.sma_50, 1.0),
        ("Price vs SMA200", t.last_close, t.sma_200, 2.0),
        ("SMA20 vs SMA50", t.sma_20, t.sma_50, 1.0),
        ("SMA50 vs SMA200", t.sma_50, t.sma_200, 1.5),
        ("MACD histogram vs zero", t.macd_histogram, 0, 1.5),
        ("Period price return vs zero", t.period_return_pct, 0, 1.0),
    ]
    checklist = [
        {"check": label, "relation": _comparison(a, b), "left": a, "right": b,
         "points": points * (1 if a > b else 0.5 if a == b else 0), "max_points": points}
        for label, a, b, points in checks
    ]
    rsi_points = 1.0 if 50 < t.rsi_14 <= 70 else 0.5 if 30 <= t.rsi_14 <= 50 or t.rsi_14 > 70 else 0.25
    score = round(sum(item["points"] for item in checklist) + rsi_points, 2)
    facts.update(checklist=checklist, rsi_points=rsi_points)
    rationale = (
        f"Price is {_comparison(t.last_close, t.sma_20)} SMA20, "
        f"{_comparison(t.last_close, t.sma_50)} SMA50, and {_comparison(t.last_close, t.sma_200)} SMA200. "
        f"SMA20 is {_comparison(t.sma_20, t.sma_50)} SMA50; "
        f"SMA50 is {_comparison(t.sma_50, t.sma_200)} SMA200. "
        f"RSI {t.rsi_14:.2f}; MACD histogram {t.macd_histogram:.2f}; "
        f"period price return {t.period_return_pct:.2f}%; annualized volatility {t.annualized_volatility_pct:.2f}%. "
        "The score is a fixed trend/momentum checklist, not a forecast."
    )
    return CategoryAssessment(score=score, rationale=rationale, evidence_ids=["TECH"]), facts


def fundamental_assessment(source: Evidence) -> tuple[CategoryAssessment, dict]:
    raw = source.data.get("metrics", {})
    metrics = {k: _number(raw.get(k)) for k in (
        "revenueGrowth", "profitMargins", "totalRevenue", "freeCashflow", "trailingPE", "forwardPE",
        "totalDebt", "totalCash", "earningsGrowth"
    )}
    growth, margin = metrics["revenueGrowth"], metrics["profitMargins"]
    revenue, fcf = metrics["totalRevenue"], metrics["freeCashflow"]
    pe_key = "trailingPE" if metrics["trailingPE"] is not None and metrics["trailingPE"] > 0 else "forwardPE"
    pe = metrics[pe_key]
    facts = {"reported_metrics": metrics, "currency": source.data.get("currency"),
             "valuation_basis": pe_key, "debt_to_cash": None, "free_cash_flow_margin_pct": None}
    debt, cash = metrics["totalDebt"], metrics["totalCash"]
    if debt is not None and debt >= 0 and cash is not None and cash > 0:
        facts["debt_to_cash"] = round(debt / cash, 4)
    if growth is None or margin is None or revenue is None or revenue <= 0 or fcf is None or pe is None or pe <= 0:
        return CategoryAssessment(score=None, rationale="Missing or unsuitable profitability, growth, cash flow or P/E data.",
                                  evidence_ids=[source.id]), facts
    fcf_margin = fcf / revenue
    facts["free_cash_flow_margin_pct"] = round(fcf_margin * 100, 4)
    # Broad absolute bands, deliberately disclosed rather than pretending to know peer valuation.
    parts = {
        "revenue_growth": _score_range(growth, -0.10, 0.20),
        "profit_margin": _score_range(margin, 0, 0.25),
        "free_cash_flow_margin": _score_range(fcf_margin, 0, 0.20),
        "positive_pe_valuation": 10 - _score_range(pe, 10, 40),
    }
    weights = {"revenue_growth": .30, "profit_margin": .30, "free_cash_flow_margin": .20, "positive_pe_valuation": .20}
    facts.update(component_scores={k: round(v, 4) for k, v in parts.items()}, component_weights=weights,
                 bands={"revenue_growth_pct": [-10, 20], "profit_margin_pct": [0, 25],
                        "fcf_margin_pct": [0, 20], "pe_lower_is_higher_score": [10, 40]})
    score = round(sum(parts[k] * weights[k] for k in parts), 2)
    cash_note = f" Debt/cash is {facts['debt_to_cash']:.2f}x (not debt/equity)." if facts["debt_to_cash"] is not None else ""
    rationale = (
        f"Revenue growth {growth*100:.2f}%; profit margin {margin*100:.2f}%; "
        f"free-cash-flow margin {fcf_margin*100:.2f}%; {pe_key} {pe:.2f}x."
        + cash_note + " Fixed heuristic bands; no sector-peer or historical valuation benchmark."
    )
    return CategoryAssessment(score=score, rationale=rationale, evidence_ids=[source.id]), facts


def analyst_assessment(source: Evidence) -> tuple[CategoryAssessment, dict]:
    ratings = source.data.get("recommendations", {})
    targets = source.data.get("targets", {})
    rating_scale = {"strongBuy": 10, "buy": 7.5, "hold": 5, "sell": 2.5, "strongSell": 0}
    counts = {k: _number(ratings.get(k)) for k in rating_scale}
    current, mean_target, median = (_number(targets.get(k)) for k in ("current", "mean", "median"))
    facts = {"counts": counts, "current": current, "mean_target": mean_target, "median_target": median,
             "positive_share_pct": None, "mean_target_upside_pct": None, "median_target_upside_pct": None}
    if (any(v is None or v < 0 or not v.is_integer() for v in counts.values())
            or sum(counts.values()) <= 0 or current is None or current <= 0 or mean_target is None or mean_target <= 0):
        return CategoryAssessment(score=None, rationale="Missing valid analyst counts or mean target/current price.",
                                  evidence_ids=[source.id]), facts
    total = sum(counts.values())
    positive = (counts["strongBuy"] + counts["buy"]) / total * 100
    upside = (mean_target / current - 1) * 100
    consensus_score = sum(counts[k] * rating_scale[k] for k in counts) / total
    target_score = _score_range(upside, -20, 20)
    score = round((consensus_score + target_score) / 2, 2)
    facts.update(total=int(total), positive_share_pct=round(positive, 4), mean_target_upside_pct=round(upside, 4),
                 median_target_upside_pct=round((median / current - 1) * 100, 4) if median is not None and median > 0 else None,
                 consensus_score=round(consensus_score, 4), target_score=round(target_score, 4),
                 target_upside_scoring_band_pct=[-20, 20], component_weights={"consensus": .5, "target_upside": .5})
    rationale = (
        f"{int(total)} ratings; {positive:.2f}% buy or strong buy. "
        f"Mean target {mean_target:.2f} vs reported current price {current:.2f}; "
        f"implied upside {upside:.2f}%. Consensus score {consensus_score:.2f}/10, "
        f"target-upside score {target_score:.2f}/10; equal weights. Analyst targets are forecasts, not guarantees."
    )
    return CategoryAssessment(score=score, rationale=rationale, evidence_ids=[source.id]), facts


def quantitative_assessments(indicators: IndicatorSnapshot, evidence: list[Evidence]) -> tuple[dict, dict]:
    by_id = {item.id: item for item in evidence}
    tech, tech_facts = technical_assessment(indicators)
    fundamental, fundamental_facts = fundamental_assessment(by_id["FUND"])
    analyst, analyst_facts = analyst_assessment(by_id["ANALYST"])
    return ({"technical": tech, "fundamentals": fundamental, "analysts": analyst},
            {"technical": tech_facts, "fundamentals": fundamental_facts, "analysts": analyst_facts})
