from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app import paper


class PaperTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.env = patch.dict("os.environ", {"STOCKLENS_PAPER_DB": str(Path(self.folder.name)/"account.sqlite3"), "STOCKLENS_DATABASE_URL": ""})
        self.env.start()
        self.client = TestClient(app)
        self.provider = patch("backend.app.paper._provider_quote", return_value=(10_000, "2026-12-23"))
        self.mock = self.provider.start()

    def tearDown(self):
        self.provider.stop()
        self.env.stop()
        self.folder.cleanup()

    def quote(self, symbol="AAPL"):
        r=self.client.post(f"/api/v1/paper/quotes/{symbol}")
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def place(self, q, side="buy", qty=1):
        return self.client.post("/api/v1/paper/orders", json={"quote_id":q["id"],"side":side,"quantity":qty})

    def account(self):
        return self.client.get("/api/v1/paper/portfolio").json()

    def test_buy_refresh_sell_and_reopen(self):
        self.assertEqual(self.account()["cash_cents"],paper.START_CASH)
        q=self.quote()
        r=self.place(q,qty=10)
        self.assertEqual(r.status_code,200,r.text)
        a=r.json()["portfolio"]
        self.assertEqual(a["cash_cents"],paper.START_CASH-100_000)
        self.assertEqual(a["positions"][0]["basis_cents"],100_000)
        self.assertEqual(a["total_pnl_cents"],0)
        self.mock.return_value=(12_000,"2026-12-23")
        a=self.client.post("/api/v1/paper/refresh").json()["portfolio"]
        self.assertEqual(a["unrealized_cents"],20_000)
        q=self.quote()
        a=self.place(q,"sell",4).json()["portfolio"]
        self.assertEqual(a["realized_cents"],8_000)
        self.assertEqual(a["unrealized_cents"],12_000)
        self.assertEqual(a["total_pnl_cents"],20_000)
        self.assertEqual(a["positions"][0]["quantity"],6)
        self.assertEqual(a["positions"][0]["basis_cents"],60_000)
        self.assertEqual(self.account(), a)
        self.assertEqual(len(a["orders"]),2)
        self.assertEqual(len(a["history"]),4)

    def test_insufficient_cash_shares_and_invalid_quantity(self):
        q=self.quote()
        self.assertEqual(self.place(q,qty=1001).status_code,409)
        self.assertEqual(self.place(q,"sell",1).status_code,409)
        self.assertEqual(self.place(q,qty=0).status_code,422)
        self.assertEqual(self.place(q,qty=1.2).status_code,422)
        self.assertEqual(self.account()["cash_cents"],paper.START_CASH)
        self.assertEqual(self.account()["orders"],[])
        self.assertEqual(self.place(q,qty=1).status_code,200)

    def test_quote_expiration_and_duplicate_retry(self):
        q=self.quote()
        r=self.place(q,qty=2)
        self.assertEqual(r.status_code,200)
        duplicate=self.place(q,qty=2)
        self.assertTrue(duplicate.json()["replayed"])
        self.assertEqual(duplicate.json()["portfolio"]["cash_cents"],paper.START_CASH-20_000)
        self.assertEqual(self.place(q,qty=3).status_code,409)
        q2=self.quote()
        with patch("backend.app.paper._now",return_value=paper._now()+timedelta(minutes=3)):
            self.assertEqual(self.place(q2).status_code,409)
            self.assertTrue(self.place(q,qty=2).json()["replayed"])
        self.assertEqual(len(self.account()["orders"]),1)

    def test_concurrent_orders_cannot_overspend(self):
        q1,q2=self.quote(),self.quote()
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses=list(pool.map(lambda q:self.place(q,qty=600).status_code,(q1,q2)))
        self.assertEqual(sorted(statuses),[200,409])
        a=self.account()
        self.assertEqual(a["cash_cents"],4_000_000)
        self.assertEqual(a["positions"][0]["quantity"],600)

    def test_average_cost_rounding_conserves_cents(self):
        self.mock.return_value=(101,"2026-12-23")
        self.place(self.quote(),qty=1)
        self.mock.return_value=(102,"2026-12-23")
        self.place(self.quote(),qty=2)
        self.mock.return_value=(200,"2026-12-23")
        self.place(self.quote(),"sell",1)
        a=self.place(self.quote(),"sell",2).json()["portfolio"]
        self.assertEqual(a["realized_cents"],600-305)
        self.assertEqual(a["total_pnl_cents"],600-305)
        self.assertEqual(a["positions"],[])

    def test_partial_provider_failure_preserves_marks(self):
        self.place(self.quote("AAPL"))
        self.place(self.quote("MSFT"))
        def price(symbol):
            if symbol=="MSFT":raise paper.PaperError("offline",502)
            return 11_000,"2026-12-23"
        self.mock.side_effect=price
        r=self.client.post("/api/v1/paper/refresh").json()
        self.assertEqual(r["unavailable"],["MSFT"])
        self.assertEqual([p["mark_cents"] for p in r["portfolio"]["positions"]],[11_000,10_000])
        self.assertEqual(r["portfolio"]["history"][-1]["reason"],"partial price refresh")
        self.assertEqual(self.client.post("/api/v1/paper/quotes/MSFT").status_code,502)

    def test_refresh_new_observation_without_duplicate_or_regression(self):
        now=paper._now().replace(second=0,microsecond=0)
        self.mock.return_value=(10000,(now-timedelta(minutes=2)).isoformat())
        self.place(self.quote(),qty=100)
        original=self.account()
        self.assertEqual(paper.refresh()["portfolio"]["history"],original["history"])
        self.mock.return_value=(10500,(now-timedelta(minutes=1)).isoformat())
        updated=paper.refresh()["portfolio"]
        self.assertEqual(updated["total_pnl_cents"],50_000)
        self.assertEqual(len(updated["history"]),len(original["history"])+1)
        self.assertEqual(paper.refresh()["portfolio"]["history"],updated["history"])
        self.mock.return_value=(9000,(now-timedelta(minutes=3)).isoformat())
        self.assertEqual(paper.refresh()["portfolio"]["equity_cents"],updated["equity_cents"])

    def test_scheduler_uses_saved_account_on_start(self):
        self.place(self.quote(),qty=10)
        self.mock.return_value=(11000,"2026-12-23")
        import time
        # Lifespan starts the worker without a manual refresh request.
        with TestClient(app) as client:
            for _ in range(50):
                account=client.get("/api/v1/paper/portfolio").json()
                if account["unrealized_cents"]==10000:
                    break
                time.sleep(.02)
            self.assertEqual(account["unrealized_cents"],10000)

    def test_vix_not_a_tradable_instrument(self):
        self.provider.stop()
        self.assertEqual(self.client.post("/api/v1/paper/quotes/VIX").status_code,400)

    def test_no_client_supplied_price(self):
        q=self.quote()
        r=self.client.post("/api/v1/paper/orders",json={"quote_id":q["id"],"side":"buy","quantity":1,"price_cents":1})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["order"]["price_cents"],10_000)


