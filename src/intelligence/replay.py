"""One-step historical replay using only purchase-time totals for training."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

import pandas as pd
from pydantic import BaseModel

from src.config import get_settings
from src.db.connection import execute_readonly_query
from . import IntelligenceResponse


class Totals(BaseModel):
    month: str
    bookings_brl: Decimal
    orders: int


class ReplayResult(IntelligenceResponse):
    cutoff: date
    target_month: str
    training: list[Totals]
    predicted_brl: Decimal | None = None
    predicted_orders: Decimal | None = None
    actual: Totals | None = None
    absolute_error_brl: Decimal | None = None
    absolute_error_orders: Decimal | None = None
    status: str
    notes: list[str] = [
        "Three complete calendar months ending on or before the cutoff. Partial months are excluded.",
        "Gross bookings include freight and cancellations. Prices are assumed available at purchase.",
        "Actuals exclude the two sparse trailing Olist months. Missing months are never filled with zero.",
    ]


MONTHLY = """
    SELECT substr(order_purchase_timestamp, 1, 7) AS period,
           SUM(ROUND(order_items_total * 100)), COUNT(order_id)
    FROM vw_order_summary
    WHERE order_purchase_timestamp >= ? AND order_purchase_timestamp < ?
    GROUP BY period ORDER BY period
"""


def monthly(start, end, settings):
    rows = execute_readonly_query(settings.db_path, MONTHLY,
                                  params=(f"{start}-01", f"{end}-01"),
                                  timeout_seconds=settings.query_timeout_seconds).rows
    return [Totals(month=m, bookings_brl=Decimal(int(cents)) / 100, orders=count)
            for m, cents, count in rows]


def replay(cutoff: date) -> ReplayResult:
    settings = get_settings()
    current = pd.Period(cutoff, freq="M")
    target = current + int(cutoff.day == current.days_in_month)
    training = monthly(target - 3, target, settings)
    result = ReplayResult(cutoff=cutoff, target_month=str(target), training=training,
                          status="insufficient_history")
    if [t.month for t in training] != [str(target - i) for i in (3, 2, 1)]:
        return result

    def average(values):
        return (Decimal(sum(values)) / 3).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    result.predicted_brl = average(t.bookings_brl for t in training)
    result.predicted_orders = average(t.orders for t in training)
    # Only after freezing predictions may the scoring stage access future evidence.
    result.status = "actual_unavailable"
    latest = execute_readonly_query(
        settings.db_path, "SELECT MAX(order_purchase_timestamp) FROM vw_order_summary",
        timeout_seconds=settings.query_timeout_seconds).rows[0][0]
    if not latest or target >= pd.Period(latest[:7], freq="M") - 1:
        return result
    actual = monthly(target, target + 1, settings)
    if actual:
        result.actual = actual[0]
        result.absolute_error_brl = abs(result.actual.bookings_brl - result.predicted_brl)
        result.absolute_error_orders = abs(result.actual.orders - result.predicted_orders)
        result.status = "scored"
    return result
