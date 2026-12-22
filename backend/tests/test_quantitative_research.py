import unittest
from datetime import date
from unittest.mock import patch

from backend.app.indicators import calculate_indicators
from backend.app.research_quant import technical_assessment, fundamental_assessment, analyst_assessment
from backend.app.research import score_assessment, evaluate_stock
from backend.app.research_sentiment import NewsClassification
from backend.app.research_evidence import Evidence
from backend.tests.test_indicators import history_from_closes
from backend.tests.test_research import assessment, EVIDENCE


def source(key, category, data):
    return Evidence(id=key, category=category, title="test fixture", url="https://example.invalid",
                    data=data, retrieved_on="2026-12-22")


class QuantitativeResearchTests(unittest.TestCase):
    def test_moving_average_order_from_reported_example(self):
        tech = calculate_indicators(history_from_closes(list(range(1, 252))))
        tech.last_close = 341.54
        tech.sma_20 = 344.4935
        tech.sma_50 = 345.6112
        tech.sma_200 = 311.4798
        score, facts = technical_assessment(tech)
        self.assertIn("SMA20 is below SMA50", score.rationale)
        self.assertEqual(facts["checklist"][3]["relation"], "below")
        self.assertEqual(facts["checklist"][3]["points"], 0)

    def test_analyst_target_calculation(self):
        data = {"recommendations": {"strongBuy": 6, "buy": 20, "hold": 12, "sell": 3, "strongSell": 3},
                "targets": {"current": 341.54, "mean": 350.33212, "median": 360}}
        result, facts = analyst_assessment(source("ANALYST", "analysts", data))
        self.assertAlmostEqual(facts["mean_target_upside_pct"], 2.5743, places=3)
        self.assertAlmostEqual(facts["positive_share_pct"], 59.0909, places=3)
        self.assertEqual(result.score, 5.98)

    def test_fundamentals_debt_cash_not_equity(self):
        data = {"metrics": {"revenueGrowth": .117, "profitMargins": .27604,
                            "totalRevenue": 478833999872, "freeCashflow": 105658376192,
                            "trailingPE": 38.03341, "totalDebt": 94478999552, "totalCash": 56722001920}}
        result, facts = fundamental_assessment(source("FUND", "fundamentals", data))
        self.assertIsNotNone(result.score)
        self.assertAlmostEqual(facts["debt_to_cash"], 1.6657, places=3)
        self.assertIn("not debt/equity", result.rationale)

    def test_missing_target_does_not_create_a_score(self):
        result, facts = analyst_assessment(source("ANALYST", "analysts", {"targets": {"current": 100}}))
        self.assertIsNone(result.score)

    def test_reject_numeric_ai_narrative(self):
        result = assessment()
        result.bull_case = "Invented forecast of 70% returns."
        self.assertEqual(score_assessment(result, EVIDENCE)[:2], (None, "INSUFFICIENT_DATA"))


    @patch("backend.app.research._local_assessment")
    @patch("backend.app.research.collect_evidence")
    def test_quantitative_scores_are_not_written_by_the_model(self, collect, local):
        tech = calculate_indicators(history_from_closes(list(range(1, 252))))
        fund = source("FUND", "fundamentals", {"metrics": {
            "revenueGrowth": .1, "profitMargins": .25, "totalRevenue": 100,
            "freeCashflow": 20, "trailingPE": 30, "totalDebt": 25, "totalCash": 20}})
        analyst = source("ANALYST", "analysts", {"recommendations": {
            "strongBuy": 6, "buy": 20, "hold": 12, "sell": 3, "strongSell": 3},
            "targets": {"current": 341.54, "mean": 350.33212}})
        sources = [fund, analyst, *EVIDENCE[2:4], source("MARKET", "sentiment", {"period_return_pct": .8875})]
        collect.return_value = (sources, [])
        local.return_value = NewsClassification(labels=[{"id": "NEWS1", "sentiment": "positive"},
                                                       {"id": "NEWS2", "sentiment": "positive"}])
        result = evaluate_stock(tech, today=date.fromisoformat(tech.as_of))
        self.assertEqual(result.assessment.analysts.score, 5.98)
        self.assertEqual(result.assessment.sentiment.score, 7.58)
        self.assertEqual(result.quantitative_facts["sentiment"]["market_direction"], "positive")
        self.assertIsNotNone(result.quantitative_facts)
        self.assertIsNotNone(result.score)
        local.assert_called_once()
