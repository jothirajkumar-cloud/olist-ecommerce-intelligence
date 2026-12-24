"""Deterministic investigation over a fixed allowlist, without generated SQL."""
from datetime import datetime, timezone
from decimal import Decimal
import re
from time import perf_counter
from typing import Literal

import pandas as pd
from pydantic import BaseModel, Field, model_validator

from src.config import get_settings
from src.db.connection import execute_readonly_query
from src.security.prompt_guard import validate_and_sanitize_question
from . import IntelligenceResponse
from .center import Center, Contribution, Month, breakdown, center
from .decisions import Request
from .history import history


class InvestigationRequest(Request):
    question: str | None = Field(None, min_length=3, max_length=500)
    anomaly: Literal["revenue", "late_pct", "cancellation_pct"] | None = None
    month: str | None = Field(None, pattern=r"^(19|20)[0-9]{2}-(0[1-9]|1[0-2])$")
    save: bool = Field(False, strict=True)

    @model_validator(mode="after")
    def require_trigger(self):
        if (self.question is None) == (self.anomaly is None):
            raise ValueError("Supply exactly one question or anomaly")
        return self


class Task(BaseModel):
    tool: str
    purpose: str


class Step(BaseModel):
    tool: str
    elapsed_ms: float
    completed_at: datetime


class Check(BaseModel):
    month: str
    metric: str
    observed: Decimal
    independent: Decimal | None
    matched: bool


class RateEvidence(BaseModel):
    region: str
    events: int
    eligible: int
    rate_pct: float


class BookingBridge(BaseModel):
    """Sequential decomposition with the interaction allocated to value per order."""
    previous_aov_brl: Decimal
    current_aov_brl: Decimal
    volume_delta_brl: Decimal
    value_delta_brl: Decimal
    total_delta_brl: Decimal
    method: str = ("Volume uses prior gross bookings per order. The remainder reflects "
                   "changes in booking value per order, including mix and freight. "
                   "This is an accounting identity, not causal attribution.")


def decompose(before: Month, after: Month) -> BookingBridge:
    old = Decimal(str(before.revenue_brl))
    new = Decimal(str(after.revenue_brl))
    delta = new - old
    previous = old / before.orders
    volume = round(previous * (after.orders - before.orders), 2)
    return BookingBridge(previous_aov_brl=round(previous, 2),
                         current_aov_brl=round(new / after.orders, 2),
                         volume_delta_brl=volume, value_delta_brl=delta - volume,
                         total_delta_brl=delta)


def regional_rates(lines, metric):
    orders = lines.drop_duplicates("order_id")
    column = "late" if metric == "late_pct" else "canceled"
    values = orders.groupby("region")[column].agg(["sum", "count"])
    return [RateEvidence(region=region, events=row["sum"], eligible=row["count"],
                         rate_pct=round(100 * row["sum"] / row["count"], 2))
            for region, row in values.iterrows() if row["count"] > 0]


class Investigation(IntelligenceResponse):
    month: str
    focus: str
    summary: str
    plan: list[Task]
    steps: list[Step]
    observations: list[Month]
    changes: dict[str, list[Contribution]]
    regional_rates: list[RateEvidence]
    booking_bridge: BookingBridge | None
    checks: list[Check]
    verified_findings: list[str]
    hypotheses: list[str]
    unsupported: list[str]
    recommendations: list[str]
    provenance: list[str]
    limitations: list[str]
    requires_human_approval: Literal[True] = True
    memory_id: str | None = None


# The materialized order totals give a second calculation at a different grain.
# Raw orders supply independently counted fulfillment outcomes.
VERIFY = """
SELECT substr(o.order_purchase_timestamp, 1, 7) AS period,
       COUNT(o.order_id), SUM(ROUND(v.order_items_total * 100)),
       SUM(CASE WHEN o.order_status = 'canceled' THEN 1 ELSE 0 END),
       SUM(CASE WHEN o.order_delivered_customer_date IS NOT NULL
                 AND o.order_estimated_delivery_date IS NOT NULL THEN 1 ELSE 0 END),
       SUM(CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date
                THEN 1 ELSE 0 END)
FROM orders o LEFT JOIN vw_order_summary v ON v.order_id = o.order_id
WHERE o.order_purchase_timestamp >= ? AND o.order_purchase_timestamp < ?
GROUP BY period
"""


def verify(months, settings):
    start, end = months[0].month, pd.Period(months[-1].month, freq="M") + 1
    rows = execute_readonly_query(settings.db_path, VERIFY,
                                  params=(start + "-01", f"{end}-01"),
                                  timeout_seconds=settings.query_timeout_seconds).rows
    lookup = {row[0]: row[1:] for row in rows}
    checks = []
    metrics = ["orders", "revenue_brl", "cancellations", "measured_deliveries", "late_deliveries"]
    for point in months:
        for index, metric in enumerate(metrics):
            observed = Decimal(str(getattr(point, metric)))
            raw = lookup.get(point.month, [None] * len(metrics))[index]
            other = Decimal(str(raw)) if raw is not None else None
            if metric == "revenue_brl" and other is not None:
                other = other / 100
            checks.append(Check(month=point.month, metric=metric, observed=observed,
                                independent=other, matched=other == observed))
    return checks


TOPICS = {
    "cancellation_pct": r"cancel",
    "late_pct": r"late|deliver|shipping|delay",
    "seller": r"seller|merchant|vendor",
    "region": r"region|state|location",
    "product_id": r"product|sku|item",
    "category": r"categor",
    "revenue": r"revenue|sales|orders?|booking|demand",
}