class ProviderQuoteTests(unittest.TestCase):
    def test_verified_usd_intraday_observation_and_currency_guard(self):
        import pandas as pd
        from types import SimpleNamespace
        from unittest.mock import Mock
        today=paper._now().replace(second=0,microsecond=0)
        ticker=Mock()
        ticker.history.return_value=pd.DataFrame({"Close":[105.125]},index=pd.to_datetime([today],utc=True))
        ticker.get_history_metadata.return_value={"currency":"USD","instrumentType":"ETF"}
        module=SimpleNamespace(Ticker=Mock(return_value=ticker))
        with patch.dict("sys.modules",{"yfinance":module}):
            self.assertEqual(paper._provider_quote("SPY"),(10513,today.isoformat()))
            self.assertEqual(ticker.history.call_args.kwargs["interval"],"1m")
            ticker.get_history_metadata.return_value={"currency":"CAD","instrumentType":"EQUITY"}
            with self.assertRaises(paper.PaperError):
                paper._provider_quote("NONUSD")
            ticker.get_history_metadata.return_value={"currency":"USD","instrumentType":"INDEX"}
            with self.assertRaises(paper.PaperError):
                paper._provider_quote("INDEX")
            ticker.get_history_metadata.return_value={"currency":"USD","instrumentType":"EQUITY"}
            ticker.history.return_value=pd.DataFrame({"Close":[100.]},index=pd.to_datetime([today-timedelta(days=8)],utc=True))
            with self.assertRaises(paper.PaperError):
                paper._provider_quote("STALE")


