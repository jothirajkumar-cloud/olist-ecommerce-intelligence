"""Offline checks that connect the React demo, the launcher and the Olist API."""

import json
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from portal.preview import SHOWCASE, app as preview, snapshot
from run_private import configure_groq
from src.analytics.service import get_overview_data
from src.api.main import app
from src.config import DEFAULT_DB_PATH
from src.db.connection import execute_readonly_query
from src.eval.runner import load_benchmark_questions
from src.intelligence.center import center
from src.intelligence.history import history
from src.intelligence.prediction import delivery


class IntegrationTests(unittest.TestCase):
    def test_paths_and_operations(self):
        spec = json.loads((SHOWCASE.parent / "openapi.json").read_text(encoding="utf8"))
        routes = lambda paths: {(path, verb) for path, ops in paths.items() for verb in ops}
        self.assertEqual(routes(app.openapi()["paths"]), routes(spec["paths"]))

    def test_preview_and_benchmark(self):
        with TestClient(preview) as client:
            self.assertEqual(client.get("/").status_code, 200)
            saved = client.get("/api/snapshot").json()
        first = load_benchmark_questions()[0]
        self.assertEqual(saved["evidence"]["questionId"], first.id)
        self.assertEqual(saved["evidence"]["question"], first.question)

    def test_default_launcher_disables_inherited_groq_settings(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": "dummy", "COMMERCEIQ_GROQ_PLANNING": "1"}):
            configure_groq(False)
            self.assertEqual(os.environ["COMMERCEIQ_GROQ_PLANNING"], "0")
            with patch("src.llm.client.Groq") as sdk, TestClient(app) as client:
                result = client.get("/api/v1/models")
                self.assertEqual(result.status_code, 200)
                self.assertFalse(result.json()["account_verified"])
                sdk.assert_not_called()


@unittest.skipUnless(DEFAULT_DB_PATH.is_file(), "Build the Olist database first")
class PublishedEvidenceTests(unittest.TestCase):
    def test_sales_atlas(self):
        saved = snapshot()
        actual = get_overview_data(DEFAULT_DB_PATH, date_range="all", region="all", category="all")
        self.assertEqual(actual.kpis.total_orders, saved["orders"])
        self.assertEqual(actual.kpis.total_revenue_brl, saved["bookings_brl"])
        by_state = {s.state: s for s in actual.state_sales}
        self.assertEqual(set(by_state), {s["state"] for s in saved["state_sales"]})
        for row in saved["state_sales"]:
            state = by_state[row["state"]]
            for field in ("orders", "unique_customers", "revenue_brl"):
                self.assertEqual(getattr(state, field), row[field], (row["state"], field))

    def test_purchase_months_and_delivered_bookings(self):
        saved = snapshot()["evidence"]
        months = {m.month: m for m in center(history(items=True), 10).trend}
        for example in saved["purchaseMonths"]:
            month = months[str(example["year"]) + {"October": "-10", "November": "-11"}[example["month"]]]
            self.assertEqual(month.orders, example["orders"])
            self.assertEqual(month.cancellations, example["cancellations"])
            self.assertEqual(month.measured_deliveries, example["measured"])
            self.assertEqual(month.late_deliveries, example["late"])
            self.assertEqual(round(100 * month.revenue_brl), example["bookingsCents"])
        total = execute_readonly_query(DEFAULT_DB_PATH, """
            SELECT SUM(ROUND(order_items_total * 100))
            FROM order_summary WHERE order_status = 'delivered'
            AND order_purchase_timestamp >= '2017-11-01'
            AND order_purchase_timestamp < '2017-12-01'
        """).rows[0][0]
        self.assertEqual(total, saved["novemberDeliveredCents"])

    def test_saved_delivery_validation(self):
        risk = delivery(history())
        self.assertEqual((risk.validation_orders, risk.validation_missing_outcomes), (18603, 368))
        self.assertEqual(round(risk.baseline_brier, 6), 0.052538)
        self.assertEqual(round(risk.brier_score, 6), 0.053066)
        self.assertEqual(round(risk.state_promise_brier, 6), 0.053675)

    def test_reference_queries_offline(self):
        questions = load_benchmark_questions()
        self.assertEqual(len(questions), 15)
        for item in questions:
            with self.subTest(question=item.id):
                results = execute_readonly_query(DEFAULT_DB_PATH, item.gold_sql)
                self.assertGreater(results.row_count, 0)
                self.assertFalse(results.truncated)
