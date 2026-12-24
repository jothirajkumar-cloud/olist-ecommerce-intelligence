"""End-to-end Text-to-SQL and grounded insight orchestration pipeline."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.config import PROJECT_ROOT, get_settings
from src.db.connection import (
    _DEFAULT_ALLOWED_ROOT,
    DatabaseSecurityError,
    QueryExecutionError,
    QueryResult,
    execute_readonly_query,
)
from src.llm.chart_recommender import ChartRecommendation, recommend_chart
from src.llm.client import (
    GroqClientError,
    GroqServiceClient,
    LLMCompletionResult,
    TokenUsage,
)
from src.llm.prompts import (
    build_insight_messages,
    build_sql_generation_messages,
    build_sql_repair_messages,
)
from src.security.prompt_guard import PromptSecurityError, validate_and_sanitize_question
from src.security.sql_validator import SQLValidationError, _tokenize_sql


_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


@dataclass(frozen=True)
class AnalystPipelineResult:
    """Structured output from one natural-language analytics query."""

    status: str  # "ok" | "cannot_answer" | "empty"
    question: str
    answer: str
    sql: Optional[str]
    reasoning: Optional[str]
    columns: Tuple[str, ...]
    rows: List[Tuple[Any, ...]]
    row_count: int
    truncated: bool
    chart: Optional[ChartRecommendation]
    model_used: str
    token_usage: TokenUsage
    llm_latency_ms: float
    sql_latency_ms: float
    total_latency_ms: float
    repaired: bool = False


def _parse_sql_json_response(raw_content: str) -> Dict[str, Any]:
    cleaned = _JSON_FENCE_RE.sub("", raw_content.strip()).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        # Attempt fallback extraction of outermost {...} block if extra text surrounded JSON
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError:
                raise GroqClientError("LLM returned malformed JSON for SQL generation.") from exc
        else:
            raise GroqClientError("LLM returned non-JSON output for SQL generation.") from exc

    if not isinstance(parsed, dict):
        raise GroqClientError("LLM SQL response must be a JSON object.")
    return parsed


def _metric_mismatch(question: str, sql: str) -> Optional[str]:
    """Narrow grain checks on an already validated query. Never rewrite SQL directly."""
    tokens = [t.value.strip('"\x60').lower() if t.kind != "STRING" else "?"
              for t in _tokenize_sql(sql)]
    if tokens.count("select") != 1:
        return None
    expression = " ".join(tokens)
    if (re.search(r"\b(unique|distinct)\s+(customers?|buyers?|shoppers?)\b", question, re.I)
            and not re.search(r"\bcustomer[ _-]?ids?\b", question, re.I)
            and "customer_unique_id" not in tokens
            and re.search(r"\bcount \( distinct (?:\w+ \. )?customer_id \)", expression)):
        return "Per-order customer_id is not buyer identity. Count distinct customer_unique_id."
    if (re.search(r"\b(excluding|without|exclude)\s+(freight|shipping)\b", question, re.I)
            and not re.search(r"\b(including|with|both|versus|vs)\b", question, re.I)
            and "freight_total" not in tokens and "item_subtotal" not in tokens
            and re.search(r"\b(sum|avg) \( (?:\w+ \. )?order_items_total \)", expression)):
        return "order_items_total includes freight. Use item_subtotal for product-only value."
    return None


def _sum_usage(a: TokenUsage, b: Optional[TokenUsage]) -> TokenUsage:
    if b is None:
        return a
    return TokenUsage(
        prompt_tokens=a.prompt_tokens + b.prompt_tokens,
        completion_tokens=a.completion_tokens + b.completion_tokens,
        total_tokens=a.total_tokens + b.total_tokens,
    )


def run_analyst_query(
    raw_question: str,
    model: Optional[str] = None,
    db_path: Optional[Path] = None,
    groq_client: Optional[GroqServiceClient] = None,
    allowed_root: Any = _DEFAULT_ALLOWED_ROOT,
) -> AnalystPipelineResult:
    """Execute the full secure Text-to-SQL and grounded insight pipeline."""
    overall_start = time.monotonic()
    settings = get_settings()
    target_db = Path(db_path) if db_path is not None else settings.db_path
    selected_model = model or settings.groq_model
    client = groq_client or GroqServiceClient()

    sanitized = validate_and_sanitize_question(raw_question)

    # Stage 1: Schema-aware SQL Generation
    gen_res: LLMCompletionResult = client.chat_completion(
        messages=build_sql_generation_messages(sanitized.question),
        model=selected_model,
        temperature=0.0,
        max_tokens=700,
        json_mode=True,
    )
    total_usage = gen_res.usage
    llm_ms = gen_res.latency_ms

    payload = _parse_sql_json_response(gen_res.content)
    if payload.get("status") == "cannot_answer" or payload.get("cannot_answer"):
        reason = str(
            payload.get("reason")
            or payload.get("cannot_answer")
            or "This question cannot be answered from the Olist e-commerce schema."
        )
        return AnalystPipelineResult(
            status="cannot_answer",
            question=sanitized.question,
            answer=reason,
            sql=None,
            reasoning=None,
            columns=(),
            rows=[],
            row_count=0,
            truncated=False,
            chart=None,
            model_used=selected_model,
            token_usage=total_usage,
            llm_latency_ms=round(llm_ms, 2),
            sql_latency_ms=0.0,
            total_latency_ms=round((time.monotonic() - overall_start) * 1000.0, 2),
        )

    candidate_sql = str(payload.get("sql") or "").strip()
    chart_hint = payload.get("chart_hint")
    reasoning = str(payload.get("reasoning") or "").strip() or None
    if not candidate_sql:
        raise GroqClientError("LLM did not provide a SQL query.")

    # Stage 2: Validate & Execute Read-Only (with 1-shot self-correction on SQL error)
    repaired = False
    query_result: Optional[QueryResult] = None
    last_error: Optional[Exception] = None

    for attempt in range(2):
        try:
            query_result = execute_readonly_query(
                db_path=target_db,
                sql=candidate_sql,
                max_rows=settings.max_query_rows,
                timeout_seconds=settings.query_timeout_seconds,
                allowed_root=allowed_root,
            )
            mismatch = _metric_mismatch(sanitized.question, candidate_sql)
            if mismatch:
                raise QueryExecutionError(mismatch)
            break
        except (SQLValidationError, DatabaseSecurityError):
            # Security rejections never get a second retry
            raise
        except QueryExecutionError as exc:
            last_error = exc
            if attempt == 1 or "interrupted" in str(exc).lower():
                raise
            repair_res = client.chat_completion(
                messages=build_sql_repair_messages(
                    question=sanitized.question,
                    failed_sql=candidate_sql,
                    error_message=str(exc),
                ),
                model=selected_model,
                temperature=0.0,
                max_tokens=700,
                json_mode=True,
            )
            total_usage = _sum_usage(total_usage, repair_res.usage)
            llm_ms += repair_res.latency_ms
            repair_payload = _parse_sql_json_response(repair_res.content)
            if repair_payload.get("status") == "cannot_answer":
                reason = str(repair_payload.get("reason") or "Unable to generate a valid SQLite query.")
                return AnalystPipelineResult(
                    status="cannot_answer",
                    question=sanitized.question,
                    answer=reason,
                    sql=candidate_sql,
                    reasoning=reasoning,
                    columns=(),
                    rows=[],
                    row_count=0,
                    truncated=False,
                    chart=None,
                    model_used=selected_model,
                    token_usage=total_usage,
                    llm_latency_ms=round(llm_ms, 2),
                    sql_latency_ms=0.0,
                    total_latency_ms=round((time.monotonic() - overall_start) * 1000.0, 2),
                    repaired=True,
                )
            candidate_sql = str(repair_payload.get("sql") or "").strip()
            chart_hint = repair_payload.get("chart_hint") or chart_hint
            reasoning = str(repair_payload.get("reasoning") or "").strip() or reasoning
            repaired = True
            if not candidate_sql:
                raise last_error

    assert query_result is not None

    # Stage 3: Chart Recommendation
    chart_rec = recommend_chart(
        columns=query_result.columns,
        rows=query_result.rows,
        llm_hint=str(chart_hint) if chart_hint else None,
    )

    # Stage 4: Grounded Insight Synthesis
    if query_result.row_count == 0:
        insight_text = (
            "The query executed successfully against the Olist SQLite database, "
            "but returned 0 matching rows. Try broadening your filters or checking category/state spelling."
        )
        status = "empty"
    else:
        insight_res = client.chat_completion(
            messages=build_insight_messages(
                question=sanitized.question,
                executed_sql=query_result.validated_sql,
                columns=query_result.columns,
                rows=query_result.rows,
                total_returned=query_result.row_count,
                truncated=query_result.truncated,
            ),
            model=selected_model,
            temperature=0.2,
            max_tokens=350,
            json_mode=False,
        )
        total_usage = _sum_usage(total_usage, insight_res.usage)
        llm_ms += insight_res.latency_ms
        insight_text = insight_res.content
        status = "ok"

    return AnalystPipelineResult(
        status=status,
        question=sanitized.question,
        answer=insight_text,
        sql=query_result.validated_sql,
        reasoning=reasoning,
        columns=query_result.columns,
        rows=query_result.rows,
        row_count=query_result.row_count,
        truncated=query_result.truncated,
        chart=chart_rec,
        model_used=selected_model,
        token_usage=total_usage,
        llm_latency_ms=round(llm_ms, 2),
        sql_latency_ms=query_result.execution_ms,
        total_latency_ms=round((time.monotonic() - overall_start) * 1000.0, 2),
        repaired=repaired,
    )
