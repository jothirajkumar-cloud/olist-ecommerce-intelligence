"""Automated Text-to-SQL benchmark runner and real evaluation history store."""

from __future__ import annotations

import csv
import io
import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.config import CURATED_GROQ_MODELS, PROCESSED_DATA_DIR, PROJECT_ROOT, get_settings
from src.db.connection import _DEFAULT_ALLOWED_ROOT, execute_readonly_query
from src.llm.client import GroqServiceClient
from src.llm.pipeline import run_analyst_query


BENCHMARK_FILE = Path(__file__).resolve().parent / "benchmark_questions.json"
DEFAULT_EVAL_HISTORY_PATH = PROCESSED_DATA_DIR / "eval_history.json"


@dataclass(frozen=True)
class BenchmarkQuestion:
    """Single gold-standard Text-to-SQL test case."""

    id: str
    category: str
    question: str
    gold_sql: str
    order_sensitive: bool = True


@dataclass(frozen=True)
class EvaluationRunItem:
    """Measured outcome of running one benchmark question on one model."""

    run_id: str
    timestamp: str
    question_id: str
    category: str
    question: str
    model: str
    sql_executed: bool
    correctness: str  # "exact_match" | "partial_match" | "mismatch" | "failed" | "reference_failed"
    generated_sql: Optional[str]
    error_message: Optional[str]
    latency_ms: float
    total_tokens: int
    row_count: int


def _classify_failure(exc: Exception) -> str:
    """Classify a query failure as 'timeout' or 'error' for benchmark reporting.

    Timeouts surface from SQLite as OperationalError('interrupted') via the
    progress-handler abort in db.connection; everything else is a plain error.
    """
    return "timeout" if "interrupt" in str(exc).lower() else "error"


def load_benchmark_questions(path: Optional[Path] = None) -> List[BenchmarkQuestion]:
    """Load curated benchmark questions from JSON."""
    target = path or BENCHMARK_FILE
    data = json.loads(target.read_text(encoding="utf-8"))
    return [BenchmarkQuestion(**item) for item in data]


def _normalize_cell(val: Any) -> Any:
    if isinstance(val, float):
        return round(val, 2)
    if isinstance(val, int) and not isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().lower()
    return val


def _normalize_rows(rows: Sequence[Tuple[Any, ...]]) -> List[Tuple[Any, ...]]:
    normalized: List[Tuple[Any, ...]] = []
    for row in rows:
        norm_row = tuple(_normalize_cell(v) for v in row)
        normalized.append(norm_row)
    return normalized


def compare_result_sets(
    gold_rows: Sequence[Tuple[Any, ...]],
    cand_rows: Sequence[Tuple[Any, ...]],
    order_sensitive: bool = True,
) -> str:
    """Compare SQLite result sets ignoring column aliases and minor float precision."""
    norm_gold = _normalize_rows(gold_rows)
    norm_cand = _normalize_rows(cand_rows)

    if not order_sensitive:
        norm_gold_cmp = sorted(norm_gold, key=lambda r: tuple(str(x) for x in r))
        norm_cand_cmp = sorted(norm_cand, key=lambda r: tuple(str(x) for x in r))
    else:
        norm_gold_cmp = norm_gold
        norm_cand_cmp = norm_cand

    if norm_gold_cmp == norm_cand_cmp:
        return "exact_match"

    # Check numeric/string value containment when LLM includes extra descriptive columns
    if len(norm_gold_cmp) == len(norm_cand_cmp) and len(norm_gold_cmp) > 0:
        row_matches = 0
        for g_row, c_row in zip(norm_gold_cmp, norm_cand_cmp):
            c_set = set(c_row)
            if all(val in c_set for val in g_row):
                row_matches += 1
        if row_matches == len(norm_gold_cmp):
            return "partial_match"

    return "mismatch"


