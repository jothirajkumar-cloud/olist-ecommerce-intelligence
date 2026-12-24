from dataclasses import replace
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.config import DEFAULT_DB_PATH, get_settings
from src.intelligence.center import center
from src.intelligence.prediction import delivery, forecast, state_promise_rates
from src.intelligence.profiles import customers, sellers

BASE = "/api/v1/intelligence/"


def sample(n=12):
    dates = pd.date_range("2020-01-01", periods=n, freq="MS")
    return pd.DataFrame(dict(
        purchased=dates, delivered=dates + pd.Timedelta(days=1),
        month=dates.to_period("M"), late=0., canceled=False, status="delivered",
        revenue=range(1, n + 1), order_id=range(n), customer="a",
        seller="s", region="r", category="c"))


def test_forecast_rolling_errors_and_gaps():
    data = sample()
    result = forecast(data)
    assert result.target_month == "2020-11"
    assert result.sales_brl.prediction == 9
    assert result.sales_brl.mae == 2
    assert result.demand_orders.mae == 0
    assert len(result.validation_months) == 7
    data.loc[10:, "revenue"] = 9999
    assert forecast(data) == result
    assert forecast(data.drop(6)).sales_brl is None


def test_delivery_uses_only_observed_labels_at_split():
    data = sample()
    data.loc[6, "delivered"] = pd.Timestamp("2020-09-01")
    data.loc[6:7, "late"] = 1.
    result = delivery(data)
    assert result.validation_start == "2020-08-01"
    assert result.validation_orders == 3
    assert result.brier_score == pytest.approx(1 / 3)
    assert result.beats_baseline is False
    assert result.regions[0].observations == 11


def test_anomaly_alerts_and_order_grain():
    data = sample()
    data.loc[9, "revenue"] = 100
    data = data.loc[data.index.repeat(30)].reset_index(drop=True)
    data.order_id = data.index
    data.loc[270:272, ["canceled", "late"]] = [True, 1.]
    lines = pd.concat([data, data.iloc[[270]]])
    result = center(lines, 5)
    assert result.trend[-1].anomaly
    assert result.trend[-1].orders == 30
    assert len(result.alerts) == 2
    assert all(alert.increase_points == 10 and alert.suggested_check for alert in result.alerts)
    assert result.contributions["seller"][0].revenue_brl == 3100
    assert sellers(lines, 5).sellers[0].orders == 300


def test_unique_customer_rfm():
    result = customers(sample())
    assert result.segments[0].segment == "loyal"
    assert result.segments[0].mean_frequency == 12
    assert result.segments[0].monetary_brl == 78


@pytest.mark.parametrize("route", ["center", "forecast", "delivery-risk", "customers", "sellers"])
def test_empty_history(route):
    with (patch("src.api.routers.intelligence.history", return_value=sample(0)),
          patch("src.api.routers.intelligence.get_settings",
                return_value=replace(get_settings(), cache_ttl_seconds=0))):
        response = TestClient(app).get(BASE + route)
        assert response.status_code == 200
        assert response.json()["currency"] == "BRL"


def test_scenario_validation_and_zero():
    client = TestClient(app)
    values = dict(orders=10, aov_brl=20, cancellation_pct=10)
    body = dict(baseline=values, alternative=dict(values, orders=15))
    result = client.post(BASE + "simulate", json=body).json()
    assert result["delta_brl"] == 90
    assert result["change_pct"] == 50
    assert result["currency"] == "BRL"
    values["cancellation_pct"] = 100
    assert client.post(BASE + "simulate", json=body).json()["change_pct"] is None
    values["cancellation_pct"] = 101
    assert client.post(BASE + "simulate", json=body).status_code == 422
    assert client.get(BASE + "center?limit=0").status_code == 422


@pytest.mark.skipif(not DEFAULT_DB_PATH.is_file(), reason="Requires built Olist database")
def test_olist_intelligence_contracts():
    client = TestClient(app)
    for path, field in (("center", "trend"), ("forecast", "validation_months"),
                        ("customers", "segments"), ("delivery-risk", "regions"),
                        ("sellers", "sellers")):
        response = client.get(BASE + path)
        assert response.status_code == 200
        assert response.json()[field]
        assert response.json()["currency"] == "BRL"
        if get_settings().cache_ttl_seconds > 0:
            with patch("src.api.routers.intelligence.history", side_effect=AssertionError):
                assert client.get(BASE + path).json() == response.json()


def test_replay_cannot_read_target_or_future():
    data = sample()
    result = forecast(data)
    assert result.sales_brl.previous_month_mae == 1
    assert result.replay[-1].actual_brl == 10
    data.loc[9:, "revenue"] = 5000
    assert forecast(data).replay[-1].predicted_brl == result.replay[-1].predicted_brl == 8


def test_investigate_disappearing_category_and_flat_history():
    data = sample()
    data["revenue"] = 100
    data.loc[9, ["category", "revenue"]] = ["new", 10]
    report = center(data, 1)
    assert report.trend[-1].anomaly_reason == "flat_history_change"
    assert report.trend[-1].z_score is None
    assert report.contributions["category"][0].name == "new"
    assert report.largest_changes["category"][0].delta_brl == -100


def test_state_promise_fallback_and_unavailable_labels():
    data = sample().assign(state="SP", promise_week=2)
    data.loc[6, "delivered"] = pd.Timestamp("2020-09-01")
    data.loc[6:7, "late"] = 1.
    data.loc[8, "delivered"] = pd.NaT
    result = delivery(data)
    assert result.validation_missing_outcomes == 1
    assert result.state_promise_brier == 0.5
    features = data.iloc[:2].assign(state=["RJ", "SP"], promise_week=[2, None])
    assert (state_promise_rates(data, features) == data.late.mean()).all()


def test_exact_cents_at_input_limit():
    inputs = dict(orders=10**9, aov_brl=10**6, cancellation_pct=0)
    body = dict(baseline=inputs, alternative=dict(inputs, cancellation_pct=1e-15))
    result = TestClient(app).post(BASE + "simulate", json=body).json()
    assert result["alternative"]["revenue_brl_exact"] == "999999999999999.99"
    assert result["delta_brl_exact"] == "-0.01"


def test_database_errors_are_sanitized():
    from src.db.connection import DatabaseSecurityError

    with patch("src.db.connection._validate_db_path", side_effect=DatabaseSecurityError("private-path")):
        response = TestClient(app).get(BASE + "forecast")
        assert response.status_code == 400
        assert "private-path" not in response.text


def test_missing_database_and_inr_relabelling_rejected():
    client = TestClient(app)
    with patch("src.db.connection._validate_db_path", side_effect=FileNotFoundError):
        assert client.get(BASE + "sellers").status_code == 503
    values = dict(orders=1, aov_brl=1, cancellation_pct=0)
    body = dict(baseline=values, alternative=values, currency="INR")
    assert client.post(BASE + "simulate", json=body).status_code == 422


def test_state_promise_pooling():
    train = pd.DataFrame({"state": ["SP", "RJ"], "promise_week": [1, 1], "late": [1., 0.]})
    rates = state_promise_rates(train, train)
    assert list(rates) == pytest.approx([51 / 101, 50 / 101])
