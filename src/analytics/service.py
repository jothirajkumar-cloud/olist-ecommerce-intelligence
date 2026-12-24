"""Analytics service computing KPIs, 6 dimensions, TTL caching, and CSV exports."""

from __future__ import annotations

import csv
import io
import logging
import threading
import time
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.analytics.queries import (
    BRAZIL_REGION_STATES,
    DATE_RANGE_BOUNDS,
    STATE_TO_MACRO_REGION,
    build_item_where_clause,
    build_order_where_clause,
)
from src.api.schemas import (
    BusinessAnalyticsResponse,
    CategoryMetric,
    CategoryPerfRow,
    CustomerBehaviorDimension,
    DataHighlightItem,
    DeliveryPerformanceDimension,
    DeliveryRegionRow,
    FilterOptions,
    OrderStatusMetric,
    OverviewKpis,
    OverviewResponse,
    PaymentMethodMetric,
    PaymentMethodsDimension,
    ProductsCategoriesDimension,
    RegionalPerfRow,
    RegionalPerformanceDimension,
    RegionShareMetric,
    RevenueTrendPoint,
    ReviewDistBucket,
    SalesQuarterPoint,
    SalesRevenueDimension,
    StateSalesMetric,
)
from src.db.connection import _DEFAULT_ALLOWED_ROOT, QueryExecutionError, execute_readonly_query


class _TTLCache:
    """Thread-safe bounded in-memory TTL cache keyed by db mtime and parameters."""

    def __init__(self, max_entries: int = 128) -> None:
        self._lock = threading.Lock()
        self._store: Dict[Tuple[Any, ...], Tuple[float, Any]] = {}
        self._max_entries = max_entries

    def get(self, key: Tuple[Any, ...], ttl_seconds: int) -> Optional[Any]:
        if ttl_seconds <= 0:
            return None
        now = time.monotonic()
        with self._lock:
            item = self._store.get(key)
            if item is None:
                return None
            expires_at, value = item
            if now > expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: Tuple[Any, ...], value: Any, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        with self._lock:
            if len(self._store) >= self._max_entries:
                oldest_key = next(iter(self._store))
                del self._store[oldest_key]
            self._store[key] = (time.monotonic() + ttl_seconds, value)


_CACHE = _TTLCache()


def clear_analytics_cache() -> None:
    """Clear the analytics TTL cache (useful in tests)."""
    with _CACHE._lock:
        _CACHE._store.clear()


def _format_category_label(raw_key: Optional[str]) -> str:
    if not raw_key or raw_key == "uncategorized":
        return "Uncategorized"
    return raw_key.replace("_", " ").title()


def _query_df(
    db_path: Path,
    sql: str,
    params: Tuple[Any, ...] = (),
    allowed_root: Any = _DEFAULT_ALLOWED_ROOT,
    *,
    operation: str = "analytics",
) -> pd.DataFrame:
    started = time.monotonic()
    try:
        res = execute_readonly_query(
            db_path=db_path,
            sql=sql,
            max_rows=500,
            allowed_root=allowed_root,
            params=params,
        )
    except QueryExecutionError as exc:
        logging.getLogger(__name__).warning(
            "analytics_query_failed operation=%s elapsed_ms=%.1f interrupted=%s",
            operation, (time.monotonic() - started) * 1000, "interrupted" in str(exc).lower())
        raise
    return pd.DataFrame(res.rows, columns=list(res.columns))


