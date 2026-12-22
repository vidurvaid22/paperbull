import unittest

from fastapi.testclient import TestClient

from backend.app.main import app


class APITests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_technical_snapshot(self):
        response = self.client.post(
            "/api/v1/technical-analysis",
            json={"symbol": "demo", "closes": [100, 102, 101, 105, 110]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "symbol": "DEMO",
            "observations": 5,
            "last_close": 110.0,
            "sma_5": 103.6,
            "period_change_pct": 10.0,
            "price_vs_sma_5": "above",
            "data_source": "user_supplied_closes",
        })

    def test_below_average(self):
        response = self.client.post(
            "/api/v1/technical-analysis",
            json={"symbol": "DEMO", "closes": [110, 105, 104, 102, 100]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["price_vs_sma_5"], "below")

    def test_equal_average(self):
        response = self.client.post(
            "/api/v1/technical-analysis",
            json={"symbol": "DEMO", "closes": [100] * 5},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["price_vs_sma_5"], "at")

    def test_rejects_invalid_input(self):
        for payload in [
            {"symbol": "DEMO", "closes": [100, 102]},
            {"symbol": "DEMO", "closes": [0, 100, 101, 102, 103]},
            {"symbol": "DEMO", "closes": [100, 101, -1, 103, 104]},
            {"symbol": "BAD SYMBOL", "closes": [100, 101, 102, 103, 104]},
            {"symbol": "DEMO", "closes": [100, 101, 102, 103, "Infinity"]},
        ]:
            with self.subTest(payload=payload):
                response = self.client.post("/api/v1/technical-analysis", json=payload)
                self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
