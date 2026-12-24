"""FastAPI endpoint integration tests (synthetic fixtures + optional real DB)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.analytics.service import clear_analytics_cache
from src.api.main import create_app
from src.config import AppSettings, DEFAULT_DB_PATH
from src.etl.build_db import build_database
from tests.fixtures import create_synthetic_olist_csvs


class TestFastAPIEndpoints(unittest.TestCase):
    """Integration tests for Milestone 2 FastAPI foundation and analytics routes."""

    def setUp(self) -> None:
        clear_analytics_cache()

    def _build_synthetic_settings(self, tmp_root: Path) -> AppSettings:
        raw_dir = create_synthetic_olist_csvs(tmp_root / "raw")
        db_path = tmp_root / "processed" / "olist.db"
        build_database(raw_dir=raw_dir, db_path=db_path)
        return AppSettings(
            raw_data_dir=raw_dir,
            db_path=db_path,
            max_query_rows=500,
            query_timeout_seconds=5.0,
            groq_model="llama-3.3-70b-versatile",
            allowed_origins=("http://localhost:5173",),
            cache_ttl_seconds=60,
        )

    def test_health_models_overview_analytics_and_cors_on_synthetic_db(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = self._build_synthetic_settings(root)

            # Patch allowed_root check inside schema_info/analytics via get_settings + clean env
            with (
                patch("src.api.main.get_settings", return_value=settings),
                patch("src.api.routers.health.get_settings", return_value=settings),
                patch("src.api.routers.overview.get_settings", return_value=settings),
                patch("src.api.routers.analytics.get_settings", return_value=settings),
                patch("src.db.connection.PROJECT_ROOT", root),
                patch.dict(os.environ, {"GROQ_API_KEY": ""}, clear=False),
            ):
                app = create_app()
                client = TestClient(app)

                # 1. Health endpoint
                health = client.get("/api/v1/health")
                self.assertEqual(health.status_code, 200)
                h_json = health.json()
                self.assertEqual(h_json["status"], "ok")
                self.assertTrue(h_json["db_ready"])
                self.assertEqual(h_json["table_counts"]["orders"], 3)
                self.assertFalse(h_json["groq_configured"])

                # 2. Models endpoint (no live credential access)
                models = client.get("/api/v1/models")
                self.assertEqual(models.status_code, 200)
                m_json = models.json()
                self.assertFalse(m_json["account_verified"])
                self.assertGreaterEqual(len(m_json["models"]), 4)

                # 3. Overview endpoint + filters + CSV export
                ov = client.get("/api/v1/overview")
                self.assertEqual(ov.status_code, 200)
                ov_json = ov.json()
                self.assertEqual(ov_json["kpis"]["total_orders"], 3)
                self.assertEqual(ov_json["kpis"]["unique_customers"], 2)
                self.assertAlmostEqual(ov_json["kpis"]["total_revenue_brl"], 395.0, places=2)

                ov_reg = client.get("/api/v1/overview?region=southeast")
                self.assertEqual(ov_reg.status_code, 200)
                self.assertEqual(ov_reg.json()["kpis"]["total_orders"], 3)

                ov_csv = client.get("/api/v1/overview/export")
                self.assertEqual(ov_csv.status_code, 200)
                self.assertIn("text/csv", ov_csv.headers["content-type"])
                self.assertIn("total_revenue_brl", ov_csv.text)

                # 4. Business Analytics 6-dimension endpoint + CSV export
                an = client.get("/api/v1/analytics/summary")
                self.assertEqual(an.status_code, 200)
                an_json = an.json()
                self.assertEqual(an_json["customer_behavior"]["repeat_customers"], 1)
                self.assertEqual(an_json["regional_performance"]["total_states"], 2)
                self.assertGreaterEqual(len(an_json["payment_methods"]["methods"]), 2)
                self.assertGreaterEqual(len(an_json["delivery_performance"]["regions"]), 1)

                an_csv = client.get("/api/v1/analytics/export?dimension=delivery_performance")
                self.assertEqual(an_csv.status_code, 200)
                self.assertIn("delivery_performance", an_csv.text)

                # 5. Restricted CORS check
                allowed_cors = client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
                self.assertEqual(allowed_cors.headers.get("access-control-allow-origin"), "http://localhost:5173")
                blocked_cors = client.get("/api/v1/health", headers={"Origin": "https://evil.example.com"})
                self.assertIsNone(blocked_cors.headers.get("access-control-allow-origin"))

    def test_missing_database_returns_clean_503(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing_settings = AppSettings(
                raw_data_dir=root / "raw",
                db_path=root / "processed" / "missing.db",
                max_query_rows=500,
                query_timeout_seconds=5.0,
                groq_model="llama-3.3-70b-versatile",
                allowed_origins=("http://localhost:5173",),
                cache_ttl_seconds=60,
            )
            with (
                patch("src.api.main.get_settings", return_value=missing_settings),
                patch("src.api.routers.overview.get_settings", return_value=missing_settings),
            ):
                client = TestClient(create_app())
                resp = client.get("/api/v1/overview")
                self.assertEqual(resp.status_code, 503)
                self.assertEqual(resp.json()["error_code"], "DATABASE_UNAVAILABLE")

    @unittest.skipUnless(DEFAULT_DB_PATH.exists(), "Requires built real data/processed/olist.db")
    def test_real_db_api_endpoints_smoke(self) -> None:
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}, clear=False):
            client = TestClient(create_app())
            health = client.get("/api/v1/health")
            self.assertEqual(health.status_code, 200)
            self.assertEqual(health.json()["table_counts"]["orders"], 99441)

            ov = client.get("/api/v1/overview")
            self.assertEqual(ov.status_code, 200)
            self.assertEqual(ov.json()["kpis"]["total_orders"], 99441)

            an = client.get("/api/v1/analytics/summary")
            self.assertEqual(an.status_code, 200)
            self.assertEqual(an.json()["regional_performance"]["total_states"], 27)


if __name__ == "__main__":
    unittest.main()
