from pydantic import BaseModel

from . import IntelligenceResponse
from .history import closed_history


class Segment(BaseModel):
    segment: str
    customers: int
    mean_recency_days: float
    mean_frequency: float
    monetary_brl: float


class Customers(IntelligenceResponse):
    reference_date: str | None = None
    segments: list[Segment] = []
    rules: str = ("Delivered orders by unique customer. Inactive over 180 days, "
                  "otherwise loyal for 2+ orders and at least median spend, "
                  "then high value for at least median spend, otherwise regular.")
    median_spend_brl: float | None = None


def customers(orders) -> Customers:
    if orders.empty:
        return Customers()
    reference = orders.purchased.max().normalize()
    delivered = orders[orders.status == "delivered"]
    rfm = delivered.groupby("customer").agg(
        last_purchase=("purchased", "max"), frequency=("order_id", "size"),
        monetary=("revenue", "sum"))
    result = Customers(reference_date=str(reference.date()))
    if rfm.empty:
        return result
    rfm["recency"] = (reference - rfm.last_purchase.dt.normalize()).dt.days
    result.median_spend_brl = rfm.monetary.median()
    high = rfm.monetary >= result.median_spend_brl
    rfm["segment"] = "regular"
    rfm.loc[high, "segment"] = "high_value"
    rfm.loc[high & (rfm.frequency >= 2), "segment"] = "loyal"
    rfm.loc[rfm.recency > 180, "segment"] = "inactive"
    for name, group in rfm.groupby("segment"):
        result.segments.append(Segment(
            segment=name, customers=len(group), mean_recency_days=group.recency.mean(),
            mean_frequency=group.frequency.mean(), monetary_brl=round(group.monetary.sum(), 2)))
    return result


class Seller(BaseModel):
    seller: str
    orders: int
    revenue_brl: float
    cancellation_pct: float
    measured_deliveries: int
    late_pct: float | None
    elevated_risk: bool | None


class Sellers(IntelligenceResponse):
    sellers: list[Seller]
    rules: str = ("Top gross bookings through the buffered purchase month. "
                  "Flag at least 10% late or 2% canceled with 30+ respective observations. "
                  "Shared orders count once per participating seller. Outcomes do not establish fault.")


def sellers(lines, limit: int) -> Sellers:
    lines = closed_history(lines)
    totals = lines.groupby("seller").revenue.sum().nlargest(limit)
    unique = lines.drop_duplicates(["seller", "order_id"])
    stats = unique.groupby("seller").agg(
        orders=("order_id", "size"), canceled=("canceled", "mean"),
        measured=("late", "count"), late=("late", "mean"))
    rows = []
    for name, value in totals.items():
        row = stats.loc[name]
        flags = []
        if row.orders >= 30:
            flags.append(row.canceled >= 0.02)
        if row.measured >= 30:
            flags.append(row.late >= 0.10)
        rows.append(Seller(
            seller=name, orders=row.orders, revenue_brl=round(value, 2),
            cancellation_pct=100 * row.canceled, measured_deliveries=row.measured,
            late_pct=100 * row.late if row.measured else None,
            elevated_risk=any(flags) if flags else None))
    return Sellers(sellers=rows)
