"""Idempotent streaming ETL pipeline loading Olist CSVs into normalized SQLite."""

from __future__ import annotations

import csv
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.config import get_settings
from src.db.schema import (
    INDEX_DDL_STATEMENTS,
    ORDER_SUMMARY_TABLE_DDL,
    POPULATE_ORDER_SUMMARY_SQL,
    RAW_DATASET_SPECS,
    TABLE_DDL_STATEMENTS,
    VIEW_DDL_STATEMENTS,
)
from src.etl.validate_raw import DatasetValidationReport, validate_raw_dataset


BATCH_SIZE = 10_000


@dataclass
class ETLBuildReport:
    """Summary of ETL execution and post-load database integrity checks."""

    db_path: Path
    table_counts: Dict[str, int]
    deduplicated_reviews: int = 0
    raw_geolocation_rows: int = 0
    aggregated_geolocation_prefixes: int = 0
    integrity_check_ok: bool = False
    foreign_key_violations: int = 0
    warnings: List[str] = field(default_factory=list)


def _clean_text(value: Optional[str], uppercase: bool = False) -> Optional[str]:
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        return None
    return cleaned.upper() if uppercase else cleaned


def _to_int(value: Optional[str]) -> Optional[int]:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    parsed = float(text)
    return int(parsed)


