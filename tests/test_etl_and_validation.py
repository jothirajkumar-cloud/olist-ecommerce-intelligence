"""Tests for raw Olist CSV validation and SQLite ETL pipeline (synthetic fixtures)."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from src.db.connection import execute_readonly_query
from src.db.schema_info import get_table_row_counts
from src.etl.build_db import build_database
from src.etl.validate_raw import validate_raw_dataset
from tests.fixtures import create_synthetic_olist_csvs


class TestRawValidationAndETL(unittest.TestCase):
    """Verify CSV validation, ETL loading, fan-out prevention, and DB integrity."""

    def test_valid_synthetic_dataset_passes_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = create_synthetic_olist_csvs(Path(tmp) / "raw")
            report = validate_raw_dataset(raw_dir)
            self.assertTrue(report.is_valid, msg=f"Unexpected errors: {report.errors}")
            self.assertEqual(report.table_results["orders"].row_count, 3)
            self.assertEqual(report.table_results["order_reviews"].duplicate_pk_rows, 1)
            self.assertTrue(any("lack English translations" in w for w in report.warnings))

    def test_missing_csv_and_missing_column_fail_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = create_synthetic_olist_csvs(Path(tmp) / "raw")
            (raw_dir / "olist_sellers_dataset.csv").unlink()
            report = validate_raw_dataset(raw_dir)
            self.assertFalse(report.is_valid)
            self.assertFalse(report.table_results["sellers"].exists)

        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = create_synthetic_olist_csvs(Path(tmp) / "raw")
            with (raw_dir / "olist_sellers_dataset.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["seller_id", "seller_city", "seller_state"])
                writer.writerow(["seller_1", "sao paulo", "SP"])
            report = validate_raw_dataset(raw_dir)
            self.assertFalse(report.is_valid)
            self.assertIn("seller_zip_code_prefix", report.table_results["sellers"].missing_columns)

    def test_invalid_numeric_and_orphan_fk_fail_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = create_synthetic_olist_csvs(Path(tmp) / "raw")
            with (raw_dir / "olist_order_items_dataset.csv").open("a", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["ord_missing", 1, "prod_1", "seller_1", "2018-01-12 10:00:00", -5.0, 10.0])

            report = validate_raw_dataset(raw_dir)
            self.assertFalse(report.is_valid)
            self.assertEqual(report.table_results["order_items"].invalid_type_rows, 1)
            self.assertEqual(report.fk_orphan_counts["order_items.order_id -> orders"], 1)

    def test_etl_builds_db_prevents_fanout_and_aggregates_geolocation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_dir = create_synthetic_olist_csvs(root / "raw")
            db_path = root / "processed" / "olist.db"

            etl_report = build_database(raw_dir=raw_dir, db_path=db_path)
            self.assertTrue(etl_report.integrity_check_ok)
            self.assertEqual(etl_report.foreign_key_violations, 0)
            self.assertEqual(etl_report.deduplicated_reviews, 1)
            self.assertEqual(etl_report.raw_geolocation_rows, 3)
            self.assertEqual(etl_report.aggregated_geolocation_prefixes, 2)

            counts = get_table_row_counts(db_path, allowed_root=root)
            self.assertEqual(counts["orders"], 3)
            self.assertEqual(counts["order_reviews"], 2)
            self.assertEqual(counts["geolocation"], 2)
            self.assertEqual(counts["vw_order_summary"], 3)

            # Verify geolocation aggregation for zip '01001'
            geo_res = execute_readonly_query(
                db_path,
                "SELECT lat, lng, state, coordinate_samples FROM geolocation WHERE zip_code_prefix = '01001'",
                allowed_root=root,
            )
            self.assertEqual(geo_res.row_count, 1)
            lat, lng, state, samples = geo_res.rows[0]
            self.assertAlmostEqual(lat, -23.555, places=4)
            self.assertAlmostEqual(lng, -46.635, places=4)
            self.assertEqual(state, "SP")
            self.assertEqual(samples, 2)

            # Verify vw_order_summary prevents 2-item x 2-payment fan-out on ord_1
            ord1_res = execute_readonly_query(
                db_path,
                "SELECT item_count, item_subtotal, freight_total, payment_count, payment_total, is_on_time "
                "FROM vw_order_summary WHERE order_id = 'ord_1'",
                allowed_root=root,
            )
            self.assertEqual(ord1_res.rows[0], (2, 150.0, 20.0, 2, 170.0, 1))

            # Verify delivered revenue sum across ord_1 (150) + ord_2 (200) = 350 (no fan-out!)
            rev_res = execute_readonly_query(
                db_path,
                "SELECT ROUND(SUM(item_subtotal), 2), ROUND(SUM(payment_total), 2) "
                "FROM vw_order_summary WHERE order_status = 'delivered'",
                allowed_root=root,
            )
            self.assertEqual(rev_res.rows[0], (350.0, 395.0))

            # Verify product_name_length typo normalization
            prod_res = execute_readonly_query(
                db_path,
                "SELECT product_name_length, product_description_length FROM products WHERE product_id = 'prod_1'",
                allowed_root=root,
            )
            self.assertEqual(prod_res.rows[0], (40, 200))


if __name__ == "__main__":
    unittest.main()
