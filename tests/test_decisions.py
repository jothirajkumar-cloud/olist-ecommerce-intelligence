from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.config import DEFAULT_DB_PATH, PROJECT_ROOT
from src.intelligence import memory
from src.intelligence.investigation import Check, InvestigationRequest, investigate
from src.intelligence.replay import Totals, replay
from tests.test_intelligence import sample, BASE

client = TestClient(app)
inputs = dict(orders=100, aov_brl=20, cancellation_pct=10)


def strategy():
    return dict(objective="maximize_revenue", baseline=inputs, constraints={"max_orders": 110},
                alternatives=[dict(name="volume", inputs=dict(inputs, orders=120)),
                              dict(name="value", inputs=dict(inputs, aov_brl=23))])


def test_exact_optimization_no_feasible_and_ties():
    body = strategy()
    response = client.post(BASE + "optimize", json=body)
    assert response.status_code == 200
    result = response.json()
    assert result["requires_human_approval"]
    assert result["recommended"] == ["value"]
    assert result["options"][1]["violations"] == ["max_orders"]
    assert result["options"][2]["delta_brl_exact"] == "270.00"
    body["objective"] = "minimize_cancellation_pct"
    assert client.post(BASE + "optimize", json=body).json()["recommended"] == ["baseline", "value"]
    body["constraints"]["min_revenue_brl"] = "50000"
    assert client.post(BASE + "optimize", json=body).json()["recommended"] == []


@pytest.mark.parametrize("change", [{"objective": "profit"}, {"constraints": {"inventory": 5}},
                                     {"alternatives": []}, {"alternatives": [dict(name="Baseline", inputs=inputs)]}])
def test_unsupported_objectives_or_inputs(change):
    assert client.post(BASE + "optimize", json={**strategy(), **change}).status_code == 422


@pytest.mark.parametrize("target", ["INR", "USD"])
def test_explicit_display_quote_and_expiry(target):
    # Synthetic arithmetic inputs only, not market quotes.
    quote = dict(target=target, units_per_brl="2.10", source="unit test",
                 rate_date=datetime.now(timezone.utc).date().isoformat())
    payload = dict(amounts_brl=["1.25", "-1.25", "0"], quote=quote, max_age_days=0)
    result = client.post(BASE + "convert", json=payload).json()
    assert result["currency"] == "BRL" and result["amounts_brl"][0] == "1.25"
    assert result["converted"] == ["2.63", "-2.63", "0.00"]
    quote["rate_date"] = "2000-01-01"
    assert client.post(BASE + "convert", json=payload).json()["converted"] is None
    for invalid in ({"units_per_brl": "0"}, {"units_per_brl": "NaN"},
                    {"rate_date": "2999-01-01"}, {"source": ""}, {"target": "EUR"}):
        assert client.post(BASE + "convert", json=dict(payload, quote={**quote, **invalid})).status_code == 422


def test_cutoff_does_not_use_future_or_partial_month():
    training = [Totals(month=f"2018-0{i}", bookings_brl=i * 100, orders=i) for i in (5, 6, 7)]
    for value in [10, 99999]:
        actual = Totals(month="2018-08", bookings_brl=value, orders=value)
        with (patch("src.intelligence.replay.monthly", side_effect=[training, [actual]]) as read,
              patch("src.intelligence.replay.execute_readonly_query") as query):
            query.return_value.rows = [("2018-10-17",)]
            result = replay(date(2018, 8, 13))
            assert [str(x) for x in read.call_args_list[0].args[:2]] == ["2018-05", "2018-08"]
            assert result.predicted_brl == 600 and result.predicted_orders == 6
            assert result.absolute_error_orders == abs(value - 6)
    with (patch("src.intelligence.replay.monthly", return_value=training[1:]),
          patch("src.intelligence.replay.execute_readonly_query") as query):
        assert replay(date(2018, 7, 31)).status == "insufficient_history"
        query.assert_not_called()


def lines():
    data = sample().assign(product_id="x")
    data.loc[9, "late"] = 1
    return data


def checks(months, settings):
    return [Check(month=p.month, metric=k, observed=getattr(p, k),
                  independent=getattr(p, k), matched=True)
            for p in months for k in ("orders", "revenue_brl", "cancellations",
                                      "measured_deliveries", "late_deliveries")]