def _to_float(value: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    return float(text)


def _batched_insert(
    conn: sqlite3.Connection,
    sql: str,
    rows: Iterable[Tuple[Any, ...]],
    batch_size: int = BATCH_SIZE,
) -> int:
    """Insert rows in fixed-size batches and return inserted count."""
    cursor = conn.cursor()
    batch: List[Tuple[Any, ...]] = []
    inserted = 0
    for row in rows:
        batch.append(row)
        if len(batch) >= batch_size:
            cursor.executemany(sql, batch)
            inserted += len(batch)
            batch.clear()
    if batch:
        cursor.executemany(sql, batch)
        inserted += len(batch)
    return inserted


def _iter_csv(csv_path: Path) -> Iterable[Dict[str, str]]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            yield row


def _load_geolocation_aggregated(conn: sqlite3.Connection, csv_path: Path) -> Tuple[int, int]:
    """Aggregate geolocation CSV rows by zip_code_prefix in a single streaming pass."""
    agg: Dict[str, List[Any]] = {}
    raw_count = 0

    for row in _iter_csv(csv_path):
        raw_count += 1
        zip_prefix = _clean_text(row.get("geolocation_zip_code_prefix"))
        lat = _to_float(row.get("geolocation_lat"))
        lng = _to_float(row.get("geolocation_lng"))
        if not zip_prefix or lat is None or lng is None:
            continue

        city = _clean_text(row.get("geolocation_city")) or ""
        state = _clean_text(row.get("geolocation_state"), uppercase=True) or ""

        entry = agg.get(zip_prefix)
        if entry is None:
            agg[zip_prefix] = [lat, lng, 1, Counter({(city, state): 1})]
        else:
            entry[0] += lat
            entry[1] += lng
            entry[2] += 1
            entry[3][(city, state)] += 1

    def _rows() -> Iterable[Tuple[Any, ...]]:
        for zip_prefix, (sum_lat, sum_lng, count, city_state_counts) in agg.items():
            (top_city, top_state), _ = city_state_counts.most_common(1)[0]
            yield (
                zip_prefix,
                round(sum_lat / count, 6),
                round(sum_lng / count, 6),
                top_city or None,
                top_state or None,
                count,
            )

    inserted = _batched_insert(
        conn,
        """
        INSERT INTO geolocation (zip_code_prefix, lat, lng, city, state, coordinate_samples)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        _rows(),
    )
    return raw_count, inserted


def build_database(
    raw_dir: Optional[Path] = None,
    db_path: Optional[Path] = None,
    validate_first: bool = True,
) -> ETLBuildReport:
    """Validate raw Olist CSVs and atomically build the normalized SQLite database."""
    settings = get_settings()
    source_dir = Path(raw_dir) if raw_dir is not None else settings.raw_data_dir
    target_db = Path(db_path) if db_path is not None else settings.db_path
    target_db.parent.mkdir(parents=True, exist_ok=True)

    warnings: List[str] = []
    if validate_first:
        val_report: DatasetValidationReport = validate_raw_dataset(source_dir)
        warnings.extend(val_report.warnings)
        for table_res in val_report.table_results.values():
            warnings.extend(table_res.warnings)
        if not val_report.is_valid:
            details = "; ".join(
                val_report.errors
                + [err for res in val_report.table_results.values() for err in res.errors]
            )
            raise ValueError(f"Raw dataset validation failed: {details}")

    tmp_db = target_db.with_suffix(".db.tmp")
    if tmp_db.exists():
        tmp_db.unlink()

    conn = sqlite3.connect(tmp_db)
    dedup_reviews = 0
    raw_geo_rows = 0
    agg_geo_rows = 0

    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA foreign_keys = ON;")

        for ddl in TABLE_DDL_STATEMENTS:
            conn.execute(ddl)
        conn.execute(ORDER_SUMMARY_TABLE_DDL)

        counts: Dict[str, int] = {}

        # 1. Category translations
        counts["category_translation"] = _batched_insert(
            conn,
            "INSERT INTO category_translation (product_category_name, product_category_name_english) VALUES (?, ?);",
            (
                (
                    _clean_text(r["product_category_name"]),
                    _clean_text(r["product_category_name_english"]),
                )
                for r in _iter_csv(source_dir / RAW_DATASET_SPECS["category_translation"].filename)
            ),
        )

        # 2. Geolocation (aggregated by zip_code_prefix)
        raw_geo_rows, agg_geo_rows = _load_geolocation_aggregated(
            conn,
            source_dir / RAW_DATASET_SPECS["geolocation"].filename,
        )
        counts["geolocation"] = agg_geo_rows

        # 3. Customers
        counts["customers"] = _batched_insert(
            conn,
            """
            INSERT INTO customers (
                customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state
            ) VALUES (?, ?, ?, ?, ?);
            """,
            (
                (
                    _clean_text(r["customer_id"]),
                    _clean_text(r["customer_unique_id"]),
                    _clean_text(r["customer_zip_code_prefix"]),
                    _clean_text(r["customer_city"]),
                    _clean_text(r["customer_state"], uppercase=True),
                )
                for r in _iter_csv(source_dir / RAW_DATASET_SPECS["customers"].filename)
            ),
        )

        # 4. Sellers
        counts["sellers"] = _batched_insert(
            conn,
            """
            INSERT INTO sellers (
                seller_id, seller_zip_code_prefix, seller_city, seller_state
            ) VALUES (?, ?, ?, ?);
            """,
            (
                (
                    _clean_text(r["seller_id"]),
                    _clean_text(r["seller_zip_code_prefix"]),
                    _clean_text(r["seller_city"]),
                    _clean_text(r["seller_state"], uppercase=True),
                )
                for r in _iter_csv(source_dir / RAW_DATASET_SPECS["sellers"].filename)
            ),
        )

        # 5. Products (normalizes upstream typos product_name_lenght / product_description_lenght)
        counts["products"] = _batched_insert(
            conn,
            """
            INSERT INTO products (
                product_id, product_category_name, product_name_length,
                product_description_length, product_photos_qty, product_weight_g,
                product_length_cm, product_height_cm, product_width_cm
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                (
                    _clean_text(r["product_id"]),
                    _clean_text(r["product_category_name"]),
                    _to_int(r.get("product_name_lenght")),
                    _to_int(r.get("product_description_lenght")),
                    _to_int(r.get("product_photos_qty")),
                    _to_float(r.get("product_weight_g")),
                    _to_float(r.get("product_length_cm")),
                    _to_float(r.get("product_height_cm")),
                    _to_float(r.get("product_width_cm")),
                )
                for r in _iter_csv(source_dir / RAW_DATASET_SPECS["products"].filename)
            ),
        )

        # 6. Orders
        counts["orders"] = _batched_insert(
            conn,
            """
            INSERT INTO orders (
                order_id, customer_id, order_status, order_purchase_timestamp,
                order_approved_at, order_delivered_carrier_date,
                order_delivered_customer_date, order_estimated_delivery_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                (
                    _clean_text(r["order_id"]),
                    _clean_text(r["customer_id"]),
                    _clean_text(r["order_status"]),
                    _clean_text(r["order_purchase_timestamp"]),
                    _clean_text(r.get("order_approved_at")),
                    _clean_text(r.get("order_delivered_carrier_date")),
                    _clean_text(r.get("order_delivered_customer_date")),
                    _clean_text(r.get("order_estimated_delivery_date")),
                )
                for r in _iter_csv(source_dir / RAW_DATASET_SPECS["orders"].filename)
            ),
        )

        # 7. Order Items
        counts["order_items"] = _batched_insert(
            conn,
            """
            INSERT INTO order_items (
                order_id, order_item_id, product_id, seller_id,
                shipping_limit_date, price, freight_value
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (
                (
                    _clean_text(r["order_id"]),
                    _to_int(r["order_item_id"]),
                    _clean_text(r["product_id"]),
                    _clean_text(r["seller_id"]),
                    _clean_text(r["shipping_limit_date"]),
                    _to_float(r["price"]),
                    _to_float(r["freight_value"]),
                )
                for r in _iter_csv(source_dir / RAW_DATASET_SPECS["order_items"].filename)
            ),
        )

        # 8. Order Payments
        counts["order_payments"] = _batched_insert(
            conn,
            """
            INSERT INTO order_payments (
                order_id, payment_sequential, payment_type, payment_installments, payment_value
            ) VALUES (?, ?, ?, ?, ?);
            """,
            (
                (
                    _clean_text(r["order_id"]),
                    _to_int(r["payment_sequential"]),
                    _clean_text(r["payment_type"]),
                    _to_int(r["payment_installments"]),
                    _to_float(r["payment_value"]),
                )
                for r in _iter_csv(source_dir / RAW_DATASET_SPECS["order_payments"].filename)
            ),
        )

        # 9. Order Reviews (deduplicate exact (review_id, order_id) pairs)
        seen_reviews = set()

        def _review_rows() -> Iterable[Tuple[Any, ...]]:
            nonlocal dedup_reviews
            for r in _iter_csv(source_dir / RAW_DATASET_SPECS["order_reviews"].filename):
                pk = (_clean_text(r["review_id"]), _clean_text(r["order_id"]))
                if pk in seen_reviews:
                    dedup_reviews += 1
                    continue
                seen_reviews.add(pk)
                yield (
                    pk[0],
                    pk[1],
                    _to_int(r["review_score"]),
                    _clean_text(r.get("review_comment_title")),
                    _clean_text(r.get("review_comment_message")),
                    _clean_text(r.get("review_creation_date")),
                    _clean_text(r.get("review_answer_timestamp")),
                )

        counts["order_reviews"] = _batched_insert(
            conn,
            """
            INSERT INTO order_reviews (
                review_id, order_id, review_score, review_comment_title,
                review_comment_message, review_creation_date, review_answer_timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            _review_rows(),
        )

        conn.execute(POPULATE_ORDER_SUMMARY_SQL)
        counts["order_summary"] = counts["orders"]

        for idx_ddl in INDEX_DDL_STATEMENTS:
            conn.execute(idx_ddl)
        for view_ddl in VIEW_DDL_STATEMENTS:
            conn.execute(view_ddl)

        conn.commit()

        # Verify database integrity & foreign keys
        fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
        integrity_row = conn.execute("PRAGMA integrity_check;").fetchone()
        integrity_ok = bool(integrity_row and integrity_row[0] == "ok")

        # Switch back to DELETE journal mode so ?mode=ro works cleanly without WAL/SHM sidecars
        conn.execute("PRAGMA journal_mode = DELETE;")
        conn.execute("ANALYZE;")
        conn.commit()
    except Exception:
        conn.close()
        if tmp_db.exists():
            tmp_db.unlink()
        raise
    else:
        conn.close()

    tmp_db.replace(target_db)

    return ETLBuildReport(
        db_path=target_db,
        table_counts=counts,
        deduplicated_reviews=dedup_reviews,
        raw_geolocation_rows=raw_geo_rows,
        aggregated_geolocation_prefixes=agg_geo_rows,
        integrity_check_ok=integrity_ok,
        foreign_key_violations=len(fk_violations),
        warnings=warnings,
    )


def main() -> int:
    """CLI entrypoint for building olist.db from data/raw/ CSVs."""
    report = build_database()
    print(f"Built SQLite database at: {report.db_path}")
    for table, count in report.table_counts.items():
        print(f"  {table}: {count} rows")
    print(
        f"  geolocation aggregated: {report.raw_geolocation_rows} raw -> "
        f"{report.aggregated_geolocation_prefixes} zip prefixes"
    )
    print(f"  integrity_check_ok={report.integrity_check_ok}, fk_violations={report.foreign_key_violations}")
    for warn in report.warnings:
        print(f"  WARN: {warn}")
    return 0 if report.integrity_check_ok and report.foreign_key_violations == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
