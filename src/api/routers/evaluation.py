"""Model Evaluation benchmark endpoints (Milestone 3)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Optional

from fastapi import APIRouter, Query, Response

from src.api.schemas import BenchmarkRunRequest, EvaluationSummaryResponse
from src.config import get_settings
from src.eval.runner import (
    export_evaluation_csv,
    load_eval_history,
    run_benchmark,
    summarize_evaluation_history,
)

router = APIRouter(prefix="/api/v1/evaluation", tags=["Model Evaluation"])


def _summary(model: Optional[str], search: Optional[str]) -> EvaluationSummaryResponse:
    records = load_eval_history()
    return EvaluationSummaryResponse(**summarize_evaluation_history(records, model_filter=model, search=search))


@router.post("/benchmark/run", response_model=EvaluationSummaryResponse)
def run_benchmark_endpoint(payload: BenchmarkRunRequest) -> EvaluationSummaryResponse:
    """Execute the curated benchmark on the requested Groq model(s).

    This is a synchronous, potentially long-running call (one Text-to-SQL
    pipeline execution per question per model). Results are appended to the
    persisted evaluation history under ``data/processed/eval_history.json``.
    """
    settings = get_settings()
    items = run_benchmark(
        models=payload.models,
        limit_questions=payload.limit_questions,
        db_path=settings.db_path,
    )
    records = [asdict(item) for item in items]
    return EvaluationSummaryResponse(**summarize_evaluation_history(records))


@router.get("/benchmark/results", response_model=EvaluationSummaryResponse)
def read_benchmark_results(
    model: Optional[str] = Query(default=None, max_length=64),
    search: Optional[str] = Query(default=None, max_length=200),
) -> EvaluationSummaryResponse:
    """Return aggregate metrics and per-run history, optionally filtered."""
    return _summary(model, search)


@router.get("/benchmark/export")
def export_benchmark_results(
    model: Optional[str] = Query(default=None, max_length=64),
    search: Optional[str] = Query(default=None, max_length=200),
) -> Response:
    """Download filtered evaluation history as CSV."""
    summary = _summary(model, search)
    csv_payload = export_evaluation_csv(summary.results)
    return Response(
        content=csv_payload,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="olist_eval_benchmark.csv"'},
    )
