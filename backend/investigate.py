"""Rule-based investigation with independent order and item checks."""

import re
from datetime import UTC, datetime
from time import perf_counter

from .analytics import pct, rows
from .insights import customers, delivery, sellers
from .scenarios import exact, number
from .trend import following, forecast, monthly


def now():
    return datetime.now(UTC).isoformat()


def contributions(db, a, b, limit=10):
    result = {}
    for key, source, amount in (
        ("state", "facts", "cents"),
        ("region", "facts", "cents"),
        ("category", "lines JOIN facts USING(id)", "lines.price+lines.freight"),
    ):
        changes = rows(
            db,
            f"""SELECT {key} name,
                       sum(CASE WHEN month=? THEN {amount} ELSE 0 END) current,
                       sum(CASE WHEN month=? THEN {amount} ELSE 0 END) previous
                       FROM {source} WHERE month IN (?,?) GROUP BY {key}
                       ORDER BY abs(current-previous) DESC, name""",
            (b, a, a, b),
        )
        total = sum(x["current"] for x in changes)
        result[key] = [
            {
                "name": x["name"],
                "revenue_brl": x["current"] / 100,
                "delta_brl": (x["current"] - x["previous"]) / 100,
                "share_pct": pct(x["current"], total) if total else None,
            }
            for x in changes[:limit]
        ]
    return result


def center(db, limit):
    history = monthly(db)
    changes, alerts = {}, []
    if len(history) >= 2:
        a, b = history[-2:]
        if following(a["month"]) == b["month"]:
            changes = contributions(db, a["month"], b["month"], limit)
            for k in ("cancellation_pct", "late_pct"):
                if a[k] is not None and b[k] is not None and b[k] > a[k]:
                    alerts.append(
                        {
                            "metric": k,
                            "previous_pct": a[k],
                            "current_pct": b[k],
                            "increase_points": b[k] - a[k],
                            "suggested_check": "Inspect order counts and delivery coverage before acting.",
                        }
                    )
    return {
        "currency": "BRL",
        "trend": history,
        "contributions": changes,
        "largest_changes": {k: v[:1] for k, v in changes.items()},
        "alerts": alerts,
        "notes": [
            "Compares the last two observed months if consecutive. The last month may be incomplete. Historical flags are descriptive."
        ],
    }


def bridge(a, b):
    old, new = number(a["revenue_brl"]), number(b["revenue_brl"])
    first, last = old / a["orders"], new / b["orders"]
    volume = number(exact((b["orders"] - a["orders"]) * first))
    return {
        "previous_aov_brl": exact(first),
        "current_aov_brl": exact(last),
        "volume_delta_brl": exact(volume),
        "value_delta_brl": exact(new - old - volume),
        "total_delta_brl": exact(new - old),
        "method": "Change in orders at the earlier average value, then change in value at the new volume.",
    }


