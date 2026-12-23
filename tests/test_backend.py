"""Local tests use fabricated fixtures and a mock transport. No live queries or credentials."""

import csv
import json
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from backend.__main__ import app as preview
from backend.analyst import DEFAULT, execute
from backend.api import CONTRACT, PREFIX, create_app
from backend.benchmark import QUESTIONS
from backend.ingest import FILES, build
from backend.snapshot import snapshot


def fixture(folder):
    """Intentionally include splits, repeat buyers, missing dates, cancellations and multiple reviews."""
    tables = {name: [] for name, _, _, _ in FILES}
    tables["products"] = [["a", "roupa"], ["b", "arte"]]
    tables["product_category_name_translation"] = [
        ["roupa", "clothing"],
        ["arte", "art"],
    ]
    for i in range(30):
        oid = f"order{i}"
        user = f"buyer{i // 2}"
        day = datetime(2017, 1 + i // 5, 1 + i % 5, 9)
        promised = (day + timedelta(days=2)).replace(hour=0)
        delivered = day + timedelta(days=1 + i % 2)
        status = "canceled" if i == 4 else "delivered"
        tables["customers"].append([oid, user, "SP" if i % 2 else "RJ"])
        tables["orders"].append(
            [oid, oid, status, day, "" if i in (3, 4) else delivered, promised]
        )
        if i == 4:
            continue
        tables["order_items"].extend(
            [[oid, 1, "a", "s1", "10.20", "1.10"], [oid, 2, "b", "s2", "5.25", "0.25"]]
        )
        tables["order_payments"].extend(
            [[oid, 1, "credit_card", "10.00", 1], [oid, 2, "voucher", "5.00", 1]]
        )
        tables["order_reviews"].extend([[oid, 4], [oid, 2]])
    for name, table, cols, _ in FILES:
        file = name + ".csv" if table == "translations" else f"olist_{name}_dataset.csv"
        with (folder / file).open("w", encoding="utf8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(cols.split())
            writer.writerows(tables[name])


def mock_groq(request):
    if request.url.path.endswith("/models"):
        return httpx.Response(200, json={"data": [{"id": DEFAULT, "active": True}]})
    body = json.loads(request.content)
    question = body["messages"][-1]["content"]
    if "order0" in request.content.decode() or "buyer0" in request.content.decode():
        raise AssertionError("Order or buyer ID sent to the model")
    sql = dict(QUESTIONS).get(question, "SELECT count(*) AS orders FROM sales")
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": sql}}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
        },
    )


class BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        folder = Path(cls.temp.name)
        fixture(folder)
        cls.path = folder / "test.sqlite"
        build(folder, cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.journal = self.path.with_name(self._testMethodName + ".sqlite")
        self.app = create_app(
            self.path, self.journal, "test-only", httpx.MockTransport(mock_groq)
        )
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

    def call(self, endpoint, body=None, params=None):
        method = "get" if body is None else "post"
        route = PREFIX + endpoint
        r = self.client.request(method, route, json=body, params=params)
        self.assertEqual(r.status_code, 200, r.text[:240])
        response = CONTRACT["paths"][route][method]["responses"]["200"]["content"][
            "application/json"
        ]["schema"]
        validator = Draft202012Validator(
            {"components": CONTRACT["components"], **response}
        )
        validator.validate(r.json())
        return r.json()

    def test_snapshot(self):
        s = snapshot()
        self.assertEqual(s["orders"], 99441)
        self.assertEqual(s["bookings_brl"], 15843553.24)
        self.assertEqual(round(s["top_three_share_pct"], 1), 62.5)
        self.assertEqual(
            round(
                next(x for x in s["state_sales"] if x["state"] == "SP")[
                    "revenue_share_pct"
                ],
                1,
            ),
            37.4,
        )
        with TestClient(preview) as client:
            self.assertEqual(client.get("/api/snapshot").json(), s)
            self.assertIn("Olist", client.get("/").text)
            self.assertEqual(client.get("/data/raw/").status_code, 404)

    def test_routes_and_health(self):
        self.assertEqual({r.path for r in self.app.routes}, set(CONTRACT["paths"]))
        self.assertTrue(self.call("/health")["db_ready"])
        self.assertTrue(self.call("/models")["account_verified"])

    def test_no_join_inflation(self):
        report = self.call("/overview")["kpis"]
        self.assertEqual(report["total_orders"], 30)
        self.assertAlmostEqual(report["total_revenue_brl"], 29 * 16.80)
        self.assertEqual(report["unique_customers"], 15)
        art = self.call(
            "/overview",
            params={"category": "art", "date_range": "2017", "region": "Southeast"},
        )
        self.assertAlmostEqual(art["kpis"]["total_revenue_brl"], 29 * 5.50)
        self.assertEqual(
            self.call("/overview", params={"region": "No match"})["kpis"][
                "total_orders"
            ],
            0,
        )
        s = self.call("/analytics/summary")
        self.assertEqual(s["sales_revenue"]["total_payment_brl"], 29 * 15)
        self.assertEqual(s["customer_behavior"]["mean_review_score"], 3)

    def test_reject_duplicate_and_preserve_database(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            fixture(folder)
            target = folder / "olist_orders_dataset.csv"
            with target.open("a", encoding="utf-8") as f:
                f.write(target.read_text().splitlines()[1] + "\n")
            with self.assertRaises(ValueError):
                build(folder, self.path)
        self.assertEqual(execute(self.path, "SELECT count(*) FROM sales")[1], [[30]])

    def test_insights_and_late_denominator(self):
        result = self.call("/intelligence/center")
        month = result["trend"][0]
        self.assertEqual(
            (month["measured_deliveries"], month["late_deliveries"]), (3, 1)
        )
        self.assertEqual(len(self.call("/intelligence/sellers")["sellers"]), 2)
        rfm = self.call("/intelligence/customers")
        self.assertEqual(sum(s["customers"] for s in rfm["segments"]), 15)
        risk = self.call("/intelligence/delivery-risk")
        self.assertIsNotNone(risk["brier_score"])
        self.assertIsNotNone(risk["baseline_brier"])
        self.assertEqual(
            risk["beats_baseline"], risk["brier_score"] < risk["baseline_brier"]
        )

    def test_forecast_and_replay(self):
        self.call("/intelligence/forecast")
        x = self.call("/intelligence/replay", params={"cutoff": "2017-03-31"})
        self.assertEqual(x["training"][-1]["month"], "2017-03")
        self.assertEqual(x["actual"]["month"], "2017-04")
        self.assertEqual(x["status"], "scored")
        y = self.call("/intelligence/replay", params={"cutoff": "2017-03-14"})
        self.assertEqual(y["target_month"], "2017-03")

    def test_investigation_and_memory(self):
        resp = self.call(
            "/intelligence/investigate",
            {"anomaly": "revenue", "month": "2017-02", "save": True},
        )
        self.assertTrue(all(x["matched"] for x in resp["checks"]))
        bridge = resp["booking_bridge"]
        self.assertAlmostEqual(
            float(bridge["volume_delta_brl"]) + float(bridge["value_delta_brl"]),
            float(bridge["total_delta_brl"]),
        )
        item = resp["memory_id"]
        result = self.client.post(
            PREFIX + "/intelligence/memory/" + item + "/decisions",
            json={"decision": "defer"},
        )
        self.assertEqual(result.status_code, 204)
        self.assertFalse(
            self.call("/intelligence/memory")[0]["decisions"][0]["action_executed"]
        )
        agent = self.call(
            "/intelligence/agent", {"question": "Forecast for 2017-02 and customers"}
        )
        self.assertEqual(agent["mode"], "deterministic")
        self.assertIn("forecast", agent["context"])

    def test_scenarios_and_currency(self):
        a = {"orders": 10, "aov_brl": 2.55, "cancellation_pct": 0}
        b = {"orders": 20, "aov_brl": 2.55, "cancellation_pct": 10}
        r = self.call("/intelligence/simulate", {"baseline": a, "alternative": b})
        self.assertEqual(r["alternative"]["revenue_brl_exact"], "45.90")
        ranked = self.call(
            "/intelligence/optimize",
            {
                "baseline": a,
                "alternatives": [{"name": "Test", "inputs": b}],
                "objective": "maximize_revenue",
                "constraints": {"max_cancellation_pct": 5},
            },
        )
        self.assertEqual(ranked["recommended"], ["Baseline"])
        quote = {
            "target": "INR",
            "units_per_brl": "16.5",
            "rate_date": date.today().isoformat(),
            "source": "fixture",
        }
        result = self.call(
            "/intelligence/convert",
            {"amounts_brl": ["1.01"], "quote": quote, "max_age_days": 1},
        )
        self.assertEqual(result["converted"], ["16.67"])
        invalid = {"baseline": a, "alternative": {**b, "cancellation_pct": 110}}
        self.assertEqual(
            self.client.post(
                PREFIX + "/intelligence/simulate", json=invalid
            ).status_code,
            422,
        )

    def test_model_roundtrip_with_mock_transport(self):
        answer = self.call("/analyst/query", {"question": "How many orders?"})
        self.assertEqual(answer["rows"], [[30]])
        self.assertEqual(answer["status"], "ok")
        group = self.call(
            "/evaluation/benchmark/run",
            {"models": [DEFAULT], "limit_questions": len(QUESTIONS)},
        )
        self.assertEqual(group["total_runs"], len(QUESTIONS))
        self.assertTrue(
            all(x["correctness"] == "exact_match" for x in group["results"])
        )
        self.assertEqual(
            self.call(
                "/evaluation/benchmark/results",
                params={"search": "highest total revenue"},
            )["total_runs"],
            1,
        )
        for route in (
            "/overview/export",
            "/analytics/export",
            "/evaluation/benchmark/export",
        ):
            r = self.client.get(PREFIX + route)
            self.assertEqual(r.status_code, 200)
            self.assertIn("text/csv", r.headers["content-type"])

    def test_external_requests_disabled_by_default(self):
        with TestClient(create_app(self.path, self.journal)) as client:
            self.assertFalse(client.get(PREFIX + "/health").json()["groq_configured"])
            self.assertEqual(
                client.post(
                    PREFIX + "/analyst/query", json={"question": "How many orders?"}
                ).status_code,
                503,
            )

    def test_reader_boundaries(self):
        for sql in (
            "SELECT * FROM buyers",
            "SELECT * FROM orders",
            "SELECT * FROM sqlite_master",
            "SELECT * FROM facts",
            "DELETE FROM sales",
            "SELECT 1; SELECT 2",
            "SELECT randomblob(1)",
        ):
            with (
                self.subTest(query=sql),
                self.assertRaises((ValueError, sqlite3.Error)),
            ):
                execute(self.path, sql)


if __name__ == "__main__":
    unittest.main()
