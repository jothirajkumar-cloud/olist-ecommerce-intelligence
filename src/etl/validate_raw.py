"""Validation of the 9 raw Olist CSV files prior to SQLite ingestion."""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from src.config import get_settings
from src.db.schema import RAW_DATASET_SPECS, RawDatasetSpec


@dataclass
class TableValidationResult:
    """Validation metrics for a single raw Olist CSV file."""

    key: str
    filename: str
    exists: bool
    row_count: int = 0
    missing_columns: Tuple[str, ...] = ()
    null_pk_rows: int = 0
    duplicate_pk_rows: int = 0
    invalid_type_rows: int = 0
    missing_value_counts: Dict[str, int] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return self.exists and not self.missing_columns and not self.errors


@dataclass
class DatasetValidationReport:
    """Aggregated validation report across all 9 raw Olist CSV files."""

    raw_dir: Path
    table_results: Dict[str, TableValidationResult]
    fk_orphan_counts: Dict[str, int] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return (
            not self.errors
            and all(res.is_valid for res in self.table_results.values())
            and all(count == 0 for count in self.fk_orphan_counts.values())
        )


def _parse_float(value: str) -> Optional[float]:
    text = value.strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _parse_int(value: str) -> Optional[int]:
    text = value.strip()
    if not text:
        return None
    try:
        # Some Olist numeric columns can appear as "1.0" in CSV exports
        parsed = float(text)
        if not parsed.is_integer():
            return None
        return int(parsed)
    except ValueError:
        return None


def _validate_row_types(key: str, row: Dict[str, str]) -> bool:
    """Validate domain-critical numeric fields for a CSV row."""
    if key == "order_items":
        item_id = _parse_int(row.get("order_item_id", ""))
        price = _parse_float(row.get("price", ""))
        freight = _parse_float(row.get("freight_value", ""))
        return (
            item_id is not None
            and item_id >= 1
            and price is not None
            and price >= 0.0
            and freight is not None
            and freight >= 0.0
        )

    if key == "order_payments":
        seq = _parse_int(row.get("payment_sequential", ""))
        inst = _parse_int(row.get("payment_installments", ""))
        val = _parse_float(row.get("payment_value", ""))
        return (
            seq is not None
            and seq >= 1
            and inst is not None
            and inst >= 0
            and val is not None
            and val >= 0.0
        )

    if key == "order_reviews":
        score = _parse_int(row.get("review_score", ""))
        return score is not None and 1 <= score <= 5

    if key == "geolocation":
        lat = _parse_float(row.get("geolocation_lat", ""))
        lng = _parse_float(row.get("geolocation_lng", ""))
        return (
            lat is not None
            and lng is not None
            and -90.0 <= lat <= 90.0
            and -180.0 <= lng <= 180.0
        )

    return True


def _validate_single_csv(
    key: str,
    spec: RawDatasetSpec,
    raw_dir: Path,
    track_keys: bool = True,
) -> Tuple[TableValidationResult, Dict[str, Set[str]]]:
    """Stream-validate one CSV file and return key sets for FK verification."""
    csv_path = raw_dir / spec.filename
    result = TableValidationResult(
        key=key,
        filename=spec.filename,
        exists=csv_path.exists() and csv_path.is_file(),
    )
    collected_keys: Dict[str, Set[str]] = defaultdict(set)

    if not result.exists:
        result.errors.append(f"Missing required CSV file: {spec.filename}")
        return result, collected_keys

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            result.errors.append(f"CSV file '{spec.filename}' has no header row.")
            return result, collected_keys

        actual_cols = {col.strip() for col in reader.fieldnames if col}
        missing = tuple(col for col in spec.required_columns if col not in actual_cols)
        if missing:
            result.missing_columns = missing
            result.errors.append(f"Missing required columns: {', '.join(missing)}")
            return result, collected_keys

        missing_counts: Dict[str, int] = {col: 0 for col in spec.required_columns}
        seen_pks: Set[Tuple[str, ...]] = set()

        for row in reader:
            result.row_count += 1
            for col in spec.required_columns:
                if not (row.get(col) or "").strip():
                    missing_counts[col] += 1

            pk_vals = tuple((row.get(col) or "").strip() for col in spec.primary_key_columns)
            if any(val == "" for val in pk_vals):
                result.null_pk_rows += 1
            elif key != "geolocation":
                if pk_vals in seen_pks:
                    result.duplicate_pk_rows += 1
                else:
                    seen_pks.add(pk_vals)

            if not _validate_row_types(key, row):
                result.invalid_type_rows += 1

            if track_keys:
                if key == "customers":
                    collected_keys["customer_id"].add((row.get("customer_id") or "").strip())
                elif key == "orders":
                    collected_keys["order_id"].add((row.get("order_id") or "").strip())
                    collected_keys["order_customer_id"].add((row.get("customer_id") or "").strip())
                elif key == "products":
                    collected_keys["product_id"].add((row.get("product_id") or "").strip())
                    cat = (row.get("product_category_name") or "").strip()
                    if cat:
                        collected_keys["product_category_name"].add(cat)
                elif key == "sellers":
                    collected_keys["seller_id"].add((row.get("seller_id") or "").strip())
                elif key == "category_translation":
                    cat = (row.get("product_category_name") or "").strip()
                    if cat:
                        collected_keys["translated_category"].add(cat)
                elif key == "order_items":
                    collected_keys["item_order_id"].add((row.get("order_id") or "").strip())
                    collected_keys["item_product_id"].add((row.get("product_id") or "").strip())
                    collected_keys["item_seller_id"].add((row.get("seller_id") or "").strip())
                elif key == "order_payments":
                    collected_keys["payment_order_id"].add((row.get("order_id") or "").strip())
                elif key == "order_reviews":
                    collected_keys["review_order_id"].add((row.get("order_id") or "").strip())

        result.missing_value_counts = {k: v for k, v in missing_counts.items() if v > 0}

    if result.row_count == 0:
        result.errors.append(f"CSV file '{spec.filename}' contains 0 data rows.")
    if result.null_pk_rows > 0:
        result.errors.append(f"Found {result.null_pk_rows} row(s) with empty primary key.")
    if result.invalid_type_rows > 0:
        result.errors.append(f"Found {result.invalid_type_rows} row(s) with invalid numeric/range values.")
    if result.duplicate_pk_rows > 0:
        if key == "order_reviews":
            result.warnings.append(
                f"Detected {result.duplicate_pk_rows} duplicate (review_id, order_id) rows; ETL will deduplicate."
            )
        else:
            result.errors.append(f"Found {result.duplicate_pk_rows} duplicate primary key row(s).")

    return result, collected_keys