def _category_metrics(db_path, where_item, params, allowed_root, *, overview, join_orders):
    """Bound each indexed Olist scan. An order belongs to exactly one range.

    Merge additive components before ranking. Never average partition averages.
    """
    keys = ["category_key", "category"] if overview else ["category"]
    extra = ("COALESCE(p.product_category_name, 'uncategorized') AS category_key,"
             if overview else
             "SUM(oi.price) AS price, COUNT(*) AS items, "
             "TOTAL(os.avg_review_score) AS scores, COUNT(os.avg_review_score) AS reviewed,")
    join = "JOIN order_summary os ON oi.order_id = os.order_id" if join_orders else ""
    parts = []
    # Open ends also cover non-hex IDs from synthetic fixtures.
    for start, end in ((None, "4"), ("4", "8"), ("8", "c"), ("c", None)):
        bounds, values = [], []
        for operator, value in ((">=", start), ("<", end)):
            if value is not None:
                bounds.append(f"oi.order_id {operator} ?")
                values.append(value)
        part = _query_df(db_path, f"""
            SELECT {extra}
                COALESCE(ct.product_category_name_english, p.product_category_name,
                         'uncategorized') AS category,
                COUNT(DISTINCT oi.order_id) AS orders,
                SUM(oi.price + oi.freight_value) AS revenue_brl
            FROM order_items oi
            {join}
            JOIN products p ON oi.product_id = p.product_id
            LEFT JOIN category_translation ct ON p.product_category_name = ct.product_category_name
            WHERE {where_item} AND {' AND '.join(bounds)}
            GROUP BY {', '.join(keys)}
            """, params=(*params, *values), allowed_root=allowed_root,
            operation="overview_categories" if overview else "category_performance")
        if len(part) >= 500:
            raise QueryExecutionError("Category report reached the safe result limit")
        if not part.empty:
            parts.append(part)
    if not parts:
        return pd.DataFrame()
    rows = pd.concat(parts).groupby(keys, as_index=False).sum()

    def rounded(total, count=1):
        if not count:
            return None
        # Match SQLite's REAL division before rounding to two places.
        value = Decimal.from_float(float(total) / int(count))
        return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    rows["revenue_brl"] = rows.revenue_brl.map(rounded)
    if overview:
        rows = rows.rename(columns={"category": "category_name"})
    else:
        rows["avg_price_brl"] = [rounded(t, n) for t, n in zip(rows.price, rows["items"])]
        rows["avg_review_score"] = [rounded(t, n) for t, n in zip(rows.scores, rows.reviewed)]
    return rows.nlargest(8 if overview else 20, "revenue_brl")


def _normalize_filters(date_range: str, region: str, category: str) -> Tuple[str, str, str]:
    dr = date_range if date_range in DATE_RANGE_BOUNDS else "all"
    rg = region if (region == "all" or region in BRAZIL_REGION_STATES) else "all"
    ct = category.strip() if category and category.strip() else "all"
    return dr, rg, ct


def _db_version_token(db_path: Path) -> int:
    return db_path.stat().st_mtime_ns


def get_filter_options(db_path: Path, allowed_root: Any = _DEFAULT_ALLOWED_ROOT) -> FilterOptions:
    """Return available date ranges, macro-regions, and top categories from SQLite."""
    cat_df = _query_df(
        db_path,
        """
        SELECT
            COALESCE(p.product_category_name, 'uncategorized') AS category_key,
            COALESCE(ct.product_category_name_english, p.product_category_name, 'uncategorized') AS category_name,
            COUNT(*) AS item_count
        FROM order_items oi
        JOIN products p ON oi.product_id = p.product_id
        LEFT JOIN category_translation ct ON p.product_category_name = ct.product_category_name
        GROUP BY category_key, category_name
        ORDER BY item_count DESC
        LIMIT 100
        """,
        allowed_root=allowed_root,
        operation="filter_options",
    )

    categories = [{"value": "all", "label": f"All Categories ({len(cat_df)})"}]
    for _, row in cat_df.iterrows():
        categories.append(
            {
                "value": str(row["category_key"]),
                "label": _format_category_label(str(row["category_name"])),
            }
        )

    date_ranges = [
        {"value": "all", "label": "Full Dataset (2016–2018)"},
        {"value": "2017-2018", "label": "Jan 2017 – Aug 2018"},
        {"value": "q4-2017", "label": "Q4 2017 (Oct – Dec 2017)"},
        {"value": "q1-2018", "label": "Q1 2018 (Jan – Mar 2018)"},
        {"value": "q2-2018", "label": "Q2 2018 (Apr – Jun 2018)"},
        {"value": "q3-2018", "label": "Q3 2018 (Jul – Sep 2018)"},
    ]
    regions = [
        {"value": "all", "label": "All Regions (27 States)"},
        {"value": "southeast", "label": "Southeast (SP, RJ, MG, ES)"},
        {"value": "south", "label": "South (PR, SC, RS)"},
        {"value": "northeast", "label": "Northeast (BA, PE, CE, ...)"},
        {"value": "center-west", "label": "Center-West (DF, GO, MT, MS)"},
        {"value": "north", "label": "North (AM, PA, ...)"},
    ]
    return FilterOptions(date_ranges=date_ranges, regions=regions, categories=categories)


