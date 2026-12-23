"""Rebuilt adapter for the project's preserved React API contract. Run via run_private.py."""

import csv
import json
import sqlite3
from datetime import date
from io import StringIO
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from jsonschema import Draft202012Validator, FormatChecker

from . import (
    ROOT,
    analytics,
    benchmark,
    history,
    insights,
    investigate,
    scenarios,
    trend,
)
from .analyst import DEFAULT, Analyst

CONTRACT = json.loads((ROOT / "frontend" / "openapi.json").read_text(encoding="utf-8"))
PREFIX = "/api/v1"


def checked(model, body):
    schema = {
        "components": CONTRACT["components"],
        "$ref": "#/components/schemas/" + model,
    }
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    error = next(validator.iter_errors(body), None)
    if error:
        where = ".".join(map(str, error.path)) or model
        raise HTTPException(
            422, f"Check {where}. The input did not match the expected format."
        )
    return body


def csv_export(data, name):
    """Flatten nested API metrics into a path/value CSV for spreadsheet review."""
    buffer = StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["metric", "value"])

    def flatten(obj, key):
        if isinstance(obj, dict):
            for k, v in obj.items():
                flatten(v, f"{key}.{k}" if key else k)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                flatten(v, f"{key}[{i}]")
        else:
            if isinstance(obj, str) and obj.lstrip().startswith(("=", "+", "-", "@")):
                obj = "'" + obj
            writer.writerow([key, obj])

    flatten(data, "")
    return Response(
        buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
    )


def create_app(path: Path, journal: Path, key=None, transport=None):
    app = FastAPI(
        title="Olist rebuilt local backend",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    ai = Analyst(path, key, transport)

    def read(fn, *args):
        with analytics.connect(path) as db:
            return fn(db, *args)

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(sqlite3.Error)
    async def unavailable(request, exc):
        return JSONResponse(
            {
                "detail": "Database operation failed. Check the CSV import and local storage."
            },
            status_code=503,
        )

    @app.get(PREFIX + "/health")
    def health():
        with analytics.connect(path) as db:
            counts = {
                k: analytics.value(db, f"SELECT count(*) FROM {k}")
                for k in (
                    "orders",
                    "buyers",
                    "items",
                    "products",
                    "reviews",
                    "payments",
                )
            }
        return {
            "status": "ok",
            "db_ready": True,
            "db_size_mb": path.stat().st_size / 1048576,
            "table_counts": counts,
            "default_model": DEFAULT,
            "groq_configured": bool(key),
        }

    @app.get(PREFIX + "/models")
    def models():
        return ai.models()

    @app.get(PREFIX + "/overview")
    def overview(date_range: str = "all", region: str = "all", category: str = "all"):
        return read(analytics.overview, date_range, region, category)

    @app.get(PREFIX + "/overview/export")
    def overview_export(
        date_range: str = "all", region: str = "all", category: str = "all"
    ):
        return csv_export(overview(date_range, region, category), "overview")

    @app.get(PREFIX + "/analytics/summary")
    def summary(date_range: str = "all", region: str = "all"):
        return read(analytics.analytics, date_range, region)

    @app.get(PREFIX + "/analytics/export")
    def analytics_export(
        dimension: str = "all", date_range: str = "all", region: str = "all"
    ):
        data = summary(date_range, region)
        if dimension != "all":
            if dimension not in data:
                raise ValueError("Unknown analytics dimension.")
            data = {dimension: data[dimension]}
        return csv_export(data, "analytics")

    @app.post(PREFIX + "/analyst/query")
    def ask(body: dict):
        checked("AnalystQueryRequest", body)
        return ai.ask(body["question"], body.get("model"))

    evaluation = PREFIX + "/evaluation/benchmark"

    @app.post(evaluation + "/run")
    def evaluate(body: dict):
        return benchmark.run(ai, journal, checked("BenchmarkRunRequest", body))

    @app.get(evaluation + "/results")
    def results(model: str = "", search: str = ""):
        return benchmark.summary(history.saved_runs(journal, model, search))

    @app.get(evaluation + "/export")
    def export(model: str = "", search: str = ""):
        return csv_export(results(model, search), "evaluation")

    analysis = PREFIX + "/intelligence"

    @app.get(analysis + "/center")
    def center(limit: int = Query(10, ge=1, le=100)):
        return read(investigate.center, limit)

    @app.get(analysis + "/forecast")
    def forecast():
        return read(trend.forecast)

    @app.get(analysis + "/customers")
    def customers():
        return read(insights.customers)

    @app.get(analysis + "/sellers")
    def sellers(limit: int = Query(10, ge=1, le=100)):
        return read(insights.sellers, limit)

    @app.get(analysis + "/delivery-risk")
    def delivery():
        return read(insights.delivery)

    @app.get(analysis + "/replay")
    def replay(cutoff: date | None = None):
        return read(trend.replay, cutoff)

    @app.post(analysis + "/simulate")
    def simulate(body: dict):
        return scenarios.compare(checked("Scenario", body))

    @app.post(analysis + "/convert")
    def convert(body: dict):
        return scenarios.convert(checked("Conversion", body))

    @app.post(analysis + "/optimize")
    def optimize(body: dict):
        return scenarios.optimize(checked("Optimize", body))

    @app.post(analysis + "/agent")
    def route(body: dict):
        return read(investigate.agent, checked("AgentRequest", body))

    @app.post(analysis + "/investigate")
    def investigation(body: dict):
        report = read(investigate.investigate, checked("InvestigationRequest", body))
        if body.get("save"):
            report["memory_id"] = history.remember(journal, report)
        return report

    @app.get(analysis + "/memory")
    def memory(limit: int = Query(20, ge=1, le=100)):
        return history.records(journal, limit)

    @app.post(analysis + "/memory/{memory_id}/decisions", status_code=204)
    def decisions(memory_id: str, body: dict):
        if not history.decide(journal, memory_id, checked("Decision", body)):
            raise HTTPException(404, "Saved report not found.")
        return Response(status_code=204)

    return app
