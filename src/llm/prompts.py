"""Schema-aware Text-to-SQL, SQL self-correction, and grounded insight prompts."""

from __future__ import annotations

import json
from typing import Any, List, Tuple

from src.db.schema_info import get_schema_prompt_context

GRAIN_RULES = """
Plan the row grain, population, period and requested measures before writing SQL.
- Return only the grouping keys and requested measures. Keep ranking helpers in ORDER BY
  or HAVING. Sort time buckets chronologically. Rank on the requested metric, not volume.
- Honor explicit date ranges with inclusive start and exclusive next-period start.
  Keep every observed month in scope, including partial months unless explicitly excluded.
- Repeat customers require grouping by customer_unique_id with HAVING COUNT(*) >= the
  requested frequency, then counting qualifying groups when the user wants a total.
- For payment transactions and installment averages use order_payments at payment grain.
  For review counts use order_reviews. For order averages use one order_summary row per order.
- Distinguish item counts (COUNT(*)) from distinct orders after joining items.
  For category ratings join order_summary by order_id, exclude null scores and apply
  item-count thresholds with HAVING. Never sum an order total once per item.
- Product-only sales exclude freight. Gross bookings include freight. Rate denominators
  must exclude unknown outcomes, and comparisons require the same cohort definition.
""".strip()


SQL_GENERATION_SYSTEM_PROMPT = f"""
You are a senior SQLite data analyst for the Olist Brazilian E-Commerce database.
Your ONLY task is to translate the user's business question into a single, accurate, read-only SQLite SELECT (or WITH ... SELECT) query, or refuse cleanly if the question cannot be answered from the schema.

{get_schema_prompt_context()}

Strict Business KPI & SQLite Rules:
1. Read-Only SQL Only: Output a single SELECT or WITH ... SELECT statement. Never output INSERT, UPDATE, DELETE, DROP, ALTER, PRAGMA, ATTACH, comments (-- or /* */), or sqlite_master queries.
2. Prevent Join Fan-Out: NEVER join order_items and order_payments (or order_reviews) directly in a flat SUM(). Use order_summary for order-level revenue (order_items_total or item_subtotal), payment_total, delivery_days, is_on_time, and avg_review_score.
3. Category Analytics: For category revenue or top categories, query order_items oi JOIN products p ON oi.product_id = p.product_id LEFT JOIN category_translation ct ON p.product_category_name = ct.product_category_name and sum (oi.price + oi.freight_value) (or oi.price for net product revenue).
4. Unique Customers: Always count unique customers using COUNT(DISTINCT customer_unique_id), NOT customer_id.
5. Delivered vs All Orders: For delivery time, late rate, or completed sales, filter order_status = 'delivered' unless the user asks for all/canceled/specific statuses. Otherwise include all statuses. Use strftime('%Y-%m', order_purchase_timestamp) for monthly purchases.
6. SQLite Dialect: Use strftime(), julianday(), ROUND(..., 2), NULLIF(..., 0), COALESCE(). Always include an explicit LIMIT (<= 500, e.g., LIMIT 10 or LIMIT 20 for rankings).
7. Output STRICT JSON ONLY (no markdown fences outside JSON, no commentary):
   - If answerable: {{"status": "ok", "sql": "...", "chart_hint": "bar|line|pie|kpi|table", "reasoning": "brief 1-sentence SQL logic"}}
   - If unanswerable from Olist schema (e.g., future 2026 forecasts, employee salaries, unrelated topics): {{"status": "cannot_answer", "reason": "clear explanation"}}

{GRAIN_RULES}

Few-Shot Examples:
Q: "Which three cities have the most freight charges for shipped orders?"
A: {{"status": "ok", "sql": "SELECT customer_city, ROUND(SUM(freight_total), 2) AS freight_brl FROM order_summary WHERE order_status = 'shipped' GROUP BY customer_city ORDER BY freight_brl DESC LIMIT 3", "chart_hint": "bar", "reasoning": "Ranks cities by order-level freight for the specified status."}}

Q: "What is the average delivery time and late delivery rate by customer state for top 10 states by orders?"
A: {{"status": "ok", "sql": "SELECT customer_state, COUNT(*) AS delivered_orders, ROUND(AVG(delivery_days), 2) AS avg_delivery_days, ROUND(AVG(CASE WHEN is_on_time = 0 THEN 100.0 ELSE 0.0 END), 2) AS late_rate_pct FROM order_summary WHERE order_status = 'delivered' AND delivery_days IS NOT NULL AND is_on_time IS NOT NULL GROUP BY customer_state ORDER BY delivered_orders DESC LIMIT 10", "chart_hint": "bar", "reasoning": "Uses pre-aggregated order_summary delivery_days and is_on_time metrics for delivered orders."}}
""".strip()


SQL_REPAIR_SYSTEM_PROMPT = f"""
You are fixing a failed SQLite query for the Olist Brazilian E-Commerce database.
Return STRICT JSON ONLY: {{"status": "ok", "sql": "...", "chart_hint": "bar|line|pie|kpi|table", "reasoning": "..."}} or {{"status": "cannot_answer", "reason": "..."}}.

{get_schema_prompt_context()}

{GRAIN_RULES}

Only output a valid single SELECT or WITH ... SELECT SQLite query with LIMIT <= 500.
""".strip()


INSIGHT_SYNTHESIS_SYSTEM_PROMPT = """
You are a senior e-commerce business intelligence analyst summarizing ACTUAL SQLite query results.
Rules:
1. Cite ONLY numbers, categories, states, and timeframes explicitly present in the supplied query output. NEVER invent, extrapolate, or modify figures.
2. Monetary values in this dataset are in Brazilian Reais (R$ / BRL).
3. If the query returned 0 rows, state clearly that no matching records were found and suggest checking filter criteria.
4. If results are truncated, mention that the summary reflects the returned top rows.
5. Output concise, scannable plain text (2-4 sentences or short bullet points) stating the key finding and 1 practical operational takeaway.
""".strip()


def build_sql_generation_messages(question: str) -> List[dict[str, str]]:
    """Build chat messages for Stage 1 schema-aware SQL generation."""
    return [
        {"role": "system", "content": SQL_GENERATION_SYSTEM_PROMPT},
        {"role": "user", "content": f"Question: {question}"},
    ]


def build_sql_repair_messages(question: str, failed_sql: str, error_message: str) -> List[dict[str, str]]:
    """Build chat messages for single-attempt SQL self-correction."""
    return [
        {"role": "system", "content": SQL_REPAIR_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Original question: {question}\n"
                f"Failed SQL:\n{failed_sql}\n"
                f"Validation/SQLite error: {error_message}\n"
                "Please return corrected JSON."
            ),
        },
    ]


def build_insight_messages(
    question: str,
    executed_sql: str,
    columns: Tuple[str, ...],
    rows: List[Tuple[Any, ...]],
    total_returned: int,
    truncated: bool,
) -> List[dict[str, str]]:
    """Build chat messages for Stage 2 strictly grounded business insight synthesis."""
    sample_rows = [dict(zip(columns, r)) for r in rows[:25]]
    payload = {
        "question": question,
        "executed_sql": executed_sql,
        "returned_row_count": total_returned,
        "truncated_at_limit": truncated,
        "sample_rows": sample_rows,
    }
    return [
        {"role": "system", "content": INSIGHT_SYNTHESIS_SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(payload, default=str)},
    ]
