"""Normalized SQLite schema, CSV mappings, indexes, and analytical views for Olist."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Tuple


@dataclass(frozen=True)
class RawDatasetSpec:
    """Expected filename, required columns, and primary key columns for a raw CSV."""

    filename: str
    table_name: str
    required_columns: Tuple[str, ...]
    primary_key_columns: Tuple[str, ...]


RAW_DATASET_SPECS: Dict[str, RawDatasetSpec] = {
    "customers": RawDatasetSpec(
        filename="olist_customers_dataset.csv",
        table_name="customers",
        required_columns=(
            "customer_id",
            "customer_unique_id",
            "customer_zip_code_prefix",
            "customer_city",
            "customer_state",
        ),
        primary_key_columns=("customer_id",),
    ),
    "orders": RawDatasetSpec(
        filename="olist_orders_dataset.csv",
        table_name="orders",
        required_columns=(
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ),
        primary_key_columns=("order_id",),
    ),
    "order_items": RawDatasetSpec(
        filename="olist_order_items_dataset.csv",
        table_name="order_items",
        required_columns=(
            "order_id",
            "order_item_id",
            "product_id",
            "seller_id",
            "shipping_limit_date",
            "price",
            "freight_value",
        ),
        primary_key_columns=("order_id", "order_item_id"),
    ),
    "order_payments": RawDatasetSpec(
        filename="olist_order_payments_dataset.csv",
        table_name="order_payments",
        required_columns=(
            "order_id",
            "payment_sequential",
            "payment_type",
            "payment_installments",
            "payment_value",
        ),
        primary_key_columns=("order_id", "payment_sequential"),
    ),
    "order_reviews": RawDatasetSpec(
        filename="olist_order_reviews_dataset.csv",
        table_name="order_reviews",
        required_columns=(
            "review_id",
            "order_id",
            "review_score",
            "review_comment_title",
            "review_comment_message",
            "review_creation_date",
            "review_answer_timestamp",
        ),
        primary_key_columns=("review_id", "order_id"),
    ),
    "products": RawDatasetSpec(
        filename="olist_products_dataset.csv",
        table_name="products",
        required_columns=(
            "product_id",
            "product_category_name",
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm",
        ),
        primary_key_columns=("product_id",),
    ),
    "sellers": RawDatasetSpec(
        filename="olist_sellers_dataset.csv",
        table_name="sellers",
        required_columns=(
            "seller_id",
            "seller_zip_code_prefix",
            "seller_city",
            "seller_state",
        ),
        primary_key_columns=("seller_id",),
    ),
    "geolocation": RawDatasetSpec(
        filename="olist_geolocation_dataset.csv",
        table_name="geolocation",
        required_columns=(
            "geolocation_zip_code_prefix",
            "geolocation_lat",
            "geolocation_lng",
            "geolocation_city",
            "geolocation_state",
        ),
        # Raw CSV has multiple points per prefix; ETL aggregates to 1 row per zip_code_prefix
        primary_key_columns=("geolocation_zip_code_prefix",),
    ),
    "category_translation": RawDatasetSpec(
        filename="product_category_name_translation.csv",
        table_name="category_translation",
        required_columns=(
            "product_category_name",
            "product_category_name_english",
        ),
        primary_key_columns=("product_category_name",),
    ),
}


ALLOWED_DB_OBJECTS: FrozenSet[str] = frozenset(
    {
        "customers",
        "orders",
        "order_items",
        "order_payments",
        "order_reviews",
        "products",
        "sellers",
        "geolocation",
        "category_translation",
        "order_summary",
        "vw_order_summary",
    }
)


TABLE_DDL_STATEMENTS: List[str] = [
    """
    CREATE TABLE IF NOT EXISTS category_translation (
        product_category_name TEXT PRIMARY KEY,
        product_category_name_english TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS geolocation (
        zip_code_prefix TEXT PRIMARY KEY,
        lat REAL NOT NULL,
        lng REAL NOT NULL,
        city TEXT,
        state TEXT,
        coordinate_samples INTEGER NOT NULL DEFAULT 1
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS customers (
        customer_id TEXT PRIMARY KEY,
        customer_unique_id TEXT NOT NULL,
        customer_zip_code_prefix TEXT NOT NULL,
        customer_city TEXT NOT NULL,
        customer_state TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS sellers (
        seller_id TEXT PRIMARY KEY,
        seller_zip_code_prefix TEXT NOT NULL,
        seller_city TEXT NOT NULL,
        seller_state TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS products (
        product_id TEXT PRIMARY KEY,
        product_category_name TEXT,
        product_name_length INTEGER,
        product_description_length INTEGER,
        product_photos_qty INTEGER,
        product_weight_g REAL,
        product_length_cm REAL,
        product_height_cm REAL,
        product_width_cm REAL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS orders (
        order_id TEXT PRIMARY KEY,
        customer_id TEXT NOT NULL,
        order_status TEXT NOT NULL,
        order_purchase_timestamp TEXT NOT NULL,
        order_approved_at TEXT,
        order_delivered_carrier_date TEXT,
        order_delivered_customer_date TEXT,
        order_estimated_delivery_date TEXT,
        FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS order_items (
        order_id TEXT NOT NULL,
        order_item_id INTEGER NOT NULL,
        product_id TEXT NOT NULL,
        seller_id TEXT NOT NULL,
        shipping_limit_date TEXT NOT NULL,
        price REAL NOT NULL CHECK (price >= 0),
        freight_value REAL NOT NULL CHECK (freight_value >= 0),
        PRIMARY KEY (order_id, order_item_id),
        FOREIGN KEY (order_id) REFERENCES orders(order_id),
        FOREIGN KEY (product_id) REFERENCES products(product_id),
        FOREIGN KEY (seller_id) REFERENCES sellers(seller_id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS order_payments (
        order_id TEXT NOT NULL,
        payment_sequential INTEGER NOT NULL,
        payment_type TEXT NOT NULL,
        payment_installments INTEGER NOT NULL CHECK (payment_installments >= 0),
        payment_value REAL NOT NULL CHECK (payment_value >= 0),
        PRIMARY KEY (order_id, payment_sequential),
        FOREIGN KEY (order_id) REFERENCES orders(order_id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS order_reviews (
        review_id TEXT NOT NULL,
        order_id TEXT NOT NULL,
        review_score INTEGER NOT NULL CHECK (review_score BETWEEN 1 AND 5),
        review_comment_title TEXT,
        review_comment_message TEXT,
        review_creation_date TEXT,
        review_answer_timestamp TEXT,
        PRIMARY KEY (review_id, order_id),
        FOREIGN KEY (order_id) REFERENCES orders(order_id)
    );
    """,
]


INDEX_DDL_STATEMENTS: List[str] = [
    "CREATE INDEX IF NOT EXISTS idx_customers_unique_id ON customers(customer_unique_id);",
    "CREATE INDEX IF NOT EXISTS idx_customers_state ON customers(customer_state);",
    "CREATE INDEX IF NOT EXISTS idx_customers_zip ON customers(customer_zip_code_prefix);",
    "CREATE INDEX IF NOT EXISTS idx_sellers_state ON sellers(seller_state);",
    "CREATE INDEX IF NOT EXISTS idx_sellers_zip ON sellers(seller_zip_code_prefix);",
    "CREATE INDEX IF NOT EXISTS idx_products_category ON products(product_category_name);",
    "CREATE INDEX IF NOT EXISTS idx_orders_customer_id ON orders(customer_id);",
    "CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(order_status);",
    "CREATE INDEX IF NOT EXISTS idx_orders_purchase_ts ON orders(order_purchase_timestamp);",
    "CREATE INDEX IF NOT EXISTS idx_orders_delivered_ts ON orders(order_delivered_customer_date);",
    "CREATE INDEX IF NOT EXISTS idx_order_items_product_id ON order_items(product_id);",
    "CREATE INDEX IF NOT EXISTS idx_order_items_seller_id ON order_items(seller_id);",
    "CREATE INDEX IF NOT EXISTS idx_order_payments_type ON order_payments(payment_type);",
    "CREATE INDEX IF NOT EXISTS idx_order_reviews_order_id ON order_reviews(order_id);",
    "CREATE INDEX IF NOT EXISTS idx_order_reviews_score ON order_reviews(review_score);",
    "CREATE INDEX IF NOT EXISTS idx_order_summary_status ON order_summary(order_status);",
    "CREATE INDEX IF NOT EXISTS idx_order_summary_purchase_ts ON order_summary(order_purchase_timestamp);",
    "CREATE INDEX IF NOT EXISTS idx_order_summary_state ON order_summary(customer_state);",
    "CREATE INDEX IF NOT EXISTS idx_order_summary_unique_cust ON order_summary(customer_unique_id);",
]


ORDER_SUMMARY_TABLE_DDL: str = """
CREATE TABLE IF NOT EXISTS order_summary (
    order_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    customer_unique_id TEXT NOT NULL,
    customer_city TEXT NOT NULL,
    customer_state TEXT NOT NULL,
    order_status TEXT NOT NULL,
    order_purchase_timestamp TEXT NOT NULL,
    order_approved_at TEXT,
    order_delivered_carrier_date TEXT,
    order_delivered_customer_date TEXT,
    order_estimated_delivery_date TEXT,
    item_count INTEGER NOT NULL,
    item_subtotal REAL NOT NULL,
    freight_total REAL NOT NULL,
    order_items_total REAL NOT NULL,
    payment_count INTEGER NOT NULL,
    payment_total REAL NOT NULL,
    max_installments INTEGER NOT NULL,
    review_count INTEGER NOT NULL,
    avg_review_score REAL,
    delivery_days REAL,
    is_on_time INTEGER
);
"""


POPULATE_ORDER_SUMMARY_SQL: str = """
INSERT INTO order_summary
WITH item_agg AS (
    SELECT
        order_id,
        COUNT(*) AS item_count,
        ROUND(SUM(price), 2) AS item_subtotal,
        ROUND(SUM(freight_value), 2) AS freight_total,
        ROUND(SUM(price + freight_value), 2) AS order_items_total
    FROM order_items
    GROUP BY order_id
),
payment_agg AS (
    SELECT
        order_id,
        COUNT(*) AS payment_count,
        ROUND(SUM(payment_value), 2) AS payment_total,
        MAX(payment_installments) AS max_installments
    FROM order_payments
    GROUP BY order_id
),
review_agg AS (
    SELECT
        order_id,
        COUNT(*) AS review_count,
        ROUND(AVG(review_score), 2) AS avg_review_score
    FROM order_reviews
    GROUP BY order_id
)
SELECT
    o.order_id,
    o.customer_id,
    c.customer_unique_id,
    c.customer_city,
    c.customer_state,
    o.order_status,
    o.order_purchase_timestamp,
    o.order_approved_at,
    o.order_delivered_carrier_date,
    o.order_delivered_customer_date,
    o.order_estimated_delivery_date,
    COALESCE(i.item_count, 0),
    COALESCE(i.item_subtotal, 0.0),
    COALESCE(i.freight_total, 0.0),
    COALESCE(i.order_items_total, 0.0),
    COALESCE(p.payment_count, 0),
    COALESCE(p.payment_total, 0.0),
    COALESCE(p.max_installments, 0),
    COALESCE(r.review_count, 0),
    r.avg_review_score,
    CASE
        WHEN o.order_delivered_customer_date IS NOT NULL
             AND o.order_purchase_timestamp IS NOT NULL
        THEN ROUND(
            julianday(o.order_delivered_customer_date)
            - julianday(o.order_purchase_timestamp),
            2
        )
        ELSE NULL
    END,
    CASE
        WHEN o.order_delivered_customer_date IS NOT NULL
             AND o.order_estimated_delivery_date IS NOT NULL
        THEN CASE
            WHEN o.order_delivered_customer_date <= o.order_estimated_delivery_date THEN 1
            ELSE 0
        END
        ELSE NULL
    END
FROM orders o
JOIN customers c ON o.customer_id = c.customer_id
LEFT JOIN item_agg i ON o.order_id = i.order_id
LEFT JOIN payment_agg p ON o.order_id = p.order_id
LEFT JOIN review_agg r ON o.order_id = r.order_id;
"""


VIEW_DDL_STATEMENTS: List[str] = [
    """
    CREATE VIEW IF NOT EXISTS vw_order_summary AS
    SELECT * FROM order_summary;
    """
]
