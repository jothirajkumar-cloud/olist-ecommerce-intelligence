"""Observed purchase months and previous-calendar-month replay."""

import itertools
from calendar import monthrange
from datetime import date, timedelta
from statistics import mean, pstdev

from .analytics import change, rows, value
from .scenarios import exact, number


def following(month):
    first = date.fromisoformat(month + "-01")
    return (first.replace(day=28) + timedelta(days=4)).isoformat()[:7]


def monthly(db):
    data = rows(
        db,
        """SELECT month,sum(cents)/100.0 revenue_brl,count(*) orders,sum(canceled) cancellations,
        count(late) measured_deliveries,coalesce(sum(late),0) late_deliveries,100*avg(canceled) cancellation_pct,
        100*avg(late) late_pct FROM facts GROUP BY month ORDER BY month""",
    )
    past = []
    for i, r in enumerate(data):
        prev = (
            data[i - 1] if i and r["month"] == following(data[i - 1]["month"]) else None
        )
        std = pstdev(past) if len(past) >= 3 else 0
        z = (r["revenue_brl"] - mean(past)) / std if std else None
        anomaly = z is not None and abs(z) >= 2
        r.update(
            change_pct=change(r["revenue_brl"], prev["revenue_brl"]) if prev else None,
            z_score=z,
            anomaly=anomaly,
            anomaly_reason="Bookings at least two standard deviations from the earlier mean."
            if anomaly
            else None,
        )
        past.append(r["revenue_brl"])
    return data


def finished(db):
    # Drop the final month if the extract ends before the last calendar day.
    end = date.fromisoformat(value(db, "SELECT date(max(purchased)) FROM facts"))
    return [
        m
        for m in monthly(db)
        if m["month"] < end.isoformat()[:7]
        or end.day == monthrange(end.year, end.month)[1]
    ]


def forecast(db):
    history = finished(db)
    replay = [
        {
            "month": b["month"],
            "predicted_brl": a["revenue_brl"],
            "actual_brl": b["revenue_brl"],
            "predicted_orders": a["orders"],
            "actual_orders": b["orders"],
        }
        for a, b in itertools.pairwise(history)
        if following(a["month"]) == b["month"]
    ]

    def estimate(field, unit):
        if not replay:
            return None
        errors = [abs(x["actual_" + unit] - x["predicted_" + unit]) for x in replay]
        pred = history[-1][field]
        mae = mean(errors)
        return {
            "prediction": pred,
            "mae": mae,
            "previous_month_mae": mae,
            "lower": max(0, pred - mae),
            "upper": pred + mae,
        }

    return {
        "currency": "BRL",
        "target_month": following(history[-1]["month"]) if history else None,
        "sales_brl": estimate("revenue_brl", "brl"),
        "demand_orders": estimate("orders", "orders"),
        "replay": replay,
        "validation_months": [x["month"] for x in replay],
        "method": "Previous calendar month carried forward. Each replay uses only its predecessor.",
        "limitation": "No seasonality. The band is one mean absolute error on either side, not a confidence interval. Sparse months can distort results.",
    }


def replay(db, cutoff):
    history = finished(db)

    def totals(m):
        return {
            "month": m["month"],
            "bookings_brl": exact(number(m["revenue_brl"])),
            "orders": m["orders"],
        }

    if cutoff is None:
        if len(history) < 2:
            raise ValueError("Replay needs two months of history.")
        cutoff = date.fromisoformat(
            following(history[-2]["month"]) + "-01"
        ) - timedelta(days=1)
    month = cutoff.isoformat()[:7]
    if cutoff.day < monthrange(cutoff.year, cutoff.month)[1]:
        month = (cutoff.replace(day=1) - timedelta(days=1)).isoformat()[:7]
    training = [totals(m) for m in history if m["month"] <= month]
    target = following(month)
    actual = next((totals(m) for m in history if m["month"] == target), None)
    prev = training[-1] if training and training[-1]["month"] == month else None
    out = {
        "currency": "BRL",
        "cutoff": cutoff.isoformat(),
        "target_month": target,
        "training": training,
        "actual": actual,
        "status": "insufficient_history" if not prev else "actual_unavailable",
        "predicted_brl": None,
        "predicted_orders": None,
        "absolute_error_brl": None,
        "absolute_error_orders": None,
        "notes": [
            "Only completed purchase months are used. Mid-month cutoffs roll back to the last month end."
        ],
    }
    if prev:
        out.update(
            predicted_brl=prev["bookings_brl"], predicted_orders=str(prev["orders"])
        )
        if actual:
            out.update(
                status="scored",
                absolute_error_brl=exact(
                    abs(number(prev["bookings_brl"]) - number(actual["bookings_brl"]))
                ),
                absolute_error_orders=str(abs(prev["orders"] - actual["orders"])),
            )
    return out