def validate_raw_dataset(raw_dir: Optional[Path] = None) -> DatasetValidationReport:
    """Validate all 9 Olist CSVs for presence, schema, types, PKs, and FK integrity."""
    target_dir = Path(raw_dir) if raw_dir is not None else get_settings().raw_data_dir
    report = DatasetValidationReport(raw_dir=target_dir, table_results={})

    if not target_dir.exists() or not target_dir.is_dir():
        report.errors.append(f"Raw dataset directory does not exist: {target_dir}")
        return report

    all_keys: Dict[str, Set[str]] = {}
    for key, spec in RAW_DATASET_SPECS.items():
        res, key_sets = _validate_single_csv(key, spec, target_dir)
        report.table_results[key] = res
        all_keys.update(key_sets)

    # Cross-table foreign key checks when parent/child tables exist
    fk_checks = [
        ("orders.customer_id -> customers", "order_customer_id", "customer_id"),
        ("order_items.order_id -> orders", "item_order_id", "order_id"),
        ("order_items.product_id -> products", "item_product_id", "product_id"),
        ("order_items.seller_id -> sellers", "item_seller_id", "seller_id"),
        ("order_payments.order_id -> orders", "payment_order_id", "order_id"),
        ("order_reviews.order_id -> orders", "review_order_id", "order_id"),
    ]
    for label, child_key, parent_key in fk_checks:
        if child_key in all_keys and parent_key in all_keys:
            orphans = all_keys[child_key] - all_keys[parent_key]
            orphans.discard("")
            report.fk_orphan_counts[label] = len(orphans)
            if orphans:
                report.errors.append(f"Referential integrity error ({label}): {len(orphans)} orphan key(s).")

    # Informational check: Olist products occasionally include categories absent from translation CSV
    if "product_category_name" in all_keys and "translated_category" in all_keys:
        untranslated = all_keys["product_category_name"] - all_keys["translated_category"]
        if untranslated:
            report.warnings.append(
                f"{len(untranslated)} product category name(s) lack English translations in "
                f"product_category_name_translation.csv (handled via LEFT JOIN)."
            )

    return report


def main() -> int:
    """CLI entrypoint for raw dataset validation."""
    report = validate_raw_dataset()
    print(f"Validating Olist raw CSVs in: {report.raw_dir}")
    for key, res in report.table_results.items():
        status = "OK" if res.is_valid else "FAIL"
        print(f"  [{status}] {res.filename}: {res.row_count} rows")
        for warn in res.warnings:
            print(f"      WARN: {warn}")
        for err in res.errors:
            print(f"      ERR:  {err}")

    for warn in report.warnings:
        print(f"  WARN: {warn}")
    for err in report.errors:
        print(f"  ERR:  {err}")

    if report.is_valid:
        print("Validation PASSED.")
        return 0
    print("Validation FAILED.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
