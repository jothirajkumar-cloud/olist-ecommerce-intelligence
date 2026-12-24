"""Deterministic chart recommendation engine based on SQL result shape."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional, Tuple


VALID_CHART_TYPES = ("bar", "line", "pie", "kpi", "table")


@dataclass(frozen=True)
class ChartRecommendation:
    """Recharts-ready chart recommendation derived from actual query output."""

    chart_type: str  # bar | line | pie | kpi | table
    x_key: Optional[str]
    y_keys: Tuple[str, ...]
    title: str
    reason: str


def _is_numeric(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _looks_temporal(col_name: str, sample_vals: List[Any]) -> bool:
    lowered = col_name.lower()
    if any(tok in lowered for tok in ("month", "quarter", "year", "date", "week", "day", "period")):
        return True
    for v in sample_vals[:5]:
        if isinstance(v, str) and len(v) >= 7 and v[:4].isdigit() and v[4] == "-":
            return True
    return False


def recommend_chart(
    columns: Tuple[str, ...],
    rows: List[Tuple[Any, ...]],
    llm_hint: Optional[str] = None,
) -> ChartRecommendation:
    """Infer the most readable chart configuration from query columns and row shape."""
    if not columns or not rows:
        return ChartRecommendation(
            chart_type="table",
            x_key=None,
            y_keys=(),
            title="Query Result",
            reason="Empty result set defaults to table view.",
        )

    # Single-row scalar KPI result
    if len(rows) == 1 and len(columns) <= 4:
        numeric_cols = tuple(
            col for idx, col in enumerate(columns) if _is_numeric(rows[0][idx])
        )
        if numeric_cols:
            return ChartRecommendation(
                chart_type="kpi",
                x_key=None,
                y_keys=numeric_cols,
                title="Key Metric Result",
                reason="Single-row numeric aggregate renders cleanly as KPI card(s).",
            )

    # Identify categorical/temporal X columns vs numeric Y columns using first non-null values
    numeric_cols: List[str] = []
    non_numeric_cols: List[str] = []
    for idx, col in enumerate(columns):
        sample_vals = [r[idx] for r in rows if r[idx] is not None]
        if sample_vals and all(_is_numeric(v) for v in sample_vals[:10]):
            numeric_cols.append(col)
        else:
            non_numeric_cols.append(col)

    if not non_numeric_cols or not numeric_cols:
        return ChartRecommendation(
            chart_type="table",
            x_key=None,
            y_keys=(),
            title="Tabular Query Output",
            reason="Requires both label and numeric columns for visual plotting.",
        )

    x_col = non_numeric_cols[0]
    y_cols = tuple(numeric_cols[:3])
    x_idx = columns.index(x_col)
    x_samples = [r[x_idx] for r in rows if r[x_idx] is not None]

    if _looks_temporal(x_col, x_samples) and len(rows) >= 2:
        return ChartRecommendation(
            chart_type="line",
            x_key=x_col,
            y_keys=y_cols,
            title=f"{y_cols[0].replace('_', ' ').title()} Over Time",
            reason=f"Temporal column '{x_col}' detected across {len(rows)} periods.",
        )

    hint = (llm_hint or "").strip().lower()
    if hint == "pie" and len(rows) <= 8 and len(y_cols) == 1:
        return ChartRecommendation(
            chart_type="pie",
            x_key=x_col,
            y_keys=(y_cols[0],),
            title=f"{y_cols[0].replace('_', ' ').title()} Share",
            reason="Compact categorical share (<= 8 slices) fits pie/donut chart.",
        )

    if len(rows) <= 25:
        return ChartRecommendation(
            chart_type="bar",
            x_key=x_col,
            y_keys=y_cols,
            title=f"{y_cols[0].replace('_', ' ').title()} by {x_col.replace('_', ' ').title()}",
            reason=f"Categorical comparison across {len(rows)} groups.",
        )

    return ChartRecommendation(
        chart_type="table",
        x_key=x_col,
        y_keys=y_cols,
        title="Detailed Query Results",
        reason=f"Large result set ({len(rows)} rows) is clearest in paginated table view.",
    )
