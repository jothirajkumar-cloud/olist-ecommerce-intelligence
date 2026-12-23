"""New, local benchmark. Compare ordered values independently of model column aliases."""

from statistics import mean
from uuid import uuid4

from .analyst import execute
from .analytics import pct
from .history import save_run
from .investigate import now

# This is a rebuilt question bank. No saved public result is counted as a new run.
QUESTIONS = [
    (
        "Which top 5 product categories generate the highest total revenue including freight?",
        "SELECT category,round(sum(bookings_brl),2) FROM categories GROUP BY category ORDER BY 2 DESC,1 LIMIT 5",
    ),
    ("Count all orders across all dates and statuses.", "SELECT count(*) FROM sales"),
    (
        "What are gross bookings across all orders?",
        "SELECT round(sum(bookings_brl),2) FROM sales",
    ),
    (
        "Which three states lead by gross bookings? Return state and amount.",
        "SELECT state,round(sum(bookings_brl),2) FROM sales GROUP BY state ORDER BY 2 DESC,1 LIMIT 3",
    ),
    (
        "Return purchase month and delivered revenue including freight for the highest delivered revenue month.",
        "SELECT month,round(sum(bookings_brl),2) FROM sales WHERE status='delivered' GROUP BY month ORDER BY 2 DESC,1 LIMIT 1",
    ),
    ("Count delivered orders.", "SELECT count(*) FROM sales WHERE status='delivered'"),
    (
        "How many unique buyers placed multiple orders?",
        "SELECT sum(buyers) FROM frequencies WHERE order_count>1",
    ),
    (
        "What is the total freight amount across all orders?",
        "SELECT round(sum(freight_brl),2) FROM sales",
    ),
    (
        "How many orders were purchased in November 2017?",
        "SELECT count(*) FROM sales WHERE month='2017-11'",
    ),
    (
        "Count canceled orders across all dates.",
        "SELECT count(*) FROM sales WHERE status='canceled'",
    ),
    (
        "How many states have at least one order?",
        "SELECT count(distinct state) FROM sales",
    ),
    ("Count measured late deliveries.", "SELECT count(*) FROM sales WHERE late=1"),
    (
        "Which five categories sold the most units? Return category and units descending.",
        "SELECT category,sum(units) FROM categories GROUP BY category ORDER BY 2 DESC,1 LIMIT 5",
    ),
    (
        "What is the average gross booking value per order?",
        "SELECT round(avg(bookings_brl),2) FROM sales",
    ),
    (
        "List each region and its order count in alphabetical order by region.",
        "SELECT region,count(*) FROM sales GROUP BY region ORDER BY 1",
    ),
]


def stats(runs):
    n = len(runs)
    return {
        "execution_success_pct": pct(sum(x["sql_executed"] for x in runs), n),
        "correctness_pct": pct(sum(x["correctness"] == "exact_match" for x in runs), n),
        "avg_latency_ms": mean(x["latency_ms"] for x in runs) if n else 0,
    }


def summary(runs):
    models = []
    for name in sorted({r["model"] for r in runs}):
        group = [r for r in runs if r["model"] == name]
        info = stats(group)
        models.append(
            dict(
                model=name,
                runs=len(group),
                avg_tokens=mean(x["total_tokens"] for x in group),
                reference_failed_runs=0,
                exact_match_pct=info["correctness_pct"],
                **info,
            )
        )
    return dict(
        has_results=bool(runs),
        total_runs=len(runs),
        reference_failed_runs=0,
        models_evaluated=len(models),
        **stats(runs),
        model_summaries=models,
        results=runs,
    )


def run(analyst, history, payload):
    models = payload.get("models") or []
    n = payload.get("limit_questions")
    if len(models) != 1 or type(n) != int or not 1 <= n <= len(QUESTIONS):
        raise ValueError("Select one model and an explicit question count.")
    runs = []
    for i, (question, reference) in enumerate(QUESTIONS[:n], 1):
        expected = execute(analyst.path, reference)[1]
        result = analyst.ask(question, models[0])
        success = result["status"] in ("ok", "empty")
        matched = success and not result["truncated"] and result["rows"] == expected
        entry = {
            "run_id": uuid4().hex,
            "timestamp": now(),
            "question_id": f"rebuilt_{i:02d}",
            "question": question,
            "model": models[0],
            "sql_executed": success,
            "correctness": "exact_match" if matched else "mismatch",
            "generated_sql": result["sql"],
            "error_message": None if success else result["answer"],
            "latency_ms": result["total_latency_ms"],
            "total_tokens": result["token_usage"]["total_tokens"],
            "row_count": result["row_count"],
        }
        save_run(history, entry)
        runs.append(entry)
    return summary(runs)
