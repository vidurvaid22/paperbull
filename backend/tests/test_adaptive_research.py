"""Synthetic regression tests for the insufficient-evidence cases."""
from datetime import date
from unittest.mock import Mock, patch
import pandas as pd
import unittest

from backend.app.indicators import calculate_indicators
from backend.app.research import evaluate_stock
from backend.app.research_evidence import _issuer_names, _news_evidence, collect_evidence
from backend.app.research_quant import fundamental_assessment
from backend.tests.test_indicators import history_from_closes
from backend.tests.test_quantitative_research import source


class AdaptiveResearchTests(unittest.TestCase):
    def test_loss_making_company_uses_reported_sales_multiple(self):
        metrics = {"revenueGrowth": .4, "profitMargins": -.25,
                   "totalRevenue": 1000, "freeCashflow": -100,
                   "trailingPE": -10, "forwardPE": -5, "priceToSalesTrailing12Months": 4}
        result, facts = fundamental_assessment(source("FUND", "fundamentals", {"metrics": metrics}))
        self.assertIsNotNone(result.score)
        self.assertEqual(facts["valuation_basis"], "priceToSalesTrailing12Months")
        self.assertEqual(facts["component_scores"]["profit_margin"], 0)
        self.assertEqual(facts["component_scores"]["free_cash_flow_margin"], 0)

    def test_lender_uses_roe_and_book_not_free_cashflow(self):
        result, facts = fundamental_assessment(source("FUND", "fundamentals",
            {"industry": "Banks - Regional", "metrics": {
                "revenueGrowth": .15, "profitMargins": .08, "returnOnEquity": .10, "priceToBook": 1.5}}))
        self.assertIsNotNone(result.score)
        self.assertEqual(facts["fundamental_profile"], "bank_or_lender")
        self.assertEqual(facts["valuation_basis"], "priceToBook")
        self.assertNotIn("free_cash_flow_margin", facts["component_scores"])

    def test_operating_margin_fallback_is_disclosed(self):
        result, facts = fundamental_assessment(source("FUND", "fundamentals", {"metrics": {
            "revenueGrowth": .2, "profitMargins": -.1, "operatingMargins": -.2,
            "priceToSalesTrailing12Months": 2}}))
        self.assertIsNotNone(result.score)
        self.assertIn("fallback", result.rationale)
        self.assertEqual(facts["component_scores"]["operating_margin"], 0)

    def test_missing_value_is_not_a_zero_score(self):
        result, facts = fundamental_assessment(source("FUND", "fundamentals", {"metrics": {
            "revenueGrowth": .3, "profitMargins": -.1, "operatingMargins": -.2}}))
        self.assertIsNone(result.score)
        self.assertIn("usable positive valuation ratio", result.rationale)

    def test_alias_and_headline_dedup(self):
        names = _issuer_names({"longName": "Nebius Group N.V.", "shortName": "Nebius Group"})
        self.assertIn("Nebius", names)
        def story(title, url):
            return {"title": title, "providerPublishTime": 1797897600, "link": url}
        results = _news_evidence([
            story("Nebius announces new data center", "https://example.com/1?utm_source=a"),
            story("Nebius announces new data center", "https://example.org/syndicated"),
            story("Nebius announces new data center!", "https://example.com/1?utm_source=b"),
            story("NBIS reports quarterly results", "https://example.com/2"),
            story("Retirement account tips", "https://example.com/3"),
        ], date(2026, 12, 22), "NBIS", names)
        self.assertEqual(len(results), 2)

    def test_same_currency_sales_ratio_fallback(self):
        metrics = {"revenueGrowth": .3, "profitMargins": -.1, "operatingMargins": -.2,
                   "totalRevenue": 100, "marketCap": 300}
        inputs = {"metrics": metrics, "currency": "USD", "market_currency": "USD"}
        score, facts = fundamental_assessment(source("FUND", "fundamentals", inputs))
        self.assertIsNotNone(score.score)
        self.assertEqual(facts["reported_metrics"]["derived_price_to_sales"], 3)
        inputs["market_currency"] = "GBP"
        self.assertIsNone(fundamental_assessment(source("FUND", "fundamentals", inputs))[0].score)

    @patch("backend.app.research_evidence.fetch_history")
    def test_targeted_search_collects_issuer_alias_and_preserves_non_pe_metrics(self, fetch):
        provider = Mock()
        ticker = provider.Ticker.return_value
        ticker.get_info.return_value = {"longName": "Nebius Group N.V.",
             "revenueGrowth": .2, "profitMargins": -.1, "priceToSalesTrailing12Months": 3}
        ticker.get_recommendations.return_value = pd.DataFrame([{"period": "0m", "strongBuy": 1,
             "buy": 1, "hold": 1, "sell": 0, "strongSell": 0}])
        ticker.get_analyst_price_targets.return_value = {"current": 100, "mean": 110}
        ticker.get_news.return_value = []
        def search(query, **kwargs):
            stories = [{"title": title, "providerPublishTime": 1797897600,
                        "link": f"https://example.com/{i}"}
                       for i, title in enumerate(["Nebius expands capacity", "NBIS releases results"])]
            return Mock(news=stories if query == "Nebius stock" else [])
        provider.Search.side_effect = search
        fetch.return_value = history_from_closes(list(range(100, 121)))
        fetch.return_value.prices[-1].date = "2026-12-22"
        with patch.dict("sys.modules", {"yfinance": provider}):
            evidence, gaps = collect_evidence("NBIS", date(2026, 12, 22))
        self.assertEqual(gaps, [])
        self.assertIn("FUND", [item.id for item in evidence])
        self.assertEqual(sum(item.id.startswith("NEWS") for item in evidence), 2)

    @patch("backend.app.research._local_assessment")
    @patch("backend.app.research.collect_evidence")
    def test_missing_news_keeps_independent_scores(self, collect, local):
        tech = calculate_indicators(history_from_closes(list(range(1, 252))))
        fund = source("FUND", "fundamentals", {"metrics": {
            "revenueGrowth": .1, "profitMargins": .1, "totalRevenue": 100,
            "freeCashflow": 10, "trailingPE": 20}})
        analyst = source("ANALYST", "analysts", {"recommendations": {
            "strongBuy": 1, "buy": 2, "hold": 3, "sell": 1, "strongSell": 0},
            "targets": {"current": 100, "mean": 105}})
        collect.return_value = ([fund, analyst], ["Missing news"])
        result = evaluate_stock(tech, today=date.fromisoformat(tech.as_of))
        self.assertEqual(result.rating, "INSUFFICIENT_DATA")
        self.assertIsNone(result.score)
        self.assertIsNotNone(result.partial_assessments["fundamentals"].score)
        self.assertIsNotNone(result.partial_assessments["analysts"].score)
        self.assertIsNotNone(result.partial_assessments["technical"].score)
        self.assertIsNone(result.partial_assessments["sentiment"].score)
        local.assert_not_called()
