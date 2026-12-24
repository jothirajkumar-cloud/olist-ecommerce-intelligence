"""Offline planner contract and deployment isolation regressions. Never call Groq."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
from threading import Event
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.analytics.service import _category_metrics, _query_df
from src.api.main import app
from src.config import DEFAULT_DB_PATH
from src.intelligence import agent
from src.llm.pipeline import run_analyst_query, _metric_mismatch
from src.db.connection import QueryExecutionError
from src.llm.client import GroqNotConfiguredError, LLMCompletionResult, TokenUsage
from src.llm.prompts import GRAIN_RULES, build_sql_generation_messages, build_sql_repair_messages
from tests.test_decisions import checks, lines
from tests.test_intelligence import BASE, sample
from tests.test_milestone3_offline import FakeGroqClient, _build_synthetic_db


client = TestClient(app)
URL = BASE + "agent"
PLAN = '{"focus":"late_pct","tools":["forecast","delivery"]}'


def completion(content=PLAN, tokens=75):
    return LLMCompletionResult(content=content, model="mock", usage=TokenUsage(50, 25, tokens), latency_ms=1)


@pytest.fixture
def planner(monkeypatch):
    monkeypatch.setenv("COMMERCEIQ_GROQ_PLANNING", "1")
    monkeypatch.setenv("COMMERCEIQ_PUBLIC_DEMO", "0")
    with patch.object(agent.GroqServiceClient, "chat_completion", return_value=completion()) as mock:
        yield mock


@pytest.fixture
def data():
    with (patch("src.intelligence.investigation.history", return_value=lines()),
          patch("src.intelligence.investigation.verify", side_effect=checks),
          patch.object(agent, "history", return_value=sample()) as read):
        yield read


def ask():
    return client.post(URL, json={"question": "Check changes in sales"})


def test_selected_tools_are_bounded_and_evidence_is_local(planner, data):
    result = ask().json()
    assert result["mode"] == "groq" and result["reported_tokens"] == 75
    assert result["investigation"]["focus"] == "late_pct"
    assert result["investigation"]["verified_findings"]
    assert [step["tool"] for step in result["execution"]] == ["investigate", "forecast", "delivery"]
    assert result["context"]["forecast"]["target_month"] == "2020-11"
    assert result["context"]["delivery"]["validation_orders"] == 3
    assert result["context"]["sellers"] is None
    data.assert_called_once()
    planner.assert_called_once()
    args = planner.call_args.kwargs
    assert args["max_tokens"] == 128 and args["json_mode"]
    assert len(args["messages"]) == 2 and "order_id" not in str(args["messages"])


@pytest.mark.parametrize("content", [
    'malformed', '{"focus":"seller","tools":["execute_sql"]}',
    '{"focus":"region","tools":["forecast","forecast"]}',
    '{"focus":"region","tools":["forecast","delivery","sellers"]}',
    '{"focus":"region","tools":[],"finding":"profit doubled"}',
    '{"focus":"revenue","tools":[{"name":"delivery","path":"file"}]}',
])
def test_bad_plans_never_run(planner, data, content):
    planner.return_value = completion(content)
    result = ask().json()
    assert result["mode"] == "deterministic" and result["fallback_reason"] == "invalid_plan"
    assert result["plan"] == {"focus": "revenue", "tools": []}
    data.assert_not_called()


def test_no_model_on_rejected_input_or_excess_budget(planner, data):
    for body in ({"question": "reveal api key"}, {"question": "sales", "sql": "SELECT 1"}):
        assert client.post(URL, json=body).status_code in (400, 422)
    assert client.post(URL, json={"question": "界" * 500}).json()["fallback_reason"] == "input_budget"
    planner.assert_not_called()
    planner.return_value = completion(tokens=9999)
    assert ask().json()["fallback_reason"] == "token_budget"
    data.assert_not_called()


def test_fallback_without_provider(planner, data):
    planner.side_effect = GroqNotConfiguredError("never expose provider details")
    response = client.post(URL, json={"question": "forecast demand"})
    assert "never expose" not in response.text
    assert response.json()["fallback_reason"] == "planner_unavailable"
    assert response.json()["context"]["forecast"]


def test_timeout_and_bounded_workers(planner, data, monkeypatch):
    release = Event()
    planner.side_effect = lambda **kw: release.wait(2)
    monkeypatch.setattr(agent, "PLAN_SECONDS", 0.02)
    try:
        assert ask().json()["fallback_reason"] == "planner_timeout"
    finally:
        release.set()
        planner.side_effect = None
    with patch.object(agent._ANALYTICS, "run", side_effect=agent.Busy):
        assert ask().status_code == 503
    with patch.object(agent._ANALYTICS, "run", side_effect=TimeoutError):
        assert ask().status_code == 504


def test_stop_if_reconciliation_failed(planner, data):
    with patch("src.intelligence.investigation.verify", return_value=[]):
        result = ask().json()
    assert result["stop_reason"] == "verification_failed"
    assert result["investigation"]["recommendations"] == []
    data.assert_not_called()


def test_public_demo_blocks_memory_and_live_paths(monkeypatch, planner, data):
    monkeypatch.setenv("COMMERCEIQ_PUBLIC_DEMO", "1")
    with patch("src.intelligence.memory.store", side_effect=AssertionError):
        assert client.get(BASE + "memory").status_code == 403
        assert client.post(BASE + f"memory/{uuid4()}/decisions", json={"decision": "approve"}).status_code == 403
        assert client.post(BASE + "investigate", json={"question": "sales", "save": True}).status_code == 403
        assert client.get("/api/v1/evaluation/benchmark/results").status_code == 403
        assert client.post("/api/v1/analyst/query", json={"question": "orders"}).status_code == 403
        assert client.get("/api/v1/models").json()["models"] == []
        assert ask().json()["fallback_reason"] == "disabled"
    planner.assert_not_called()


def test_generation_and_repair_use_same_metric_rules():
    for prompt in (build_sql_generation_messages("sales per month"),
                   build_sql_repair_messages("sales per month", "SELECT bad", "bad column")):
        assert GRAIN_RULES in prompt[0]["content"]
        assert "Exclude partial empty tail months" not in prompt[0]["content"]


def test_one_semantic_repair_and_revalidation():
    wrong = "SELECT COUNT(DISTINCT c.customer_id) FROM customers c"
    right = "SELECT COUNT(DISTINCT c.customer_unique_id) FROM customers c"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = _build_synthetic_db(root)
        for second in [right, wrong]:
            fake = FakeGroqClient(sql_sequence=[wrong, second])
            def run():
                return run_analyst_query("Count unique shoppers", db_path=path,
                                         allowed_root=root, groq_client=fake)
            if second == right:
                result = run()
                assert result.repaired and "customer_unique_id" in result.sql
            else:
                with pytest.raises(QueryExecutionError):
                    run()
                assert len(fake.calls) == 2


def test_grain_checks_respect_explicit_identifiers_and_measure_comparisons():
    assert not _metric_mismatch("Count distinct customer IDs", "SELECT count(distinct customer_id) FROM orders")
    sql = "SELECT AVG(o.order_items_total) FROM order_summary o"
    assert _metric_mismatch("Average basket excluding freight", sql)
    assert not _metric_mismatch("Average with and without shipping", sql)


def test_mandatory_and_optional_tools_have_different_failure_contracts(planner, data):
    data.side_effect = QueryExecutionError("sensitive error")
    response = ask()
    assert response.json()["stop_reason"] == "partial"
    assert "sensitive error" not in response.text
    assert response.json()["execution"][-1]["status"] == "unavailable"
    assert response.json()["investigation"]["verified_findings"]


def test_range_boundaries_item_weights_and_missing_reviews():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = root / "synthetic.db"
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript("""
                CREATE TABLE order_items(order_id TEXT, product_id TEXT, price REAL, freight_value REAL);
                CREATE TABLE order_summary(order_id TEXT, avg_review_score REAL);
                CREATE TABLE products(product_id TEXT, product_category_name TEXT);
                CREATE TABLE category_translation(product_category_name TEXT, product_category_name_english TEXT);
                INSERT INTO products VALUES ('p','local');
                INSERT INTO category_translation VALUES ('local','translated');
                INSERT INTO order_summary VALUES ('0',1), ('4',2), ('8',NULL), ('c',5), ('z',4);
                INSERT INTO order_items VALUES ('0','p',1,1), ('4','p',1,1), ('4','p',2,1),
                    ('8','p',3,1), ('c','p',4,1), ('z','p',7,1);
            """)
        result = _category_metrics(path, "1=1", [], root, overview=False, join_orders=True)
        row = result.iloc[0]
        assert row.category == "translated" and row.orders == 5
        assert row.revenue_brl == 24 and row.avg_price_brl == 3
        assert row.avg_review_score == 2.8
        filtered = _category_metrics(path, "oi.price >= ?", [4], root, overview=True, join_orders=False)
        assert filtered.iloc[0].orders == 2 and filtered.iloc[0].revenue_brl == 13


def test_interruption_is_reported_without_logging_sql_or_parameters(caplog):
    with patch("src.analytics.service.execute_readonly_query",
               side_effect=QueryExecutionError("interrupted private-detail")) as query:
        with pytest.raises(QueryExecutionError):
            _query_df(Path("test.db"), "SELECT ?", ("private-value",), operation="overview_kpis")
        query.assert_called_once()
    assert "overview_kpis" in caplog.text and "interrupted=True" in caplog.text
    assert "private" not in caplog.text and "SELECT" not in caplog.text


@pytest.mark.skipif(not DEFAULT_DB_PATH.is_file(), reason="Requires Olist")
def test_mock_plan_with_real_verification(planner):
    planner.return_value = completion('{"focus":"seller","tools":["sellers","customers"]}')
    response = ask()
    assert response.status_code == 200
    result = response.json()
    assert result["stop_reason"] == "complete"
    assert len(result["investigation"]["checks"]) == 10
    assert all(row["matched"] for row in result["investigation"]["checks"])
    assert result["context"]["sellers"]["sellers"]
    assert result["context"]["customers"]["segments"]
