"""Parameterized, read-only SQLite queries for Overview & Business Analytics."""

from __future__ import annotations

from typing import Dict, List, Tuple

BRAZIL_REGION_STATES: Dict[str, Tuple[str, ...]] = {
    "southeast": ("SP", "RJ", "MG", "ES"),
    "south": ("PR", "SC", "RS"),
    "northeast": ("BA", "PE", "CE", "MA", "PB", "RN", "AL", "SE", "PI"),
    "center-west": ("DF", "GO", "MT", "MS"),
    "north": ("AM", "PA", "TO", "RO", "AC", "AP", "RR"),
}

STATE_TO_MACRO_REGION: Dict[str, str] = {
    state: region.replace("-", " ").title()
    for region, states in BRAZIL_REGION_STATES.items()
    for state in states
}

DATE_RANGE_BOUNDS: Dict[str, Tuple[str, str]] = {
    "all": ("2016-01-01 00:00:00", "2099-12-31 23:59:59"),
    "2017-2018": ("2017-01-01 00:00:00", "2018-08-31 23:59:59"),
    "q4-2017": ("2017-10-01 00:00:00", "2017-12-31 23:59:59"),
    "q1-2018": ("2018-01-01 00:00:00", "2018-03-31 23:59:59"),
    "q2-2018": ("2018-04-01 00:00:00", "2018-06-30 23:59:59"),
    "q3-2018": ("2018-07-01 00:00:00", "2018-09-30 23:59:59"),
}


def build_order_where_clause(
    date_range: str = "all",
    region: str = "all",
    category: str = "all",
    alias: str = "v",
) -> Tuple[str, List[object]]:
    """Build parameterized WHERE predicates for vw_order_summary-style queries."""
    clauses: List[str] = ["1=1"]
    params: List[object] = []

    if date_range in DATE_RANGE_BOUNDS and date_range != "all":
        start_ts, end_ts = DATE_RANGE_BOUNDS[date_range]
        clauses.append(f"{alias}.order_purchase_timestamp >= ? AND {alias}.order_purchase_timestamp <= ?")
        params.extend([start_ts, end_ts])

    if region != "all" and region in BRAZIL_REGION_STATES:
        states = BRAZIL_REGION_STATES[region]
        placeholders = ", ".join("?" for _ in states)
        clauses.append(f"{alias}.customer_state IN ({placeholders})")
        params.extend(states)

    if category != "all":
        clauses.append(
            f"EXISTS (SELECT 1 FROM order_items oi JOIN products p ON oi.product_id = p.product_id "
            f"WHERE oi.order_id = {alias}.order_id AND COALESCE(p.product_category_name, 'uncategorized') = ?)"
        )
        params.append(category)

    return " AND ".join(clauses), params


def build_item_where_clause(
    date_range: str = "all",
    region: str = "all",
    category: str = "all",
) -> Tuple[str, List[object], bool]:
    """Build parameterized WHERE predicates for order_items + order_summary + products.

    Returns:
        (where_sql, params, needs_order_summary_join)
    """
    clauses: List[str] = ["1=1"]
    params: List[object] = []
    needs_order_join = False

    if date_range in DATE_RANGE_BOUNDS and date_range != "all":
        start_ts, end_ts = DATE_RANGE_BOUNDS[date_range]
        clauses.append("os.order_purchase_timestamp >= ? AND os.order_purchase_timestamp <= ?")
        params.extend([start_ts, end_ts])
        needs_order_join = True

    if region != "all" and region in BRAZIL_REGION_STATES:
        states = BRAZIL_REGION_STATES[region]
        placeholders = ", ".join("?" for _ in states)
        clauses.append(f"os.customer_state IN ({placeholders})")
        params.extend(states)
        needs_order_join = True

    if category != "all":
        clauses.append("COALESCE(p.product_category_name, 'uncategorized') = ?")
        params.append(category)

    return " AND ".join(clauses), params, needs_order_join
