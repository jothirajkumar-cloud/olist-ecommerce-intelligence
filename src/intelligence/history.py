"""Fixed queries over the guarded Olist snapshot."""
import sqlite3
import time
from contextlib import closing

import pandas as pd

from src.analytics.queries import STATE_TO_MACRO_REGION
from src.config import AppSettings, get_settings
from src.db.connection import QueryExecutionError, open_readonly_connection


def history(items: bool = False, settings: AppSettings | None = None, *,
            include_product: bool = False) -> pd.DataFrame:
    settings = settings or get_settings()
    columns = """
        v.order_id, v.customer_unique_id AS customer, v.customer_state AS state,
        v.order_purchase_timestamp AS purchased, v.order_status AS status,
        v.order_delivered_customer_date AS delivered, v.is_on_time AS on_time
    """
    if items:
        sql = """SELECT v.order_id, v.customer_state AS state,
            substr(v.order_purchase_timestamp, 1, 7) AS purchased,
            v.order_status AS status, v.is_on_time AS on_time FROM vw_order_summary v"""
    else:
        sql = f"""SELECT {columns}, v.order_items_total AS revenue,
            v.order_estimated_delivery_date AS promised FROM vw_order_summary v"""

    try:
        with closing(open_readonly_connection(settings.db_path)) as conn:
            def read(query):
                deadline = time.monotonic() + settings.query_timeout_seconds
                conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 50000)
                return pd.read_sql_query(query, conn)

            # An active SELECT holds one SQLite read snapshot across the three scans.
            # The authorizer intentionally disallows explicit transaction statements.
            if items:
                snapshot = conn.execute("SELECT order_id FROM vw_order_summary LIMIT 1")
            data = read(sql)
            if items:
                # Sequential scans avoid repeated random product lookups on disk.
                lines = read("""SELECT order_id, seller_id AS seller, product_id,
                              price + freight_value AS revenue FROM order_items""")
                categories = read("""SELECT p.product_id,
                    COALESCE(t.product_category_name_english, p.product_category_name) AS category
                    FROM products p LEFT JOIN category_translation t
                    ON t.product_category_name=p.product_category_name""")
                snapshot.close()
                lines["category"] = lines.product_id.map(categories.set_index("product_id").category)
                if not include_product:
                    lines = lines.drop(columns="product_id")
                data = data.merge(lines, how="left", on="order_id", validate="one_to_many")
                data["revenue"] = data.revenue.fillna(0.0)
    except (sqlite3.Error, pd.errors.DatabaseError) as exc:
        raise QueryExecutionError("Intelligence history unavailable") from exc

    data["purchased"] = pd.to_datetime(data.purchased, errors="coerce", format="mixed")
    if not items:
        data["delivered"] = pd.to_datetime(data.delivered, errors="coerce", format="mixed")
        promised = pd.to_datetime(data.pop("promised"), errors="coerce", format="mixed")
        days = (promised - data.purchased.dt.normalize()).dt.days
        data["promise_week"] = days.where(days >= 0) // 7
    data = data.dropna(subset=["purchased"]).copy()
    data["month"] = data.purchased.dt.to_period("M")
    data["region"] = data.state.map(STATE_TO_MACRO_REGION).fillna("Unknown")
    data["canceled"] = data.status.eq("canceled")
    data["late"] = 1 - pd.to_numeric(data.on_time)
    return data


def closed_history(data: pd.DataFrame) -> pd.DataFrame:
    # Reserve the last two purchase months for Olist's sparse extraction tail.
    if data.empty:
        return data
    return data[data.month < data.month.max() - 1]