def get_overview_data(
    db_path: Path,
    date_range: str = "all",
    region: str = "all",
    category: str = "all",
    cache_ttl_seconds: int = 300,
    allowed_root: Any = _DEFAULT_ALLOWED_ROOT,
) -> OverviewResponse:
    """Compute real Overview Dashboard KPIs, trends, categories, states, and highlights."""
    dr, rg, ct = _normalize_filters(date_range, region, category)
    cache_key = ("overview", str(db_path.resolve()), _db_version_token(db_path), dr, rg, ct)
    cached = _CACHE.get(cache_key, cache_ttl_seconds)
    if cached is not None:
        return cached

    where_order, order_params = build_order_where_clause(dr, rg, ct, alias="v")
    where_item, item_params, needs_os_join = build_item_where_clause(dr, rg, ct)
    os_join_sql = "JOIN order_summary os ON oi.order_id = os.order_id" if needs_os_join else ""

    # Order-level KPIs from vw_order_summary (fan-out free)
    kpi_df = _query_df(
        db_path,
        f"""
        SELECT
            COUNT(*) AS total_orders,
            COUNT(CASE WHEN v.order_status = 'delivered' THEN 1 END) AS delivered_orders,
            COUNT(DISTINCT v.customer_unique_id) AS unique_customers,
            ROUND(COALESCE(SUM(v.item_subtotal), 0.0), 2) AS product_revenue_brl,
            ROUND(COALESCE(SUM(v.freight_total), 0.0), 2) AS freight_revenue_brl,
            ROUND(COALESCE(SUM(v.order_items_total), 0.0), 2) AS order_items_total_brl,
            ROUND(COALESCE(SUM(v.payment_total), 0.0), 2) AS payment_total_brl,
            ROUND(COALESCE(AVG(CASE WHEN v.order_status = 'delivered' AND v.is_on_time IS NOT NULL THEN v.is_on_time * 100.0 END), 0.0), 2) AS on_time_pct
        FROM vw_order_summary v
        WHERE {where_order}
        """,
        params=tuple(order_params),
        allowed_root=allowed_root,
        operation="overview_kpis",
    )

    row = kpi_df.iloc[0]
    total_orders = int(row["total_orders"] or 0)
    delivered_orders = int(row["delivered_orders"] or 0)
    unique_customers = int(row["unique_customers"] or 0)

    # When filtered to a specific product category, compute category-scoped item revenue
    if ct != "all":
        cat_rev_df = _query_df(
            db_path,
            f"""
            SELECT
                ROUND(COALESCE(SUM(oi.price), 0.0), 2) AS product_rev,
                ROUND(COALESCE(SUM(oi.freight_value), 0.0), 2) AS freight_rev
            FROM order_items oi
            {os_join_sql}
            JOIN products p ON oi.product_id = p.product_id
            WHERE {where_item}
            """,
            params=tuple(item_params),
            allowed_root=allowed_root,
            operation="overview_category_revenue",
        )
        product_rev = float(cat_rev_df.iloc[0]["product_rev"] or 0.0)
        freight_rev = float(cat_rev_df.iloc[0]["freight_rev"] or 0.0)
        total_rev = round(product_rev + freight_rev, 2)
    else:
        product_rev = float(row["product_revenue_brl"] or 0.0)
        freight_rev = float(row["freight_revenue_brl"] or 0.0)
        total_rev = float(row["order_items_total_brl"] or 0.0)

    aov = round(total_rev / total_orders, 2) if total_orders > 0 else 0.0
    delivered_rate = round((delivered_orders / total_orders) * 100.0, 1) if total_orders > 0 else 0.0
    on_time_pct = round(float(row["on_time_pct"] or 0.0), 1)

    # Monthly trend (Pandas/NumPy computes period-over-period half-comparison delta)
    if ct == "all":
        trend_sql = f"""
            SELECT
                strftime('%Y-%m', v.order_purchase_timestamp) AS month,
                ROUND(COALESCE(SUM(v.order_items_total), 0.0), 2) AS revenue_brl,
                COUNT(DISTINCT v.order_id) AS orders
            FROM vw_order_summary v
            WHERE {where_order}
            GROUP BY month
            ORDER BY month ASC
        """
        trend_df = _query_df(db_path, trend_sql, params=tuple(order_params), allowed_root=allowed_root,
                             operation="overview_monthly")
    else:
        trend_sql = f"""
            SELECT
                strftime('%Y-%m', os.order_purchase_timestamp) AS month,
                ROUND(COALESCE(SUM(oi.price + oi.freight_value), 0.0), 2) AS revenue_brl,
                COUNT(DISTINCT oi.order_id) AS orders
            FROM order_items oi
            JOIN order_summary os ON oi.order_id = os.order_id
            JOIN products p ON oi.product_id = p.product_id
            WHERE {where_item}
            GROUP BY month
            ORDER BY month ASC
        """
        trend_df = _query_df(db_path, trend_sql, params=tuple(item_params), allowed_root=allowed_root,
                             operation="overview_monthly_category")

    revenue_trends = [
        RevenueTrendPoint(month=str(r["month"]), revenue_brl=float(r["revenue_brl"]), orders=int(r["orders"]))
        for _, r in trend_df.iterrows()
    ]

    rev_delta_pct: Optional[float] = None
    orders_delta_pct: Optional[float] = None
    # Exclude partial low-volume tail months (e.g., Olist Sep/Oct 2018 canceled-only rows)
    if not trend_df.empty:
        min_orders_threshold = max(1, int(trend_df["orders"].max() * 0.05))
        active_trend_df = trend_df[
            (trend_df["revenue_brl"] > 0) & (trend_df["orders"] >= min_orders_threshold)
        ]
    else:
        active_trend_df = trend_df
    if len(active_trend_df) >= 2:
        revs = active_trend_df["revenue_brl"].to_numpy(dtype=float)
        ords = active_trend_df["orders"].to_numpy(dtype=float)
        prev_rev, curr_rev = float(revs[-2]), float(revs[-1])
        prev_ord, curr_ord = float(ords[-2]), float(ords[-1])
        if prev_rev > 0:
            rev_delta_pct = round(((curr_rev - prev_rev) / prev_rev) * 100.0, 1)
        if prev_ord > 0:
            orders_delta_pct = round(((curr_ord - prev_ord) / prev_ord) * 100.0, 1)

    # Top Product Categories
    cat_df = _category_metrics(db_path, where_item, item_params, allowed_root,
                               overview=True, join_orders=needs_os_join)
    top_categories = [
        CategoryMetric(
            category_key=str(r["category_key"]),
            category_label=_format_category_label(str(r["category_name"])),
            revenue_brl=float(r["revenue_brl"]),
            orders=int(r["orders"]),
            share_pct=round((float(r["revenue_brl"]) / total_rev) * 100.0, 1) if total_rev > 0 else 0.0,
        )
        for _, r in cat_df.iterrows()
    ]

    # State & Macro-region Sales
    state_df = _query_df(
        db_path,
        f"""
        SELECT
            v.customer_state AS state,
            COUNT(DISTINCT v.order_id) AS orders,
            COUNT(DISTINCT v.customer_unique_id) AS unique_customers,
            ROUND(COALESCE(SUM(v.order_items_total), 0.0), 2) AS revenue_brl
        FROM vw_order_summary v
        WHERE {where_order}
        GROUP BY v.customer_state
        ORDER BY revenue_brl DESC
        """,
        params=tuple(order_params),
        allowed_root=allowed_root,
        operation="overview_states",
    )

    state_total_rev = float(state_df["revenue_brl"].sum()) if not state_df.empty else 0.0
    state_sales: List[StateSalesMetric] = []
    region_agg: Dict[str, Dict[str, float]] = {}

    for _, r in state_df.iterrows():
        st = str(r["state"])
        macro = STATE_TO_MACRO_REGION.get(st, "Other")
        rev_val = float(r["revenue_brl"])
        ord_val = int(r["orders"])
        cust_val = int(r["unique_customers"])
        state_sales.append(
            StateSalesMetric(
                state=st,
                macro_region=macro,
                orders=ord_val,
                unique_customers=cust_val,
                revenue_brl=rev_val,
                revenue_share_pct=round((rev_val / state_total_rev) * 100.0, 1) if state_total_rev > 0 else 0.0,
            )
        )
        bucket = region_agg.setdefault(macro, {"revenue": 0.0, "orders": 0})
        bucket["revenue"] += rev_val
        bucket["orders"] += ord_val

    region_shares = sorted(
        [
            RegionShareMetric(
                macro_region=macro,
                revenue_brl=round(vals["revenue"], 2),
                revenue_share_pct=round((vals["revenue"] / state_total_rev) * 100.0, 1) if state_total_rev > 0 else 0.0,
                orders=int(vals["orders"]),
            )
            for macro, vals in region_agg.items()
        ],
        key=lambda x: x.revenue_brl,
        reverse=True,
    )

    # Order Status Distribution
    status_df = _query_df(
        db_path,
        f"""
        SELECT
            v.order_status AS order_status,
            COUNT(DISTINCT v.order_id) AS orders
        FROM vw_order_summary v
        WHERE {where_order}
        GROUP BY v.order_status
        ORDER BY orders DESC
        """,
        params=tuple(order_params),
        allowed_root=allowed_root,
        operation="overview_status",
    )
    order_statuses = [
        OrderStatusMetric(
            order_status=str(r["order_status"]),
            orders=int(r["orders"]),
            share_pct=round((int(r["orders"]) / total_orders) * 100.0, 1) if total_orders > 0 else 0.0,
        )
        for _, r in status_df.iterrows()
    ]

    # Deterministic SQL-grounded data highlights (no LLM hallucination)
    highlights: List[DataHighlightItem] = []
    if top_categories:
        lead_cat = top_categories[0]
        highlights.append(
            DataHighlightItem(
                title="Leading Category",
                detail=f"{lead_cat.category_label} leads filtered sales with R$ {lead_cat.revenue_brl:,.2f} ({lead_cat.share_pct}% share) across {lead_cat.orders:,} orders.",
            )
        )
    if state_sales:
        lead_st = state_sales[0]
        highlights.append(
            DataHighlightItem(
                title="Top State Concentration",
                detail=f"{lead_st.state} ({lead_st.macro_region}) accounts for {lead_st.revenue_share_pct}% of revenue (R$ {lead_st.revenue_brl:,.2f}) across {lead_st.unique_customers:,} unique customers.",
            )
        )
    if revenue_trends:
        peak_pt = max(revenue_trends, key=lambda p: p.revenue_brl)
        highlights.append(
            DataHighlightItem(
                title="Peak Revenue Month",
                detail=f"{peak_pt.month} recorded peak monthly volume at R$ {peak_pt.revenue_brl:,.2f} across {peak_pt.orders:,} orders.",
            )
        )

    result = OverviewResponse(
        filters_applied={"date_range": dr, "region": rg, "category": ct},
        filter_options=get_filter_options(db_path, allowed_root=allowed_root),
        kpis=OverviewKpis(
            total_revenue_brl=round(total_rev, 2),
            product_revenue_brl=round(product_rev, 2),
            freight_revenue_brl=round(freight_rev, 2),
            total_orders=total_orders,
            delivered_orders=delivered_orders,
            delivered_rate_pct=delivered_rate,
            on_time_delivery_pct=on_time_pct,
            unique_customers=unique_customers,
            average_order_value_brl=aov,
            revenue_delta_pct=rev_delta_pct,
            orders_delta_pct=orders_delta_pct,
        ),
        revenue_trends=revenue_trends,
        top_categories=top_categories,
        state_sales=state_sales,
        region_shares=region_shares,
        order_statuses=order_statuses,
        data_highlights=highlights,
    )
    _CACHE.set(cache_key, result, cache_ttl_seconds)
    return result


