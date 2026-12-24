from statistics import mean, stdev

from pydantic import BaseModel

from . import IntelligenceResponse
from .history import closed_history


class Month(BaseModel):
    month: str
    revenue_brl: float
    orders: int
    cancellations: int
    measured_deliveries: int
    late_deliveries: int
    cancellation_pct: float
    late_pct: float | None
    change_pct: float | None
    z_score: float | None
    anomaly: bool
    anomaly_reason: str | None = None


class Contribution(BaseModel):
    name: str
    revenue_brl: float
    delta_brl: float
    share_pct: float | None


class Alert(BaseModel):
    metric: str
    previous_pct: float
    current_pct: float
    increase_points: float
    suggested_check: str


class Center(IntelligenceResponse):
    trend: list[Month]
    contributions: dict[str, list[Contribution]]
    largest_changes: dict[str, list[Contribution]] = {}
    alerts: list[Alert]
    notes: list[str]


def breakdown(data, key, current, previous, limit):
    values = data.groupby(["month", data[key].fillna("Unknown")]).revenue.sum().unstack(0, fill_value=0)
    total = values[current].sum()
    delta = (values[current] - values[previous]).round(2)

    def rows(names):
        return [
            Contribution(name=name, revenue_brl=round(values.at[name, current], 2),
                         delta_brl=delta.at[name],
                         share_pct=round(100 * values.at[name, current] / total, 2) if total else None)
            for name in names
        ]

    movers = delta[delta != 0].abs().nlargest(limit)
    return rows(values[current].nlargest(limit).index), rows(movers.index)


def center(lines, limit: int, *, through=None) -> Center:
    data = closed_history(lines)
    if through is not None:
        data = data[data.month <= through]
    orders = data.drop_duplicates("order_id")
    totals = data.groupby("month").revenue.sum().round(2)
    result = Center(trend=[], contributions={}, alerts=[], notes=[
        "Gross bookings include freight and canceled orders. Last two purchase months excluded.",
        "Absolute z-score >= 3 against six prior consecutive months flags unusual bookings.",
        "A change after six identical months is flagged separately without a z-score.",
        "Largest changes rank absolute booking differences. Dimensions overlap and must not be added.",
        "Alerts flag increases of at least one percentage point with 30+ observations per month.",
        "Snapshot outcomes describe purchase cohorts. Contributions are descriptive, not causal.",
    ])
    for month, group in orders.groupby("month", sort=True):
        revenue = float(totals[month])
        previous = totals.get(month - 1)
        prior = [float(totals[month - i]) for i in range(1, 7) if month - i in totals]
        sigma = stdev(prior) if len(prior) == 6 else 0
        z = (revenue - mean(prior)) / sigma if sigma else None
        reason = None
        if z is not None and abs(z) >= 3:
            reason = "z_score"
        elif len(prior) == 6 and not sigma and revenue != prior[0]:
            reason = "flat_history_change"
        measured = group.late.count()
        result.trend.append(Month(
            month=str(month), revenue_brl=round(revenue, 2), orders=len(group),
            cancellations=group.canceled.sum(), measured_deliveries=measured,
            late_deliveries=group.late.sum(), cancellation_pct=100 * group.canceled.mean(),
            late_pct=100 * group.late.mean() if measured else None,
            change_pct=round(100 * (revenue / previous - 1), 2) if previous else None,
            z_score=z, anomaly=reason is not None, anomaly_reason=reason,
        ))

    if len(totals) < 2 or totals.index[-2] != totals.index[-1] - 1:
        result.notes.append("Two consecutive observed months required for comparison.")
        return result
    previous, current = totals.index[-2:]
    pair = data[data.month >= previous]
    for key in ("category", "region", "seller"):
        result.contributions[key], result.largest_changes[key] = breakdown(
            pair, key, current, previous, limit)
    before, after = result.trend[-2:]
    for metric, count in (("late_pct", "measured_deliveries"), ("cancellation_pct", "orders")):
        if min(getattr(before, count), getattr(after, count)) < 30:
            continue
        old, new = getattr(before, metric), getattr(after, metric)
        if round(new - old, 8) >= 1:
            check = ("Compare promised and actual delivery dates across destinations."
                     if metric == "late_pct" else
                     "Review canceled order records and compare affected categories.")
            result.alerts.append(Alert(metric=metric, previous_pct=old, current_pct=new,
                                       increase_points=new - old, suggested_check=check))
    return result
