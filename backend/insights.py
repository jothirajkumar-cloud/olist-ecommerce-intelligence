"""Transparent RFM rules, seller checks and an independently rebuilt delivery model."""

from collections import defaultdict
from math import sqrt
from statistics import mean, median

from .analytics import rows, value


def customers(db):
    day = value(db, "SELECT date(max(purchased)) FROM facts")
    buyers = db.execute(
        """SELECT count(*) n,sum(cents) spend,
        cast(julianday(?)-julianday(date(max(purchased))) as integer) days
        FROM facts WHERE status='delivered' GROUP BY buyer""",
        (day,),
    ).fetchall()
    middle = median(b["spend"] for b in buyers) if buyers else None
    groups = defaultdict(list)
    for b in buyers:
        if b["days"] > 180:
            key = "inactive"
        elif b["spend"] < middle:
            key = "regular"
        else:
            key = "loyal" if b["n"] >= 2 else "high_value"
        groups[key].append(b)
    segments = [
        {
            "segment": k,
            "customers": len(g),
            "mean_recency_days": mean(b["days"] for b in g),
            "mean_frequency": mean(b["n"] for b in g),
            "monetary_brl": sum(b["spend"] for b in g) / 100,
        }
        for k, g in sorted(groups.items())
    ]
    return {
        "currency": "BRL",
        "reference_date": day,
        "segments": segments,
        "median_spend_brl": middle / 100 if middle is not None else None,
        "rules": "Delivered orders by unique buyer at the last purchase date. Inactive after 180 days, then loyal for repeat buyers at or above median spend, high value for other buyers at or above the median, otherwise regular.",
    }


def sellers(db, limit=10):
    result = rows(
        db,
        """WITH participations AS (
        SELECT id,seller,sum(price+freight) amount FROM lines GROUP BY id,seller)
        SELECT seller,count(*) orders,sum(amount)/100.0 revenue_brl,100*avg(canceled) cancellation_pct,
        count(late) measured_deliveries,100*avg(late) late_pct FROM participations JOIN facts USING(id)
        GROUP BY seller ORDER BY revenue_brl DESC,seller LIMIT ?""",
        (limit,),
    )
    for row in result:
        enough = row["measured_deliveries"] >= 30
        row["elevated_risk"] = (
            row["cancellation_pct"] >= 2 or (enough and row["late_pct"] >= 10)
            if row["orders"] >= 30
            else None
        )
    return {
        "currency": "BRL",
        "sellers": result,
        "rules": "All months. Each seller gets only their own lines, with one observation per participating order. Flags require at least 30 observations for the metric and at least 10% late or 2% cancelled. Outcomes do not establish fault.",
    }


def wilson(k, n):
    z = 1.95996398454
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * sqrt((p * (1 - p) + z * z / (4 * n)) / n) / den
    return max(0, mid - half), min(1, mid + half)


def delivery(db):
    # Split on a date, keeping every order from the boundary day on the same side.
    day = value(
        db, "SELECT date(max(max(purchased,coalesce(delivered,purchased)))) FROM facts"
    )
    regions = []
    for name, n, k in db.execute("""SELECT region,count(*),sum(late) FROM facts
                               WHERE late IS NOT NULL GROUP BY region"""):
        lo, hi = wilson(k, n)
        regions.append(
            {
                "region": name,
                "observations": n,
                "probability": k / n,
                "lower_95": lo,
                "upper_95": hi,
            }
        )
    cutoff = value(
        db,
        """SELECT date(purchased) FROM facts ORDER BY purchased
                      LIMIT 1 OFFSET (SELECT cast(count(*)*0.8 AS integer) FROM facts)""",
    )
    answer = {
        "currency": "BRL",
        "as_of": day,
        "validation_start": cutoff,
        "validation_orders": 0,
        "overall_probability": value(db, "SELECT avg(late) FROM facts"),
        "validation_missing_outcomes": value(
            db,
            "SELECT count(*) FROM facts WHERE purchased>=? AND late IS NULL",
            (cutoff,),
        ),
        "regions": regions,
        "beats_baseline": None,
        "brier_score": None,
        "baseline_brier": None,
        "state_promise_brier": None,
        "notes": "Insufficient dated deliveries for a chronological two-class training split.",
    }
    sample = rows(
        db,
        """SELECT state,cast(julianday(date(promised))-julianday(date(purchased)) AS integer) promised_days,
                 purchased,delivered,late FROM facts WHERE late IS NOT NULL ORDER BY purchased,id""",
    )
    train = [r for r in sample if r["purchased"] < cutoff and r["delivered"] < cutoff]
    test = [r for r in sample if r["purchased"] >= cutoff]
    if len({r["late"] for r in train}) < 2 or not test:
        return answer
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import brier_score_loss
    from sklearn.pipeline import make_pipeline

    def features(sample):
        return [
            {"state": r["state"], "promised_weeks": r["promised_days"] / 7}
            for r in sample
        ]

    y = [r["late"] for r in train]
    actual = [r["late"] for r in test]
    model = make_pipeline(DictVectorizer(), LogisticRegression(max_iter=500))
    model.fit(features(train), y)
    model_score = float(
        brier_score_loss(actual, model.predict_proba(features(test))[:, 1])
    )
    baseline = float(brier_score_loss(actual, [mean(y)] * len(actual)))
    answer.update(
        validation_orders=len(test),
        brier_score=model_score,
        baseline_brier=baseline,
        beats_baseline=model_score < baseline,
        notes="Rebuilt logistic regression with buyer state and quoted lead time. Split by purchase date at the 80th percentile. Training labels must be known before the split. Constant baseline uses the training late rate. Regional figures cover all measured deliveries with Wilson intervals. No second model was fitted.",
    )
    return answer
