"""AI Analyst Text-to-SQL query endpoint (Milestone 3)."""

from __future__ import annotations

from fastapi import APIRouter

from src.api.schemas import (
    AnalystQueryRequest,
    AnalystQueryResponse,
    ChartRecommendationResponse,
    TokenUsageResponse,
)
from src.config import get_settings
from src.llm.pipeline import run_analyst_query

router = APIRouter(prefix="/api/v1/analyst", tags=["AI Analyst"])


@router.post("/query", response_model=AnalystQueryResponse)
def ask_analyst(payload: AnalystQueryRequest) -> AnalystQueryResponse:
    """Translate a natural-language question into validated, grounded analytics.

    Pipeline: prompt-injection guard -> schema-aware Groq SQL generation ->
    read-only SQL validation/execution (1 repair retry on execution errors
    only) -> deterministic chart recommendation -> grounded insight.
    Security, configuration, and rate-limit errors are mapped to stable
    error envelopes by exception handlers in ``src.api.main``.
    """
    settings = get_settings()
    result = run_analyst_query(
        raw_question=payload.question,
        model=payload.model,
        db_path=settings.db_path,
    )
    chart = None
    if result.chart is not None:
        chart = ChartRecommendationResponse(
            chart_type=result.chart.chart_type,
            x_key=result.chart.x_key,
            y_keys=list(result.chart.y_keys),
            title=result.chart.title,
            reason=result.chart.reason,
        )
    return AnalystQueryResponse(
        status=result.status,  # type: ignore[arg-type]
        question=result.question,
        answer=result.answer,
        sql=result.sql,
        reasoning=result.reasoning,
        columns=list(result.columns),
        rows=[list(row) for row in result.rows],
        row_count=result.row_count,
        truncated=result.truncated,
        chart=chart,
        model_used=result.model_used,
        token_usage=TokenUsageResponse(
            prompt_tokens=result.token_usage.prompt_tokens,
            completion_tokens=result.token_usage.completion_tokens,
            total_tokens=result.token_usage.total_tokens,
        ),
        llm_latency_ms=result.llm_latency_ms,
        sql_latency_ms=result.sql_latency_ms,
        total_latency_ms=result.total_latency_ms,
        repaired=result.repaired,
    )