def investigate(db, data):
    started = perf_counter()
    text = (data.get("question") or "").lower()
    focus = data.get("anomaly") or (
        "late_pct"
        if "late" in text or "delay" in text
        else "cancellation_pct"
        if "cancel" in text
        else "revenue"
    )
    history = monthly(db)
    months = [r["month"] for r in history]
    matches = re.findall(r"\b\d{4}-\d{2}\b", text)
    named = [
        m
        for m in months
        if datetime.strptime(m, "%Y-%m").strftime("%B %Y").lower() in text
    ]
    target = (
        data.get("month")
        or (matches or named or ["2017-11" if "2017-11" in months else months[-1]])[-1]
    )
    if target not in months:
        raise ValueError("Choose a purchase month from the imported data.")
    i = months.index(target)
    b = history[i]
    a = history[i - 1] if i and following(months[i - 1]) == target else None
    observations = [a, b] if a else [b]
    checks, findings = [], []
    for obs in observations:
        month = obs["month"]
        n, amount = db.execute(
            """SELECT count(distinct o.id),coalesce(sum(i.price+i.freight),0)
                            FROM orders o LEFT JOIN items i USING(id) WHERE substr(o.purchased,1,7)=?""",
            (month,),
        ).fetchone()
        for metric, x, y in (
            ("orders", str(obs["orders"]), str(n)),
            (
                "gross_bookings_brl",
                exact(number(obs["revenue_brl"])),
                exact(number(amount) / 100),
            ),
        ):
            checks.append(
                {
                    "month": month,
                    "metric": metric,
                    "observed": x,
                    "independent": y,
                    "matched": x == y,
                }
            )
            if x == y:
                findings.append(f"{month} · {metric.replace('_', ' ')} = {x}")
    field = "revenue_brl" if focus == "revenue" else focus

    def describe(r):
        if r[field] is None:
            return "no measured deliveries"
        return f"R$ {r[field]:,.2f}" if focus == "revenue" else f"{r[field]:.2f}%"

    rates = []
    if focus != "revenue":
        col = "late" if focus == "late_pct" else "canceled"
        rates = rows(
            db,
            f"""SELECT region,sum({col}) events,count({col}) eligible,100*avg({col}) rate_pct
                   FROM facts WHERE month=? AND {col} IS NOT NULL GROUP BY region ORDER BY rate_pct DESC""",
            (target,),
        )
    summary = (
        (
            "Gross bookings"
            if focus == "revenue"
            else focus.replace("_pct", " rate").title()
        )
        + " · "
        + " → ".join(f"{obs['month']} ({describe(obs)})" for obs in observations)
    )
    changes = contributions(db, a["month"], target) if a else {}
    plan = [
        {
            "tool": "reconcile",
            "purpose": "Compare order-grain totals to independent item and order queries.",
        }
    ]
    return {
        "currency": "BRL",
        "month": target,
        "focus": focus,
        "summary": summary,
        "plan": plan,
        "steps": [
            {
                "tool": "reconcile",
                "elapsed_ms": (perf_counter() - started) * 1000,
                "completed_at": now(),
            }
        ],
        "observations": observations,
        "changes": changes,
        "regional_rates": rates,
        "booking_bridge": bridge(a, b) if a else None,
        "checks": checks,
        "verified_findings": findings,
        "hypotheses": [],
        "unsupported": ["Changes alone cannot establish cause."],
        "recommendations": [
            "Check delivery capacity in the regions with the largest rate changes."
            if focus == "late_pct"
            else "Review large shifts by state and category alongside order volume before changing the plan."
        ],
        "provenance": [
            "Local Olist order, buyer and item records. All statuses, grouped by purchase month."
        ],
        "limitations": [
            "Direct investigation uses keyword and month rules. Select a month explicitly to override the default. End months may be partial."
        ],
        "requires_human_approval": True,
        "memory_id": None,
    }


def agent(db, data):
    report = investigate(db, data)
    execution = [
        {
            "tool": "investigate",
            "status": "completed",
            "elapsed_ms": report["steps"][0]["elapsed_ms"],
        }
    ]
    context = {}
    for key, pattern, fn in [
        ("forecast", "forecast|predict", forecast),
        ("delivery", "late|deliver", delivery),
        ("customers", "customer|buyer", customers),
        ("sellers", "seller", sellers),
    ]:
        if re.search(pattern, data["question"], re.IGNORECASE):
            start = perf_counter()
            context[key] = fn(db)
            execution.append(
                {
                    "tool": key,
                    "status": "completed",
                    "elapsed_ms": (perf_counter() - start) * 1000,
                }
            )
    ok = all(c["matched"] for c in report["checks"])
    return {
        "currency": "BRL",
        "mode": "deterministic",
        "fallback_reason": "Local keyword routing.",
        "plan": {"focus": report["focus"], "tools": list(context)},
        "model": None,
        "reported_tokens": None,
        "investigation": report,
        "context": context,
        "execution": execution,
        "stop_reason": "complete" if ok else "verification_failed",
        "requires_human_approval": True,
        "note": "Additional reports use the whole extract. This planner takes no actions.",
    }
