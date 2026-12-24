"""Tests for SQL validation and read-only SQLite execution security controls."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.db.connection import (
    DatabaseSecurityError,
    QueryExecutionError,
    execute_readonly_query,
    open_readonly_connection,
)
from src.etl.build_db import build_database
from src.security.sql_validator import SQLValidationError, validate_readonly_sql
from tests.fixtures import create_synthetic_olist_csvs


class TestSQLValidatorAndReadOnlyDB(unittest.TestCase):
    """Verify multi-layer SQL validation and SQLite engine-level read-only enforcement."""

    def test_valid_select_and_cte_queries_pass_and_enforce_limit(self) -> None:
        q1 = validate_readonly_sql("SELECT order_id FROM orders;")
        self.assertIn("LIMIT 500", q1)
        self.assertFalse(q1.endswith(";"))

        q2 = validate_readonly_sql("WITH s AS (SELECT order_id FROM orders) SELECT * FROM s LIMIT 10")
        self.assertEqual(q2, "WITH s AS (SELECT order_id FROM orders) SELECT * FROM s LIMIT 10")

        # Oversized LIMIT must be clamped to max_rows
        q3 = validate_readonly_sql("SELECT order_id FROM orders LIMIT 99999", max_rows=50)
        self.assertIn("LIMIT 50", q3)

        # Keywords inside string literals should NOT trigger false positives
        q4 = validate_readonly_sql("SELECT order_id FROM orders WHERE order_status = 'delete_drop_update'")
        self.assertIn("LIMIT 500", q4)

    def test_dangerous_sql_patterns_are_rejected(self) -> None:
        bad_queries = [
            "",
            "   ",
            "DROP TABLE orders",
            "DELETE FROM orders WHERE order_id = 'ord_1'",
            "INSERT INTO orders VALUES ('x','y','delivered','2018-01-01',NULL,NULL,NULL,NULL)",
            "UPDATE orders SET order_status = 'canceled'",
            "ALTER TABLE orders ADD COLUMN hack TEXT",
            "PRAGMA table_info(orders)",
            "ATTACH DATABASE 'evil.db' AS evil",
            "SELECT * FROM orders; DROP TABLE orders;",
            "SELECT * FROM orders -- inline comment",
            "SELECT * FROM /* block comment */ orders",
            "SELECT name FROM sqlite_master WHERE type = 'table'",
            "SELECT * FROM \"sqlite_schema\"",
            "WITH x AS (SELECT 1) DELETE FROM orders",
        ]
        for query in bad_queries:
            with self.subTest(query=query):
                with self.assertRaises(SQLValidationError):
                    validate_readonly_sql(query)

    def test_engine_level_readonly_authorizer_blocks_writes_and_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_dir = create_synthetic_olist_csvs(root / "raw")
            db_path = root / "processed" / "olist.db"
            build_database(raw_dir=raw_dir, db_path=db_path)

            # Even bypassing validate_readonly_sql, the SQLite authorizer & mode=ro block writes
            conn = open_readonly_connection(db_path, allowed_root=root)
            try:
                with self.assertRaises(sqlite3.DatabaseError):
                    conn.execute("DELETE FROM orders;")
                with self.assertRaises(sqlite3.DatabaseError):
                    conn.execute("CREATE TABLE hacked(x INT);")
                with self.assertRaises(sqlite3.DatabaseError):
                    conn.execute("SELECT name FROM sqlite_master;")
                with self.assertRaises(sqlite3.DatabaseError):
                    conn.execute("PRAGMA user_version = 99;")
                with self.assertRaises(sqlite3.DatabaseError):
                    conn.execute("SELECT load_extension('evil');")

                # Verify CTEs against allowed tables succeed under authorizer
                rows = conn.execute(
                    "WITH c AS (SELECT order_id FROM orders) SELECT COUNT(*) FROM c;"
                ).fetchall()
                self.assertEqual(rows[0][0], 3)
            finally:
                conn.close()

    def test_path_traversal_and_timeout_protection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project_sub = root / "project"
            outside = root / "outside"
            raw_dir = create_synthetic_olist_csvs(outside / "raw")
            outside_db = outside / "olist.db"
            build_database(raw_dir=raw_dir, db_path=outside_db)

            with self.assertRaises(DatabaseSecurityError):
                open_readonly_connection(outside_db, allowed_root=project_sub)

            # Verify progress handler aborts long-running recursive CTE queries
            in_proj_db = project_sub / "processed" / "olist.db"
            build_database(raw_dir=raw_dir, db_path=in_proj_db)
            slow_cte = (
                "WITH RECURSIVE cnt(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM cnt WHERE x < 100000000) "
                "SELECT COUNT(*) FROM cnt"
            )
            with self.assertRaises(QueryExecutionError):
                execute_readonly_query(
                    in_proj_db,
                    slow_cte,
                    timeout_seconds=0.05,
                    allowed_root=project_sub,
                )


if __name__ == "__main__":
    unittest.main()
