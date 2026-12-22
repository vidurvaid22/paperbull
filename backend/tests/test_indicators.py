from datetime import date, timedelta
import unittest
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from backend.app.indicators import calculate_indicators
from backend.app.main import app
from backend.app.market_data import HistoricalPrices, PriceObservation


def history_from_closes(closes):
    return HistoricalPrices(
        symbol="DEMO", period="1y", observations=len(closes),
        prices=[
            PriceObservation(date=(date(2025, 1, 1) + timedelta(days=i)).isoformat(), close=close)
            for i, close in enumerate(closes)
        ],
    )


class IndicatorTests(unittest.TestCase):
    def test_linear_series(self):
        result = calculate_indicators(history_from_closes(list(range(1, 251))))
        self.assertEqual(result.sma_20, 240.5)
        self.assertEqual(result.sma_50, 225.5)
        self.assertEqual(result.sma_200, 150.5)
        self.assertEqual(result.rsi_14, 100)
        self.assertEqual(result.macd, 7)
        self.assertEqual(result.macd_signal_9, 7)
        self.assertEqual(result.macd_histogram, 0)

    def test_flat_series(self):
        result = calculate_indicators(history_from_closes([100] * 250))
        self.assertEqual(result.rsi_14, 50)
        self.assertEqual(result.annualized_volatility_pct, 0)
        self.assertEqual(result.period_return_pct, 0)

    def test_declining_series(self):
        result = calculate_indicators(history_from_closes(list(range(100, 50, -1))))
        self.assertEqual(result.rsi_14, 0)
        self.assertEqual(result.macd, -7)

    def test_insufficient_history(self):
        result = calculate_indicators(history_from_closes([100, 101]))
        self.assertIsNone(result.sma_20)
        self.assertIsNone(result.rsi_14)
        self.assertIsNone(result.macd)
        self.assertIsNone(result.annualized_volatility_pct)

    def test_macd_signal_requires_34_prices(self):
        self.assertIsNone(calculate_indicators(history_from_closes(list(range(1, 34)))).macd_signal_9)
        self.assertEqual(calculate_indicators(history_from_closes(list(range(1, 35)))).macd_signal_9, 7)

    @patch("backend.app.market_data._download_history")
    def test_endpoint(self, mock_download):
        mock_download.return_value = pd.DataFrame(
            {"Close": list(range(1, 251))},
            index=pd.date_range("2025-01-01", periods=250),
        )
        response = TestClient(app).get("/api/v1/stocks/DEMO/technical-analysis")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["sma_200"], 150.5)
        mock_download.assert_called_once_with("DEMO", "1y")
