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
        "totalDebt", "totalCash", "earningsGrowth", "operatingMargins", "returnOnEquity",
        "priceToBook", "priceToSalesTrailing12Months", "marketCap"
    )}
    growth, margin = metrics["revenueGrowth"], metrics["profitMargins"]
    revenue, fcf = metrics["totalRevenue"], metrics["freeCashflow"]
    industry = str(source.data.get("industry") or "").lower()
    lender = industry.startswith("banks") or industry in {"credit services", "mortgage finance"}
    facts = {"reported_metrics": metrics, "currency": source.data.get("currency"),
             "fundamental_profile": "bank_or_lender" if lender else "operating_company",
             "industry": source.data.get("industry"), "valuation_basis": None,
             "debt_to_cash": None, "free_cash_flow_margin_pct": None,
             "component_scores": {}, "component_weights": {}, "bands": {}, "missing_inputs": []}
    debt, cash = metrics["totalDebt"], metrics["totalCash"]
    if not lender and debt is not None and debt >= 0 and cash is not None and cash > 0:
        facts["debt_to_cash"] = round(debt / cash, 4)
    if not lender and revenue is not None and revenue > 0 and fcf is not None:
        facts["free_cash_flow_margin_pct"] = round(fcf / revenue * 100, 4)

    parts, weights, bands, notes, missing = {}, {}, {}, [], []
    def add(label, value, weight, low, high, *, inverse=False, display=None):
        if value is None:
            missing.append(label.replace("_", " "))
            return
        score = _score_range(value, low, high)
        parts[label] = 10 - score if inverse else score
        weights[label] = weight
        bands[label] = [low, high]
        if display:
            notes.append(display)

    add("revenue_growth", growth, .30, -.10, .20,
        display=f"Revenue growth {growth*100:.2f}%." if growth is not None else None)
    add("profit_margin", margin, .30, 0, .25,
        display=f"Profit margin {margin*100:.2f}%." if margin is not None else None)

    if lender:
        roe = metrics["returnOnEquity"]
        add("return_on_equity", roe, .20, 0, .20,
            display=f"Return on equity {roe*100:.2f}%." if roe is not None else None)
        notes.append("Bank/lender profile uses return on equity instead of industrial free cash flow.")
        valuation_options = [("priceToBook", .5, 4), ("trailingPE", 10, 40), ("forwardPE", 10, 40)]
    else:
        if revenue is not None and revenue > 0 and fcf is not None:
            fcf_margin = fcf / revenue
            add("free_cash_flow_margin", fcf_margin, .20, 0, .20,
                display=f"Free-cash-flow margin {fcf_margin*100:.2f}%.")
        else:
            op = metrics["operatingMargins"]
            add("operating_margin", op, .20, 0, .20,
                display=f"Operating margin {op*100:.2f}% (fallback; free cash flow unavailable)." if op is not None else None)
        valuation_options = [("trailingPE", 10, 40), ("forwardPE", 10, 40),
                             ("priceToSalesTrailing12Months", .5, 10)]
        # When reported earnings are negative or zero, prioritize sales valuation
        # rather than treating a forward profit estimate as established earnings.
        if margin is not None and margin <= 0:
            valuation_options = [("priceToSalesTrailing12Months", .5, 10), ("forwardPE", 10, 40)]

    # A sales multiple can also be computed from a same-currency market
    # capitalization and revenue snapshot. Never divide across unknown currencies.
    sales = metrics["priceToSalesTrailing12Months"]
    cap = metrics["marketCap"]
    financial_currency, market_currency = source.data.get("currency"), source.data.get("market_currency")
    if ((sales is None or sales <= 0) and cap is not None and cap > 0
            and revenue is not None and revenue > 0
            and financial_currency and financial_currency == market_currency):
        metrics["derived_price_to_sales"] = cap / revenue
        valuation_options = [
            ("derived_price_to_sales", low, high) if key == "priceToSalesTrailing12Months" else (key, low, high)
            for key, low, high in valuation_options
        ]
    for basis, low, high in valuation_options:
        value = metrics[basis]
        if value is not None and value > 0:
            facts["valuation_basis"] = basis
            add("valuation", value, .20, low, high, inverse=True,
                display=f"{basis} {value:.2f}x (valuation basis).")
            break
    else:
        missing.append("usable positive valuation ratio (" + ", ".join(key for key, _, _ in valuation_options) + ")")
    if facts["debt_to_cash"] is not None:
        notes.append(f"Debt/cash is {facts['debt_to_cash']:.2f}x (not debt/equity).")
    facts.update(component_scores={k: round(v, 4) for k, v in parts.items()},
                 component_weights=weights, bands=bands, missing_inputs=missing)
    rationale = " ".join(notes)
    if missing:
        return CategoryAssessment(score=None, rationale=(rationale + " Missing: " + "; ".join(missing) + ".").strip(),
                                  evidence_ids=[source.id]), facts
    score = round(sum(parts[k] * weights[k] for k in parts), 2)
    rationale += " Fixed experimental bands; alternate valuation profiles are not peer-adjusted or backtested."
    return CategoryAssessment(score=score, rationale=rationale.strip(), evidence_ids=[source.id]), facts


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
    if "FUND" in by_id:
        fundamental, fundamental_facts = fundamental_assessment(by_id["FUND"])
    else:
        fundamental = CategoryAssessment(score=None, rationale="Fundamental source unavailable.", evidence_ids=[])
        fundamental_facts = {}
    if "ANALYST" in by_id:
        analyst, analyst_facts = analyst_assessment(by_id["ANALYST"])
    else:
        analyst = CategoryAssessment(score=None, rationale="Analyst source unavailable.", evidence_ids=[])
        analyst_facts = {}
    return ({"technical": tech, "fundamentals": fundamental, "analysts": analyst},
            {"technical": tech_facts, "fundamentals": fundamental_facts, "analysts": analyst_facts})
