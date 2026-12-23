"""Persistence API tests, plus opt-in round trip against a disposable test database."""
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import database
from backend.app.main import app
from backend.app.indicators import calculate_indicators
from backend.app.research import ResearchResult
from backend.tests.test_indicators import history_from_closes


def sample(symbol="DEMO"):
    history = history_from_closes(list(range(1, 252)))
    history.symbol = symbol
    technical = calculate_indicators(history)
    research = ResearchResult(
        symbol=symbol, model="qwen3:4b", research_date=technical.as_of,
        technical=technical, evidence=[], assessment=None, score=None,
        rating="INSUFFICIENT_DATA", rating_reasons=["Synthetic test data."],
        weights={"technical": .3, "fundamentals": .3, "analysts": .2, "sentiment": .2},
        buy_threshold=7.5,
    )
    return research, history


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    @patch.dict(os.environ, {"STOCKLENS_DATABASE_URL": ""})
    def test_database_optional(self):
        self.assertEqual(self.client.get("/api/v1/storage/status").json()["status"], "disabled")
        self.assertEqual(self.client.get("/api/v1/watchlist").status_code, 503)
        self.assertEqual(self.client.get("/api/v1/research-history").status_code, 503)
        research, history = sample()
        receipt = database.save_research(research, history)
        self.assertEqual(receipt.status, "disabled")
        with patch("backend.app.main.fetch_history", return_value=history), patch(
            "backend.app.main.evaluate_stock", return_value=research
        ):
            result = self.client.post("/api/v1/stocks/DEMO/research")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["storage"]["status"], "disabled")
        self.assertEqual(result.json()["rating"], "INSUFFICIENT_DATA")

    @patch.dict(os.environ, {"STOCKLENS_DATABASE_URL": "dbname=unused"})
    @patch("backend.app.database.connection", side_effect=database.DatabaseUnavailable("test"))
    def test_unavailable_database_does_not_block_research(self, connect):
        research, history = sample()
        with patch("backend.app.main.fetch_history", return_value=history), patch(
            "backend.app.main.evaluate_stock", return_value=research
        ):
            result = self.client.post("/api/v1/stocks/DEMO/research")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["storage"]["status"], "unavailable")
        self.assertEqual(self.client.get("/api/v1/storage/status").json()["status"], "unavailable")

    def test_validation(self):
        self.assertEqual(self.client.put("/api/v1/watchlist/BAD%20TICKER").status_code, 422)
        self.assertEqual(self.client.get("/api/v1/research-history?limit=1000").status_code, 422)
        self.assertEqual(self.client.get("/api/v1/research-history/0").status_code, 422)


@unittest.skipUnless(os.environ.get("STOCKLENS_TEST_DATABASE_URL"), "Set a disposable PostgreSQL test DB for integration tests.")
class PostgreSQLRoundTripTests(unittest.TestCase):
    def test_saved_run_and_watchlist_round_trip(self):
        # Only run against a fresh disposable database supplied explicitly.
        with patch.dict(os.environ, {"STOCKLENS_DATABASE_URL": os.environ["STOCKLENS_TEST_DATABASE_URL"]}):
            client = TestClient(app)
            database.initialize()
            database.initialize()  # idempotent schema setup
            self.assertEqual(client.get("/api/v1/storage/status").json()["status"], "ready")
            research, history = sample("DEMO")
            with patch("backend.app.main.fetch_history", return_value=history), patch(
                "backend.app.main.evaluate_stock", return_value=research
            ):
                saved = client.post("/api/v1/stocks/DEMO/research")
            self.assertEqual(saved.status_code, 200, saved.text)
            receipt = saved.json()["storage"]
            self.assertEqual(receipt["status"], "saved")
            run_id = receipt["run_id"]
            listing = client.get("/api/v1/research-history?symbol=demo").json()
            self.assertEqual(listing[0]["id"], run_id)
            reopened = client.get(f"/api/v1/research-history/{run_id}").json()
            self.assertEqual(reopened["history"]["prices"], history.model_dump()["prices"])
            self.assertEqual(reopened["research"]["rating_reasons"], research.rating_reasons)
            self.assertEqual(reopened["research"]["storage"]["run_id"], run_id)
            self.assertEqual(client.get("/api/v1/research-history/999999999").status_code, 404)
            self.assertEqual(client.put("/api/v1/watchlist/demo").status_code, 200)
            self.assertEqual(client.put("/api/v1/watchlist/DEMO").status_code, 200)
            items = client.get("/api/v1/watchlist").json()
            self.assertEqual(sum(item["symbol"] == "DEMO" for item in items), 1)
            self.assertEqual(client.delete("/api/v1/watchlist/DEMO").status_code, 200)
            self.assertNotIn("DEMO", [item["symbol"] for item in client.get("/api/v1/watchlist").json()])
