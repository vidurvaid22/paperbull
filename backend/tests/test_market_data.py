import unittest
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from backend.app.main import app


class MarketDataTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.frame = pd.DataFrame(
            {"Close": [103.0, float("nan"), 100.0]},
            index=pd.to_datetime(["2026-12-18", "2026-12-17", "2026-12-16"]),
        )

    @patch("backend.app.market_data._download_history")
    def test_fetch_normalizes_dates_and_prices(self, mock_download):
        mock_download.return_value = self.frame
        result = self.client.get("/api/v1/stocks/aapl/history?period=3mo")
        self.assertEqual(result.status_code, 200)
        mock_download.assert_called_once_with("AAPL", "3mo")
        self.assertEqual(result.json()["prices"], [
            {"date": "2026-12-16", "close": 100.0},
            {"date": "2026-12-18", "close": 103.0},
        ])
        self.assertEqual(result.json()["observations"], 2)

    @patch("backend.app.market_data._download_history")
    def test_empty_provider_result(self, mock_download):
        mock_download.return_value = pd.DataFrame()
        result = self.client.get("/api/v1/stocks/DEMO/history")
        self.assertEqual(result.status_code, 502)

    @patch("backend.app.market_data._download_history")
    def test_provider_error(self, mock_download):
        mock_download.side_effect = TimeoutError("test")
        result = self.client.get("/api/v1/stocks/DEMO/history")
        self.assertEqual(result.status_code, 502)

    @patch("backend.app.market_data._download_history")
    def test_invalid_period_and_symbol(self, mock_download):
        self.assertEqual(self.client.get("/api/v1/stocks/AAPL/history?period=anything").status_code, 422)
        self.assertEqual(self.client.get("/api/v1/stocks/BAD%20SYMBOL/history").status_code, 422)
        mock_download.assert_not_called()