def get_business_analytics_data(
    db_path: Path,
    date_range: str = "all",
    region: str = "all",
    cache_ttl_seconds: int = 300,
    allowed_root: Any = _DEFAULT_ALLOWED_ROOT,
) -> BusinessAnalyticsResponse:
    """Compute all 6 Business Analytics dimensions from read-only Olist SQLite."""
    dr, rg, _ = _normalize_filters(date_range, region, "all")
    cache_key = ("analytics", str(db_path.resolve()), _db_version_token(db_path), dr, rg)
    cached = _CACHE.get(cache_key, cache_ttl_seconds)
    if cached is not None:
        return cached

    where_order, order_params = build_order_where_clause(dr, rg, "all", alias="v")
    where_item, item_params, needs_os_join = build_item_where_clause(dr, rg, "all")
    os_join_sql = "JOIN order_summary os ON oi.order_id = os.order_id" if needs_os_join else ""

    # 1. Sales & Revenue
    sales_totals_df = _query_df(
        db_path,
        f"""
        SELECT
            ROUND(COALESCE(SUM(v.item_subtotal), 0.0), 2) AS net_product_sales_brl,
            ROUND(COALESCE(SUM(v.freight_total), 0.0), 2) AS freight_revenue_brl,
            ROUND(COALESCE(SUM(v.payment_total), 0.0), 2) AS total_payment_brl,
            ROUND(COALESCE(AVG(CASE WHEN v.item_count > 0 THEN v.item_count * 1.0 END), 0.0), 2) AS avg_items_per_order
        FROM vw_order_summary v
        WHERE {where_order}
        """,
        params=tuple(order_params),
        allowed_root=allowed_root,
    )
    s_row = sales_totals_df.iloc[0]

    quarter_df = _query_df(
        db_path,
        f"""
        SELECT
            strftime('%Y', v.order_purchase_timestamp) || '-Q' ||
            CAST(((CAST(strftime('%m', v.order_purchase_timestamp) AS INTEGER) - 1) / 3) + 1 AS TEXT) AS quarter,
            ROUND(COALESCE(SUM(v.item_subtotal), 0.0), 2) AS product_revenue_brl,
            ROUND(COALESCE(SUM(v.freight_total), 0.0), 2) AS freight_revenue_brl,
            COUNT(DISTINCT v.order_id) AS orders
        FROM vw_order_summary v
        WHERE {where_order}
        GROUP BY quarter
        ORDER BY quarter ASC
        """,
        params=tuple(order_params),
        allowed_root=allowed_root,
    )
    quarterly_series = [
        SalesQuarterPoint(
            quarter=str(r["quarter"]),
            product_revenue_brl=float(r["product_revenue_brl"]),
            freight_revenue_brl=float(r["freight_revenue_brl"]),
            orders=int(r["orders"]),
        )
        for _, r in quarter_df.iterrows()
    ]

    yoy_growth_pct: Optional[float] = None
    active_q_df = quarter_df[quarter_df["product_revenue_brl"] > 0].reset_index(drop=True)
    if len(active_q_df) >= 5:
        latest = float(active_q_df.iloc[-1]["product_revenue_brl"])
        year_ago = float(active_q_df.iloc[-5]["product_revenue_brl"])
        if year_ago > 0:
            yoy_growth_pct = round(((latest - year_ago) / year_ago) * 100.0, 1)

    sales_revenue = SalesRevenueDimension(
        net_product_sales_brl=float(s_row["net_product_sales_brl"] or 0.0),
        freight_revenue_brl=float(s_row["freight_revenue_brl"] or 0.0),
        total_payment_brl=float(s_row["total_payment_brl"] or 0.0),
        avg_items_per_order=float(s_row["avg_items_per_order"] or 0.0),
        yoy_growth_pct=yoy_growth_pct,
        quarterly_series=quarterly_series,
    )

    # 2. Products & Categories (uses order_summary.avg_review_score; avoids review fan-out)
    prod_df = _category_metrics(db_path, where_item, item_params, allowed_root,
                                overview=False, join_orders=True)
    total_cat_df = _query_df(
        db_path,
        f"""
        SELECT COUNT(DISTINCT COALESCE(p.product_category_name, 'uncategorized')) AS cnt
        FROM order_items oi
        {os_join_sql}
        JOIN products p ON oi.product_id = p.product_id
        WHERE {where_item}
        """,
        params=tuple(item_params),
        allowed_root=allowed_root,
    )
    products_categories = ProductsCategoriesDimension(
        total_categories=int(total_cat_df.iloc[0]["cnt"] or 0),
        categories=[
            CategoryPerfRow(
                category=_format_category_label(str(r["category"])),
                orders=int(r["orders"]),
                revenue_brl=float(r["revenue_brl"]),
                avg_price_brl=float(r["avg_price_brl"]),
                avg_review_score=float(r["avg_review_score"]) if pd.notna(r["avg_review_score"]) else None,
            )
            for _, r in prod_df.iterrows()
        ],
    )

    # 3. Customer Behavior
    cust_freq_df = _query_df(
        db_path,
        f"""
        WITH cust_orders AS (
            SELECT v.customer_unique_id, COUNT(DISTINCT v.order_id) AS order_cnt
            FROM vw_order_summary v
            WHERE {where_order}
            GROUP BY v.customer_unique_id
        )
        SELECT
            COUNT(*) AS unique_customers,
            COUNT(CASE WHEN order_cnt = 1 THEN 1 END) AS single_order_customers,
            COUNT(CASE WHEN order_cnt >= 2 THEN 1 END) AS repeat_customers
        FROM cust_orders
        """,
        params=tuple(order_params),
        allowed_root=allowed_root,
    )
    cf = cust_freq_df.iloc[0]
    uniq_cust = int(cf["unique_customers"] or 0)
    single_cust = int(cf["single_order_customers"] or 0)
    repeat_cust = int(cf["repeat_customers"] or 0)
    repeat_rate = round((repeat_cust / uniq_cust) * 100.0, 2) if uniq_cust > 0 else 0.0
    single_share = round((single_cust / uniq_cust) * 100.0, 2) if uniq_cust > 0 else 0.0

    rev_dist_df = _query_df(
        db_path,
        f"""
        SELECT r.review_score AS review_score, COUNT(*) AS cnt
        FROM order_reviews r
        JOIN vw_order_summary v ON r.order_id = v.order_id
        WHERE {where_order}
        GROUP BY r.review_score
        ORDER BY r.review_score DESC
        """,
        params=tuple(order_params),
        allowed_root=allowed_root,
    )
    total_revs = int(rev_dist_df["cnt"].sum()) if not rev_dist_df.empty else 0
    if total_revs > 0:
        scores = rev_dist_df["review_score"].to_numpy(dtype=float)
        weights = rev_dist_df["cnt"].to_numpy(dtype=float)
        mean_score = round(float(np.average(scores, weights=weights)), 2)
    else:
        mean_score = 0.0

    score_counts = {int(r["review_score"]): int(r["cnt"]) for _, r in rev_dist_df.iterrows()}
    review_distribution = [
        ReviewDistBucket(
            review_score=s,
            count=score_counts.get(s, 0),
            share_pct=round((score_counts.get(s, 0) / total_revs) * 100.0, 1) if total_revs > 0 else 0.0,
        )
        for s in (5, 4, 3, 2, 1)
    ]
    five_star_share = review_distribution[0].share_pct if review_distribution else 0.0

    customer_behavior = CustomerBehaviorDimension(
        unique_customers=uniq_cust,
        single_order_customers=single_cust,
        repeat_customers=repeat_cust,
        repeat_rate_pct=repeat_rate,
        single_order_share_pct=single_share,
        mean_review_score=mean_score,
        five_star_share_pct=five_star_share,
        review_distribution=review_distribution,
    )

    # 4. Regional Performance
    reg_df = _query_df(
        db_path,
        f"""
        SELECT
            v.customer_state AS state,
            COUNT(DISTINCT v.customer_unique_id) AS unique_customers,
            COUNT(DISTINCT v.order_id) AS orders,
            ROUND(COALESCE(SUM(v.order_items_total), 0.0), 2) AS revenue_brl
        FROM vw_order_summary v
        WHERE {where_order}
        GROUP BY v.customer_state
        ORDER BY revenue_brl DESC
        """,
        params=tuple(order_params),
        allowed_root=allowed_root,
    )
    tot_reg_rev = float(reg_df["revenue_brl"].sum()) if not reg_df.empty else 0.0
    regional_performance = RegionalPerformanceDimension(
        total_states=len(reg_df),
        states=[
            RegionalPerfRow(
                state=str(r["state"]),
                macro_region=STATE_TO_MACRO_REGION.get(str(r["state"]), "Other"),
                unique_customers=int(r["unique_customers"]),
                orders=int(r["orders"]),
                revenue_brl=float(r["revenue_brl"]),
                revenue_share_pct=round((float(r["revenue_brl"]) / tot_reg_rev) * 100.0, 1) if tot_reg_rev > 0 else 0.0,
            )
            for _, r in reg_df.iterrows()
        ],
    )

    # 5. Payment Methods
    pay_df = _query_df(
        db_path,
        f"""
        SELECT
            p.payment_type AS payment_type,
            COUNT(*) AS transactions,
            ROUND(COALESCE(SUM(p.payment_value), 0.0), 2) AS total_value_brl,
            ROUND(COALESCE(AVG(p.payment_installments), 0.0), 2) AS avg_installments
        FROM order_payments p
        JOIN vw_order_summary v ON p.order_id = v.order_id
        WHERE {where_order}
        GROUP BY p.payment_type
        ORDER BY total_value_brl DESC
        """,
        params=tuple(order_params),
        allowed_root=allowed_root,
    )
    tot_pay_val = float(pay_df["total_value_brl"].sum()) if not pay_df.empty else 0.0
    tot_pay_tx = int(pay_df["transactions"].sum()) if not pay_df.empty else 0
    avg_inst_overall = (
        round(
            float(
                np.average(
                    pay_df["avg_installments"].to_numpy(dtype=float),
                    weights=pay_df["transactions"].to_numpy(dtype=float),
                )
            ),
            2,
        )
        if tot_pay_tx > 0
        else 0.0
    )
    payment_methods = PaymentMethodsDimension(
        avg_installments_overall=avg_inst_overall,
        methods=[
            PaymentMethodMetric(
                payment_type=str(r["payment_type"]),
                transactions=int(r["transactions"]),
                total_value_brl=float(r["total_value_brl"]),
                share_pct=round((float(r["total_value_brl"]) / tot_pay_val) * 100.0, 1) if tot_pay_val > 0 else 0.0,
                avg_installments=float(r["avg_installments"]),
            )
            for _, r in pay_df.iterrows()
        ],
    )

    # 6. Delivery Performance by Macro-Region (aggregate by state in SQL first)
    deliv_state_df = _query_df(
        db_path,
        f"""
        SELECT
            v.customer_state AS state,
            COUNT(*) AS delivered_orders,
            SUM(v.delivery_days) AS sum_delivery_days,
            SUM(CASE WHEN v.is_on_time = 0 THEN 1 ELSE 0 END) AS late_orders
        FROM vw_order_summary v
        WHERE {where_order}
          AND v.order_status = 'delivered'
          AND v.delivery_days IS NOT NULL
          AND v.is_on_time IS NOT NULL
        GROUP BY v.customer_state
        """,
        params=tuple(order_params),
        allowed_root=allowed_root,
    )
    deliv_buckets: Dict[str, Dict[str, float]] = {}
    tot_deliv_orders = 0
    tot_deliv_days = 0.0
    tot_late = 0
    for _, r in deliv_state_df.iterrows():
        macro = STATE_TO_MACRO_REGION.get(str(r["state"]), "Other")
        cnt = int(r["delivered_orders"])
        sum_d = float(r["sum_delivery_days"] or 0.0)
        late = int(r["late_orders"] or 0)
        tot_deliv_orders += cnt
        tot_deliv_days += sum_d
        tot_late += late
        b = deliv_buckets.setdefault(macro, {"cnt": 0, "sum_days": 0.0, "late": 0})
        b["cnt"] += cnt
        b["sum_days"] += sum_d
        b["late"] += late

    delivery_regions = sorted(
        [
            DeliveryRegionRow(
                macro_region=macro,
                delivered_orders=int(b["cnt"]),
                avg_delivery_days=round(b["sum_days"] / b["cnt"], 1) if b["cnt"] > 0 else 0.0,
                late_sla_pct=round((b["late"] / b["cnt"]) * 100.0, 1) if b["cnt"] > 0 else 0.0,
            )
            for macro, b in deliv_buckets.items()
        ],
        key=lambda row: row.avg_delivery_days,
        reverse=True,
    )
    delivery_performance = DeliveryPerformanceDimension(
        overall_avg_delivery_days=round(tot_deliv_days / tot_deliv_orders, 1) if tot_deliv_orders > 0 else 0.0,
        overall_late_sla_pct=round((tot_late / tot_deliv_orders) * 100.0, 1) if tot_deliv_orders > 0 else 0.0,
        regions=delivery_regions,
    )

    result = BusinessAnalyticsResponse(
        filters_applied={"date_range": dr, "region": rg},
        sales_revenue=sales_revenue,
        products_categories=products_categories,
        customer_behavior=customer_behavior,
        regional_performance=regional_performance,
        payment_methods=payment_methods,
        delivery_performance=delivery_performance,
    )
    _CACHE.set(cache_key, result, cache_ttl_seconds)
    return result


