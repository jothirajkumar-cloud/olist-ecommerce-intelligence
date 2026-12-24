"""Compact schema description helper for documentation and LLM prompts."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from src.db.connection import _DEFAULT_ALLOWED_ROOT, open_readonly_connection
from src.db.schema import ALLOWED_DB_OBJECTS


SCHEMA_SUMMARY_TEXT = """
SQLite Database Schema (Olist Brazilian E-Commerce, monetary values in BRL):

Preferred Pre-Aggregated Table (1 row per order_id — ALWAYS prefer this for order-level revenue, delivery, customer, and review metrics to avoid order_items x order_payments join fan-out):
- order_summary(order_id PK, customer_id, customer_unique_id, customer_city, customer_state, order_status, order_purchase_timestamp, order_approved_at, order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date, item_count, item_subtotal, freight_total, order_items_total, payment_count, payment_total, max_installments, review_count, avg_review_score, delivery_days, is_on_time)
  (View vw_order_summary is an identical alias of order_summary.)

Normalized Base Tables:
1. customers(customer_id PK, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state)
   - customer_id is per-order; ALWAYS use COUNT(DISTINCT customer_unique_id) for unique or repeat buyers.
   - customer_state is uppercase 2-letter Brazilian state code (e.g., 'SP', 'RJ', 'MG', 'RS', 'PR', 'BA').
2. orders(order_id PK, customer_id FK->customers, order_status, order_purchase_timestamp, order_approved_at, order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date)
   - order_status values: 'delivered', 'shipped', 'canceled', 'unavailable', 'invoiced', 'processing', 'created', 'approved'.
3. order_items(order_id PK/FK->orders, order_item_id PK, product_id FK->products, seller_id FK->sellers, shipping_limit_date, price, freight_value)
4. order_payments(order_id PK/FK->orders, payment_sequential PK, payment_type, payment_installments, payment_value)
   - payment_type values: 'credit_card', 'boleto', 'voucher', 'debit_card', 'not_defined'.
5. order_reviews(review_id PK, order_id PK/FK->orders, review_score, review_comment_title, review_comment_message, review_creation_date, review_answer_timestamp)
   - review_score is integer 1..5.
6. products(product_id PK, product_category_name, product_name_length, product_description_length, product_photos_qty, product_weight_g, product_length_cm, product_height_cm, product_width_cm)
7. sellers(seller_id PK, seller_zip_code_prefix, seller_city, seller_state)
8. category_translation(product_category_name PK, product_category_name_english)
   - Use LEFT JOIN category_translation ct ON p.product_category_name = ct.product_category_name and COALESCE(ct.product_category_name_english, p.product_category_name, 'uncategorized').
9. geolocation(zip_code_prefix PK, lat, lng, city, state, coordinate_samples)
""".strip()


def get_table_row_counts(
    db_path: Path,
    allowed_root: Any = _DEFAULT_ALLOWED_ROOT,
) -> Dict[str, int]:
    """Return row counts for all allowed Olist tables using a read-only connection."""
    counts: Dict[str, int] = {}
    conn = open_readonly_connection(db_path, allowed_root=allowed_root)
    try:
        cursor = conn.cursor()
        for obj_name in sorted(ALLOWED_DB_OBJECTS):
            cursor.execute(f"SELECT COUNT(*) FROM {obj_name};")
            counts[obj_name] = int(cursor.fetchone()[0])
    finally:
        conn.close()
    return counts


def get_schema_prompt_context() -> str:
    """Return compact, token-efficient schema text for Text-to-SQL prompts."""
    return SCHEMA_SUMMARY_TEXT
