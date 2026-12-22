"""Narrow model task and deterministic aggregation of news/market evidence."""

from math import isfinite
from typing import Literal
from pydantic import BaseModel, ConfigDict

from backend.app.indicators import IndicatorSnapshot
from backend.app.research_evidence import Evidence
from backend.app.research_quant import CategoryAssessment


class NewsLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    sentiment: Literal["positive", "negative", "neutral", "mixed", "uncertain"]


class NewsClassification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    labels: list[NewsLabel]


def aggregate_sentiment(classification: NewsClassification, evidence: list[Evidence]) -> tuple[CategoryAssessment, dict]:
    news_ids = {item.id for item in evidence if item.id.startswith("NEWS") and item.category == "sentiment"}
    labels = classification.labels
    provided_ids = [label.id for label in labels]
    facts = {"news_labels": [label.model_dump() for label in labels], "market_return_pct": None,
             "market_direction": None, "news_score": None, "market_score": None,
             "weights": {"news": .8, "market": .2}, "market_scoring_band_pct": [-5, 5]}
    if len(provided_ids) != len(set(provided_ids)) or set(provided_ids) != news_ids:
        return CategoryAssessment(score=None, rationale="Missing, repeated or unknown news IDs.", evidence_ids=[]), facts

    market = next((item for item in evidence if item.id == "MARKET"), None)
    try:
        market_return = float(market.data["period_return_pct"])
        if not isfinite(market_return):
            raise ValueError("Nonfinite benchmark")
    except (AttributeError, KeyError, TypeError, ValueError):
        return CategoryAssessment(score=None, rationale="Valid market benchmark unavailable.", evidence_ids=provided_ids), facts

    direction = "positive" if market_return > 0 else "negative" if market_return < 0 else "flat"
    market_score = max(0., min(10., 5 + market_return))
    facts.update(market_return_pct=market_return, market_direction=direction, market_score=round(market_score, 4))
    values = {"positive": 8., "negative": 2., "neutral": 5., "mixed": 5.}
    usable = [label for label in labels if label.sentiment in values]
    if len(usable) < 2:
        return CategoryAssessment(score=None, rationale="Fewer than two classifiable news items.",
                                  evidence_ids=provided_ids + ["MARKET"]), facts
    news_score = sum(values[label.sentiment] for label in usable) / len(usable)
    facts.update(news_score=round(news_score, 4), usable_news=len(usable),
                 label_scores=values, excluded_uncertain=len(labels) - len(usable))
    counts = {kind: sum(label.sentiment == kind for label in labels)
              for kind in ("positive", "negative", "neutral", "mixed", "uncertain")}
    facts["counts"] = counts
    score = round(.8 * news_score + .2 * market_score, 2)
    rationale = (f"News classification: {counts['positive']} positive, {counts['negative']} negative, "
                 f"{counts['neutral']} neutral, {counts['mixed']} mixed, {counts['uncertain']} uncertain. "
                 f"The benchmark direction is {direction}; the market score is calculated from the reported return. "
                 "Headline-level sentiment is not a comprehensive news or market forecast.")
    return CategoryAssessment(score=score, rationale=rationale, evidence_ids=provided_ids + ["MARKET"]), facts


def build_cases(indicators: IndicatorSnapshot, quantitative_facts: dict,
                sentiment_facts: dict) -> dict:
    """Compose only statements grounded in Python comparisons or model news labels."""
    tech = quantitative_facts["technical"]
    fund = quantitative_facts["fundamentals"]["reported_metrics"]
    analyst = quantitative_facts["analysts"]
    upside = analyst["mean_target_upside_pct"]
    volatility = indicators.annualized_volatility_pct
    positive, negative = [], []

    for field, label in (("sma_20", "short-term moving average"), ("sma_50", "medium-term moving average"),
                         ("sma_200", "long-term moving average")):
        average = tech[field]
        if indicators.last_close > average:
            positive.append(f"Price is above its {label} [TECH].")
        elif indicators.last_close < average:
            negative.append(f"Price is below its {label} [TECH].")
    if fund["revenueGrowth"] > 0:
        positive.append("Reported revenue growth is positive [FUND].")
    elif fund["revenueGrowth"] < 0:
        negative.append("Reported revenue growth is negative [FUND].")
    if fund["profitMargins"] > 0:
        positive.append("Reported profit margin is positive [FUND].")
    elif fund["profitMargins"] < 0:
        negative.append("Reported profit margin is negative [FUND].")
    if upside > 0:
        positive.append("Mean analyst target is above the reported price [ANALYST].")
    elif upside < 0:
        negative.append("Mean analyst target is below the reported price [ANALYST].")
    for item in sentiment_facts["news_labels"]:
        if item["sentiment"] == "positive":
            positive.append(f"Local classifier finds favorable news tone [{item['id']}].")
        elif item["sentiment"] == "negative":
            negative.append(f"Local classifier finds unfavorable news tone [{item['id']}].")
    market_direction = sentiment_facts["market_direction"]
    if market_direction == "positive":
        positive.append("The broad benchmark return is positive [MARKET].")
    elif market_direction == "negative":
        negative.append("The broad benchmark return is negative [MARKET].")

    # Explicit experimental thresholds, not a calibrated probability or a full risk model.
    below_long_average = indicators.last_close < indicators.sma_200
    if volatility >= 50 or upside <= -20:
        risk, risk_summary = "high", "High-risk heuristic triggered by historical volatility or negative analyst-target gap [TECH, ANALYST]."
    elif volatility >= 20 or below_long_average or upside <= 0:
        risk, risk_summary = "moderate", "Moderate-risk heuristic triggered by volatility, long-term price trend or limited analyst-target support [TECH, ANALYST]."
    else:
        risk, risk_summary = "low", "The fixed volatility, trend and target-gap risk thresholds were not triggered [TECH, ANALYST]. This is not a guarantee of safety."
    sentiment_facts["risk_rubric"] = {"high_volatility_pct": 50, "moderate_volatility_pct": 20,
                                      "high_target_gap_pct": -20, "moderate_target_gap_pct": 0,
                                      "below_long_average": below_long_average,
                                      "annualized_volatility_pct": volatility, "mean_target_upside_pct": upside}
    return {
        "risk": risk, "risk_evidence_ids": ["TECH", "ANALYST"], "risk_summary": risk_summary,
        "bull_case": " ".join(positive) or "No favorable conditions identified by the limited rubric.",
        "bear_case": " ".join(negative) or "No adverse conditions identified by the limited rubric.",
        "catalysts": [f"Monitor the developments reported in [{item['id']}]."
                      for item in sentiment_facts["news_labels"] if item["sentiment"] != "uncertain"],
        "uncertainties": ["Headline classifications may be wrong and do not verify reporting.",
                          "Analyst targets and company snapshots may not be current or comparable.",
                          "Fixed score and risk thresholds have not been backtested."],
    }