def export_overview_csv(overview: OverviewResponse) -> str:
    """Serialize Overview KPIs and top state/category summary as CSV text."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["section", "name", "value", "secondary_metric"])
    writer.writerow(["kpi", "total_revenue_brl", overview.kpis.total_revenue_brl, ""])
    writer.writerow(["kpi", "product_revenue_brl", overview.kpis.product_revenue_brl, ""])
    writer.writerow(["kpi", "freight_revenue_brl", overview.kpis.freight_revenue_brl, ""])
    writer.writerow(["kpi", "total_orders", overview.kpis.total_orders, f"{overview.kpis.delivered_rate_pct}% delivered"])
    writer.writerow(["kpi", "unique_customers", overview.kpis.unique_customers, ""])
    writer.writerow(["kpi", "average_order_value_brl", overview.kpis.average_order_value_brl, ""])
    for cat in overview.top_categories:
        writer.writerow(["top_category", cat.category_label, cat.revenue_brl, f"{cat.orders} orders"])
    for st in overview.state_sales:
        writer.writerow(["state_sales", st.state, st.revenue_brl, f"{st.orders} orders"])
    return buf.getvalue()


def export_analytics_csv(analytics: BusinessAnalyticsResponse, dimension: str = "all") -> str:
    """Serialize requested Business Analytics dimension(s) to CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["dimension", "label", "metric_1", "metric_2", "metric_3"])

    if dimension in ("all", "sales_revenue"):
        for q in analytics.sales_revenue.quarterly_series:
            writer.writerow(["sales_revenue", q.quarter, q.product_revenue_brl, q.freight_revenue_brl, q.orders])
    if dimension in ("all", "products_categories"):
        for c in analytics.products_categories.categories:
            writer.writerow(["products_categories", c.category, c.revenue_brl, c.avg_price_brl, c.avg_review_score])
    if dimension in ("all", "customer_behavior"):
        for b in analytics.customer_behavior.review_distribution:
            writer.writerow(["customer_behavior", f"{b.review_score}_star", b.count, b.share_pct, ""])
    if dimension in ("all", "regional_performance"):
        for s in analytics.regional_performance.states:
            writer.writerow(["regional_performance", s.state, s.unique_customers, s.revenue_brl, s.revenue_share_pct])
    if dimension in ("all", "payment_methods"):
        for m in analytics.payment_methods.methods:
            writer.writerow(["payment_methods", m.payment_type, m.total_value_brl, m.share_pct, m.avg_installments])
    if dimension in ("all", "delivery_performance"):
        for d in analytics.delivery_performance.regions:
            writer.writerow(["delivery_performance", d.macro_region, d.delivered_orders, d.avg_delivery_days, d.late_sla_pct])
    return buf.getvalue()