class PostgresUnavailableTests(unittest.TestCase):
    def test_migrated_marker_prevents_accidental_legacy_fallback(self):
        with tempfile.TemporaryDirectory() as d, patch.dict("os.environ", {
            "STOCKLENS_DATABASE_URL":"",
            "STOCKLENS_PAPER_DB":str(Path(d)/"legacy.sqlite3"),
        }):
            paper.mark_postgres_setup()
            self.assertEqual(TestClient(app).get("/api/v1/paper/portfolio").status_code,503)
            self.assertFalse((Path(d)/"legacy.sqlite3").exists())

    def test_configured_but_unavailable_does_not_switch_account(self):
        from backend.app import database
        with tempfile.TemporaryDirectory() as d, patch.dict("os.environ", {
            "STOCKLENS_DATABASE_URL":"dbname=unavailable",
            "STOCKLENS_PAPER_DB":str(Path(d)/"must-not-create.sqlite3"),
        }), patch("backend.app.database.connection", side_effect=database.DatabaseUnavailable("offline")):
            self.assertEqual(TestClient(app).get("/api/v1/paper/portfolio").status_code,503)
            self.assertFalse((Path(d)/"must-not-create.sqlite3").exists())


import os
@unittest.skipUnless(os.environ.get("STOCKLENS_TEST_DATABASE_URL"), "Set a fresh disposable PostgreSQL database.")
class PaperPostgresTests(unittest.TestCase):
    def test_migrate_and_trade(self):
        from backend.app import database,paper_postgres
        dsn=os.environ["STOCKLENS_TEST_DATABASE_URL"]
        with tempfile.TemporaryDirectory() as folder, patch.dict("os.environ",{
            "STOCKLENS_PAPER_DB":str(Path(folder)/"legacy.sqlite3"),"STOCKLENS_DATABASE_URL":""
        }), patch("backend.app.paper._provider_quote",return_value=(10000,paper._now().isoformat())) as provider:
            old_quote=paper.quote("AAPL")
            paper.place_order(paper.OrderRequest(quote_id=old_quote["id"],side="buy",quantity=10))
            legacy=paper.portfolio()
            with patch.dict("os.environ",{"STOCKLENS_DATABASE_URL":dsn}):
                # Fail rather than alter an existing test/real paper ledger.
                with database.connection() as c:
                    self.assertIsNone(c.execute("SELECT to_regnamespace('stocklens_paper') AS schema").fetchone()["schema"])
                paper_postgres.initialize()
                self.assertEqual(paper.portfolio(),legacy)
                paper_postgres.initialize()
                self.assertEqual(paper.portfolio(),legacy)
                self.assertTrue(paper.place_order(paper.OrderRequest(quote_id=old_quote["id"],side="buy",quantity=10))["replayed"])
                provider.return_value=(12000,(paper._now()+timedelta(seconds=1)).isoformat())
                self.assertEqual(paper.refresh()["portfolio"]["unrealized_cents"],20000)
                sale=paper.quote("AAPL")
                result=paper.place_order(paper.OrderRequest(quote_id=sale["id"],side="sell",quantity=5))
                self.assertEqual(result["portfolio"]["realized_cents"],10000)
                self.assertGreater(result["order"]["id"],legacy["orders"][0]["id"])
                self.assertEqual(paper.portfolio(),result["portfolio"])
            self.assertEqual(paper.portfolio(),legacy) # Original SQLite untouched
