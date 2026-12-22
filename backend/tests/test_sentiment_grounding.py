import unittest

from backend.app.research_sentiment import NewsClassification, aggregate_sentiment, build_cases
from backend.app.indicators import calculate_indicators
from backend.tests.test_indicators import history_from_closes
from backend.tests.test_quantitative_research import source


class SentimentGroundingTests(unittest.TestCase):
    def setUp(self):
        self.sources = [source("NEWS1", "sentiment", {}), source("NEWS2", "sentiment", {}),
                        source("MARKET", "sentiment", {"period_return_pct": .8875})]

    def test_positive_market_return_is_not_reversed(self):
        labels = NewsClassification(labels=[{"id": "NEWS1", "sentiment": "mixed"},
                                            {"id": "NEWS2", "sentiment": "neutral"}])
        result, facts = aggregate_sentiment(labels, self.sources)
        self.assertEqual(facts["market_direction"], "positive")
        self.assertIn("benchmark direction is positive", result.rationale)
        self.assertGreater(result.score, 5)

    def test_duplicate_or_invented_news_id_withholds_score(self):
        for second in ("NEWS1", "NEWS999"):
            labels = NewsClassification(labels=[{"id": "NEWS1", "sentiment": "positive"},
                                                {"id": second, "sentiment": "positive"}])
            self.assertIsNone(aggregate_sentiment(labels, self.sources)[0].score)

    def test_uncertain_news_is_not_assumed_neutral(self):
        labels = NewsClassification(labels=[{"id": "NEWS1", "sentiment": "uncertain"},
                                            {"id": "NEWS2", "sentiment": "positive"}])
        self.assertIsNone(aggregate_sentiment(labels, self.sources)[0].score)

    def test_cases_do_not_reverse_sma200_or_market(self):
        tech = calculate_indicators(history_from_closes(list(range(1, 252))))
        tech.last_close = 341.54
        tech.sma_20, tech.sma_50, tech.sma_200 = 344.49, 345.61, 311.48
        tech.annualized_volatility_pct = 25.44
        facts = {"technical": {"sma_20": 344.49, "sma_50": 345.61, "sma_200": 311.48},
                 "fundamentals": {"reported_metrics": {"revenueGrowth": .117, "profitMargins": .276}},
                 "analysts": {"mean_target_upside_pct": 2.5743}}
        sentiment = {"market_direction": "positive", "news_labels": []}
        cases = build_cases(tech, facts, sentiment)
        self.assertIn("above its long-term", cases["bull_case"])
        self.assertIn("benchmark return is positive", cases["bull_case"])
        self.assertNotIn("below its long-term", cases["bear_case"])
        self.assertIn("below its short-term", cases["bear_case"])
        self.assertEqual(cases["risk"], "moderate")
