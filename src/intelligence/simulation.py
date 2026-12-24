"""Deterministic scenarios with explicit inputs in natural units."""
from decimal import Decimal, ROUND_HALF_UP

from pydantic import BaseModel, ConfigDict, Field

from . import IntelligenceResponse


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    orders: int = Field(ge=0, le=1_000_000_000)
    aov_brl: float = Field(ge=0, le=1_000_000)
    cancellation_pct: float = Field(ge=0, le=100)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baseline: Inputs
    alternative: Inputs


class Projection(BaseModel):
    inputs: Inputs
    revenue_brl: float
    revenue_brl_exact: str


class Comparison(IntelligenceResponse):
    baseline: Projection
    alternative: Projection
    delta_brl: float
    delta_brl_exact: str
    change_pct: float | None
    assumptions: list[str]


def simulate(request: Scenario) -> Comparison:
    def revenue(values: Inputs) -> Decimal:
        retained = 1 - Decimal(str(values.cancellation_pct)) / 100
        amount = values.orders * Decimal(str(values.aov_brl)) * retained
        return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    base = revenue(request.baseline)
    alt = revenue(request.alternative)
    return Comparison(
        baseline=Projection(inputs=request.baseline, revenue_brl=float(base), revenue_brl_exact=str(base)),
        alternative=Projection(inputs=request.alternative, revenue_brl=float(alt), revenue_brl_exact=str(alt)),
        delta_brl=float(alt - base),
        delta_brl_exact=str(alt - base),
        change_pct=round(float((alt - base) * 100 / base), 2) if base else None,
        assumptions=[
            "Both scenarios cover the same period. Orders are before cancellations.",
            "Canceled orders earn zero. Remaining orders earn the stated average including freight.",
            "No returns, costs, capacity limits or behavioral feedback. This is conditional arithmetic.",
        ],
    )
