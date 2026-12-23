from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch
import unittest

import pandas as pd
from fastapi.testclient import TestClient

from backend.app import database, watchlist_quotes as quotes
from backend.app.main import app


class WatchlistQuoteTests(unittest.TestCase):
    def setUp(self):
        quotes._cache.clear()
        self.now = datetime(2026,12,23,16,tzinfo=timezone.utc)
        self.time = patch("backend.app.watchlist_quotes._now", return_value=self.now)
        self.time.start()
        self.frame = pd.DataFrame({"Close":[100,103,105]},index=pd.DatetimeIndex([
            "2026-12-22 15:59","2026-12-23 09:30","2026-12-23 10:59"
        ],tz="America/New_York"))

    def tearDown(self):
        self.time.stop()
        quotes._cache.clear()

    def test_previous_session_not_open_and_currency(self):
        result = quotes._quote_from_frame("AAPL",self.frame,{"currency":"USD"},"1m")
        self.assertEqual(result.price,105.)
        self.assertEqual(result.change_pct,5.)
        self.assertEqual(result.as_of,"2026-12-23T15:59:00+00:00")
        self.assertEqual(result.currency,"USD")
        only_today=self.frame.iloc[1:]
        self.assertIsNone(quotes._quote_from_frame("AAPL",only_today,{},"1m").change_pct)

    def test_intraday_fallback_is_labeled(self):
        ticker=Mock()
        ticker.history.side_effect=[RuntimeError("provider error"),pd.DataFrame(
          {"Close":[100.,98.]},index=pd.to_datetime(["2026-12-22","2026-12-23"]))]
        ticker.get_history_metadata.return_value={"currency":"CAD"}
        with patch.dict("sys.modules",{"yfinance":SimpleNamespace(Ticker=Mock(return_value=ticker))}):
            result=quotes._fetch_quote("DEMO.TO")
        self.assertEqual(result.interval,"1d")
        self.assertEqual(result.as_of,"2026-12-23")
        self.assertEqual(result.change_pct,-2.)
        self.assertEqual(result.currency,"CAD")
        self.assertEqual(ticker.history.call_args_list[0].kwargs["interval"],"1m")

    def test_api_cache_and_failure_fallback(self):
        watch=[database.WatchItem(symbol=s,added_at=self.now) for s in ["AAPL","MSFT"]]
        good=quotes._quote_from_frame("AAPL",self.frame,{"currency":"USD"},"1m")
        def source(symbol):
            if symbol=="AAPL": return good
            raise RuntimeError("no provider data")
        with patch("backend.app.database.list_watchlist",return_value=watch), patch(
            "backend.app.watchlist_quotes._fetch_quote",side_effect=source) as fetch:
            client=TestClient(app)
            response=client.get("/api/v1/watchlist/quotes")
            self.assertEqual(response.status_code,200,response.text)
            items=response.json()
            self.assertEqual(items[0]["price"],105.)
            self.assertIsNone(items[1]["price"])
            self.assertEqual(items[1]["status"],"unavailable")
            self.assertEqual(client.get("/api/v1/watchlist/quotes").json(),items)
            self.assertEqual(fetch.call_count,2)
            quotes._cache["AAPL"]=(0,good)
            fetch.side_effect=RuntimeError("offline")
            r=client.get("/api/v1/watchlist/quotes").json()
            self.assertEqual(r[0]["price"],105.)
            self.assertEqual(r[0]["status"],"stale")

    def test_bound_and_removal(self):
        with patch("backend.app.watchlist_quotes._fetch_quote",side_effect=lambda s:quotes.WatchQuote(symbol=s)) as fetch:
            symbols=[f"T{i}" for i in range(35)]
            result=quotes.quotes(symbols)
            self.assertEqual(len(result),35)
            self.assertEqual(fetch.call_count,30)
            self.assertEqual(result[-1].status,"deferred")
            quotes.quotes(["T0"])
            self.assertEqual(set(quotes._cache),{"T0"})

    def test_database_unavailable(self):
        with patch("backend.app.database.list_watchlist",side_effect=database.DatabaseUnavailable("offline")):
            self.assertEqual(TestClient(app).get("/api/v1/watchlist/quotes").status_code,503)
