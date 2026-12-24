"""Offline comparison of supplied options and explicit display quotes."""
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import IntelligenceResponse
from .simulation import Inputs, Projection, Scenario, simulate


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Constraints(Request):
    max_orders: int | None = Field(None, strict=True, ge=0, le=10**9)
    max_cancellation_pct: float | None = Field(None, strict=True, ge=0, le=100)
    min_revenue_brl: Decimal | None = Field(None, ge=0, max_digits=18, decimal_places=2)


class Strategy(Request):
    name: str = Field(min_length=1, max_length=80)
    inputs: Inputs


class Optimize(Request):
    objective: Literal["maximize_revenue", "minimize_cancellation_pct"]
    constraints: Constraints
    baseline: Inputs
    alternatives: list[Strategy] = Field(min_length=1, max_length=20)

    @field_validator("alternatives")
    @classmethod
    def unique_names(cls, values):
        names = {v.name.casefold() for v in values}
        if len(names) != len(values) or "baseline" in names:
            raise ValueError("Use distinct strategy names. Baseline is reserved.")
        return values


class Option(Projection):
    name: str
    violations: list[str]
    delta_brl_exact: str
    change_pct: float | None


class Ranking(IntelligenceResponse):
    objective: str
    constraints: Constraints
    options: list[Option]
    recommended: list[str]
    assumptions: list[str]
    requires_human_approval: Literal[True] = True


def optimize(request: Optimize) -> Ranking:
    limits = request.constraints
    options = []
    baseline = Strategy(name="baseline", inputs=request.baseline)
    for strategy in [baseline, *request.alternatives]:
        values = strategy.inputs
        result = simulate(Scenario(baseline=request.baseline, alternative=values))
        violations = []
        if limits.max_orders is not None and values.orders > limits.max_orders:
            violations.append("max_orders")
        if (limits.max_cancellation_pct is not None
                and values.cancellation_pct > limits.max_cancellation_pct):
            violations.append("max_cancellation_pct")
        if (limits.min_revenue_brl is not None
                and Decimal(result.alternative.revenue_brl_exact) < limits.min_revenue_brl):
            violations.append("min_revenue_brl")
        options.append(Option(**result.alternative.model_dump(), name=strategy.name,
                              violations=violations, delta_brl_exact=result.delta_brl_exact,
                              change_pct=result.change_pct))

    def score(row):
        if request.objective == "maximize_revenue":
            return Decimal(row.revenue_brl_exact)
        return -Decimal(str(row.inputs.cancellation_pct))

    feasible = [row for row in options if not row.violations]
    best = max(map(score, feasible), default=None)
    return Ranking(objective=request.objective, constraints=limits, options=options,
                   recommended=[row.name for row in feasible if score(row) == best],
                   assumptions=result.assumptions + [
                       "Only submitted choices and constraints are compared. No profit or execution guarantee."
                   ])


Money = Annotated[Decimal, Field(max_digits=18, decimal_places=2)]


class Quote(Request):
    target: Literal["INR", "USD"]
    units_per_brl: Decimal = Field(gt=0, max_digits=18, decimal_places=10)
    rate_date: date
    source: str = Field(min_length=1, max_length=120)

    @field_validator("rate_date", mode="before")
    @classmethod
    def check_date(cls, value):
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError("Supply YYYY-MM-DD")
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value or parsed > datetime.now(timezone.utc).date():
            raise ValueError("Use a historical or current date")
        return parsed


class Conversion(Request):
    amounts_brl: list[Money] = Field(min_length=1, max_length=500)
    quote: Quote
    max_age_days: int = Field(strict=True, ge=0, le=36500)


class Display(IntelligenceResponse):
    amounts_brl: list[Money]
    quote: Quote
    converted: list[Decimal] | None
    status: Literal["converted", "expired"]
    checked_on: date
    note: str = "User-supplied display rate. Source and rate have not been independently verified."


def convert(request: Conversion) -> Display:
    today = datetime.now(timezone.utc).date()
    expired = (today - request.quote.rate_date).days > request.max_age_days
    with localcontext() as context:
        context.prec = 40
        amounts = None if expired else [
            (amount * request.quote.units_per_brl).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            for amount in request.amounts_brl
        ]
    return Display(amounts_brl=request.amounts_brl, quote=request.quote, converted=amounts,
                   status="expired" if expired else "converted", checked_on=today)