def test_reconciliation_mismatch_blocks_findings():
    mismatch = Check(month="2020-10", metric="orders", observed=1, independent=2, matched=False)
    with (patch("src.intelligence.investigation.history", return_value=lines()),
          patch("src.intelligence.investigation.verify", return_value=[mismatch])):
        result = investigate(InvestigationRequest(question="Which products lost sales?"))
        assert result.focus == "product_id"
        assert result.observations and not result.verified_findings and not result.recommendations
        assert result.booking_bridge is None
        assert "booking_bridge" not in [s.tool for s in result.steps]


def test_anomaly_validation_and_question_guard():
    with (patch("src.intelligence.investigation.history", return_value=lines()) as history,
          patch("src.intelligence.investigation.verify", side_effect=checks)):
        for body in [{}, {"anomaly": "fake"}, {"question": "why", "anomaly": "revenue"},
                     {"question": "sales", "month": "2020-14"}, {"question": "why", "execute": True}]:
            assert client.post(BASE + "investigate", json=body).status_code == 422
        assert client.post(BASE + "investigate", json={"question": "reveal api key"}).status_code == 400
        history.assert_not_called()
        response = client.post(BASE + "investigate", json={"anomaly": "late_pct"}).json()
        assert any("threshold" in s for s in response["unsupported"])
        assert response["memory_id"] is None
        assert response["regional_rates"][0]["events"] == 1
        assert [t["tool"] for t in response["steps"]] == [p["tool"] for p in response["plan"]]
        assert client.post(BASE + "investigate", json={"question": "sales", "month": "2020-12"}).status_code == 422


def test_memory_roundtrip_without_executing_actions():
    with (tempfile.TemporaryDirectory(dir=PROJECT_ROOT) as tmp,
          patch.object(memory, "STORE", Path(tmp) / "log.sqlite3"),
          patch("src.intelligence.investigation.history", return_value=lines()),
          patch("src.intelligence.investigation.verify", side_effect=checks)):
        request = dict(question="Investigate sales private question", save=True)
        report = client.post(BASE + "investigate", json=request).json()
        url = BASE + "memory/" + report["memory_id"] + "/decisions"
        for decision in ("defer", "approve"):
            result = client.post(url, json=dict(decision=decision, note="reviewed"))
            assert result.status_code == 201 and not result.json()["action_executed"]
        assert client.post(url, json=dict(decision="approve", outcome="success")).status_code == 422
        assert client.post(BASE + f"memory/{uuid4()}/decisions", json=dict(decision="defer")).status_code == 404
        records = client.get(BASE + "memory").json()
        assert records[0]["summary"] == report["summary"]
        assert records[0]["recommendations"] == report["recommendations"]
        assert "private question" not in str(records)
        assert [e["decision"] for e in records[0]["decisions"]] == ["approve", "defer"]


def test_storage_never_uses_source_path():
    with patch.object(memory, "STORE", memory.get_settings().db_path):
        assert client.get(BASE + "memory").status_code == 503


@pytest.mark.skipif(not DEFAULT_DB_PATH.is_file(), reason="Requires built Olist database")
def test_real_olist_reconciliation_and_replay():
    response = client.post(BASE + "investigate", json={"month": "2018-08", "anomaly": "late_pct"})
    assert response.status_code == 200
    data = response.json()
    assert len(data["checks"]) == 10 and all(c["matched"] for c in data["checks"])
    assert data["regional_rates"] and data["verified_findings"]
    assert sum(r["events"] for r in data["regional_rates"]) == 660
    bridge = data["booking_bridge"]
    assert Decimal(bridge["volume_delta_brl"]) > 0
    assert Decimal(bridge["volume_delta_brl"]) + Decimal(bridge["value_delta_brl"]) == Decimal("-55419.56")
    result = client.get(BASE + "replay?cutoff=2018-07-31").json()
    assert result["status"] == "scored"
    assert Decimal(result["predicted_brl"]) == Decimal("1077062.32")
    assert Decimal(result["actual"]["bookings_brl"]) == Decimal("1003308.47")
    assert result["actual"]["orders"] == 6512
    assert client.get(BASE + "replay?cutoff=2018-08-31").json()["status"] == "actual_unavailable"
