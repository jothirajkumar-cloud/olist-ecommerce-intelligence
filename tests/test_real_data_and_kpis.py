"""Real-data integration tests for Olist SQLite DB, KPI math, and security.

NOTE: These tests operate on the ACTUAL Olist dataset at data/processed/olist.db
(distinct from synthetic fixtures in tests/fixtures.py). They skip cleanly if
the real database has not been built yet.
"""

from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path

from src.analytics.service import clear_analytics_cache, get_business_analytics_data, get_overview_data
from src.config import DEFAULT_DB_PATH
from src.db.connection import QueryExecutionError, execute_readonly_query, open_readonly_connection
from src.db.schema_info import get_table_row_counts


REAL_DB_EXISTS = DEFAULT_DB_PATH.exists() and DEFAULT_DB_PATH.is_file()


@unittest.skipUnless(REAL_DB_EXISTS, "Requires real built SQLite DB at data/processed/olist.db")
class TestRealOlistDatabaseAndKPIs(unittest.TestCase):
    """Independent validation of real Olist ETL output, KPIs, fan-out prevention, and security."""

    def setUp(self) -> None:
        clear_analytics_cache()

    def test_real_table_counts_indexes_and_integrity(self) -> None:
        counts = get_table_row_counts(DEFAULT_DB_PATH)
        self.assertEqual(counts["customers"], 99441)
        self.assertEqual(counts["orders"], 99441)
        self.assertEqual(counts["order_items"], 112650)
        self.assertEqual(counts["order_payments"], 103886)
        self.assertEqual(counts["products"], 32951)
        self.assertEqual(counts["sellers"], 3095)
        self.assertEqual(counts["category_translation"], 71)
        self.assertEqual(counts["vw_order_summary"], 99441)
        # Geolocation aggregated from 1,000,163 raw rows down to unique zip prefixes
        self.assertGreater(counts["geolocation"], 10000)
        self.assertLess(counts["geolocation"], 50000)
        # Reviews deduplicated if exact (review_id, order_id) duplicates existed
        self.assertGreater(counts["order_reviews"], 90000)
        self.assertLessEqual(counts["order_reviews"], 99224)

        # Verify indexes and integrity directly (readonly URI)
        conn = sqlite3.connect(f"file:{DEFAULT_DB_PATH.resolve().as_posix()}?mode=ro", uri=True)
        try:
            indexes = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'index' AND name LIKE 'idx_%';"
                ).fetchall()
            }
            self.assertGreaterEqual(len(indexes), 15)
            integrity = conn.execute("PRAGMA integrity_check;").fetchone()[0]
            self.assertEqual(integrity, "ok")
        finally:
            conn.close()

    def test_independent_kpi_validation_prevents_join_fanout(self) -> None:
        """Compare vw_order_summary & service KPIs directly against single-table sums."""
        raw_items = execute_readonly_query(
            DEFAULT_DB_PATH,
            "SELECT ROUND(SUM(price), 2), ROUND(SUM(freight_value), 2) FROM order_items",
        ).rows[0]
        raw_payments = execute_readonly_query(
            DEFAULT_DB_PATH,
            "SELECT ROUND(SUM(payment_value), 2) FROM order_payments",
        ).rows[0]
        raw_customers = execute_readonly_query(
            DEFAULT_DB_PATH,
            "SELECT COUNT(DISTINCT customer_unique_id) FROM customers",
        ).rows[0]
        summary_sums = execute_readonly_query(
            DEFAULT_DB_PATH,
            "SELECT ROUND(SUM(item_subtotal), 2), ROUND(SUM(freight_total), 2), ROUND(SUM(payment_total), 2) "
            "FROM vw_order_summary",
        ).rows[0]

        self.assertAlmostEqual(summary_sums[0], raw_items[0], places=2)
        self.assertAlmostEqual(summary_sums[1], raw_items[1], places=2)
        self.assertAlmostEqual(summary_sums[2], raw_payments[0], places=2)

        overview = get_overview_data(DEFAULT_DB_PATH, date_range="all", region="all", category="all")
        self.assertEqual(overview.kpis.total_orders, 99441)
        self.assertEqual(overview.kpis.unique_customers, raw_customers[0])
        self.assertAlmostEqual(overview.kpis.product_revenue_brl, raw_items[0], places=2)
        self.assertAlmostEqual(overview.kpis.freight_revenue_brl, raw_items[1], places=2)
        self.assertAlmostEqual(
            overview.kpis.total_revenue_brl,
            round(raw_items[0] + raw_items[1], 2),
            places=2,
        )

        analytics = get_business_analytics_data(DEFAULT_DB_PATH, date_range="all", region="all")
        self.assertAlmostEqual(analytics.sales_revenue.net_product_sales_brl, raw_items[0], places=2)
        self.assertAlmostEqual(analytics.sales_revenue.total_payment_brl, raw_payments[0], places=2)
        self.assertEqual(analytics.customer_behavior.unique_customers, raw_customers[0])

    def test_real_db_security_authorizer_limits_and_timeout(self) -> None:
        conn = open_readonly_connection(DEFAULT_DB_PATH)
        try:
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute("DELETE FROM orders;")
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute("SELECT name FROM sqlite_master;")
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute("PRAGMA table_info(orders);")
        finally:
            conn.close()

        # Verify 500-row result limit is enforced even on large tables
        res = execute_readonly_query(DEFAULT_DB_PATH, "SELECT order_id FROM orders")
        self.assertEqual(res.row_count, 500)

        # Verify execution timeout aborts runaway query
        with self.assertRaises(QueryExecutionError):
            execute_readonly_query(
                DEFAULT_DB_PATH,
                "WITH RECURSIVE r(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM r WHERE x < 100000000) "
                "SELECT COUNT(*) FROM r",
                timeout_seconds=0.05,
            )


if __name__ == "__main__":
    unittest.main()
