"""One-step forecasts and purchase-time regional delivery risk."""
from math import sqrt

import pandas as pd
from pydantic import BaseModel

from . import IntelligenceResponse
from .history import closed_history


class Estimate(BaseModel):
    prediction: float
    mae: float
    previous_month_mae: float
    lower: float
    upper: float


class Replay(BaseModel):
    month: str
    predicted_brl: float
    actual_brl: float
    predicted_orders: float
    actual_orders: int


class Forecast(IntelligenceResponse):
    target_month: str | None = None
    sales_brl: Estimate | None = None
    demand_orders: Estimate | None = None
    validation_months: list[str] = []
    replay: list[Replay] = []
    method: str = "Trailing three-month mean. Bands use the largest absolute error in up to 12 rolling tests."
    limitation: str = "Gross bookings including freight and cancellations. Bands do not guarantee coverage."


def estimate(series, predictions) -> Estimate:
    errors = (series.loc[predictions.index] - predictions).abs()
    naive = series.diff().loc[predictions.index].abs()
    point = series.tail(3).mean()
    width = errors.max()
    return Estimate(prediction=round(point, 2), mae=round(errors.mean(), 2),
                    previous_month_mae=round(naive.mean(), 2),
                    lower=round(max(0, point - width), 2), upper=round(point + width, 2))


def forecast(orders) -> Forecast:
    monthly = closed_history(orders).groupby("month").revenue.agg(["sum", "size"])
    # Never bridge a missing month or fill unobserved demand with zero.
    if not monthly.empty:
        end = orders.month.max() - 2
        monthly = monthly.reindex(pd.period_range(monthly.index.min(), end, freq="M"))
        gaps = monthly.index[monthly["size"].isna()]
        if len(gaps):
            monthly = monthly.loc[monthly.index > gaps[-1]]
    if len(monthly) < 9:
        return Forecast(limitation="Need nine consecutive observed months before the two-month buffer.")
    predicted = monthly.shift(1).rolling(3).mean().dropna().tail(12)
    replay = [
        Replay(month=str(month), predicted_brl=round(row["sum"], 2),
               actual_brl=round(monthly.at[month, "sum"], 2),
               predicted_orders=round(row["size"], 2), actual_orders=monthly.at[month, "size"])
        for month, row in predicted.iterrows()
    ]
    return Forecast(target_month=str(monthly.index[-1] + 1), replay=replay,
                    validation_months=predicted.index.astype(str).tolist(),
                    sales_brl=estimate(monthly["sum"], predicted["sum"]),
                    demand_orders=estimate(monthly["size"], predicted["size"]))


class Risk(BaseModel):
    region: str
    observations: int
    probability: float
    lower_95: float
    upper_95: float


class Delivery(IntelligenceResponse):
    as_of: str | None = None
    validation_start: str | None = None
    validation_orders: int = 0
    brier_score: float | None = None
    baseline_brier: float | None = None
    beats_baseline: bool | None = None
    state_promise_brier: float | None = None
    overall_probability: float | None = None
    validation_missing_outcomes: int = 0
    regions: list[Risk] = []
    notes: str = ("Use the overall measured late rate as the default. Regional rates are descriptive "
                  "with Wilson intervals. State and promised weeks are evaluated offline only. "
                  "Conditional on delivery. Slow unresolved shipments may bias estimates downward.")


def risk(region, labels) -> Risk:
    n = len(labels)
    p = labels.mean()
    z = 1.96
    scale = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / scale
    half = z * sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / scale
    return Risk(region=region, observations=n, probability=p,
                lower_95=max(0, center - half), upper_95=min(1, center + half))


def state_promise_rates(train, features):
    """Pool sparse state and promised-week cells toward 100 global-rate observations."""
    keys = ["state", "promise_week"]
    prior = train.late.mean()
    grouped = train.groupby(keys).late.agg(["sum", "count"])
    rates = (grouped["sum"] + 100 * prior) / (grouped["count"] + 100)
    return features[keys].join(rates.rename("rate"), on=keys).rate.fillna(prior)


def delivery(orders) -> Delivery:
    if orders.empty:
        return Delivery()
    cutoff = orders.purchased.max()
    split = (orders.month.max() - 4).start_time
    known = orders[(orders.delivered <= cutoff) & (orders.delivered >= orders.purchased)
                   & orders.late.notna()]
    # Only outcomes already observed at the validation boundary can train the model.
    train = known[known.delivered < split]
    cohort = (orders.purchased >= split) & (orders.month < orders.month.max() - 1)
    test = known.loc[cohort]
    result = Delivery(as_of=cutoff.isoformat(), validation_start=split.date().isoformat(),
                      validation_orders=len(test), validation_missing_outcomes=int(cohort.sum()) - len(test),
                      overall_probability=float(known.late.mean()) if len(known) else None)
    if len(train) and len(test):
        baseline = train.late.mean()
        predicted = test.region.map(train.groupby("region").late.mean()).fillna(baseline)
        result.brier_score = float(((predicted - test.late) ** 2).mean())
        result.baseline_brier = float(((baseline - test.late) ** 2).mean())
        result.beats_baseline = result.brier_score < result.baseline_brier
        if {"state", "promise_week"}.issubset(orders.columns):
            candidate = state_promise_rates(train, test[["state", "promise_week"]])
            result.state_promise_brier = float(((candidate - test.late) ** 2).mean())
    result.regions = [risk(name, group.late) for name, group in known.groupby("region")]
    return result
