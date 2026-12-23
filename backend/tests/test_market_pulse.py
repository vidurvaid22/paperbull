from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app import market_pulse


class MarketPulseTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        market_pulse._cached = None
        market_pulse._expires = 0
        today = datetime.now(timezone.utc).date()
        self.frame = pd.DataFrame({"Close": [100., 102.]}, index=pd.to_datetime([today - timedelta(days=1), today]))

    def tearDown(self):
        market_pulse._cached = None
        market_pulse._expires = 0

    @patch("backend.app.market_data._download_history")
    def test_market_pulse_provider_mapping_order_and_cache(self, download):
        download.return_value = self.frame
        result = self.client.get("/api/v1/market/pulse")
        self.assertEqual(result.status_code, 200)
        items = result.json()["items"]
        self.assertEqual([item["symbol"] for item in items], ["SPY", "RSP", "QQQ", "IWM", "VIX"])
        self.assertEqual(items[-1]["unit"], "points")
        self.assertEqual(items[0]["last_close"], 102.)
        self.assertEqual(items[0]["change_pct"], 2.)
        self.assertEqual(items[0]["change"], 2.)
        self.assertFalse(items[0]["stale"])
        self.assertEqual(len(items[0]["sparkline"]), 2)
        self.assertEqual({c.args for c in download.call_args_list}, {(s, "1mo") for s in ("SPY", "RSP", "QQQ", "IWM", "^VIX")})
        self.assertEqual(self.client.get("/api/v1/market/pulse").json(), result.json())
        self.assertEqual(download.call_count, 5)

    @patch("backend.app.market_data._download_history")
    def test_partial_failure_retains_other_benchmarks(self, download):
        def source(symbol, period):
            if symbol == "RSP":
                raise TimeoutError()
            return self.frame
        download.side_effect = source
        result = self.client.get("/api/v1/market/pulse").json()["items"]
        self.assertEqual(result[1]["status"], "unavailable")
        self.assertIsNone(result[1]["last_close"])
        self.assertEqual(result[1]["sparkline"], [])
        self.assertEqual(result[2]["status"], "available")

    @patch("backend.app.market_data._download_history")
    def test_benchmark_history_and_validation(self, download):
        download.return_value = self.frame
        response = self.client.get("/api/v1/market/vix/history?period=3mo")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["symbol"], "VIX")
        download.assert_called_once_with("^VIX", "3mo")
        self.assertEqual(self.client.get("/api/v1/market/AAPL/history").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/market/VIX/history?period=1d").status_code, 422)
        self.assertEqual(download.call_count, 1)

    @patch("backend.app.market_data._download_history")
    def test_one_old_observation_without_invented_change(self, download):
        download.return_value = pd.DataFrame({"Close": [15.]}, index=pd.to_datetime(["2020-01-01"]))
        result = self.client.get("/api/v1/market/pulse").json()["items"][-1]
        self.assertTrue(result["stale"])
        self.assertIsNone(result["change_pct"])
        self.assertEqual(result["last_close"], 15.)