def load_eval_history(history_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Load persisted real evaluation logs; returns [] if no benchmark has run yet."""
    target = history_path or DEFAULT_EVAL_HISTORY_PATH
    if not target.exists():
        return []
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def save_eval_history(records: List[Dict[str, Any]], history_path: Optional[Path] = None) -> None:
    """Persist evaluation logs to JSON outside read-only olist.db."""
    target = history_path or DEFAULT_EVAL_HISTORY_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(records, indent=2), encoding="utf-8")


def run_benchmark(
    models: Optional[Sequence[str]] = None,
    limit_questions: Optional[int] = None,
    db_path: Optional[Path] = None,
    groq_client: Optional[GroqServiceClient] = None,
    history_path: Optional[Path] = None,
    persist: bool = True,
    allowed_root: Any = _DEFAULT_ALLOWED_ROOT,
) -> List[EvaluationRunItem]:
    """Execute curated benchmark questions across requested Groq models."""
    settings = get_settings()
    target_db = Path(db_path) if db_path is not None else settings.db_path
    selected_models = list(models) if models else [settings.groq_model]
    for m in selected_models:
        if m not in CURATED_GROQ_MODELS:
            raise ValueError(f"Unsupported model in benchmark request: {m}")

    questions = load_benchmark_questions()
    if limit_questions is not None and limit_questions > 0:
        questions = questions[:limit_questions]

    client = groq_client or GroqServiceClient()
    run_id = uuid.uuid4().hex[:10]
    timestamp = datetime.now(timezone.utc).isoformat()
    items: List[EvaluationRunItem] = []

    # Cache gold query outputs per question. A failing reference query
    # (e.g. its own timeout) must not abort the whole benchmark: record
    # the failure per question and mark affected items "reference_failed"
    # so they stay distinguishable from generated-query failures.
    gold_cache: Dict[str, List[Tuple[Any, ...]]] = {}
    gold_failures: Dict[str, str] = {}
    for q in questions:
        try:
            gold_res = execute_readonly_query(
                db_path=target_db,
                sql=q.gold_sql,
                max_rows=settings.max_query_rows,
                timeout_seconds=settings.query_timeout_seconds,
                allowed_root=allowed_root,
            )
            gold_cache[q.id] = gold_res.rows
        except Exception as exc:
            gold_failures[q.id] = f"Reference query failed ({_classify_failure(exc)}): {exc}"

    for model_id in selected_models:
        for q in questions:
            try:
                res = run_analyst_query(
                    raw_question=q.question,
                    model=model_id,
                    db_path=target_db,
                    groq_client=client,
                    allowed_root=allowed_root,
                )
                if res.status == "cannot_answer" or res.sql is None:
                    ref_error = gold_failures.get(q.id)
                    items.append(
                        EvaluationRunItem(
                            run_id=run_id,
                            timestamp=timestamp,
                            question_id=q.id,
                            category=q.category,
                            question=q.question,
                            model=model_id,
                            sql_executed=False,
                            correctness="reference_failed" if ref_error else "failed",
                            generated_sql=res.sql,
                            error_message=(
                                f"{ref_error} | Generated query unavailable: {res.answer}"
                                if ref_error
                                else res.answer
                            ),
                            latency_ms=res.total_latency_ms,
                            total_tokens=res.token_usage.total_tokens,
                            row_count=0,
                        )
                    )
                else:
                    ref_error = gold_failures.get(q.id)
                    if ref_error is not None:
                        # No gold result to score against: keep the generated
                        # query's execution/latency metrics, but mark the item
                        # reference_failed instead of guessing correctness.
                        match_status = "reference_failed"
                        item_error: Optional[str] = ref_error
                    else:
                        match_status = compare_result_sets(
                            gold_cache[q.id],
                            res.rows,
                            order_sensitive=q.order_sensitive,
                        )
                        item_error = None
                    items.append(
                        EvaluationRunItem(
                            run_id=run_id,
                            timestamp=timestamp,
                            question_id=q.id,
                            category=q.category,
                            question=q.question,
                            model=model_id,
                            sql_executed=True,
                            correctness=match_status,
                            generated_sql=res.sql,
                            error_message=item_error,
                            latency_ms=res.total_latency_ms,
                            total_tokens=res.token_usage.total_tokens,
                            row_count=res.row_count,
                        )
                    )
            except Exception as exc:
                ref_error = gold_failures.get(q.id)
                gen_error = f"Generated query failed ({_classify_failure(exc)}): {exc}"
                items.append(
                    EvaluationRunItem(
                        run_id=run_id,
                        timestamp=timestamp,
                        question_id=q.id,
                        category=q.category,
                        question=q.question,
                        model=model_id,
                        sql_executed=False,
                        correctness="reference_failed" if ref_error else "failed",
                        generated_sql=None,
                        error_message=f"{ref_error} | {gen_error}" if ref_error else gen_error,
                        latency_ms=0.0,
                        total_tokens=0,
                        row_count=0,
                    )
                )

    if persist:
        existing = load_eval_history(history_path=history_path)
        combined = existing + [asdict(item) for item in items]
        save_eval_history(combined, history_path=history_path)

    return items


def summarize_evaluation_history(
    records: Sequence[Dict[str, Any]],
    model_filter: Optional[str] = None,
    search: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute real aggregate execution %, correctness %, and latency per model."""
    filtered = list(records)
    if model_filter and model_filter != "all":
        filtered = [r for r in filtered if r.get("model") == model_filter]
    if search and search.strip():
        needle = search.strip().lower()
        filtered = [
            r
            for r in filtered
            if needle in str(r.get("question", "")).lower()
            or needle in str(r.get("model", "")).lower()
            or needle in str(r.get("category", "")).lower()
        ]

    total_runs = len(filtered)
    if total_runs == 0:
        return {
            "has_results": False,
            "total_runs": 0,
            "reference_failed_runs": 0,
            "models_evaluated": 0,
            "execution_success_pct": 0.0,
            "correctness_pct": 0.0,
            "avg_latency_ms": 0.0,
            "model_summaries": [],
            "results": [],
        }

    # Benchmark-infrastructure failures (gold/reference query failed). Kept in
    # the denominators above for transparency, but reported separately so
    # model-quality metrics can be interpreted against them.
    ref_failed = sum(1 for r in filtered if r.get("correctness") == "reference_failed")
    exec_ok = sum(1 for r in filtered if r.get("sql_executed"))
    correct_ok = sum(1 for r in filtered if r.get("correctness") in ("exact_match", "partial_match"))
    latencies = [float(r.get("latency_ms", 0.0)) for r in filtered if float(r.get("latency_ms", 0.0)) > 0]
    avg_latency = round(sum(latencies) / len(latencies), 1) if latencies else 0.0

    by_model: Dict[str, List[Dict[str, Any]]] = {}
    for r in filtered:
        by_model.setdefault(str(r.get("model", "unknown")), []).append(r)

    model_summaries: List[Dict[str, Any]] = []
    for model_name, m_rows in by_model.items():
        m_total = len(m_rows)
        m_exec = sum(1 for r in m_rows if r.get("sql_executed"))
        m_exact = sum(1 for r in m_rows if r.get("correctness") == "exact_match")
        m_corr = sum(1 for r in m_rows if r.get("correctness") in ("exact_match", "partial_match"))
        m_ref_failed = sum(1 for r in m_rows if r.get("correctness") == "reference_failed")
        m_lats = [float(r.get("latency_ms", 0.0)) for r in m_rows if float(r.get("latency_ms", 0.0)) > 0]
        m_toks = [int(r.get("total_tokens", 0)) for r in m_rows]
        model_summaries.append(
            {
                "model": model_name,
                "runs": m_total,
                "reference_failed_runs": m_ref_failed,
                "execution_success_pct": round((m_exec / m_total) * 100.0, 1),
                "exact_match_pct": round((m_exact / m_total) * 100.0, 1),
                "correctness_pct": round((m_corr / m_total) * 100.0, 1),
                "avg_latency_ms": round(sum(m_lats) / len(m_lats), 1) if m_lats else 0.0,
                "avg_tokens": round(sum(m_toks) / m_total, 1),
            }
        )

    model_summaries.sort(key=lambda s: (s["correctness_pct"], s["execution_success_pct"]), reverse=True)

    return {
        "has_results": True,
        "total_runs": total_runs,
        "reference_failed_runs": ref_failed,
        "models_evaluated": len(by_model),
        "execution_success_pct": round((exec_ok / total_runs) * 100.0, 1),
        "correctness_pct": round((correct_ok / total_runs) * 100.0, 1),
        "avg_latency_ms": avg_latency,
        "model_summaries": model_summaries,
        "results": list(reversed(filtered)),
    }


def export_evaluation_csv(records: Sequence[Dict[str, Any]]) -> str:
    """Serialize real evaluation results to CSV text."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "run_id",
            "timestamp",
            "question_id",
            "category",
            "question",
            "model",
            "sql_executed",
            "correctness",
            "latency_ms",
            "total_tokens",
            "row_count",
            "generated_sql",
            "error_message",
        ]
    )
    for r in records:
        writer.writerow(
            [
                r.get("run_id", ""),
                r.get("timestamp", ""),
                r.get("question_id", ""),
                r.get("category", ""),
                r.get("question", ""),
                r.get("model", ""),
                r.get("sql_executed", False),
                r.get("correctness", ""),
                r.get("latency_ms", 0.0),
                r.get("total_tokens", 0),
                r.get("row_count", 0),
                r.get("generated_sql", ""),
                r.get("error_message", ""),
            ]
        )
    return buf.getvalue()