def investigate(request: InvestigationRequest, *, planned_focus: str | None = None) -> Investigation:
    question = validate_and_sanitize_question(request.question).question if request.question else ""
    focus = request.anomaly or planned_focus or next(
        (key for key, pattern in TOPICS.items() if re.search(pattern, question, re.I)), "overview")
    through = pd.Period(request.month, freq="M") if request.month else None
    settings = get_settings()
    plan = [
        Task(tool="purchase_lines", purpose="Read item prices, freight and linked order outcomes."),
        Task(tool="cohort_analysis", purpose=f"Compare adjacent purchase months with focus on {focus}."),
        Task(tool="product_changes", purpose="Rank product changes including disappearing products."),
    ]
    rate_focus = focus in ("late_pct", "cancellation_pct")
    if rate_focus:
        plan.append(Task(tool="regional_rates", purpose=f"Count eligible orders and events for {focus}."))
    plan.append(Task(tool="reconcile", purpose="Check both months against order totals and raw outcomes."))
    plan.append(Task(tool="booking_bridge", purpose="Separate volume and value changes if totals reconcile."))
    steps = []

    def run(name, fn, *args, **kwargs):
        if name != plan[len(steps)].tool:
            raise RuntimeError("Unexpected analysis step")
        start = perf_counter()
        value = fn(*args, **kwargs)
        steps.append(Step(tool=name, elapsed_ms=round((perf_counter() - start) * 1000, 3),
                          completed_at=datetime.now(timezone.utc)))
        return value

    lines = run("purchase_lines", history, items=True, settings=settings, include_product=True)
    report: Center = run("cohort_analysis", center, lines, 3, through=through)
    if not report.contributions or (through is not None and report.trend[-1].month != request.month):
        raise InsufficientHistory("Need two consecutive observed months before the Olist buffer.")
    before, after = report.trend[-2:]
    current = pd.Period(after.month, freq="M")
    pair = lines[lines.month.isin([current - 1, current])]
    _, products = run("product_changes", breakdown, pair, "product_id", current, current - 1, 3)
    changes = dict(report.largest_changes, product_id=products)
    rates = run("regional_rates", regional_rates, pair[pair.month == current], focus) if rate_focus else []
    checks = run("reconcile", verify, [before, after], settings)
    verified, hypotheses, suggestions = [], [], []
    unsupported = ["These comparisons cannot establish causality or the effect of an intervention."]
    if question and (focus == "overview" or re.search(r"profit|margin|inventory|advertis|cost|forecast", question, re.I)):
        unsupported.append("The question exceeds the supported monthly comparison. Review the descriptive evidence only.")
    if request.anomaly:
        triggered = after.anomaly if focus == "revenue" else any(a.metric == focus for a in report.alerts)
        if not triggered:
            unsupported.append("The submitted anomaly did not meet the detection threshold for this month.")

    summary = f"{before.month} to {after.month} | {focus}"
    bridge = None
    if len(checks) == 10 and all(c.matched for c in checks):
        bridge = run("booking_bridge", decompose, before, after)
        delta = bridge.total_delta_brl
        summary += f" | Gross bookings changed by BRL {delta:+.2f}."
        verified.append(summary)
        verified.append(f"Orders changed from {before.orders} to {after.orders}.")
        for alert in sorted(report.alerts, key=lambda a: a.metric != focus):
            # Recompute the percentage from reconciled integer counts rather than
            # copying the displayed rate difference.
            def fraction(point):
                if alert.metric == "late_pct":
                    return Decimal(point.late_deliveries) / point.measured_deliveries
                return Decimal(point.cancellations) / point.orders

            increase = (fraction(after) - fraction(before)) * 100
            verified.append(f"{alert.metric} rose by {increase:.2f} percentage points.")
            suggestions.append(alert.suggested_check)
        dimension = focus if focus in changes else "category"
        if rate_focus:
            eligible = [row for row in rates if row.eligible >= 30 and row.events]
            if eligible:
                row = max(eligible, key=lambda r: r.events)
                hypotheses.append("Order volume or regional mix may account for the event count.")
                suggestions.append(f"Review {focus} records for {row.region} "
                                   f"({row.events} events in {row.eligible} eligible orders).")
        elif changes[dimension]:
            mover = changes[dimension][0]
            hypotheses.append(f"Volume or unit value may have changed for {dimension} {mover.name}.")
            suggestions.append(f"Inspect units and item prices for {dimension} {mover.name} "
                               f"(observed booking change BRL {mover.delta_brl:+.2f}).")
        if not suggestions:
            suggestions.append("Compare the two verified order counts before considering any intervention.")
    else:
        summary += " | Reconciliation failed."
        unsupported.append("Conflicting evidence. Withhold business recommendations until reconciled.")
    return Investigation(
        month=after.month, focus=focus, summary=summary, plan=plan, steps=steps,
        observations=[before, after], changes=changes, regional_rates=rates, checks=checks,
        booking_bridge=bridge,
        verified_findings=verified, hypotheses=hypotheses, unsupported=unsupported,
        recommendations=suggestions,
        provenance=["Olist order_items plus freight, products and category_translation",
                    "vw_order_summary purchase month, destination state and order totals",
                    "orders status and delivery timestamps for independent outcome counts"],
        limitations=report.notes + [
            "Keywords select a topic only. Use month for dates. No entity filtering or free-form reasoning.",
            "Reconciliation uses the same source snapshot. Ranked contributors are descriptive.",
            "Outcomes reflect final snapshot status, not information available in that month.",
        ])


class InsufficientHistory(ValueError):
    """The requested comparison has no supported pair of purchase cohorts."""
