"""Explicit what-if assumptions and currency quotes. No external prices."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

ASSUMPTIONS = [
    "Projected BRL = orders × average order value × (1 − cancellation percentage / 100).",
    "All retained orders earn the entered average. Taxes, returns, inventory and costs are outside this scenario.",
]


def number(raw):
    try:
        n = Decimal(str(raw))
    except InvalidOperation as e:
        raise ValueError("Enter a decimal amount.") from e
    if not n.is_finite() or abs(n) > 10**16 or n.as_tuple().exponent < -16:
        raise ValueError("Amount is outside supported precision.")
    return n


def exact(n):
    with localcontext() as ctx:
        ctx.prec = 48
        return str(n.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def projection(inputs):
    amount = (
        number(inputs["orders"])
        * number(inputs["aov_brl"])
        * (1 - number(inputs["cancellation_pct"]) / 100)
    )
    result = exact(amount)
    return {"inputs": inputs, "revenue_brl": float(result), "revenue_brl_exact": result}


def compare(data):
    before, after = (projection(data[k]) for k in ("baseline", "alternative"))
    base = number(before["revenue_brl_exact"])
    delta = number(after["revenue_brl_exact"]) - base
    return {
        "currency": "BRL",
        "baseline": before,
        "alternative": after,
        "delta_brl": float(delta),
        "delta_brl_exact": exact(delta),
        "change_pct": float(100 * delta / base) if base else None,
        "assumptions": ASSUMPTIONS,
    }


def optimize(data):
    limits = dict(data["constraints"])
    if limits.get("min_revenue_brl") is not None:
        limits["min_revenue_brl"] = exact(number(limits["min_revenue_brl"]))
    options = []
    names = set()
    for plan in [
        {"name": "Baseline", "inputs": data["baseline"]},
        *data["alternatives"],
    ]:
        name, x = plan["name"].strip(), plan["inputs"]
        if not name or name.casefold() in names:
            raise ValueError("Use a distinct plan name. Baseline is reserved.")
        names.add(name.casefold())
        c = compare({"baseline": data["baseline"], "alternative": x})
        violations = []
        for k in ("orders", "cancellation_pct"):
            bound = limits.get("max_" + k)
            if bound is not None and x[k] > bound:
                violations.append("Exceeds maximum " + k.replace("_", " "))
        if limits.get("min_revenue_brl") is not None and number(
            c["alternative"]["revenue_brl_exact"]
        ) < number(limits["min_revenue_brl"]):
            violations.append("Below minimum revenue")
        options.append(
            dict(
                **c["alternative"],
                name=name,
                violations=violations,
                delta_brl_exact=c["delta_brl_exact"],
                change_pct=c["change_pct"],
            )
        )

    def score(o):
        if data["objective"] == "maximize_revenue":
            return -number(o["revenue_brl_exact"])
        return o["inputs"]["cancellation_pct"]

    options.sort(key=lambda o: (bool(o["violations"]), score(o)))
    winners = [
        o["name"]
        for o in options
        if not o["violations"] and score(o) == score(options[0])
    ]
    return {
        "currency": "BRL",
        "objective": data["objective"],
        "options": options,
        "constraints": limits,
        "recommended": winners,
        "assumptions": ASSUMPTIONS,
        "requires_human_approval": True,
    }


def convert(data):
    q = dict(data["quote"])
    rate = number(q["units_per_brl"])
    age = (date.today() - date.fromisoformat(q["rate_date"])).days
    if rate <= 0 or age < 0:
        raise ValueError("Use a positive rate dated today or earlier.")
    q["units_per_brl"] = str(rate)
    amounts = [exact(number(x)) for x in data["amounts_brl"]]
    stale = age > data["max_age_days"]
    return {
        "currency": "BRL",
        "amounts_brl": amounts,
        "quote": q,
        "checked_on": date.today().isoformat(),
        "status": "expired" if stale else "converted",
        "converted": None if stale else [exact(number(a) * rate) for a in amounts],
        "note": "User-supplied indicative quote. Original values remain in BRL.",
    }
