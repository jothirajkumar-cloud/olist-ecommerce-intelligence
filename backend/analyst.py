"""Optional Groq Text-to-SQL for the private portal. The model never receives result rows."""

import re
import sqlite3
from math import isfinite
from time import perf_counter

import httpx
from fastapi import HTTPException

from .analytics import connect

BASE = "https://api.groq.com/openai/v1"
DEFAULT = "openai/gpt-oss-20b"
MODELS = {DEFAULT: "OpenAI GPT-OSS 20B", "openai/gpt-oss-120b": "OpenAI GPT-OSS 120B"}
PROMPT = """Return one read-only SQLite SELECT, no prose, code fences or explanation.
For an unsupported request reply UNSUPPORTED. Never invent columns or data.
Only these three tables exist. Query one table at a time.
sales(month, state, region, status, bookings_brl, price_brl, freight_brl, units, late, delivery_days)
has one row per order. Month is YYYY-MM by purchase date. State is its Brazilian abbreviation.
late is 0/1 for measured deliveries and NULL otherwise. Delivery days are numeric.
categories(month, category, status, bookings_brl, units, orders) groups order lines per month/category/status.
frequencies(order_count, buyers) gives buyer counts by number of orders, across all dates.
Gross bookings and revenue including freight are bookings_brl across all statuses unless specified.
Delivered revenue uses status='delivered'. Cancellations have status='canceled'.
Round money to two decimals, percentages on the 0 to 100 scale to two decimals.
Use clear aliases. Honor requested columns, order and limits. Break ties alphabetically.
Allowed functions: count, sum, avg, min, max, round, coalesce, nullif, abs, substr, lower, upper, strftime."""
TABLES = {"sales", "categories", "frequencies"}
FUNCTIONS = {
    "count",
    "sum",
    "avg",
    "min",
    "max",
    "round",
    "coalesce",
    "nullif",
    "abs",
    "substr",
    "lower",
    "upper",
    "strftime",
    "like",
}


def authorize(action, arg1, arg2, database, source):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and arg1 in TABLES and database in ("main", None):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() in FUNCTIONS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def execute(path, sql):
    """Use a new connection for each SELECT. No raw SQL endpoint is exposed."""
    if not re.match(r"(?i)^select\b", sql.strip()) or len(sql) > 4096:
        raise ValueError("Only a short SELECT is supported.")
    with connect(path) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA temp_store=MEMORY")
        for limit, n in [
            (sqlite3.SQLITE_LIMIT_LENGTH, 16384),
            (sqlite3.SQLITE_LIMIT_COLUMN, 24),
            (sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 32),
            (sqlite3.SQLITE_LIMIT_COMPOUND_SELECT, 1),
        ]:
            db.setlimit(limit, n)
        db.set_authorizer(authorize)
        stop = perf_counter() + 3
        db.set_progress_handler(lambda: int(perf_counter() > stop), 10000)
        cur = db.execute(sql)
        columns = [f[0] for f in cur.description]
        result = [list(x) for x in cur.fetchmany(101)]
        if any(
            isinstance(x, bytes) or (isinstance(x, float) and not isfinite(x))
            for row in result
            for x in row
        ):
            raise ValueError("Use finite, printable results.")
        return columns, result[:100], len(result) > 100


def describe(cols, rows):
    def show(k, v):
        if v is None:
            return "unavailable"
        if isinstance(v, (int, float)) and k.lower().endswith("_brl"):
            return f"R$ {v:,.2f}"
        return str(v)

    return "\n".join(
        " · ".join(k.replace("_", " ") + " = " + show(k, v) for k, v in zip(cols, r))
        for r in rows[:5]
    )


class Analyst:
    def __init__(self, path, key=None, transport=None):
        self.path, self.key, self.transport = path, key, transport
        self.verified = {}

    def request(self, path, body=None):
        if not self.key:
            raise HTTPException(
                503,
                "Groq is disabled. Use the local opt-in launcher for live questions.",
            )
        try:
            with httpx.Client(
                transport=self.transport, timeout=30, trust_env=False
            ) as client:
                response = client.request(
                    "GET" if body is None else "POST",
                    BASE + path,
                    json=body,
                    headers={"Authorization": "Bearer " + self.key},
                )
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(
                502,
                "Groq request failed. Check network, key, account access and limits.",
            ) from exc

    def models(self):
        status = "Live questions disabled"
        if self.key:
            try:
                catalog = self.request("/models")["data"]
                self.verified = {
                    x["id"]: x
                    for x in catalog
                    if x["id"] in MODELS and x.get("active", True)
                }
                status = (
                    "Verified" if self.verified else "No supported models available"
                )
            except (HTTPException, KeyError, TypeError):
                self.verified = {}
                status = "Could not verify model access"
        return {
            "default_model": DEFAULT,
            "account_verified": bool(self.verified),
            "verification_status": status,
            "models": [
                {
                    "id": k,
                    "label": label,
                    "context_window": self.verified.get(k, {}).get("context_window")
                    or 0,
                    "recommended_for": "SQL analysis",
                    "account_verified": k in self.verified,
                    "availability_note": status,
                }
                for k, label in MODELS.items()
            ],
        }

    def ask(self, question, model=None):
        model = model or DEFAULT
        if model not in MODELS:
            raise ValueError("Select a supported model.")
        if model not in self.verified:
            self.models()
        if model not in self.verified:
            raise HTTPException(
                503, "Live model access has not been verified. Check local setup."
            )
        start = perf_counter()
        data = self.request(
            "/chat/completions",
            {
                "model": model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": PROMPT},
                    {"role": "user", "content": question},
                ],
            },
        )
        generated = perf_counter()
        try:
            sql = data["choices"][0]["message"]["content"].strip()
            usage = {
                k: int(data["usage"][k])
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            }
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
            raise HTTPException(
                502, "Groq did not return SQL and token usage in the expected format."
            ) from exc
        sql = re.sub(
            r"^\x60{3}(?:sql|sqlite)?\s*|\s*\x60{3}$", "", sql, flags=re.IGNORECASE
        ).strip()
        result = {
            "question": question,
            "model_used": model,
            "token_usage": usage,
            "sql": sql,
            "llm_latency_ms": (generated - start) * 1000,
            "repaired": False,
        }
        try:
            cols, rows, truncated = execute(self.path, sql)
        except (ValueError, sqlite3.Error, OverflowError):
            result.update(
                status="cannot_answer",
                columns=[],
                rows=[],
                row_count=0,
                truncated=False,
                answer="The query was unsupported or could not run on the reporting tables. Try another question.",
            )
        else:
            result.update(
                columns=cols,
                rows=rows,
                row_count=len(rows),
                truncated=truncated,
                status="ok" if rows else "empty",
                answer=describe(cols, rows) or "No matching rows.",
                reasoning="Computed locally from the displayed SQL. Review filters and denominators before relying on it.",
            )
            if (
                len(cols) > 1
                and len(rows) > 1
                and all(isinstance(r[1], (float, int)) for r in rows)
            ):
                result["chart"] = {
                    "chart_type": "bar",
                    "x_key": cols[0],
                    "y_keys": [cols[1]],
                    "title": cols[1].replace("_", " ").title(),
                    "reason": "Grouped numeric values.",
                }
        result.update(
            total_latency_ms=(perf_counter() - start) * 1000,
            sql_latency_ms=(perf_counter() - generated) * 1000,
        )
        return result
