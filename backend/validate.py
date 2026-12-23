"""Reconcile an imported extract with the published snapshot. No service or AI needed."""

import argparse
from decimal import Decimal
from pathlib import Path

from . import DB
from .analytics import connect, overview, value
from .snapshot import snapshot
from .trend import monthly


def cents(amount):
    return int((Decimal(str(amount)) * 100).to_integral_value())


def validate(path):
    saved = snapshot()
    failures = []

    def check(label, expected, actual):
        if expected != actual:
            failures.append(f"{label} expected {expected}, got {actual}")

    with connect(path) as db:
        view = overview(db)
        kpi = view["kpis"]
        check("Order count", saved["orders"], kpi["total_orders"])
        check(
            "Gross bookings",
            cents(saved["bookings_brl"]),
            cents(kpi["total_revenue_brl"]),
        )
        current = {r["state"]: r for r in view["state_sales"]}
        check("State coverage", len(saved["state_sales"]), len(current))
        for area in saved["state_sales"]:
            code = area["state"]
            row = current.get(code, {})
            for metric in ("orders", "unique_customers"):
                check(f"{code} {metric}", area[metric], row.get(metric))
            check(
                code + " bookings",
                cents(area["revenue_brl"]),
                cents(row.get("revenue_brl", -1)),
            )
        history = {r["month"]: r for r in monthly(db)}
        for point in saved["evidence"]["purchaseMonths"]:
            month = f"{point['year']}-{calendar_months().index(point['month']) + 1:02d}"
            m = history.get(month, {})
            for key, metric in [
                ("orders", "orders"),
                ("cancellations", "cancellations"),
                ("measured", "measured_deliveries"),
                ("late", "late_deliveries"),
            ]:
                check(month + " " + key, point[key], m.get(metric))
            check(
                month + " bookings",
                point["bookingsCents"],
                cents(m.get("revenue_brl", -1)),
            )
        check(
            "Delivered bookings in November 2017",
            saved["evidence"]["novemberDeliveredCents"],
            value(
                db,
                "SELECT sum(cents) FROM facts WHERE month='2017-11' AND status='delivered'",
            ),
        )
    if failures:
        raise ValueError("\n".join(failures))
    print(
        f"{saved['orders']:,} orders. R$ {saved['bookings_brl']:,.2f} gross bookings."
    )
    print(
        f"Top three states {saved['top_three_share_pct']:.1f}%. São Paulo {current['SP']['revenue_share_pct']:.1f}%."
    )
    print("All state totals and highlighted month checks match the public snapshot.")


def calendar_months():
    return [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB)
    parser.add_argument(
        "--model",
        action="store_true",
        help="Also fit and score the independently rebuilt model.",
    )
    args = parser.parse_args()
    validate(args.db)
    if args.model:
        from .insights import delivery

        with connect(args.db) as db:
            scores = delivery(db)
        print("Rebuilt experiment only")
        for key in (
            "validation_start",
            "validation_orders",
            "validation_missing_outcomes",
            "brier_score",
            "baseline_brier",
            "beats_baseline",
        ):
            print(key, scores[key])
