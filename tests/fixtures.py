"""SYNTHETIC TEST FIXTURES ONLY — NOT ACTUAL OLIST KAGGLE DATA.

These fixtures mirror the exact schema and known edge cases of the 9 Olist CSV
files (split payments, multi-item orders, duplicate review pairs, untranslated
product categories, and multi-point zip prefixes) for deterministic testing.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List, Tuple


def _write_csv(path: Path, headers: List[str], rows: List[Tuple[object, ...]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)


def create_synthetic_olist_csvs(target_dir: Path) -> Path:
    """Create a complete synthetic 9-file Olist CSV dataset in target_dir."""
    target_dir.mkdir(parents=True, exist_ok=True)

    _write_csv(
        target_dir / "product_category_name_translation.csv",
        ["product_category_name", "product_category_name_english"],
        [
            ("eletronicos", "electronics"),
            ("moveis_decoracao", "furniture_decor"),
        ],
    )

    _write_csv(
        target_dir / "olist_geolocation_dataset.csv",
        [
            "geolocation_zip_code_prefix",
            "geolocation_lat",
            "geolocation_lng",
            "geolocation_city",
            "geolocation_state",
        ],
        [
            ("01001", -23.5500, -46.6300, "sao paulo", "sp"),
            ("01001", -23.5600, -46.6400, "sao paulo", "SP"),
            ("20040", -22.9068, -43.1729, "rio de janeiro", "rj"),
        ],
    )

    # Note: cust_1 and cust_2 share customer_unique_id 'uniq_alice' (repeat customer)
    _write_csv(
        target_dir / "olist_customers_dataset.csv",
        [
            "customer_id",
            "customer_unique_id",
            "customer_zip_code_prefix",
            "customer_city",
            "customer_state",
        ],
        [
            ("cust_1", "uniq_alice", "01001", "sao paulo", "SP"),
            ("cust_2", "uniq_alice", "01001", "sao paulo", "sp"),
            ("cust_3", "uniq_bob", "20040", "rio de janeiro", "RJ"),
        ],
    )

    _write_csv(
        target_dir / "olist_sellers_dataset.csv",
        ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"],
        [
            ("seller_1", "01001", "sao paulo", "SP"),
            ("seller_2", "20040", "rio de janeiro", "RJ"),
        ],
    )

    # Note: prod_3 uses an untranslated category + raw Olist CSV header typos ('lenght')
    _write_csv(
        target_dir / "olist_products_dataset.csv",
        [
            "product_id",
            "product_category_name",
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm",
        ],
        [
            ("prod_1", "eletronicos", 40, 200, 2, 500, 20, 10, 15),
            ("prod_2", "moveis_decoracao", 55, 350, 3, 2500, 40, 25, 30),
            ("prod_3", "categoria_sem_traducao", 30, 120, 1, 300, 15, 10, 10),
        ],
    )

    _write_csv(
        target_dir / "olist_orders_dataset.csv",
        [
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ],
        [
            # On-time delivered order (multi-item + multi-payment)
            (
                "ord_1",
                "cust_1",
                "delivered",
                "2018-01-10 10:00:00",
                "2018-01-10 10:15:00",
                "2018-01-11 09:00:00",
                "2018-01-14 15:00:00",
                "2018-01-20 00:00:00",
            ),
            # Late delivered order
            (
                "ord_2",
                "cust_2",
                "delivered",
                "2018-02-01 12:00:00",
                "2018-02-01 12:30:00",
                "2018-02-02 10:00:00",
                "2018-02-15 18:00:00",
                "2018-02-10 00:00:00",
            ),
            # Canceled order with NULL delivery dates
            (
                "ord_3",
                "cust_3",
                "canceled",
                "2018-03-05 08:00:00",
                "2018-03-05 08:10:00",
                "",
                "",
                "2018-03-20 00:00:00",
            ),
        ],
    )

    # ord_1 has 2 items: 100.0 + 50.0 = 150.0 subtotal, 10.0 + 10.0 = 20.0 freight
    _write_csv(
        target_dir / "olist_order_items_dataset.csv",
        [
            "order_id",
            "order_item_id",
            "product_id",
            "seller_id",
            "shipping_limit_date",
            "price",
            "freight_value",
        ],
        [
            ("ord_1", 1, "prod_1", "seller_1", "2018-01-12 10:00:00", 100.0, 10.0),
            ("ord_1", 2, "prod_3", "seller_1", "2018-01-12 10:00:00", 50.0, 10.0),
            ("ord_2", 1, "prod_2", "seller_2", "2018-02-05 12:00:00", 200.0, 25.0),
        ],
    )

    # ord_1 has 2 split payments: 120.0 + 50.0 = 170.0 total
    _write_csv(
        target_dir / "olist_order_payments_dataset.csv",
        [
            "order_id",
            "payment_sequential",
            "payment_type",
            "payment_installments",
            "payment_value",
        ],
        [
            ("ord_1", 1, "credit_card", 3, 120.0),
            ("ord_1", 2, "voucher", 1, 50.0),
            ("ord_2", 1, "boleto", 1, 225.0),
            ("ord_3", 1, "credit_card", 1, 80.0),
        ],
    )

    # Includes 1 duplicate (rev_1, ord_1) row to verify ETL deduplication
    _write_csv(
        target_dir / "olist_order_reviews_dataset.csv",
        [
            "review_id",
            "order_id",
            "review_score",
            "review_comment_title",
            "review_comment_message",
            "review_creation_date",
            "review_answer_timestamp",
        ],
        [
            ("rev_1", "ord_1", 5, "Otimo", "Entrega rapida", "2018-01-15 00:00:00", "2018-01-15 10:00:00"),
            ("rev_1", "ord_1", 5, "Otimo", "Entrega rapida", "2018-01-15 00:00:00", "2018-01-15 10:00:00"),
            ("rev_2", "ord_2", 2, "Atrasou", "Chegou depois do prazo", "2018-02-16 00:00:00", "2018-02-16 12:00:00"),
        ],
    )

    return target_dir
