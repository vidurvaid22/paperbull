from datetime import date
import os
import unittest
from unittest.mock import patch, Mock

from backend.app.indicators import calculate_indicators
from backend.app.research import CategoryAssessment, ModelAssessment, ResearchConfigError, evaluate_stock, score_assessment, _local_assessment
from backend.app.research_sentiment import NewsClassification
from backend.app.research_evidence import Evidence, _news_evidence, _issuer_names
from backend.tests.test_indicators import history_from_closes


def assessment(risk="moderate"):
    def c(ids):
        return CategoryAssessment(score=8, rationale="Synthetic test evidence", evidence_ids=ids)
    return ModelAssessment(technical=c(["TECH"]), fundamentals=c(["FUND"]),
                           analysts=c(["ANALYST"]), sentiment=c(["NEWS1", "MARKET"]),
                           risk=risk, risk_evidence_ids=["FUND"], risk_summary="Example risk",
                           bull_case="Example", bear_case="Example", catalysts=[], uncertainties=[])


EVIDENCE = [Evidence(id=id, category=cat, title="Test", url="https://example.com", data={}, retrieved_on="2026-12-22")
            for id, cat in [("FUND", "fundamentals"), ("ANALYST", "analysts"),
                            ("NEWS1", "sentiment"), ("NEWS2", "sentiment"), ("MARKET", "sentiment")]]


class FreeResearchTests(unittest.TestCase):
    def test_rating_and_risk_override(self):
        self.assertEqual(score_assessment(assessment(), EVIDENCE)[:2], (8.0, "BUY"))
        self.assertEqual(score_assessment(assessment("high"), EVIDENCE)[:2], (8.0, "NO_BUY"))

    def test_rejects_made_up_or_wrong_category_evidence(self):
        result = assessment()
        result.fundamentals.evidence_ids = ["NEWS1"]
        self.assertEqual(score_assessment(result, EVIDENCE)[:2], (None, "INSUFFICIENT_DATA"))
        result.fundamentals.evidence_ids = ["MADEUP"]
        self.assertEqual(score_assessment(result, EVIDENCE)[:2], (None, "INSUFFICIENT_DATA"))

    def test_news_date_and_url_filters(self):
        today = date(2026, 12, 22)
        def story(url, published):
            return {"content": {"title": "Apple reports results", "pubDate": published, "canonicalUrl": {"url": url}}}
        stories = _news_evidence([story("https://example.com/a", "2026-12-21"),
                                  story("https://example.com/a", "2026-12-21"),
                                  story("https://example.com/old", "2026-10-01"),
                                  story("javascript:alert(1)", "2026-12-21")], today, "AAPL", ["Apple"])
        self.assertEqual(len(stories), 1)

    @patch("backend.app.research._local_assessment")
    @patch("backend.app.research.collect_evidence")
    def test_skips_model_when_evidence_missing(self, collect, run):
        technical = calculate_indicators(history_from_closes(list(range(1, 251))))
        collect.return_value = ([], ["Missing news"])
        result = evaluate_stock(technical, today=date.fromisoformat(technical.as_of))
        self.assertEqual(result.rating, "INSUFFICIENT_DATA")
        run.assert_not_called()

    @patch.dict(os.environ, {"STOCKLENS_OLLAMA_HOST": "127.0.0.1"})
    @patch("backend.app.research.httpx.Client")
    def test_only_loopback_and_validated_local_response(self, client):
        technical = calculate_indicators(history_from_closes(list(range(1, 251))))
        ctx = client.return_value.__enter__.return_value
        response = Mock()
        response.json.return_value = {"done": True, "message": {"content": NewsClassification(labels=[
            {"id": "NEWS1", "sentiment": "mixed"}, {"id": "NEWS2", "sentiment": "neutral"}]).model_dump_json()}}
        ctx.post.return_value = response
        result = _local_assessment("qwen3:4b", technical, EVIDENCE)
        self.assertEqual(result.labels[0].sentiment, "mixed")
        prompt = ctx.post.call_args.kwargs["json"]["messages"][1]["content"]
        self.assertNotIn("MARKET", prompt)
        self.assertNotIn("sma_200", prompt)
        self.assertEqual(ctx.post.call_args.args[0], "http://127.0.0.1:11434/api/chat")
        self.assertFalse(client.call_args.kwargs["trust_env"])


    @patch.dict(os.environ, {"STOCKLENS_OLLAMA_HOST": "ollama"})
    @patch("backend.app.research.httpx.Client")
    def test_private_compose_model_endpoint(self, client):
        technical = calculate_indicators(history_from_closes(list(range(1, 251))))
        ctx = client.return_value.__enter__.return_value
        ctx.post.return_value.json.return_value = {
            "done": True,
            "message": {"content": NewsClassification(labels=[
                {"id": "NEWS1", "sentiment": "neutral"}, {"id": "NEWS2", "sentiment": "mixed"}
            ]).model_dump_json()}
        }
        _local_assessment("qwen3:4b", technical, EVIDENCE)
        self.assertEqual(ctx.post.call_args.args[0], "http://ollama:11434/api/chat")

    @patch.dict(os.environ, {"STOCKLENS_OLLAMA_HOST": "example.com"})
    @patch("backend.app.research.httpx.Client")
    def test_rejects_remote_model_host(self, client):
        technical = calculate_indicators(history_from_closes(list(range(1, 251))))
        with self.assertRaises(ResearchConfigError):
            _local_assessment("qwen3:4b", technical, EVIDENCE)
        client.assert_not_called()

    def test_irrelevant_yahoo_headlines_are_excluded(self):
        today = date(2026, 12, 22)
        names = _issuer_names({"longName": "Apple Inc."})
        self.assertEqual(names, ["Apple"])
        headlines = [
            "Is 65 Too Late For A Roth Conversion?",
            "How Wall Street legend Carl Icahn lost most of his fortune",
            "AAPL shares move after earnings",
            "Apple announces new product",
            "How to make apple pie",
            "The 5 Largest Companies",
        ]
        stories = [{"title": title, "providerPublishTime": 1797897600,
                    "link": f"https://example.com/{i}"} for i, title in enumerate(headlines)]
        results = _news_evidence(stories, today, "AAPL", names)
        self.assertEqual([item.title for item in results], headlines[2:4])
